# -*- coding: utf-8 -*-
"""Testes da v2.17 (bloco 1: ajuda e comunicação).

Cobre boas-vindas na primeira execução, novidades ao atualizar, ajuda/manual e
F1, página Sobre (link, Copiar SHA-256 e horário da verificação), assistente
(Copiar relatório e Abrir issue no GitHub) e o indicador ≈ / legendas.
"""
import json
import os
import sys
import tempfile
import time
import types
import unittest
import urllib.parse
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_core as core
import logi_ui as ui


class _FakeClipboard:
    def __init__(self):
        self.text = None
        self.updated = False

    def clipboard_clear(self):
        self.text = None

    def clipboard_append(self, text):
        self.text = text

    def update_idletasks(self):
        self.updated = True


class BoasVindasENovidadesTest(unittest.TestCase):
    def _open(self, initial=None):
        tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        path = os.path.join(tmp, "cfg.json")
        if initial is not None:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(initial, f)
        p1 = mock.patch.object(ui, "CONFIG_PATH", path)
        p2 = mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "n.json"))
        p1.start()
        p2.start()
        self.addCleanup(p2.stop)
        self.addCleanup(p1.stop)
        return ui.Config(), path

    def test_primeira_execucao_e_boas_vindas(self):
        cfg, path = self._open()
        self.assertTrue(cfg.first_run)
        self.assertFalse(cfg.data["welcome_seen"])
        self.assertEqual(cfg.data["seen_version"], "")
        self.assertEqual(ui.startup_notice(cfg), "welcome")
        self.assertTrue(ui.welcome_pending(cfg))

        cfg.mark_welcome_shown(False)
        self.assertFalse(cfg.data["welcome_seen"])
        self.assertEqual(cfg.data["seen_version"], ui.APP_VERSION)
        self.assertEqual(ui.startup_notice(cfg), "welcome")

        cfg.mark_welcome_shown(True)
        self.assertTrue(cfg.data["welcome_seen"])
        self.assertIsNone(ui.startup_notice(cfg))
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertTrue(saved["welcome_seen"])
        self.assertEqual(saved["seen_version"], ui.APP_VERSION)

    def test_preferencias_antigas_ja_passed_pelas_boas_vindas(self):
        cfg, _ = self._open({"compact": True})
        self.assertFalse(cfg.first_run)
        self.assertTrue(cfg.data["welcome_seen"])
        self.assertEqual(cfg.data["seen_version"], "")
        self.assertFalse(ui.welcome_pending(cfg))
        self.assertTrue(ui.version_news_pending(cfg, "2.17"))
        self.assertEqual(ui.startup_notice(cfg, "2.17"), "news")

    def test_novidades_so_uma_vez_por_versao(self):
        cfg, path = self._open({"welcome_seen": True, "seen_version": "2.16"})
        self.assertEqual(cfg.data["seen_version"], "2.16")
        self.assertEqual(ui.startup_notice(cfg, "2.17"), "news")
        self.assertIsNone(ui.startup_notice(cfg, "2.16"))
        cfg.mark_version_seen("2.17")
        self.assertIsNone(ui.startup_notice(cfg, "2.17"))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["seen_version"], "2.17")

    def test_versao_vista_invalida_e_sanitizada(self):
        cfg, _ = self._open({"welcome_seen": True, "seen_version": "??"})
        self.assertEqual(cfg.data["seen_version"], "")
        self.assertEqual(ui.startup_notice(cfg, "2.17"), "news")

    def test_startup_notice_abre_a_janela_certa(self):
        cfg, _ = self._open()
        cfg.data["welcome_seen"] = False
        with mock.patch.object(ui, "open_welcome_window") as bem, \
                mock.patch.object(ui, "open_news_window") as news:
            self.assertEqual(ui.maybe_show_startup_notice(cfg), "welcome")
            bem.assert_called_once_with(cfg)
            news.assert_not_called()

        cfg.data["welcome_seen"] = True
        cfg.data["seen_version"] = ""
        with mock.patch.object(ui, "open_welcome_window") as bem, \
                mock.patch.object(ui, "open_news_window") as news:
            self.assertEqual(ui.maybe_show_startup_notice(cfg), "news")
            news.assert_called_once_with(cfg)
            bem.assert_not_called()

        cfg.data["seen_version"] = ui.APP_VERSION
        with mock.patch.object(ui, "open_welcome_window") as bem, \
                mock.patch.object(ui, "open_news_window") as news:
            self.assertIsNone(ui.maybe_show_startup_notice(cfg))
            bem.assert_not_called()
            news.assert_not_called()

    def test_textos_das_boas_vindas(self):
        texto = ui.welcome_message()
        self.assertIn("Clique esquerdo", texto)
        self.assertIn("Clique direito", texto)
        self.assertIn("Nada é enviado pela internet", texto)
        self.assertEqual(len(ui.WELCOME_POINTS), 3)

    def test_notas_da_versao_e_changelog(self):
        with mock.patch.object(ui, "doc_path", return_value=None):
            notas = ui.version_notes("2.17")
        self.assertIn("Boas-vindas", notas)
        self.assertIn("Copiar SHA-256", notas)
        self.assertIn("Abrir issue no GitHub", notas)

        changelog = (
            "# Changelog\n\n"
            "## 2.17 — Teste\n\n"
            "### Novidades\n"
            "- item novo\n\n"
            "## 2.16 — Antigo\n"
            "- item velho\n"
        )
        secao = ui._extract_changelog_section(changelog, "2.17")
        self.assertIn("item novo", secao)
        self.assertNotIn("item velho", secao)
        self.assertNotIn("— Teste", secao)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "CHANGELOG.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(changelog)
            with mock.patch.object(ui, "doc_path", side_effect=lambda n: path
                                   if n == "CHANGELOG.md" else None):
                notas = ui.version_notes("2.17")
        self.assertIn("item novo", notas)

        texto = ui.markdown_to_text("## Título\n### Sub\n- item **forte** `x`")
        self.assertIn("Título", texto)
        self.assertIn("▸ Sub", texto)
        self.assertIn("• item forte x", texto)


