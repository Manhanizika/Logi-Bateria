# -*- coding: utf-8 -*-
"""Testes da v2.14: estimativa de tempo restante para carregar."""
import os
import sys
import threading
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_core as core
import logi_ui as ui


class FormatoEtaTest(unittest.TestCase):
    def test_widget_curto(self):
        self.assertEqual(core.format_eta_short(5), "≈5m")
        self.assertEqual(core.format_eta_short(35), "≈35m")
        self.assertEqual(core.format_eta_short(60), "≈1h")
        self.assertEqual(core.format_eta_short(65), "≈1h05m")
        self.assertEqual(core.format_eta_short(125), "≈2h05m")

    def test_menu_e_tooltip(self):
        self.assertEqual(core.format_eta_text(35), "≈35 min restantes")
        self.assertEqual(core.format_eta_text(60), "≈1 h restante")
        self.assertEqual(core.format_eta_text(70), "≈1 h 10 min restantes")


class EstimadorTest(unittest.TestCase):
    def test_estimativa_linear(self):
        est = core.ChargeEstimator()
        base = 1000.0
        eta = None
        for minute, pct in enumerate(range(50, 57)):
            eta = est.observe("Mouse", pct, True, base + minute * 60)
        # 1 ponto percentual por minuto; restam 44 -> arredonda para 45
        self.assertEqual(eta, 45)
        self.assertEqual(est.eta("Mouse"), 45)

    def test_nao_estima_sem_tempo_ou_subida_suficiente(self):
        est = core.ChargeEstimator()
        self.assertIsNone(est.observe("Mouse", 50, True, 0))
        self.assertIsNone(est.observe("Mouse", 55, True, 120))   # menos de 6 min
        self.assertIsNone(est.observe("Mouse", 55, True, 360))   # sem subir além
        self.assertIsNotNone(est.observe("Mouse", 57, True, 480))  # 7% em 8 min

    def test_saltos_aproximados_sao_estaveis(self):
        est = core.ChargeEstimator()
        # 10 minutos parado em 50%, depois salta para 55%
        for i in range(41):
            self.assertIsNone(est.observe("Mouse", 50, True, i * 15))
        eta = est.observe("Mouse", 55, True, 615)
        self.assertEqual(eta, 90)
        # Leituras repetidas no mesmo nível mantêm a estimativa
        self.assertEqual(est.observe("Mouse", 55, True, 630), 90)
        # Mais 5% em 10 min: mantém o ritmo (restam 40% -> ~80 min)
        self.assertEqual(est.observe("Mouse", 60, True, 1215), 80)

    def test_parar_de_carregar_zera_a_sessao(self):
        est = core.ChargeEstimator()
        for minute, pct in enumerate(range(50, 57)):
            est.observe("Mouse", pct, True, 1000 + minute * 60)
        self.assertEqual(est.eta("Mouse"), 45)
        self.assertIsNone(est.observe("Mouse", 56, False, 1400))
        self.assertIsNone(est.eta("Mouse"))
        # nova sessão começa do zero
        self.assertIsNone(est.observe("Mouse", 10, True, 2000))

    def test_leituras_inconsistentes_ou_lacuna_reiniciam(self):
        est = core.ChargeEstimator()
        for minute, pct in enumerate(range(50, 57)):
            est.observe("Mouse", pct, True, 1000 + minute * 60)
        # queda no percentual durante a carga
        self.assertIsNone(est.observe("Mouse", 40, True, 1400))
        for minute, pct in enumerate(range(50, 57)):
            est.observe("Mouse", pct, True, 5000 + minute * 60)
        # lacuna maior que a permitida
        self.assertIsNone(est.observe("Mouse", 58, True, 5000 + 6 * 60 + core.CHARGE_MAX_GAP + 1))

    def test_cem_por_cento_ou_sem_percentual_nao_tem_eta(self):
        est = core.ChargeEstimator()
        self.assertIsNone(est.observe("Mouse", None, True, 1000))
        self.assertIsNone(est.observe("Mouse", 100, True, 1000))
        self.assertIsNone(est.eta("Mouse"))
        for minute, pct in enumerate(range(90, 97)):
            est.observe("Fone", pct, True, 2000 + minute * 60)
        self.assertEqual(est.eta("Fone"), 5)
        self.assertIsNone(est.observe("Fone", 100, True, 3000))
        self.assertIsNone(est.eta("Fone"))


class _Cfg:
    data = {}

    def display_name(self, name):
        return name

    def is_hidden(self, name):
        return False

    def threshold(self, name):
        return core.LOW_BATTERY

    def enabled(self, name, kind):
        return False


def _monitor():
    m = ui.Monitor.__new__(ui.Monitor)
    m.devices = {}
    m.alerted = set()
    m.prev_pct = {}
    m.last_timings = {}
    m.last_update = 0.0
    m.on_update = None
    m.on_alert = None
    m.charger = core.ChargeEstimator()
    m.config = _Cfg()
    m.headset = types.SimpleNamespace(value=None)
    m.attackshark = types.SimpleNamespace(readings={})
    return m


