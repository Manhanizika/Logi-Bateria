# -*- coding: utf-8 -*-
"""Testes dos recursos da v2.8: paralelismo, caches/eventos, identidade, diagnóstico e config."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_core as core
import logi_ble as ble
import logi_compat as compat
import logi_ui as ui


class RedacaoTest(unittest.TestCase):
    def test_mask_mac(self):
        masked = core.mask_mac("AA:BB:CC:DD:EE:FF")
        self.assertEqual(masked, core.mask_mac("aabbccddeeff"))
        self.assertTrue(masked.endswith("EE:FF"))
        self.assertNotIn("AA", masked)
        self.assertNotIn("BB", masked)
        self.assertIn("??", core.mask_mac(""))

    def test_redact_text(self):
        txt = "Fone AA:BB:CC:DD:EE:FF e DEV_A1B2C3D4E5F6"
        out = core.redact_text(txt)
        self.assertNotIn("AA:BB:CC:DD:EE:FF", out)
        self.assertNotIn("A1B2C3D4E5F6", out)
        self.assertIn("EE:FF", out)
        self.assertIn("DEV_", out)

    def test_mask_serial(self):
        self.assertEqual(core.mask_serial("ABCDEF123456"), "***456")
        self.assertEqual(core.mask_serial("AB"), "**")
        self.assertEqual(core.mask_serial(""), "")

    def test_identidade_mascarada(self):
        ident = core.register_identity("Teste Ident", "ble", "AA:BB:CC:DD:EE:FF", "esquerdo")
        self.assertEqual(ident, ("ble", core.mask_mac("AA:BB:CC:DD:EE:FF"), "esquerdo"))
        self.assertEqual(core.device_identity("Teste Ident"), ident)
        core._DEVICE_IDS.pop("Teste Ident", None)


class FontesParalelasTest(unittest.TestCase):
    def test_ordem_tempos_e_excecao(self):
        def boom():
            raise RuntimeError("falhou")

        def slow():
            time.sleep(0.8)
            return {"Tarde": (1, False)}

        with mock.patch.object(core, "log_error"):
            res, tempos = core.run_parallel_sources(
                [("A", lambda: {"A1": (10, False)}), ("B", boom),
                 ("C", lambda: {"C1": (20, True)}), ("D", slow)], budget=0.25)
        self.assertEqual(list(res), ["A", "B", "C"])
        self.assertEqual(res["A"], {"A1": (10, False)})
        self.assertEqual(res["B"], {})
        self.assertEqual(res["C"], {"C1": (20, True)})
        self.assertIn("A", tempos)
        self.assertLess(tempos["A"], 0.25)

    def test_paralelo_e_mais_rapido_que_sequencial(self):
        def sleeper():
            time.sleep(0.2)
            return {"X": (50, False)}

        t0 = time.perf_counter()
        res, _ = core.run_parallel_sources([("A", sleeper), ("B", sleeper), ("C", sleeper)], budget=2)
        dt = time.perf_counter() - t0
        self.assertEqual(len(res), 3)
        self.assertLess(dt, 0.5)


class OrdenacaoTest(unittest.TestCase):
    def test_modos(self):
        devs = [("Teclado K", core.Reading(80, False, time.time())),
                ("Mouse M", core.Reading(20, False, time.time())),
                ("Controle C", core.Reading(50, False, time.time()))]
        self.assertEqual([n for n, _ in ui.sort_devices(devs, "pct")],
                         ["Mouse M", "Controle C", "Teclado K"])
        self.assertEqual([n for n, _ in ui.sort_devices(devs, "name")],
                         ["Controle C", "Mouse M", "Teclado K"])
        por_icone = [n for n, _ in ui.sort_devices(devs, "icon")]
        self.assertEqual(por_icone[0], "Mouse M")          # mouse antes de teclado/controle
        self.assertEqual(por_icone[-1], "Controle C")


class ConfigV28Test(unittest.TestCase):
    def _config(self, data, tmp):
        cfg_path = os.path.join(tmp, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with mock.patch.object(ui, "CONFIG_PATH", cfg_path), \
                mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "nao_existe.json")):
            return ui.Config()

    def test_padroes_e_validacao(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({}, tmp)
            self.assertEqual(cfg.data["poll_seconds"], core.POLL_SECONDS)
            self.assertEqual(cfg.data["sort"], "icon")
            cfg = self._config({"poll_seconds": 30, "sort": "pct"}, tmp)
            self.assertEqual(cfg.data["poll_seconds"], 30)
            self.assertEqual(cfg.data["sort"], "pct")
            cfg = self._config({"poll_seconds": 1, "sort": "invalido"}, tmp)
            self.assertEqual(cfg.data["poll_seconds"], core.POLL_SECONDS)
            self.assertEqual(cfg.data["sort"], "icon")

    def test_intervalo_adaptativo_com_carga(self):
        m = ui.Monitor()
        m.devices = {"A": core.Reading(50, False, time.time())}
        m.config.data["poll_seconds"] = 120
        self.assertEqual(m.poll_interval(), 120)
        m.devices["B"] = core.Reading(60, True, time.time())
        self.assertEqual(m.poll_interval(), core.CHARGING_POLL_SECONDS)
        m.config.data["poll_seconds"] = 10                  # mínimo permitido
        self.assertEqual(m.poll_interval(), 10)
        m.devices = {"C": core.Reading(60, True, time.time() - core.STALE_AFTER - 1)}
        m.config.data["poll_seconds"] = 120
        self.assertEqual(m.poll_interval(), 120)            # carregando, mas leitura velha: ignora
        m.devices = {"C": core.Reading(60, True, time.time())}
        self.assertEqual(m.poll_interval(), core.CHARGING_POLL_SECONDS)


class DiagnosticoTest(unittest.TestCase):
    def test_diagnostico_json_mascarado(self):
        core._DEVICE_IDS.pop("Fone Teste", None)
        core.register_identity("Fone Teste", "ble", core.mask_mac("11:22:33:44:55:66"), "estojo")
        orig = {name: getattr(compat, name) for name in
                ("scan", "scan_hyperx", "scan_8bitdo", "scan_extra", "scan_gamesir",
                 "scan_brands", "scan_compx", "scan_darmoshark", "scan_centurion",
                 "scan_bluetooth", "scan_xinput", "scan_hid_battery")}
        try:
            compat.scan = lambda: {"Fone Teste": (70, False)}
            for name in orig:
                if name != "scan":
                    setattr(compat, name, lambda: {})
            rep = compat.diagnostic_report()
            self.assertEqual(rep["version"], core.APP_VERSION)
            self.assertEqual(len(rep["devices"]), 1)
            dev = rep["devices"][0]
            self.assertEqual(dev["percent"], 70)
            self.assertEqual(dev["transport"], "ble")
            self.assertEqual(dev["anchor"], core.mask_mac("11:22:33:44:55:66"))
            self.assertEqual(dev["slot"], "estojo")
            self.assertNotIn("11:22:33:44:55:66", json.dumps(rep))
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "diag.json")
                data = compat.compat_report_json(path)
                self.assertTrue(os.path.exists(path))
                self.assertNotIn("11:22:33:44:55:66", data)
                parsed = json.loads(data)
                self.assertEqual(parsed["devices"][0]["name"], "Fone Teste")
        finally:
            for name, fn in orig.items():
                setattr(compat, name, fn)
            core._DEVICE_IDS.pop("Fone Teste", None)


class QCYTest(unittest.TestCase):
    def test_componentes_esquerdo_direito_estojo(self):
        self.assertEqual(ble._parse_qcy("595280"), [
            ("esquerdo", 0x59, False), ("direito", 0x52, False), ("estojo", 0x00, True)])
        self.assertEqual(ble._parse_qcy("003200"), [("direito", 0x32, False)])


class TestarLeituraTest(unittest.TestCase):
    def test_testar_leitura_usa_fonte_do_aparelho(self):
        old_scan, old_cent = ui.scan, ui.scan_centurion
        old_inv = ui.invalidate_hidpp_cache
        calls = {"inv": 0}

        def inv():
            calls["inv"] += 1

        try:
            core.register_identity("Mouse Teste", "logitech", "***ABC", "slot1")
            ui.scan = lambda: {"Mouse Teste": (77, False)}
            ui.scan_centurion = lambda: {}
            ui.invalidate_hidpp_cache = inv
            pct, charging, dt, title = ui.test_device_reading("Mouse Teste")
            self.assertEqual((pct, charging, title), (77, False, "Logitech"))
            self.assertGreaterEqual(dt, 0.0)
            self.assertEqual(calls["inv"], 1)
        finally:
            ui.scan, ui.scan_centurion = old_scan, old_cent
            ui.invalidate_hidpp_cache = old_inv
            core._DEVICE_IDS.pop("Mouse Teste", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
