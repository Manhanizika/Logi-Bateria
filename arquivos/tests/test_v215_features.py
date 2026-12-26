# -*- coding: utf-8 -*-
"""Testes da v2.15: autonomia estimada, silêncio/horário silencioso, ajustes de
aparência (ETA no widget, animação, ordem manual) e assistente de compatibilidade.

Todos os testes que gravam preferências usam uma pasta temporária (mock de
CONFIG_PATH) durante toda a operação para não tocar na configuração real.
"""
import datetime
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


class FormatoTempoTest(unittest.TestCase):
    def test_hhmm(self):
        self.assertEqual(ui.format_hhmm(22 * 60), "22:00")
        self.assertEqual(ui.format_hhmm(7 * 60), "07:00")
        self.assertEqual(ui.parse_hhmm("22:00"), 1320)
        self.assertEqual(ui.parse_hhmm("7:05"), 425)
        self.assertEqual(ui.parse_hhmm(0), 0)
        self.assertEqual(ui.parse_hhmm(1439), 1439)
        for ruim in (None, True, -1, 1440, "", "7", "22:60", "24:00", "22:0", "abc"):
            self.assertIsNone(ui.parse_hhmm(ruim), ruim)

    def test_eta_longo(self):
        self.assertEqual(core.format_eta_short(270), "≈4h30m")
        self.assertEqual(core.format_eta_text(270), "≈4 h 30 min restantes")
        self.assertEqual(core.format_eta_text(780), "≈13 h restante")

    def test_amanha_as_oito(self):
        agora = datetime.datetime(2026, 3, 15, 23, 30, 0).timestamp()
        esperado = datetime.datetime(2026, 3, 16, 8, 0, 0).timestamp()
        self.assertAlmostEqual(ui.tomorrow_morning_ts(agora), esperado, delta=1)


class EstimativaAutonomiaTest(unittest.TestCase):
    def _queda(self, est):
        base = 1000.0
        self.assertIsNone(est.observe_discharge("Mouse", 80, False, base))
        self.assertIsNone(est.observe_discharge("Mouse", 79, False, base + 600))
        # 2 pontos em 20 min = 0,1 %/min; 78% restantes -> 780 min (13 h)
        self.assertEqual(est.observe_discharge("Mouse", 78, False, base + 1200), 780)
        return base

    def test_autonomia_linear_e_arredondamento_15(self):
        est = core.ChargeEstimator()
        base = self._queda(est)
        self.assertEqual(est.discharge_eta("Mouse"), 780)
        # 77% a 0,1 %/min = 770 min -> arredonda para 765 (múltiplo de 15)
        self.assertEqual(est.observe_discharge("Mouse", 77, False, base + 1800), 765)
        self.assertEqual(core.format_eta_text(est.discharge_eta("Mouse")),
                         "≈12 h 45 min restantes")

    def test_sem_queda_suficiente_nao_estima(self):
        est = core.ChargeEstimator()
        base = 2000.0
        for i in range(5):
            self.assertIsNone(est.observe_discharge("Mouse", 80, False, base + i * 600))
        # caiu só 1 ponto em 20 min: ainda não estima
        self.assertIsNone(est.observe_discharge("Mouse", 79, False, base + 2400))
        self.assertIsNone(est.discharge_eta("Mouse"))
        self.assertIsNone(est.observe_discharge("Mouse", 79, False, base + 3000))

    def test_carregar_ou_subir_percentual_reinicia(self):
        est = core.ChargeEstimator()
        base = self._queda(est)
        self.assertIsNone(est.observe_discharge("Mouse", 78, True, base + 1300))
        self.assertIsNone(est.discharge_eta("Mouse"))
        base = self._queda(est)
        # subiu enquanto usava bateria: leitura inconsistente
        self.assertIsNone(est.observe_discharge("Mouse", 79, False, base + 1300))
        self.assertIsNone(est.discharge_eta("Mouse"))

    def test_lacuna_invalida_e_limites(self):
        est = core.ChargeEstimator()
        base = self._queda(est)
        self.assertIsNone(est.observe_discharge("Mouse", 77, False,
                                               base + 1200 + core.DISCHARGE_MAX_GAP + 1))
        self.assertIsNone(est.discharge_eta("Mouse"))
        for pct in (None, 0, -1, 101, True):
            self.assertIsNone(est.observe_discharge("Fone", pct, False, base))
            self.assertIsNone(est.discharge_eta("Fone"))
        # 100% é um nível válido para começar a usar bateria
        self.assertIsNone(est.observe_discharge("Fone", 100, False, base))
        self.assertIsNone(est.observe_discharge("Fone", 99, False, base + 600))
        self.assertEqual(est.observe_discharge("Fone", 98, False, base + 1200), 975)

    def test_teto_de_72h(self):
        est = core.ChargeEstimator()
        hist = [(0.0, 100), (2700.0, 99), (5400.0, 98)]   # 2% em 90 min
        self.assertIsNone(est._estimate_discharge(hist, 98, 5400.0))

    def test_aparelhos_independentes(self):
        est = core.ChargeEstimator()
        base = 1000.0
        est.observe_discharge("Mouse", 80, False, base)
        est.observe_discharge("Mouse", 79, False, base + 600)
        est.observe_discharge("Mouse", 78, False, base + 1200)
        self.assertEqual(est.discharge_eta("Mouse"), 780)
        self.assertIsNone(est.discharge_eta("Fone"))
        self.assertIsNone(est.observe_discharge("Fone", 50, False, base))


