# -*- coding: utf-8 -*-
"""Testes da v2.16: ações por aparelho nas Configurações, painel de status ao
clicar no widget e verificação de atualizações sob demanda (link + SHA-256).
"""
import json
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_core as core
import logi_ui as ui


class _Resp:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _release_payload(tag="v2.16", exe_sha="a" * 64, rar_sha="b" * 64):
    return {
        "tag_name": tag,
        "html_url": "https://github.com/Manhanizika/Logi-Bateria/releases/tag/" + tag,
        "body": "Notas da versão 2.16",
        "assets": [
            {"name": "LogiBateria.exe", "digest": "sha256:" + exe_sha},
            {"name": "LogiBateria-2.16.rar", "digest": "sha256:" + rar_sha},
        ],
    }


class AtualizacoesTest(unittest.TestCase):
    def test_comparar_versoes(self):
        self.assertTrue(ui.is_newer_version("v2.16", "2.15"))
        self.assertTrue(ui.is_newer_version("2.16.0", "2.15.9"))
        self.assertFalse(ui.is_newer_version("v2.15", "2.15"))
        self.assertFalse(ui.is_newer_version("2.14", "2.15"))
        self.assertFalse(ui.is_newer_version("", "2.15"))
        self.assertFalse(ui.is_newer_version(None, "2.15"))
        self.assertEqual(ui.parse_version("v2.16.0.0"), (2, 16, 0, 0))

    def test_extrair_release_com_sha_dos_assets(self):
        info = ui.extract_release_info(_release_payload(), current="2.15")
        self.assertEqual(info["version"], "2.16")
        self.assertTrue(info["newer"])
        self.assertEqual(info["exe_sha256"], "a" * 64)
        self.assertEqual(info["rar_sha256"], "b" * 64)
        self.assertIn("/releases/tag/v2.16", info["url"])
        self.assertEqual(info["notes"], "Notas da versão 2.16")

    def test_extrair_release_com_sha_no_corpo(self):
        exe_sha, rar_sha = "1" * 64, "2" * 64
        payload = {
            "tag_name": "v2.16",
            "body": (f"LogiBateria.exe SHA-256: {exe_sha}\n"
                     f"LogiBateria.rar SHA-256: {rar_sha}"),
            "assets": [],
        }
        info = ui.extract_release_info(payload, current="2.16")
        self.assertFalse(info["newer"])
        self.assertEqual(info["exe_sha256"], exe_sha)
        self.assertEqual(info["rar_sha256"], rar_sha)

    def test_mensagem_mostra_link_e_sha256(self):
        info = ui.extract_release_info(_release_payload(), current="2.15")
        info["ok"] = True
        texto = ui.format_update_message(info)
        self.assertIn("Atualização disponível", texto)
        self.assertIn("https://github.com/Manhanizika/Logi-Bateria/releases/tag/v2.16", texto)
        self.assertIn("LogiBateria.exe SHA-256: " + "a" * 64, texto)
        self.assertIn("LogiBateria.rar SHA-256: " + "b" * 64, texto)
        self.assertIn("nada é verificado em segundo plano", texto)

        atual = ui.extract_release_info(_release_payload(tag="v2.16"), current="2.16")
        atual["ok"] = True
        self.assertIn("versão mais recente", ui.format_update_message(atual))

    def test_fetch_sucesso_e_falha_com_mocks(self):
        payload = json.dumps(_release_payload()).encode("utf-8")
        opener = mock.Mock(return_value=_Resp(payload))
        info = ui.fetch_latest_release(current="2.15", opener=opener, timeout=3)
        self.assertTrue(info["ok"])
        self.assertTrue(info["newer"])
        self.assertEqual(info["exe_sha256"], "a" * 64)
        req = opener.call_args[0][0]
        self.assertIn("api.github.com", req.full_url)
        self.assertEqual(opener.call_args[1]["timeout"], 3)

        def falha(*_a, **_k):
            raise OSError("sem internet")

        with mock.patch.object(ui, "log_error"):
            erro = ui.fetch_latest_release(current="2.15", opener=falha)
        self.assertFalse(erro["ok"])
        self.assertIn("sem internet", erro["error"])
        msg = ui.format_update_message(erro)
        self.assertIn("Não foi possível verificar atualizações", msg)
        self.assertIn("nada é verificado em segundo plano", msg)

    def test_checagem_so_acontece_ao_clicar(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "cfg.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({}, f)
            with mock.patch.object(ui, "CONFIG_PATH", cfg_path), \
                    mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "n.json")):
                cfg = ui.Config()
            m = _FakeM(cfg)
            with mock.patch.object(ui, "check_updates_async") as checar, \
                    mock.patch.object(ui, "headset_dongle_present", return_value=False):
                model = ui.build_menu_model(m, lambda: None, appearance=True)
                checar.assert_not_called()
            item = _menu_find(model, "Verificar atualizações...")
            self.assertIsNotNone(item)
            with mock.patch.object(ui, "check_updates_async") as checar:
                item[2]()
            checar.assert_called_once_with()

    def test_check_updates_async_chama_on_done(self):
        info = {"ok": True, "version": "2.16", "current": "2.15", "newer": True,
                "url": ui.RELEASES_URL, "exe_sha256": "a" * 64}
        done = mock.Mock()
        with mock.patch.object(ui, "fetch_latest_release", return_value=info) as fetch:
            self.assertTrue(ui.check_updates_async(on_done=done))
            # espera a thread terminar
            limite = time.time() + 2
            while not done.called and time.time() < limite:
                time.sleep(0.01)
        fetch.assert_called_once_with()
        done.assert_called_once_with(info)