class AjudaEManualTest(unittest.TestCase):
    def test_secoes_e_texto_de_ajuda(self):
        texto = ui.help_window_text()
        for chave in ("Como usar", "Tempos estimados e ≈", "Sem resposta recente",
                      "Oculto ≠ desconectado", "Privacidade", "Atalhos", "F1"):
            self.assertIn(chave, texto)
        self.assertEqual(len(ui.help_sections()), len(ui.HELP_SECTIONS))

    def test_manual_e_changelog_abrem_documento_local_com_fallback(self):
        with mock.patch.object(ui, "open_local_document") as abrir:
            ui.open_manual()
            abrir.assert_called_once_with("LEIA-ME.md", ui.MANUAL_URL)
        with mock.patch.object(ui, "open_local_document") as abrir:
            ui.open_changelog()
            abrir.assert_called_once_with("CHANGELOG.md", ui.CHANGELOG_URL)

    def test_doc_path_encontra_arquivo_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            alvo = os.path.join(tmp, "LEIA-ME.md")
            with open(alvo, "w", encoding="utf-8") as f:
                f.write("manual")
            with mock.patch.object(ui, "_doc_candidates", return_value=[alvo]):
                self.assertEqual(ui.doc_path("LEIA-ME.md"), alvo)
            with mock.patch.object(ui, "_doc_candidates", return_value=[alvo + ".nao"]):
                self.assertIsNone(ui.doc_path("LEIA-ME.md"))
            falso_os = types.SimpleNamespace(path=os.path, startfile=mock.Mock())
            with mock.patch.object(ui, "_doc_candidates", return_value=[alvo]), \
                    mock.patch.object(ui, "IS_WIN", True), \
                    mock.patch.object(ui, "os", falso_os):
                self.assertEqual(ui.open_local_document("LEIA-ME.md"), alvo)
                falso_os.startfile.assert_called_once_with(alvo)

    def test_open_help_abre_janela_e_open_url_so_por_clique(self):
        with mock.patch.object(ui, "open_help_window") as janela:
            self.assertTrue(ui.open_help())
            janela.assert_called_once_with()
        with mock.patch.object(ui.webbrowser, "open", return_value=True) as nav:
            self.assertTrue(ui.open_url(ui.MANUAL_URL))
            nav.assert_called_once_with(ui.MANUAL_URL, new=2)
        with mock.patch.object(ui.webbrowser, "open") as nav:
            self.assertFalse(ui.open_url(""))
            self.assertFalse(ui.open_url(None))
            nav.assert_not_called()

    def test_copiar_para_area_de_transferencia(self):
        clip = _FakeClipboard()
        self.assertTrue(ui.copy_to_clipboard(clip, "texto de teste"))
        self.assertEqual(clip.text, "texto de teste")
        self.assertTrue(clip.updated)
        self.assertTrue(ui.copy_to_clipboard(clip, 123))
        self.assertEqual(clip.text, "123")

        class _Falha:
            def clipboard_clear(self):
                raise RuntimeError("sem clipboard")

        with mock.patch.object(ui, "log_error"):
            self.assertFalse(ui.copy_to_clipboard(_Falha(), "x"))

    def test_f1_chamado_em_funcoes_e_menu_tem_ajuda(self):
        cfg = types.SimpleNamespace(
            data=dict(ui.Config.DEFAULTS),
            display_name=lambda n: n,
            is_hidden=lambda n: False,
            threshold=lambda n: ui.Config.DEFAULTS["low_threshold"],
            enabled_raw=lambda n, k: True)
        m = types.SimpleNamespace(
            config=cfg, devices={}, ordered_devices=lambda: [],
            config_device_names=lambda: [],
            refresh=types.SimpleNamespace(set=mock.Mock()),
            on_update=mock.Mock())
        with mock.patch.object(ui, "headset_dongle_present", return_value=False), \
                mock.patch.object(ui, "autostart_enabled", return_value=False), \
                mock.patch.object(ui, "open_help") as ajuda, \
                mock.patch.object(ui, "open_url") as url:
            model = ui.build_menu_model(m, lambda: None, appearance=False)
            ajuda.assert_not_called()
            url.assert_not_called()
            item = [it for it in model if it[0] == "item"
                    and it[1] == "Ajuda / Manual..."]
            self.assertEqual(len(item), 1)
            item[0][2]()
            ajuda.assert_called_once_with()