class ConfigV215Test(unittest.TestCase):
    def _config(self, data, tmp):
        cfg_path = os.path.join(tmp, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        p1 = mock.patch.object(ui, "CONFIG_PATH", cfg_path)
        p2 = mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "nao_existe.json"))
        p1.start()
        p2.start()
        self.addCleanup(p2.stop)
        self.addCleanup(p1.stop)
        return ui.Config()

    def test_padroes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({}, tmp)
            self.assertEqual(cfg.data["device_order"], [])
            self.assertTrue(cfg.data["show_eta_widget"])
            self.assertTrue(cfg.data["animate_charge"])
            self.assertEqual(cfg.data["snooze_until"], 0)
            self.assertFalse(cfg.data["quiet_enabled"])
            self.assertEqual(cfg.data["quiet_start"], ui.QUIET_DEFAULT_START)
            self.assertEqual(cfg.data["quiet_end"], ui.QUIET_DEFAULT_END)
            self.assertTrue(cfg.data["quiet_keep_low"])
            self.assertIn(("manual", "Ordem manual"), core.SORT_MODES)

    def test_leitura_sanitizada(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({
                "sort": "manual",
                "device_order": ["B", "A", "B", 3, None],
                "show_eta_widget": False, "animate_charge": False,
                "snooze_until": 12345.5, "quiet_enabled": True,
                "quiet_start": "23:30", "quiet_end": "07:15",
                "quiet_keep_low": False,
            }, tmp)
            self.assertEqual(cfg.data["sort"], "manual")
            self.assertEqual(cfg.data["device_order"], ["B", "A"])
            self.assertFalse(cfg.data["show_eta_widget"])
            self.assertFalse(cfg.data["animate_charge"])
            self.assertEqual(cfg.data["snooze_until"], 12345.5)
            self.assertTrue(cfg.data["quiet_enabled"])
            self.assertEqual(cfg.data["quiet_start"], 23 * 60 + 30)
            self.assertEqual(cfg.data["quiet_end"], 7 * 60 + 15)
            self.assertFalse(cfg.data["quiet_keep_low"])

            cfg = self._config({
                "snooze_until": True, "quiet_start": "25:99",
                "quiet_end": None, "sort": "invalido",
            }, tmp)
            self.assertEqual(cfg.data["snooze_until"], 0)
            self.assertEqual(cfg.data["quiet_start"], ui.QUIET_DEFAULT_START)
            self.assertEqual(cfg.data["quiet_end"], ui.QUIET_DEFAULT_END)
            self.assertEqual(cfg.data["sort"], "icon")

    def test_reset_look_e_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({}, tmp)
            cfg.set("show_eta_widget", False)
            cfg.set("animate_charge", False)
            cfg.set("device_order", ["X", "Y"])
            cfg.set("sort", "manual")
            with open(os.path.join(tmp, "cfg.json"), encoding="utf-8") as f:
                gravado = json.load(f)
            self.assertFalse(gravado["show_eta_widget"])
            self.assertEqual(gravado["device_order"], ["X", "Y"])
            cfg.reset_look()
            self.assertTrue(cfg.data["show_eta_widget"])
            self.assertTrue(cfg.data["animate_charge"])
            self.assertEqual(cfg.data["device_order"], [])
            self.assertEqual(cfg.data["sort"], "icon")


class SilencioTest(unittest.TestCase):
    def _cfg(self, tmp):
        cfg_path = os.path.join(tmp, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({}, f)
        p1 = mock.patch.object(ui, "CONFIG_PATH", cfg_path)
        p2 = mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "nao.json"))
        p1.start()
        p2.start()
        self.addCleanup(p2.stop)
        self.addCleanup(p1.stop)
        return ui.Config()

    def _ts(self, h, m=0, day=15):
        return datetime.datetime(2026, 1, day, h, m, 0).timestamp()

    def test_snooze_temporario(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            self.assertFalse(cfg.is_snoozed(1000))
            cfg.snooze(60, now=1000)
            self.assertEqual(cfg.data["snooze_until"], 4600.0)
            self.assertTrue(cfg.is_snoozed(4599))
            self.assertFalse(cfg.is_snoozed(4600))
            cfg.snooze(8 * 60, now=1000)
            self.assertEqual(cfg.data["snooze_until"], 1000 + 8 * 3600)
            cfg.snooze_until_tomorrow(now=self._ts(23, 30))
            self.assertAlmostEqual(cfg.data["snooze_until"],
                                   ui.tomorrow_morning_ts(self._ts(23, 30)), delta=1)
            self.assertTrue(cfg.is_snoozed(self._ts(23, 30) + 60))
            cfg.clear_snooze()
            self.assertFalse(cfg.is_snoozed(self._ts(23, 30) + 60))

    def test_horario_silencioso_atravessa_meia_noite(self):
        cfg = types.SimpleNamespace(data={"quiet_enabled": True,
                                          "quiet_start": 22 * 60, "quiet_end": 7 * 60})
        self.assertTrue(ui.quiet_hours_active(cfg, self._ts(22, 0)))
        self.assertTrue(ui.quiet_hours_active(cfg, self._ts(23, 30)))
        self.assertTrue(ui.quiet_hours_active(cfg, self._ts(2, 0)))
        self.assertTrue(ui.quiet_hours_active(cfg, self._ts(6, 59)))
        self.assertFalse(ui.quiet_hours_active(cfg, self._ts(7, 0)))
        self.assertFalse(ui.quiet_hours_active(cfg, self._ts(12, 0)))
        self.assertFalse(ui.quiet_hours_active(cfg, self._ts(21, 59)))
        cfg.data["quiet_enabled"] = False
        self.assertFalse(ui.quiet_hours_active(cfg, self._ts(23, 0)))
        cfg.data["quiet_start"] = cfg.data["quiet_end"] = 5 * 60
        cfg.data["quiet_enabled"] = True
        self.assertFalse(ui.quiet_hours_active(cfg, self._ts(5, 0)))

    def test_alert_blocked(self):
        cfg = types.SimpleNamespace(data={"snooze_until": 0, "quiet_enabled": True,
                                          "quiet_start": 22 * 60, "quiet_end": 7 * 60,
                                          "quiet_keep_low": True})
        noite = self._ts(23, 0)
        dia = self._ts(12, 0)
        self.assertFalse(ui.alert_blocked(cfg, "baixa", dia))
        self.assertFalse(ui.alert_blocked(cfg, "carregada", dia))
        self.assertFalse(ui.alert_blocked(cfg, "baixa", noite))
        self.assertTrue(ui.alert_blocked(cfg, "carregada", noite))
        cfg.data["quiet_keep_low"] = False
        self.assertTrue(ui.alert_blocked(cfg, "baixa", noite))
        self.assertTrue(ui.alert_blocked(cfg, "carregada", noite))
        cfg.data["snooze_until"] = dia + 100
        self.assertTrue(ui.alert_blocked(cfg, "baixa", dia))
        self.assertTrue(ui.alert_blocked(cfg, "carregada", dia))


class OrdemManualTest(unittest.TestCase):
    def _cfg(self, tmp):
        cfg_path = os.path.join(tmp, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({}, f)
        p1 = mock.patch.object(ui, "CONFIG_PATH", cfg_path)
        p2 = mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "n.json"))
        p1.start()
        p2.start()
        self.addCleanup(p2.stop)
        self.addCleanup(p1.stop)
        return ui.Config()

    def test_sort_devices_manual(self):
        def r(pct):
            return core.Reading(pct, False, 1000.0, "")

        itens = [("Mouse", r(50)), ("Fone", r(90)), ("Teclado", r(70)),
                 ("Gamepad", r(20))]
        ordem = ui.sort_devices(itens, "manual", order=["Teclado", "Mouse"])
        self.assertEqual([n for n, _ in ordem], ["Teclado", "Mouse", "Fone", "Gamepad"])
        # sem ordem manual, os não listados seguem a ordem padrão por tipo
        ordem = ui.sort_devices(itens, "manual")
        self.assertEqual([n for n, _ in ordem], [n for n, _ in ui.sort_devices(itens, "icon")])

    def test_move_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            nomes = ["A", "B", "C"]
            self.assertTrue(cfg.move_device("B", nomes, -1))
            self.assertEqual(cfg.data["device_order"], ["B", "A", "C"])
            self.assertEqual(cfg.data["sort"], "manual")
            self.assertFalse(cfg.move_device("B", nomes, -1))
            self.assertTrue(cfg.move_device("B", nomes, 1))
            self.assertEqual(cfg.data["device_order"], ["A", "B", "C"])
            self.assertTrue(cfg.move_device("C", nomes, -1))
            self.assertEqual(cfg.data["device_order"], ["A", "C", "B"])
            self.assertFalse(cfg.move_device("C", nomes, 2))
            self.assertFalse(cfg.move_device("X", nomes, 1))


