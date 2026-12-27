# -*- coding: utf-8 -*-
"""Testes dos recursos da v2.9: novos aparelhos (parsers), robustez, preferências e atalhos."""
import json
import os
import queue
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_core as core
import logi_extra as extra
import logi_ui as ui


# --------------------------------------------------------------------------
# Parsers dos novos aparelhos (implementado, não verificado em hardware)
# --------------------------------------------------------------------------

class JblTest(unittest.TestCase):
    def test_hidv3_request(self):
        req = extra.jbl_v3_request()
        self.assertEqual(req[:6], bytes([0x88, 0x00, 0xDD, 0x01, 0x00, 0x01]))
        self.assertEqual(req[9:11], bytes([0x0D, 0x00]))

    def test_hidv3_parse(self):
        rep = bytearray(64)
        rep[:6] = bytes([0x86, 0x00, 0xDD, 0x01, 0x00, 0x01])
        rep[11] = 0x0D
        rep[13] = 0x01
        rep[15] = 0x80 | 42                     # carga + 42%
        self.assertEqual(extra.jbl_v3_parse(bytes(rep)), (42, True))
        self.assertEqual(extra.jbl_v3_parse(bytes(rep[:15])), None)
        rep[10] = 0x80                         # status de erro
        self.assertEqual(extra.jbl_v3_parse(bytes(rep)), None)
        rep[10] = 0x00
        rep[11] = 0x0E                         # feature errada
        self.assertEqual(extra.jbl_v3_parse(bytes(rep)), None)
        rep[11] = 0x0D
        rep[13] = 0x00                         # feature vazia
        self.assertEqual(extra.jbl_v3_parse(bytes(rep)), None)
        rep[13] = 0x01
        rep[15] = 101                          # nível inválido
        self.assertEqual(extra.jbl_v3_parse(bytes(rep)), None)

    def test_quantum_910_passivo(self):
        self.assertEqual(extra.jbl_910_parse(bytes([0x08, 73])), (73, False))
        self.assertEqual(extra.jbl_910_parse(bytes([0x2F, 73])), None)
        self.assertEqual(extra.jbl_910_parse(bytes([0x09, 0x01])), None)


class SonyTest(unittest.TestCase):
    def test_dualsense(self):
        self.assertEqual(extra.sony_parse_dualsense(0x05), (50, False))
        self.assertEqual(extra.sony_parse_dualsense(0x15), (50, True))
        self.assertEqual(extra.sony_parse_dualsense(0x20), (100, True))
        self.assertEqual(extra.sony_parse_dualsense(0x27), (100, True))
        self.assertEqual(extra.sony_parse_dualsense(0x00), (0, False))
        self.assertEqual(extra.sony_parse_dualsense(0x0B), None)   # 11: inválido
        self.assertEqual(extra.sony_parse_dualsense(0x3F), None)

    def test_ds4(self):
        self.assertEqual(extra.sony_parse_ds4(0x07), (70, False))
        self.assertEqual(extra.sony_parse_ds4(0x10 | 9), (90, True))
        self.assertEqual(extra.sony_parse_ds4(0x10 | 11), (100, True))
        self.assertEqual(extra.sony_parse_ds4(0x0B), None)
        self.assertEqual(extra.sony_parse_ds4(0x0C), None)

    def test_report_info_e_parse(self):
        self.assertEqual(extra.sony_report_info(True, False), (0x01, 53, 64))
        self.assertEqual(extra.sony_report_info(True, True), (0x31, 54, 78))
        self.assertEqual(extra.sony_report_info(False, False), (0x01, 30, 64))
        self.assertEqual(extra.sony_report_info(False, True), (0x11, 32, 78))

        usb_ds = bytearray(64)
        usb_ds[0] = 0x01
        usb_ds[53] = 0x10 | 6
        self.assertEqual(extra.sony_parse_report(bytes(usb_ds), True, False), (60, True))

        bt_ds4 = bytearray(78)
        bt_ds4[0] = 0x11
        bt_ds4[32] = 0x10 | 4
        self.assertEqual(extra.sony_parse_report(bytes(bt_ds4), False, True), (40, True))

        self.assertIsNone(extra.sony_parse_report(bytes(usb_ds[:40]), True, False))
        usb_ds[0] = 0x31
        self.assertIsNone(extra.sony_parse_report(bytes(usb_ds), True, False))

    def test_models(self):
        self.assertIn(0x0CE6, extra.SONY_MODELS)
        self.assertIn(0x0DF2, extra.SONY_MODELS)
        self.assertNotIn(0x05C5, extra.SONY_MODELS)      # não é DualShock 4
        self.assertNotIn(0x0BA0, extra.SONY_MODELS)