class SobreEAtualizacoesTest(unittest.TestCase):
    def test_link_da_release(self):
        self.assertEqual(ui.release_page_url(None), ui.RELEASES_URL)
        self.assertEqual(ui.release_page_url({"url": "https://exemplo/r"}), "https://exemplo/r")
        self.assertEqual(ui.release_page_url({"url": ""}), ui.RELEASES_URL)

    def test_sha_para_copiar(self):
        info = {"exe_sha256": "a" * 64, "rar_sha256": "b" * 64}
        texto = ui.update_sha256_text(info)
        self.assertIn("LogiBateria.exe SHA-256: " + "a" * 64, texto)
        self.assertIn("LogiBateria.rar SHA-256: " + "b" * 64, texto)
        self.assertEqual(ui.update_sha256_text({"sha256": "c" * 64}),
                         "LogiBateria.exe SHA-256: " + "c" * 64)
        self.assertEqual(ui.update_sha256_text({}), "")

    def test_mensagem_com_horario_da_verificacao_manual(self):
        agora = time.mktime((2026, 12, 26, 14, 35, 0, 0, 0, -1))
        quando = time.strftime("%H:%M", time.localtime(agora))
        atual = {"ok": True, "current": "2.17", "version": "2.17", "newer": False,
                 "url": "https://github.com/Manhanizika/Logi-Bateria/releases/tag/v2.17",
                 "exe_sha256": "a" * 64, "notes": "Notas"}
        msg = ui.format_update_message(atual, now=agora)
        self.assertIn("Você está na versão mais recente", msg)
        self.assertIn(f"verificado manualmente agora às {quando}.", msg)
        self.assertIn("LogiBateria.exe SHA-256: " + "a" * 64, msg)
        self.assertIn("nada é verificado em segundo plano", msg)

        nova = {"ok": True, "current": "2.17", "version": "2.18", "newer": True,
                "url": "https://exemplo/v218", "rar_sha256": "b" * 64}
        msg = ui.format_update_message(nova, now=agora)
        self.assertIn("Atualização disponível", msg)
        self.assertIn(f"verificado manualmente agora às {quando}.", msg)

        erro = {"ok": False, "error": "sem rede", "url": ui.RELEASES_URL}
        msg = ui.format_update_message(erro, now=agora)
        self.assertIn(f"tentativa manual às {quando}", msg)
        self.assertIn("sem rede", msg)
        self.assertIn("nada é verificado em segundo plano", msg)

    def test_sobre_copia_sha_e_link(self):
        self.assertTrue(callable(getattr(ui.SettingsWindow, "_copy_update_sha", None)))
        self.assertTrue(callable(getattr(ui.SettingsWindow, "_release_link", None)))
        win = object.__new__(ui.SettingsWindow)
        clip = _FakeClipboard()
        win.root = clip
        win.flash = mock.Mock()
        win._last_update_info = {"exe_sha256": "d" * 64}
        win._copy_update_sha()
        self.assertEqual(clip.text, "LogiBateria.exe SHA-256: " + "d" * 64)
        win.flash.assert_called_once_with("SHA-256 copiado ✓")
        self.assertEqual(win._release_link(), ui.RELEASES_URL)
        win._last_update_info = {"url": "https://exemplo/release"}
        self.assertEqual(win._release_link(), "https://exemplo/release")