class _FakeM:
    def __init__(self, cfg):
        self.config = cfg
        self.devices = {}
        self.refresh = types.SimpleNamespace(set=mock.Mock())
        self.on_update = mock.Mock()
        self.hotkeys = None

    def display(self, name):
        return self.config.display_name(name)

    def kind_of(self, name):
        return ui.device_kind(name)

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


def _menu_find(model, title):
    for it in model:
        if it[0] in ("item", "sub") and it[1] == title:
            return it
        if it[0] == "sub":
            achou = _menu_find(it[2], title)
            if achou is not None:
                return achou
    return None


class MenuV215Test(unittest.TestCase):
    def _cfg(self, tmp):
        path = os.path.join(tmp, "cfg.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({}, f)
        p1 = mock.patch.object(ui, "CONFIG_PATH", path)
        p2 = mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "n.json"))
        p1.start()
        p2.start()
        self.addCleanup(p2.stop)
        self.addCleanup(p1.stop)
        return ui.Config()

    def _model(self, tmp, appearance=True):
        cfg = self._cfg(tmp)
        m = _FakeM(cfg)
        m.devices = {"Mouse": core.Reading(55, False, time.time()),
                     "Fone": core.Reading(80, False, time.time())}
        with mock.patch.object(ui, "headset_dongle_present", return_value=False):
            model = ui.build_menu_model(m, lambda: None, appearance=appearance)
        return cfg, m, model

    def test_menu_avisos_snooze_e_horario(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg, m, model = self._model(tmp)
            avisos = _menu_find(model, "Avisos")
            self.assertIsNotNone(avisos)
            um = _menu_find(avisos[2], "Silenciar por 1 hora")
            oito = _menu_find(avisos[2], "Silenciar por 8 horas")
            amanha = _menu_find(avisos[2], "Silenciar até amanhã (08:00)")
            self.assertIsNotNone(um)
            self.assertIsNotNone(oito)
            self.assertIsNotNone(amanha)
            with mock.patch.object(ui.time, "time", return_value=5000.0):
                um[2]()
            self.assertEqual(cfg.data["snooze_until"], 5000.0 + 3600)
            self.assertTrue(m.on_update.called)
            with mock.patch.object(ui.time, "time", return_value=5000.0):
                oito[2]()
            self.assertEqual(cfg.data["snooze_until"], 5000.0 + 8 * 3600)
            with mock.patch.object(ui.time, "time", return_value=5000.0):
                amanha[2]()
            self.assertEqual(cfg.data["snooze_until"], ui.tomorrow_morning_ts(5000.0))

            avisos = _menu_find(model, "Avisos")
            quiet = _menu_find(avisos[2], "Horário silencioso")
            self.assertIsNotNone(quiet)
            ativar = _menu_find(quiet[2], "Ativar horário silencioso (22:00–07:00)")
            self.assertIsNotNone(ativar)
            self.assertFalse(ativar[3])
            ativar[2]()
            self.assertTrue(cfg.data["quiet_enabled"])
            manter = _menu_find(avisos[2], "Avisar bateria baixa mesmo assim")
            self.assertIsNotNone(manter)
            self.assertTrue(manter[3])
            manter[2]()
            self.assertFalse(cfg.data["quiet_keep_low"])

    def test_menu_aparencia_toggles_e_ordem_manual(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg, m, model = self._model(tmp)
            aparencia = _menu_find(model, "Aparência")
            self.assertIsNotNone(aparencia)
            eta = _menu_find(aparencia[2], "Mostrar tempo estimado no widget")
            animar = _menu_find(aparencia[2], "Animar carga")
            self.assertTrue(eta[3])
            self.assertTrue(animar[3])
            eta[2]()
            self.assertFalse(cfg.data["show_eta_widget"])
            animar[2]()
            self.assertFalse(cfg.data["animate_charge"])
            ordenar = _menu_find(aparencia[2], "Ordenar dispositivos")
            self.assertEqual([it[1] for it in ordenar[2]],
                             [label for _, label in core.SORT_MODES])
            manual = _menu_find(ordenar[2], "Ordem manual")
            self.assertFalse(manual[3])
            manual[2]()
            self.assertEqual(cfg.data["sort"], "manual")

    def test_menu_dispositivos_assistente_e_mover(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg, m, model = self._model(tmp)
            disp = _menu_find(model, "Dispositivos")
            self.assertIsNotNone(disp)
            assist = _menu_find(disp[2], "Meu aparelho não aparece...")
            self.assertIsNotNone(assist)
            with mock.patch.object(ui, "open_troubleshoot_assistant") as abrir:
                assist[2]()
            abrir.assert_called_once_with()

            mouse = _menu_find(disp[2], "Mouse")
            self.assertIsNotNone(mouse)
            baixo = _menu_find(mouse[2], "Mover para baixo")
            cima = _menu_find(mouse[2], "Mover para cima")
            self.assertIsNotNone(baixo)
            self.assertIsNotNone(cima)
            # a lista visível está em ordem de tipo; mover fixa a ordem manual
            visiveis = [n for n, _ in m.ordered_devices()]
            i = visiveis.index("Mouse")
            if i < len(visiveis) - 1:
                baixo[2]()
                self.assertEqual(cfg.data["sort"], "manual")
                self.assertEqual([n for n, _ in m.ordered_devices()][i + 1], "Mouse")
            else:
                cima[2]()
                self.assertEqual(cfg.data["sort"], "manual")
                self.assertEqual([n for n, _ in m.ordered_devices()][i - 1], "Mouse")

    def test_assistente_passos(self):
        passos = ui.compat_assistant_steps()
        self.assertEqual(len(passos), 4)
        texto = " ".join(t + " " + b for t, b in passos)
        self.assertIn("relatório", texto.lower())
        self.assertIn("github.com/Manhanizika/Logi-Bateria/issues", texto)
        self.assertTrue(any("Bluetooth" in t for t, _ in passos))
        self.assertTrue(any("receptor" in t.lower() or "usb" in t.lower()
                            for t, _ in passos))


class WidgetV215Test(unittest.TestCase):
    def test_eta_autonomia_no_widget_e_toggle(self):
        sem = ui.render_widget([("mouse", 56, False, False, False)], 40, True)
        com = ui.render_widget([("mouse", 56, False, False, False, 270)], 40, True)
        self.assertGreater(com.width, sem.width)
        oculto = ui.render_widget([("mouse", 56, False, False, False, 270)], 40, True,
                                  {"show_eta": False})
        self.assertEqual(oculto.width, sem.width)
        compacto = ui.render_widget([("mouse", 56, False, False, False, 270)], 40, True,
                                    {"compact": True})
        compacto_sem = ui.render_widget([("mouse", 56, False, False, False)], 40, True,
                                        {"compact": True})
        self.assertEqual(compacto.width, compacto_sem.width)
        velho = ui.render_widget([("mouse", 56, False, True, False, 270)], 40, True)
        velho_sem = ui.render_widget([("mouse", 56, False, True, False)], 40, True)
        self.assertEqual(velho.width, velho_sem.width)

    def test_animar_carga(self):
        itens = [("mouse", 56, True, False, False)]
        quadro0 = ui.render_widget(itens, 40, True, {"frame": 0})
        quadro2 = ui.render_widget(itens, 40, True, {"frame": 2})
        self.assertNotEqual(quadro0.tobytes(), quadro2.tobytes())
        parado0 = ui.render_widget(itens, 40, True, {"frame": 0, "animate_charge": False})
        parado2 = ui.render_widget(itens, 40, True, {"frame": 2, "animate_charge": False})
        self.assertEqual(parado0.tobytes(), parado2.tobytes())

    def test_anim_step_respeita_config(self):
        w = object.__new__(ui.TaskbarWidget)
        w.quitting = False
        w.hwnd = 123
        w.frame = 0
        w.redraw = mock.Mock()
        w._items = lambda: [("mouse", 56, True, False, False, 45)]
        w.m = types.SimpleNamespace(config=types.SimpleNamespace(
            data={"animate_charge": False}))
        w.anim_step()
        self.assertEqual(w.frame, 0)
        w.redraw.assert_not_called()
        w.m.config.data["animate_charge"] = True
        w.anim_step()
        self.assertEqual(w.frame, 1)
        w.redraw.assert_called_once_with()

    def test_preview_style_reflete_toggles(self):
        cfg = types.SimpleNamespace(data={"compact": False, "scale": 100,
                                          "color_normal": None, "color_low": None,
                                          "show_eta_widget": False,
                                          "animate_charge": False})
        st = ui.settings_preview_style(cfg)
        self.assertFalse(st["show_eta"])
        self.assertFalse(st["animate_charge"])


class _CfgMonitor:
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
    m.config = _CfgMonitor()
    m.headset = types.SimpleNamespace(value=None)
    m.attackshark = types.SimpleNamespace(readings={})
    return m


class MonitorAutonomiaTest(unittest.TestCase):
    def _monitor_usando(self):
        m = _monitor()
        base = time.time() - 1300.0
        clock = [base]

        def ler(*_args):
            pct = 80 - int((clock[0] - base) // 600)     # cai 1% a cada 10 min
            return ({ui.SOURCES[0][0]: {"Mouse": (pct, False)}}, {})

        with mock.patch.object(ui, "run_parallel_sources", side_effect=ler), \
                mock.patch.object(ui.time, "time", side_effect=lambda: clock[0]):
            for minute in (0, 10, 20):
                clock[0] = base + minute * 60
                m.update()
        return m, clock[0]

    def test_update_alimenta_autonomia_e_label(self):
        m, agora = self._monitor_usando()
        r = m.devices["Mouse"]
        self.assertEqual(r.pct, 78)
        self.assertEqual(m.discharge_eta("Mouse", r, agora), 780)
        texto = m.label("Mouse", r, agora)
        self.assertIn("🔋 (≈13 h restante)", texto)
        self.assertIsNone(m.charge_eta("Mouse", r, agora))

    def test_leitura_velha_ou_carregando_nao_mostra_autonomia(self):
        m, agora = self._monitor_usando()
        velho = core.Reading(78, False, agora - core.STALE_AFTER - 1, "")
        self.assertIsNone(m.discharge_eta("Mouse", velho, agora))
        self.assertIn("última leitura", m.label("Mouse", velho, agora))
        self.assertNotIn("restantes", m.label("Mouse", velho, agora))
        carregando = core.Reading(78, True, agora, "")
        self.assertIsNone(m.discharge_eta("Mouse", carregando, agora))

    def test_menu_mostra_autonomia(self):
        m, agora = self._monitor_usando()
        cfg_path_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(cfg_path_tmp.cleanup)
        cfg_path = os.path.join(cfg_path_tmp.name, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({}, f)
        with mock.patch.object(ui, "CONFIG_PATH", cfg_path), \
                mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(cfg_path_tmp.name, "n.json")):
            m.config = ui.Config()
        m.refresh = types.SimpleNamespace(set=mock.Mock())
        with mock.patch.object(ui, "headset_dongle_present", return_value=False):
            model = ui.build_menu_model(m, lambda: None)
        labels = [it[1] for it in model if it[0] == "label"]
        self.assertTrue(any("🔋 (≈13 h restante)" in t for t in labels))

    def test_widget_items_passa_autonomia(self):
        class _M:
            def ordered_devices(self):
                return [("Mouse", core.Reading(78, False, 1000.0, ""))]

            def kind_of(self, name):
                return "mouse"

            def threshold(self, name):
                return 15

            def discharge_eta(self, name, r, now):
                return 780

        w = object.__new__(ui.TaskbarWidget)
        w.m = _M()
        with mock.patch.object(ui.time, "time", return_value=1000.0):
            itens = w._items()
        self.assertEqual(itens, [("mouse", 78, False, False, False, 780)])


if __name__ == "__main__":
    unittest.main()