class NintendoTest(unittest.TestCase):
    def test_bateria(self):
        self.assertEqual(extra.nintendo_parse_battery(0x80 | 0x10), (100, True))  # raw=8 -> 100
        self.assertEqual(extra.nintendo_parse_battery(0x40), (50, False))          # raw=4 -> 50
        self.assertEqual(extra.nintendo_parse_battery(0x20), (25, False))          # raw=2 -> 25
        self.assertEqual(extra.nintendo_parse_battery(0x00), (0, False))
        self.assertEqual(extra.nintendo_parse_battery(0x90 | 0x10), (100, True))  # raw=9? ver abaixo
        self.assertIsNone(extra.nintendo_parse_battery(0xE0))                      # raw>8 inválido

    def test_report_e_subcomando(self):
        for rid in (0x30, 0x21, 0x31):
            self.assertEqual(extra.nintendo_parse_report(bytes([rid, 0, 0x60 | 0x10])),
                             (75, True))
        self.assertIsNone(extra.nintendo_parse_report(bytes([0x3F, 0, 0x60])))
        self.assertIsNone(extra.nintendo_parse_report(bytes([0x30, 0])))
        pkt = extra.nintendo_subcommand_packet(3)
        self.assertEqual(len(pkt), 49)
        self.assertEqual(pkt[:11], bytes([0x01, 3, 0x00, 0x01, 0x40, 0x40, 0x00, 0x01,
                                          0x40, 0x40, 0x02]))
        self.assertEqual(pkt[11:], bytes(38))


class RazerTest(unittest.TestCase):
    def _mtk_reply(self, command, seq, value, domain=0x80, bad_checksum=False):
        r = bytearray(64)
        r[0] = 0x02
        r[2] = 0x60 | (seq & 0x1F)
        r[8] = 0x80
        r[9] = domain
        r[10] = command
        r[11] = 0x01
        r[12] = 0x01
        r[13] = value
        x = 0
        for b in r[1:62]:
            x ^= b
        r[62] = x ^ (1 if bad_checksum else 0)
        return bytes(r)

    def test_mediatek_frame(self):
        f = extra.razer_mtk_frame(0x21, 5, wired=True)
        self.assertEqual(f[0], 0x02)
        self.assertEqual(f[2], 0x60 | 5)
        self.assertEqual(f[6], 0x04)
        self.assertEqual(f[9], 0x00)
        self.assertEqual(f[10], 0x21)
        x = 0
        for b in f[:62]:
            x ^= b
        self.assertEqual(f[62], x)
        r = extra.razer_mtk_frame(0x2A, 1, wired=False)
        self.assertEqual((r[9], r[10]), (0x80, 0x2A))

    def test_mediatek_parse(self):
        rep = self._mtk_reply(0x21, 5, 77)
        self.assertEqual(extra.razer_mtk_parse(rep, 0x21, 5, 0x80), 77)
        self.assertIsNone(extra.razer_mtk_parse(rep, 0x2A, 5, 0x80))          # comando errado
        self.assertIsNone(extra.razer_mtk_parse(rep, 0x21, 6, 0x80))          # sequência errada
        self.assertIsNone(extra.razer_mtk_parse(rep[:40], 0x21, 5, 0x80))     # curto
        self.assertIsNone(extra.razer_mtk_parse(
            self._mtk_reply(0x21, 5, 77, bad_checksum=True), 0x21, 5, 0x80))
        self.assertEqual(extra.razer_mtk_parse(rep, 0x21, 5, 0x00), 77)       # receptor aceita 0x80
        zero = bytearray(self._mtk_reply(0x21, 5, 77))
        zero[12] = 0
        zero[62] = 0
        for b in zero[1:62]:
            zero[62] ^= b
        self.assertIsNone(extra.razer_mtk_parse(bytes(zero), 0x21, 5, 0x80))

    def test_pa_frame_e_remote(self):
        self.assertEqual(extra.razer_pa_remote(True)[:12],
                         bytes([0x02, 0x80, 7, 0, 0, 0x50, 0x41, 0x0E, 0, 2, 0xE1, 1]))
        self.assertEqual(extra.razer_pa_remote(False)[11], 0)
        self.assertEqual(extra.razer_pa_frame(0x21)[:11],
                         bytes([0x02, 0x80, 8, 0, 0, 0x50, 0x41, 8, 0, 3, 0x21]))

    def test_pa_parse(self):
        rep = bytearray(64)
        rep[0] = 0x02
        rep[12], rep[13], rep[14], rep[15] = 0x21, 1, 1, 64
        self.assertEqual(extra.razer_pa_parse(bytes(rep), 0x21), bytes([64]))
        self.assertIsNone(extra.razer_pa_parse(bytes(rep), 0x2A))
        # resposta sem o report ID 0x02 à esquerda (offset -1)
        shifted = bytearray(64)
        shifted[11], shifted[12], shifted[13], shifted[14] = 0x2A, 1, 1, 1
        self.assertEqual(extra.razer_pa_parse(bytes(shifted), 0x2A), bytes([1]))

    def test_barracuda_pro(self):
        f = extra.razer_barracuda_frame(0x21)
        self.assertEqual(f[:9], bytes([0x01, 0x80, 8, 0x50, 0x41, 8, 8, 3, 0x21]))
        self.assertEqual(extra.razer_barracuda_remote(True)[:10],
                         bytes([0x01, 0x80, 7, 0x50, 0x41, 0x0E, 8, 2, 0xE1, 1]))
        rep = bytearray(64)
        rep[3], rep[4] = 0x50, 0x49              # 'P','I'
        rep[13], rep[14], rep[15], rep[16] = 0x21, 1, 1, 34
        self.assertEqual(extra.razer_barracuda_parse(bytes(rep), 0x21), bytes([34]))
        rep[13] = 0x2A
        self.assertIsNone(extra.razer_barracuda_parse(bytes(rep), 0x21))

    def test_2020(self):
        req = extra.razer2020_request()
        self.assertEqual(req[:9], bytes([0xFF, 0x0A, 0x00, 0xFD, 0x04, 0x12, 0xF1, 0x02, 0x05]))
        self.assertEqual(len(req), 64)
        rep = bytearray(64)
        rep[:9] = extra.RAZER2020_PREFIX
        rep[11], rep[12], rep[13], rep[14] = 0x01, 0x03, 0xE8, 80
        self.assertEqual(extra.razer2020_parse(bytes(rep)), (1, 1000, 80))
        self.assertIsNone(extra.razer2020_parse(bytes(rep[:60])))
        velho = bytearray(rep)
        velho[:9] = bytes([0xFF, 0x01, 0x00, 0xFE, 0x12, 0x04, 0x1F, 0x08, 0x05])
        self.assertIsNone(extra.razer2020_parse(bytes(velho)))