class MonitorEtaTest(unittest.TestCase):
    def _monitor_com_historico(self):
        m = _monitor()
        clock = [1000.0]

        def ler(*_args):
            pct = 50 + int((clock[0] - 1000) // 60)
            return ({ui.SOURCES[0][0]: {"Mouse": (pct, True)}}, {})

        with mock.patch.object(ui, "run_parallel_sources", side_effect=ler), \
                mock.patch.object(ui.time, "time", side_effect=lambda: clock[0]):
            for minute in range(7):
                clock[0] = 1000.0 + minute * 60
                m.update()
        return m, clock[0]

    def test_update_alimenta_estimador_e_label_mostra_eta(self):
        m, agora = self._monitor_com_historico()
        r = m.devices["Mouse"]
        self.assertEqual(m.charge_eta("Mouse", r, agora), 45)
        texto = m.label("Mouse", r, agora)
        self.assertIn("⚡ (carregando, ≈45 min restantes)", texto)

    def test_carregando_sem_dados_mostra_calculando(self):
        m = _monitor()
        r = core.Reading(50, True, 1000.0, "")
        m.charger.observe("Mouse", 50, True, 1000.0)
        self.assertIn("(carregando, calculando...)", m.label("Mouse", r, 1000.0))

    def test_leitura_velha_nao_mostra_eta(self):
        m, agora = self._monitor_com_historico()
        velho = agora - core.STALE_AFTER - 1
        r = core.Reading(56, True, velho, "")
        texto = m.label("Mouse", r, agora)
        self.assertNotIn("restantes", texto)
        self.assertIn("última leitura", texto)
        self.assertIsNone(m.charge_eta("Mouse", r, agora))

    def test_fora_da_carga_nao_mostra_eta(self):
        m, agora = self._monitor_com_historico()
        r = core.Reading(56, False, agora, "")
        self.assertIsNone(m.charge_eta("Mouse", r, agora))
        self.assertNotIn("carregando", m.label("Mouse", r, agora))

    def _monitor_com_config_real(self):
        import json
        import tempfile
        m = _monitor()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg_path = os.path.join(tmp.name, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({}, f)
        with mock.patch.object(ui, "CONFIG_PATH", cfg_path), \
                mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp.name, "n.json")):
            m.config = ui.Config()
        base = time.time() - 400
        for minute, pct in enumerate(range(50, 57)):
            m.charger.observe("Mouse", pct, True, base + minute * 60)
        m.devices = {"Mouse": core.Reading(56, True, base + 360, "fonte")}
        m.refresh = threading.Event()
        return m

    def test_menu_inclui_eta(self):
        m = self._monitor_com_config_real()
        with mock.patch.object(ui, "headset_dongle_present", return_value=False):
            model = ui.build_menu_model(m, lambda: None)
        labels = [it[1] for it in model if it[0] == "label"]
        self.assertTrue(any("⚡ (carregando, ≈45 min restantes)" in t for t in labels))

    @unittest.skipUnless(core.IS_WIN, "tooltip do widget só existe no Windows")
    def test_tooltip_inclui_eta(self):
        m = self._monitor_com_config_real()
        w = object.__new__(ui.TaskbarWidget)
        w.m = m
        self.assertIn("⚡ (carregando, ≈45 min restantes)", w._tooltip_text())


class WidgetEtaTest(unittest.TestCase):
    def test_eta_aparece_no_modo_completo_e_some_no_compacto(self):
        sem = ui.render_widget([("mouse", 56, True, False, False)], 40, True)
        com = ui.render_widget([("mouse", 56, True, False, False, 45)], 40, True)
        self.assertGreater(com.width, sem.width)
        sem_c = ui.render_widget([("mouse", 56, True, False, False)], 40, True,
                                 {"compact": True})
        com_c = ui.render_widget([("mouse", 56, True, False, False, 45)], 40, True,
                                 {"compact": True})
        self.assertEqual(com_c.width, sem_c.width)

    def test_leitura_esmaecida_nao_desenha_eta(self):
        com_eta = ui.render_widget([("mouse", 56, True, True, False, 45)], 40, True)
        sem_eta = ui.render_widget([("mouse", 56, True, True, False)], 40, True)
        self.assertEqual(com_eta.width, sem_eta.width)

    @unittest.skipUnless(core.IS_WIN, "widget da barra só existe no Windows")
    def test_widget_passa_eta_para_o_desenho(self):
        class _M:
            def ordered_devices(self):
                return [("Mouse", core.Reading(56, True, 1000.0, ""))]

            def kind_of(self, name):
                return "mouse"

            def threshold(self, name):
                return 15

            def charge_eta(self, name, r, now):
                return 45

        w = object.__new__(ui.TaskbarWidget)
        w.m = _M()
        with mock.patch.object(ui.time, "time", return_value=1000.0):
            items = w._items()
        self.assertEqual(items, [("mouse", 56, True, False, False, 45)])


if __name__ == "__main__":
    unittest.main()