class _FakeConfig:
    def __init__(self):
        self.data = {"names": {}, "icons": {}, "thresholds": {}, "low_threshold": 15,
                     "hidden": [], "sort": "icon", "device_order": [],
                     "show_eta_widget": True, "animate_charge": True, "compact": False,
                     "scale": 100, "color_normal": None, "color_low": None,
                     "monitor": 0, "snooze_until": 0, "quiet_enabled": False,
                     "quiet_start": 22 * 60, "quiet_end": 7 * 60, "quiet_keep_low": True,
                     "mute_all": False, "notify_mode": "normal", "poll_seconds": 60,
                     "devices": {}, "hotkeys": {}}

    def display_name(self, name):
        return self.data["names"].get(name) or name

    def is_hidden(self, name):
        return name in self.data["hidden"]

    def threshold(self, name):
        return self.data["thresholds"].get(name, self.data["low_threshold"])

    def set_name(self, name, text):
        if text:
            self.data["names"][name] = text
        else:
            self.data["names"].pop(name, None)

    def set_icon(self, name, kind):
        if kind:
            self.data["icons"][name] = kind
        else:
            self.data["icons"].pop(name, None)


class _FakeM:
    def __init__(self, cfg, devices=None):
        self.config = cfg
        self.devices = devices or {}
        self.refresh = types.SimpleNamespace(set=mock.Mock())
        self.on_update = mock.Mock()
        self.hotkeys = None

    def display(self, name):
        return self.config.display_name(name)

    def kind_of(self, name):
        return self.config.data["icons"].get(name) or ui.device_kind(name)

    def threshold(self, name):
        return self.config.threshold(name)

    def label(self, name, r):
        return f"{self.display(name)}: {r.pct}%"

    def ordered_devices(self):
        return ui.sort_devices(list(self.devices.items()),
                               self.config.data.get("sort", "icon"),
                               self.display, self.kind_of,
                               self.config.data.get("device_order", []))

    def config_device_names(self):
        return list(self.devices)

    def charge_eta(self, name, r, now=None):
        return 35 if r.charging else None

    def discharge_eta(self, name, r, now=None):
        return None if r.charging else 780


def _menu_find(model, title):
    for it in model:
        if it[0] in ("item", "sub") and it[1] == title:
            return it
        if it[0] == "sub":
            achou = _menu_find(it[2], title)
            if achou is not None:
                return achou
    return None