class CorsairTest(unittest.TestCase):
    def test_parse_bragi(self):
        b = bytes([0x09, 0x02, 0x00, 0x2A, 0x02, 0x00, 0x00])     # 554 décimos = 55,4%
        self.assertEqual(extra.corsair_bragi_parse(b, slot=1), (0x09, 554))
        self.assertEqual(extra.corsair_bragi_parse(b, slot=None), (0x09, 554))
        self.assertIsNone(extra.corsair_bragi_parse(b, slot=0))              # é o slot 1
        self.assertIsNone(extra.corsair_bragi_parse(b, slot=3))
        # resposta do receptor/fio (0x08) para o slot 0: aceita 8|0
        rec = bytes([0x08, 0x02, 0x00, 0xE8, 0x03, 0x00, 0x00])  # 1000 décimos = 100%
        self.assertEqual(extra.corsair_bragi_parse(rec, slot=0), (0x08, 1000))
        self.assertIsNone(extra.corsair_bragi_parse(rec, slot=1))
        # com o report ID 0 à esquerda (offset 1)
        self.assertEqual(extra.corsair_bragi_parse(b"\x00" + b, slot=1), (0x09, 554))
        recusa = bytes([0x09, 0x02, 0x05, 0, 0, 0, 0])
        self.assertIsNone(extra.corsair_bragi_parse(recusa, slot=1))

    def test_nivel_e_carga(self):
        self.assertEqual(extra.corsair_level_pct(554), 55)
        self.assertEqual(extra.corsair_level_pct(1000), 100)
        self.assertIsNone(extra.corsair_level_pct(0))
        self.assertIsNone(extra.corsair_level_pct(1001))
        self.assertIsNone(extra.corsair_level_pct(None))
        self.assertTrue(extra.corsair_charging(1))
        self.assertFalse(extra.corsair_charging(2))
        self.assertFalse(extra.corsair_charging(3))
        self.assertIsNone(extra.corsair_charging(0))

    def test_request(self):
        req = extra.corsair_bragi_request(0x09, 0x0F)
        self.assertEqual(req[:4], bytes([0x00, 0x09, 0x02, 0x0F]))
        self.assertEqual(len(req), 65)