class AssistenteCompatibilidadeTest(unittest.TestCase):
    def test_botoes_do_assistente(self):
        self.assertEqual(ui.ASSISTANT_BUTTONS, ("Copiar relatório", "Abrir issue no GitHub"))
        passos = ui.compat_assistant_steps()
        texto = " ".join(t + " " + b for t, b in passos)
        self.assertIn("relatório", texto.lower())
        self.assertIn("github.com/Manhanizika/Logi-Bateria/issues", texto)

    def test_relatorio_para_copiar(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "compatibilidade.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("RELATORIO SALVO")
            self.assertEqual(ui.assistant_report_text(path), "RELATORIO SALVO")

        faltando = os.path.join(tempfile.gettempdir(), "lb_nao_existe_2_17.txt")
        try:
            os.remove(faltando)
        except OSError:
            pass
        with mock.patch.object(ui, "compat_report", return_value="RELATORIO NOVO") as gerar:
            self.assertEqual(ui.assistant_report_text(faltando), "RELATORIO NOVO")
            gerar.assert_called_once_with()
        with mock.patch.object(ui, "compat_report", side_effect=RuntimeError("falhou")), \
                mock.patch.object(ui, "log_error"):
            self.assertEqual(ui.assistant_report_text(faltando), "")

    def test_url_da_issue_com_versao_e_sistema(self):
        url = ui.build_issue_url("2.17", "Windows 11 (teste)")
        self.assertTrue(url.startswith(ui.NEW_ISSUE_URL + "?"))
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        self.assertIn("2.17", q["title"][0])
        self.assertIn("Logi Bateria 2.17", q["body"][0])
        self.assertIn("Sistema: Windows 11 (teste)", q["body"][0])
        self.assertIn("Copiar relatório", q["body"][0])
        self.assertNotIn("http", q["body"][0].split("---")[0])


class _FakeM:
    def __init__(self, cfg, devices):
        self.config = cfg
        self.devices = devices
        self.on_update = None

    def ordered_devices(self):
        return list(self.devices.items())

    def display(self, name):
        return self.config.display_name(name)

    def kind_of(self, name):
        return "gamepad"

    def threshold(self, name):
        return self.config.threshold(name)

    def charge_eta(self, name, r, now=None):
        return None

    def discharge_eta(self, name, r, now=None):
        return None


class _FakeCfg:
    def __init__(self):
        self.data = {"names": {}, "thresholds": {}, "low_threshold": 15}

    def display_name(self, name):
        return self.data["names"].get(name) or name

    def threshold(self, name):
        return self.data["thresholds"].get(name, self.data["low_threshold"])


class IndicadorAproximadoETextosTest(unittest.TestCase):
    def setUp(self):
        self.nome = "Controle 1"
        if self.nome not in ui.APPROX_NAMES:
            ui.APPROX_NAMES.add(self.nome)
            self.addCleanup(ui.APPROX_NAMES.discard, self.nome)

    def test_info_nas_configuracoes_mostra_aproximado_oculto_e_sem_resposta(self):
        agora = time.time()
        info = ui.device_settings_info(
            self.nome, core.Reading(50, True, agora - 10, "XInput"),
            now=agora, hidden=True, original=True)
        texto = " | ".join(info)
        self.assertIn("Percentual aproximado (≈)", texto)
        self.assertIn("≈50% ⚡", texto)
        self.assertIn("Oculto do widget ≠ desconectado", texto)
        self.assertIn(f"Nome original: {self.nome}", texto)

        velho = core.Reading(25, False, agora - core.STALE_AFTER - 10)
        info = ui.device_settings_info(self.nome, velho, now=agora)
        texto = " | ".join(info)
        self.assertIn("Sem resposta recente", texto)
        self.assertIn("≈25%", texto)
        self.assertNotIn("desconectado:", texto)

        sem = ui.device_settings_info("Outro", None, now=agora, approx=False)
        self.assertIn("Sem leitura recente", " | ".join(sem))
        comum = ui.device_settings_info("Outro", core.Reading(80, False, agora),
                                        now=agora, approx=False)
        self.assertNotIn("≈", " | ".join(comum))

    def test_painel_mostra_marcador_e_legendas(self):
        agora = time.time()
        cfg = _FakeCfg()
        m = _FakeM(cfg, {
            self.nome: core.Reading(50, False, agora - 5, "XInput"),
            "Teclado": core.Reading(90, False, agora - core.STALE_AFTER - 5, "HID"),
            "Mouse": core.Reading(70, False, agora - 5, "Logitech"),
        })
        entradas = ui.device_status_entries(m, now=agora)
        por_nome = {e["name"]: e for e in entradas}
        self.assertTrue(por_nome[self.nome]["approx"])
        self.assertFalse(por_nome["Mouse"]["approx"])
        self.assertTrue(por_nome["Teclado"]["stale"])
        notes = ui.status_panel_notes(entradas)
        self.assertIn("≈ = percentual aproximado", notes)
        self.assertIn("Sem resposta recente =", notes)
        self.assertIn("Oculto ≠ desconectado", notes)
        self.assertIn("F1 abre a ajuda", notes)

        # sem aproximado e sem aparelho velho, as legendas específicas somem
        entradas = ui.device_status_entries(_FakeM(cfg, {
            "Mouse": core.Reading(70, False, agora - 5, "Logitech")}), now=agora)
        notes = ui.status_panel_notes(entradas)
        self.assertNotIn("≈ = percentual aproximado", notes)
        self.assertNotIn("Sem resposta recente =", notes)
        self.assertIn("Oculto ≠ desconectado", notes)

        chave = ui.status_panel_key(entradas)
        entradas[0]["approx"] = True
        self.assertNotEqual(chave, ui.status_panel_key(entradas))

    def test_monitor_label_e_tooltip_usam_o_mesmo_aproximado(self):
        self.assertEqual(ui.APPROX_MARK, "≈")
        self.assertIn("≈", ui.APPROX_HINT)
        m = ui.Monitor.__new__(ui.Monitor)
        m.devices = {}
        m.config = _FakeCfg()
        m.display = lambda n: n
        m.charge_eta = lambda n, r, now=None: None
        m.discharge_eta = lambda n, r, now=None: None
        rotulo = m.label(self.nome, core.Reading(50, False, time.time()))
        self.assertTrue(rotulo.startswith(f"{self.nome}: ≈50%"))


if __name__ == "__main__":
    unittest.main()