class ConfigAcoesAparelhoTest(unittest.TestCase):
    def _cfg(self, tmp):
        path = os.path.join(tmp, "cfg.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({}, f)
        with mock.patch.object(ui, "CONFIG_PATH", path), \
                mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "n.json")):
            return ui.Config()

    def test_renomear_ocultar_icone_e_limite(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            self.assertEqual(ui.apply_device_rename(cfg, "Mouse", "  Mouse do escritório  "),
                             "Mouse do escritório")
            self.assertEqual(cfg.data["names"]["Mouse"], "Mouse do escritório")
            self.assertEqual(ui.apply_device_rename(cfg, "Mouse", "Mouse"), "Mouse")
            self.assertNotIn("Mouse", cfg.data["names"])
            self.assertEqual(ui.apply_device_rename(cfg, "Mouse", "   "), "Mouse")

            cfg.toggle_hidden("Mouse")
            self.assertTrue(cfg.is_hidden("Mouse"))
            cfg.toggle_hidden("Mouse")
            self.assertFalse(cfg.is_hidden("Mouse"))

            cfg.set_icon("Mouse", "keyboard")
            self.assertEqual(cfg.data["icons"]["Mouse"], "keyboard")
            cfg.set_icon("Mouse", None)
            self.assertNotIn("Mouse", cfg.data["icons"])

            cfg.set_threshold("Mouse", 30)
            self.assertEqual(cfg.threshold("Mouse"), 30)
            cfg.set_threshold("Mouse", None)
            self.assertEqual(cfg.threshold("Mouse"), 15)

    def test_configuracoes_tem_secao_e_acoes_por_aparelho(self):
        chaves = [k for k, _, _ in ui.SETTINGS_SECTIONS]
        self.assertIn("dispositivos", chaves)
        self.assertIn("dispositivos", ui.SETTINGS_PAGE_INFO)
        for metodo in ("_page_dispositivos", "_rename_device_dialog",
                       "_toggle_device_hidden", "_move_device", "_use_general_threshold",
                       "_page_avisos", "_run_update_check"):
            self.assertTrue(callable(getattr(ui.SettingsWindow, metodo, None)), metodo)
        self.assertEqual([rot for _, rot in ui.SNOOZE_PRESETS],
                         ["Silenciar por 1 hora", "Silenciar por 8 horas",
                          "Silenciar até amanhã (08:00)"])


class PainelStatusTest(unittest.TestCase):
    def test_entradas_status_com_autonomia_e_carga(self):
        cfg = _FakeConfig()
        agora = time.time()
        m = _FakeM(cfg, {
            "Mouse": core.Reading(78, False, agora - 30, "Logitech"),
            "Fone": core.Reading(56, True, agora - 10, "Bluetooth"),
            "Teclado": core.Reading(10, False, agora - core.STALE_AFTER - 100, "HID"),
        })
        entradas = ui.device_status_entries(m, now=agora)
        self.assertEqual([e["name"] for e in entradas], ["Fone", "Mouse", "Teclado"])
        mouse = [e for e in entradas if e["name"] == "Mouse"][0]
        self.assertFalse(mouse["charging"])
        self.assertIn("Autonomia estimada", mouse["eta_text"])
        self.assertIn("13 h", mouse["eta_text"])
        self.assertIn("Última leitura:", mouse["last_read"])
        self.assertIn("Logitech", mouse["last_read"])
        fone = [e for e in entradas if e["name"] == "Fone"][0]
        self.assertTrue(fone["charging"])
        self.assertIn("Carregando", fone["eta_text"])
        self.assertIn("35 min", fone["eta_text"])
        teclado = [e for e in entradas if e["name"] == "Teclado"][0]
        self.assertTrue(teclado["stale"])
        self.assertTrue(teclado["low"])
        self.assertEqual(teclado["eta_text"], "Sem resposta recente")
        self.assertIn("desatualizada", teclado["last_read"])
        chave = ui.status_panel_key(entradas)
        entradas[0]["pct"] = 57
        self.assertNotEqual(chave, ui.status_panel_key(entradas))

    def test_clique_esquerdo_abre_painel_e_direito_abre_menu(self):
        if not hasattr(ui, "TaskbarWidget"):
            self.skipTest("somente Windows")
        w = object.__new__(ui.TaskbarWidget)
        w.hwnd = 123
        w.msg_taskbar_created = 777
        w.m = object()
        w._taskbars = lambda: ["bar", "sec"]
        w.show_menu = mock.Mock()
        w.u = types.SimpleNamespace(DefWindowProcW=mock.Mock(return_value=0),
                                    PostQuitMessage=mock.Mock())
        with mock.patch.object(ui, "open_status_panel") as abrir:
            ret = w._wndproc(123, ui.WM_LBUTTONUP, 0, 0)
        self.assertEqual(ret, 0)
        abrir.assert_called_once_with(w.m, n_monitors=2)
        w.show_menu.assert_not_called()

        with mock.patch.object(ui, "open_status_panel") as abrir:
            ret = w._wndproc(123, ui.WM_RBUTTONUP, 0, 0)
        self.assertEqual(ret, 0)
        abrir.assert_not_called()
        w.show_menu.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