class SteelSeriesTest(unittest.TestCase):
    def test_nova7(self):
        self.assertEqual(extra.ss_parse_nova7(bytes([0xB0, 3, 60, 1])), (60, True))
        self.assertEqual(extra.ss_parse_nova7(bytes([0x00, 0xB0, 3, 60, 2])), (60, True))
        self.assertIsNone(extra.ss_parse_nova7(bytes([0xB0, 2, 60, 1])))
        self.assertIsNone(extra.ss_parse_nova7(bytes([0xB0, 3, 60, 0])))
        self.assertIsNone(extra.ss_parse_nova7(bytes([0xB0, 3, 101, 1])))
        self.assertEqual(extra.ss_parse_nova7_discrete(bytes([0xB0, 3, 3, 1])), (75, True))
        self.assertIsNone(extra.ss_parse_nova7_discrete(bytes([0xB0, 3, 5, 1])))

    def test_nova5_e_arctis7plus(self):
        self.assertEqual(extra.ss_parse_nova5(bytes([0xB0, 3, 0, 45, 1])), (45, True))
        self.assertEqual(extra.ss_parse_nova5(bytes([0xB0, 3, 0, 45, 0])), (45, False))
        self.assertIsNone(extra.ss_parse_nova5(bytes([0xB0, 2, 0, 45, 1])))
        self.assertIsNone(extra.ss_parse_nova5(bytes([0xB0, 3, 0, 101, 1])))
        self.assertEqual(extra.ss_parse_arctis7plus(bytes([0xB0, 3, 2, 1])), (50, True))
        self.assertIsNone(extra.ss_parse_arctis7plus(bytes([0xB0, 1, 2, 1])))
        self.assertIsNone(extra.ss_parse_arctis7plus(bytes([0xB0, 3, 5, 1])))

    def test_gamebuds(self):
        # dois fones: bytes 3 e 4 = status, bytes 5 e 6 = níveis
        self.assertEqual(extra.ss_parse_gamebuds(bytes([0xB0, 0, 0, 3, 0, 80, 0])), (80, False))
        self.assertEqual(extra.ss_parse_gamebuds(bytes([0xB0, 0, 0, 3, 3, 80, 55])), (55, False))
        self.assertIsNone(extra.ss_parse_gamebuds(bytes([0xB0, 0, 0, 0, 0, 80, 55])))
        self.assertIsNone(extra.ss_parse_gamebuds(bytes([0xB0, 0, 0, 3, 0, 101, 0])))

    def test_mouses(self):
        self.assertEqual(extra.ss_parse_rival3(bytes([0xAA, 55, 0, 1])), (55, True))
        self.assertEqual(extra.ss_parse_rival3(bytes([0x00, 0xAA, 55, 0, 0])), (55, False))
        self.assertEqual(extra.ss_parse_rival3(bytes([0xAA, 55, 0, 1]), True), (55, False))
        self.assertEqual(extra.ss_parse_aerox(bytes([0xD2, 0x80 | 11]), 0xD2), (50, True))
        self.assertEqual(extra.ss_parse_aerox(bytes([0xD2, 50]), 0xD2), (50, False))
        self.assertIsNone(extra.ss_parse_aerox(bytes([0x92, 50]), 0xD2))
        self.assertIsNone(extra.ss_parse_aerox(bytes([0xD2, 0]), 0xD2))
        # acima de 21 já é porcentagem direta (não escala 5)
        self.assertEqual(extra.ss_parse_aerox(bytes([0xD2, 0x80 | 22]), 0xD2), (22, True))
        self.assertEqual(extra.ss_parse_aerox(bytes([0xD2, 22]), 0xD2), (22, False))
        self.assertIsNone(extra.ss_parse_aerox(bytes([0xD2, 0x80 | 101]), 0xD2))
        self.assertEqual(extra.ss_parse_aerox(bytes([0xD2, 0xFF]), 0xD2, True), (100, True))
        self.assertEqual(extra.ss_parse_aerox_gen2(bytes([0xD2, 1, 70]), 0xD2), (70, True))
        self.assertEqual(extra.ss_parse_aerox_gen2(bytes([0x00, 0xD2, 2, 70]), 0xD2), (70, True))
        self.assertIsNone(extra.ss_parse_aerox_gen2(bytes([0xD2, 3, 70]), 0xD2))

    def test_nova_pro_e_apex(self):
        rep = bytearray(32)
        rep[6] = 4
        rep[15] = 2
        self.assertEqual(extra.ss_parse_nova_pro(bytes(rep)), (50, True))
        rep[15] = 8
        self.assertEqual(extra.ss_parse_nova_pro(bytes(rep)), (50, False))
        self.assertIsNone(extra.ss_parse_nova_pro(bytes(rep[:15])))
        rep[15] = 1
        self.assertIsNone(extra.ss_parse_nova_pro(bytes(rep)))
        self.assertEqual(extra.ss_parse_apex(bytes([0x00, 0x12, 0x80 | 11])), (50, True))
        self.assertEqual(extra.ss_parse_apex(bytes([0x12, 11])), (50, False))
        self.assertIsNone(extra.ss_parse_apex(bytes([0x00, 0x12, 0x00])))
        self.assertIsNone(extra.ss_parse_apex(bytes([0x00, 0x12, 22])))


class ExtrasRegistroTest(unittest.TestCase):
    def test_owns_hid_e_pids(self):
        self.assertTrue(extra.owns_hid(0x0ECB, 0x2088))      # JBL 910
        self.assertTrue(extra.owns_hid(0x054C, 0x0CE6))      # DualSense
        self.assertTrue(extra.owns_hid(0x057E, 0x2009))      # Pro Controller
        self.assertTrue(extra.owns_hid(0x1532, 0x0528))      # BlackShark 2020
        self.assertTrue(extra.owns_hid(0x1532, 0x053A))      # Barracuda Pro
        self.assertTrue(extra.owns_hid(0x1B1C, 0x1B7F))      # Corsair Dark Core
        self.assertTrue(extra.owns_hid(0x1038, 0x22A1))      # Nova 7
        self.assertFalse(extra.owns_hid(0x046D, 0xC53F))
        self.assertFalse(extra.owns_hid(0x1532, 0x0001))

    def test_scan_extra_sem_aparelhos(self):
        with mock.patch.object(extra.hid, "enumerate", return_value=[]):
            self.assertEqual(extra.scan_extra(), {})
            linhas = extra.extra_diagnose()
        self.assertTrue(linhas)
        self.assertIn("nenhum aparelho", linhas[-1])

    def test_device_kind_novos_nomes(self):
        self.assertEqual(core.device_kind("Razer Barracuda Pro"), "headset")
        self.assertEqual(core.device_kind("Razer BlackShark V2 Pro (2023)"), "headset")
        self.assertEqual(core.device_kind("Corsair Dark Core RGB Pro SE"), "mouse")
        self.assertEqual(core.device_kind("Corsair M75 Wireless"), "mouse")
        self.assertEqual(core.device_kind("Corsair K57 RGB Wireless"), "keyboard")
        self.assertEqual(core.device_kind("SteelSeries Apex Pro TKL Wireless"), "keyboard")
        self.assertEqual(core.device_kind("SteelSeries Aerox 3 Wireless"), "mouse")
        self.assertEqual(core.device_kind("DualSense Wireless Controller"), "gamepad")
        self.assertEqual(core.device_kind("JBL Quantum 650 Wireless"), "headset")


# --------------------------------------------------------------------------
# Robustez: rotação de log, fontes travadas, PowerShell persistente
# --------------------------------------------------------------------------

class RotacaoLogTest(unittest.TestCase):
    def test_rotaciona_e_mascara(self):
        with tempfile.TemporaryDirectory() as tmp:
            err = os.path.join(tmp, "erro.log")
            with mock.patch.object(core, "ERROR_LOG", err), \
                    mock.patch.object(core, "LOG_MAX_BYTES", 80), \
                    mock.patch.object(core, "LOG_BACKUPS", 2):
                with open(err, "w", encoding="utf-8") as f:
                    f.write("x" * 90)
                core.log_error("primeiro")
                self.assertTrue(os.path.exists(err + ".1"))
                with open(err, encoding="utf-8") as f:
                    self.assertIn("primeiro", f.read())
                self.assertFalse(os.path.exists(err + ".2"))

                with open(err, "a", encoding="utf-8") as f:
                    f.write("y" * 90)
                core.log_error("segundo")
                self.assertTrue(os.path.exists(err + ".1"))
                self.assertTrue(os.path.exists(err + ".2"))
                with open(err, encoding="utf-8") as f:
                    self.assertIn("segundo", f.read())
                with open(err + ".1", encoding="utf-8") as f:
                    self.assertIn("primeiro", f.read())
                with open(err + ".2", encoding="utf-8") as f:
                    self.assertIn("x" * 90, f.read())

                core.log_error("MAC AA:BB:CC:DD:EE:FF")
                with open(err, encoding="utf-8") as f:
                    texto = f.read()
                self.assertNotIn("AA:BB:CC:DD:EE:FF", texto)
                self.assertIn("EE:FF", texto)


class FonteTravadaTest(unittest.TestCase):
    def test_nao_relanca_fonte_travada(self):
        title = "Fonte Travada Teste"
        release = threading.Event()
        chamadas = []

        def travada():
            chamadas.append("travada")
            release.wait(5)
            return {"Travado": (10, False)}

        try:
            t0 = time.perf_counter()
            res, _ = core.run_parallel_sources([(title, travada)], budget=0.15)
            self.assertLess(time.perf_counter() - t0, 1.0)
            self.assertNotIn(title, res)

            res2, _ = core.run_parallel_sources(
                [(title, lambda: {"Novo": (20, False)})], budget=0.5)
            self.assertNotIn(title, res2)                    # thread antiga ainda viva
            self.assertEqual(chamadas, ["travada"])

            release.set()
            th = core._STUCK_SOURCES.get(title)
            if th is not None:
                th.join(2.0)
            time.sleep(0.05)
            res3, _ = core.run_parallel_sources(
                [(title, lambda: {"Novo": (20, False)})], budget=0.5)
            self.assertEqual(res3.get(title), {"Novo": (20, False)})
        finally:
            release.set()
            with core._STUCK_LOCK:
                core._STUCK_SOURCES.pop(title, None)


class _FakePipe:
    def __init__(self, on_write=None):
        self.on_write = on_write
        self.closed = False

    def write(self, data):
        if self.on_write:
            self.on_write(data)
        return len(data)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class _FakeOut:
    def __init__(self):
        self.q = queue.Queue()
        self.closed = False

    def push(self, line):
        self.q.put(line)

    def readline(self):
        return self.q.get()

    def close(self):
        self.closed = True


class _FakeProc:
    def __init__(self, stdout, stdin=None, on_kill=None):
        self.stdout = stdout
        self.stdin = stdin or _FakePipe()
        self.on_kill = on_kill
        self.killed = False

    def poll(self):
        return None if not self.killed else 1

    def kill(self):
        self.killed = True
        if self.on_kill:
            self.on_kill()
        self.stdout.push(b"")


@unittest.skipUnless(core.IS_WIN, "PowerShell só no Windows")
class PsHostTest(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.get("LOGI_NO_PS_HOST")
        os.environ.pop("LOGI_NO_PS_HOST", None)
        core.close_powershell_host()
        core._PS_HOST_DOWN_UNTIL = 0.0

    def tearDown(self):
        core.close_powershell_host()
        core._PS_HOST_DOWN_UNTIL = 0.0
        if self._env is None:
            os.environ.pop("LOGI_NO_PS_HOST", None)
        else:
            os.environ["LOGI_NO_PS_HOST"] = self._env

    def test_host_persistente_responde(self):
        import re as _re
        procs = []

        def on_write(data):
            text = data.decode("utf-8", "ignore")
            mb = _re.search(r"__LOGI_BEGIN_(\d+)__", text)
            me = _re.search(r"__LOGI_END_(\d+)__", text)
            if mb and me:
                out = procs[0].stdout
                out.push(mb.group(0).encode())
                out.push(b"saida-persistente")
                out.push(me.group(0).encode())

        out = _FakeOut()
        stdin = _FakePipe(on_write)

        def fake_popen(*a, **k):
            procs.append(_FakeProc(out, stdin))
            return procs[0]

        with mock.patch.object(core.subprocess, "Popen", side_effect=fake_popen), \
                mock.patch.object(core.subprocess, "run",
                                  side_effect=AssertionError("não era para usar o avulso")):
            self.assertEqual(core._powershell("Get-Teste", timeout=2), "saida-persistente\n")
            self.assertEqual(core._powershell("Get-Teste", timeout=2), "saida-persistente\n")
        self.assertEqual(len(procs), 1)                    # reaproveitou o mesmo processo

    def test_timeout_mata_host_e_usa_avulso_com_cooldown(self):
        estado = {"popens": 0, "runs": 0}

        def fake_popen(*a, **k):
            estado["popens"] += 1
            return _FakeProc(_FakeOut())                   # nunca responde

        def fake_run(*a, **k):
            estado["runs"] += 1
            return types.SimpleNamespace(stdout=b"avulso\n")

        with mock.patch.object(core.subprocess, "Popen", side_effect=fake_popen), \
                mock.patch.object(core.subprocess, "run", side_effect=fake_run):
            t0 = time.perf_counter()
            out = core._powershell("Start-Sleep 5", timeout=0.3)
            self.assertEqual(out, "avulso\n")
            self.assertLess(time.perf_counter() - t0, 1.5)
            self.assertEqual(estado, {"popens": 1, "runs": 1})
            # durante o cooldown nem tenta abrir outro host
            out2 = core._powershell("Get-Outro", timeout=0.3)
            self.assertEqual(out2, "avulso\n")
            self.assertEqual(estado, {"popens": 1, "runs": 2})

    def test_host_desligado_por_variavel(self):
        os.environ["LOGI_NO_PS_HOST"] = "1"
        with mock.patch.object(core.subprocess, "Popen",
                               side_effect=AssertionError("não devia abrir host")), \
                mock.patch.object(core.subprocess, "run",
                                  return_value=types.SimpleNamespace(stdout=b"ok\n")):
            self.assertEqual(core._powershell("Get-X", timeout=1), "ok\n")


# --------------------------------------------------------------------------
# Interface: configuração, notificações, preferências, atalhos, menus
# --------------------------------------------------------------------------

class _FakeM:
    def __init__(self, cfg):
        self.config = cfg
        self.devices = {}
        self.refresh = threading.Event()
        self.on_update = mock.Mock()
        self.hotkeys = None

    def display(self, name):
        return self.config.display_name(name)

    def label(self, name, r):
        return f"{self.display(name)}: {r.pct}%"

    def ordered_devices(self):
        return list(self.devices.items())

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


class ConfigV29Test(unittest.TestCase):
    def _config(self, data, tmp):
        cfg_path = os.path.join(tmp, "cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with mock.patch.object(ui, "CONFIG_PATH", cfg_path), \
                mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "nao_existe.json")):
            return ui.Config()

    def test_notify_mode_e_hotkeys(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({}, tmp)
            self.assertEqual(cfg.data["notify_mode"], "normal")
            self.assertEqual(cfg.data["hotkeys"],
                             {"refresh": "Ctrl+Alt+B", "compact": "Ctrl+Alt+C"})
            cfg = self._config({"notify_mode": "discreto",
                                "hotkeys": {"refresh": "Shift+F9", "compact": "invalido"}}, tmp)
            self.assertEqual(cfg.data["notify_mode"], "discreto")
            self.assertEqual(cfg.data["hotkeys"]["refresh"], "Shift+F9")
            self.assertIsNone(cfg.data["hotkeys"]["compact"])
            cfg = self._config({"notify_mode": "barulhento"}, tmp)
            self.assertEqual(cfg.data["notify_mode"], "normal")

    def test_exportar_importar_sanitizado(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({}, tmp)
            cfg.data["notify_mode"] = "discreto"
            cfg.data["compact"] = True
            cfg.data["low_threshold"] = 25
            cfg.data["names"]["Fone AA:BB:CC:DD:EE:FF"] = "Sala"
            cfg.data["hotkeys"]["refresh"] = "Ctrl+Shift+R"
            cfg.data["hidden"] = ["Mouse X"]
            path = os.path.join(tmp, "prefs.json")
            ui.export_config(cfg, path)

            with open(path, encoding="utf-8") as f:
                bruto = f.read()
            self.assertNotIn("AA:BB:CC:DD:EE:FF", bruto)
            self.assertIn("**:**:**:EE:FF", bruto)
            payload = json.loads(bruto)
            self.assertEqual(payload["format"], "logi-bateria-preferencias")

            with mock.patch.object(ui, "CONFIG_PATH", os.path.join(tmp, "outra.json")), \
                    mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "x.json")):
                outro = ui.Config()
                outro.data["notify_mode"] = "normal"
                outro.data["compact"] = False
                outro.data["low_threshold"] = 15
                ui.import_config(outro, path)
            self.assertEqual(outro.data["notify_mode"], "discreto")
            self.assertTrue(outro.data["compact"])
            self.assertEqual(outro.data["low_threshold"], 25)
            self.assertEqual(outro.data["hidden"], ["Mouse X"])
            self.assertEqual(outro.data["hotkeys"]["refresh"], "Ctrl+Shift+R")
            self.assertEqual(outro.data["hotkeys"]["compact"], "Ctrl+Alt+C")

    def test_importar_invalido(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._config({}, tmp)
            for name, content in (("vazio.json", "{}"), ("lista.json", "[1, 2]"),
                                  ("texto.json", "não é json")):
                path = os.path.join(tmp, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                with self.assertRaises((ValueError, OSError)):
                    ui.import_config(cfg, path)
            # dicionário solto (sem o envelope) também é aceito e validado
            solto = os.path.join(tmp, "solto.json")
            with open(solto, "w", encoding="utf-8") as f:
                json.dump({"poll_seconds": 30, "sort": "pct", "notify_mode": "visual",
                           "hotkeys": {"refresh": None}}, f)
            data = ui.load_config_file(solto)
            self.assertEqual(data["poll_seconds"], 30)
            self.assertEqual(data["sort"], "pct")
            self.assertEqual(data["notify_mode"], "visual")
            self.assertIsNone(data["hotkeys"]["refresh"])


class AtalhosTest(unittest.TestCase):
    def test_parse_e_formato(self):
        self.assertEqual(ui.parse_hotkey("Ctrl+Alt+B"), (ui.MOD_CONTROL | ui.MOD_ALT, ord("B")))
        self.assertEqual(ui.parse_hotkey("shift+win+f5"),
                         (ui.MOD_SHIFT | ui.MOD_WIN, 0x70 + 4))
        self.assertEqual(ui.parse_hotkey("Alt+1"), (ui.MOD_ALT, ord("1")))
        for ruim in ("", None, "B", "Ctrl+", "Ctrl+Nada", "Ctrl+Alt+BB", "Ctrl+Alt+Ctrl"):
            self.assertIsNone(ui.parse_hotkey(ruim), ruim)
        self.assertEqual(ui.format_hotkey("alt+ctrl+b"), "Ctrl+Alt+B")
        self.assertEqual(ui.format_hotkey("ctrl+shift+f9"), "Ctrl+Shift+F9")
        self.assertIsNone(ui.format_hotkey("xx"))

    def test_manager_sem_windows_nao_registra(self):
        with mock.patch.object(ui, "IS_WIN", False):
            mgr = ui.HotkeyManager({"refresh": lambda: None})
            self.assertEqual(mgr.start({"refresh": "Ctrl+Alt+B"}), {})
            mgr.stop()


class NotificacoesTest(unittest.TestCase):
    def test_toast_visual_nao_cria_icone(self):
        with mock.patch.object(ui.pystray, "Icon") as icon_cls:
            ui.toast("Título", "Mensagem", 10, mode="visual")
            icon_cls.assert_not_called()

    def test_toast_discreto_e_normal(self):
        duracoes = []
        with mock.patch.object(ui.pystray, "Icon") as icon_cls, \
                mock.patch.object(ui, "time") as fake_time:
            fake_time.sleep.side_effect = duracoes.append
            icon = icon_cls.return_value
            icon.run_detached.side_effect = lambda setup: setup(icon)
            ui.toast("T", "M", 20, mode="discreto")
            ui.toast("T", "M", 20, mode="normal")
        self.assertEqual(duracoes, [3, 8])
        self.assertEqual(icon.notify.call_count, 2)

    def test_monitor_visual_nao_chama_alerta(self):
        m = object.__new__(ui.Monitor)
        m.config = types.SimpleNamespace(data=dict(ui.Config.DEFAULTS))
        avisos = []
        m.on_alert = lambda t, msg, pct: avisos.append((t, msg, pct))
        m.config.data["notify_mode"] = "visual"
        m._alert("Bateria baixa", "X está com 10%.", 10)
        self.assertEqual(avisos, [])
        m.config.data["notify_mode"] = "discreto"
        m._alert("Bateria baixa", "X está com 10%.", 10)
        self.assertEqual(avisos, [("Bateria baixa", "X está com 10%.", 10)])

    def test_tray_alert_respeita_modo(self):
        m = object.__new__(ui.TrayApp)
        m.m = types.SimpleNamespace(config=types.SimpleNamespace(
            data=dict(ui.Config.DEFAULTS)))
        m.icon = mock.Mock()
        m.m.config.data["notify_mode"] = "visual"
        m.alert("T", "M", 10)
        m.icon.notify.assert_not_called()
        m.m.config.data["notify_mode"] = "normal"
        m.alert("T", "M", 10)
        m.icon.notify.assert_called_once_with("M", "T")


class MenuESettingsTest(unittest.TestCase):
    def _cfg(self, tmp):
        path = os.path.join(tmp, "cfg.json")
        with mock.patch.object(ui, "CONFIG_PATH", path), \
                mock.patch.object(ui, "LEGACY_CONFIG_PATH", os.path.join(tmp, "nao.json")):
            return ui.Config()

    def test_sources_e_probe(self):
        titles = [t for t, _ in ui.SOURCES]
        self.assertIn("Extras", titles)
        self.assertLess(titles.index("Extras"), titles.index("Compx"))
        for transport in ("jbl", "sony-usb", "sony-bt", "nintendo-bt", "razer", "corsair",
                          "steelseries"):
            name = f"Teste {transport}"
            core.register_identity(name, transport, "ancora", "slot")
            try:
                title, fn = ui._probe_source(name)
                self.assertEqual(title, "Extras")
                self.assertIs(fn, ui.scan_extra)
            finally:
                core._DEVICE_IDS.pop(name, None)

    def test_menu_reorganizado(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            m = _FakeM(cfg)
            m.devices = {"Mouse X": core.Reading(55, False, time.time())}
            model = ui.build_menu_model(m, lambda: None, appearance=True, n_monitors=2)
        top = [it[1] for it in model if it[0] in ("item", "sub")]
        self.assertEqual(top, ["Configurações...", "Dispositivos", "Avisos", "Aparência",
                               "Preferências", "Atualizar agora", "Iniciar com o Windows",
                               "Verificar compatibilidade...", "Verificar atualizações...",
                               "Ajuda / Manual...", "Sair"])
        prefs = _menu_find(model, "Preferências")
        self.assertIsNotNone(_menu_find(prefs[2], "Exportar preferências..."))
        self.assertIsNotNone(_menu_find(prefs[2], "Importar preferências..."))
        self.assertIsNotNone(_menu_find(prefs[2], "Atalhos de teclado"))
        avisos = _menu_find(model, "Avisos")
        estilo = _menu_find(avisos[2], "Estilo das notificações")
        self.assertEqual([it[1] for it in estilo[2]], [rot for _, rot in core.NOTIFY_MODES])

    def test_menu_estilo_e_atalhos_mudam_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            m = _FakeM(cfg)
            with mock.patch.object(ui, "CONFIG_PATH", os.path.join(tmp, "cfg.json")), \
                    mock.patch.object(ui, "restart_hotkeys") as restart:
                model = ui.build_menu_model(m, lambda: None, appearance=True)
                notif = _menu_find(model, "Avisos")
                estilo = _menu_find(notif[2], "Estilo das notificações")
                discreto = [it for it in estilo[2] if it[1].startswith("Discreta")][0]
                discreto[2]()
                self.assertEqual(cfg.data["notify_mode"], "discreto")
                self.assertTrue(m.on_update.called)
                prefs = _menu_find(model, "Preferências")
                hk = _menu_find(prefs[2], "Atalhos de teclado")
                refresh = [it for it in hk[2] if it[1].startswith("Atualizar agora")][0]
                self.assertTrue(refresh[3])
                refresh[2]()
                self.assertIsNone(cfg.data["hotkeys"]["refresh"])
                self.assertTrue(restart.called)

    def test_preview_ao_vivo(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            img1 = ui.settings_preview_image(cfg, dark=True)
            self.assertEqual(img1.size[1], 40)
            cfg.data["compact"] = True
            img2 = ui.settings_preview_image(cfg, dark=True)
            self.assertLess(img2.width, img1.width)
            cfg.data["scale"] = 140
            cfg.data["color_normal"] = "#3DDC84"
            img3 = ui.settings_preview_image(cfg, dark=False)
            self.assertGreater(img3.width, img2.width)
            self.assertEqual(ui.settings_preview_style(cfg)["color_normal"], (0x3D, 0xDC, 0x84))


if __name__ == "__main__":
    unittest.main()
