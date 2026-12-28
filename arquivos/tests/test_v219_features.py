# -*- coding: utf-8 -*-
"""Testes da v2.19: marcas adicionais (Glorious, ASUS ROG/TUF, MSI, ZOWIE,
Keychron, Finalmouse e Scyrox), somente leitura.

Cobre os parsers puros de cada protocolo, as tabelas de modelos, a varredura
simulada com um HID falso, a integracao nas fontes/relatorios e a guarda
owns_hid do HID padrao. Nada foi validado em hardware real.
"""
import contextlib
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_brands as brands
import logi_compat as compat
import logi_core as core
import logi_hidstd as hidstd
import logi_ui as ui


def _forget(*names):
    for name in names:
        core.KNOWN_KINDS.pop(name, None)
        core.PROTOCOL_NOTES.pop(name, None)
        core.APPROX_NAMES.discard(name)
        core._DEVICE_IDS.pop(name, None)


def _fill(length, values):
    r = bytearray(length)
    for index, value in values.items():
        r[index] = value
    return bytes(r)


class _FakeDev:
    """HID simulado: respostas por path conforme o pedido gravado."""

    responders = {}
    initial = {}
    opened = []
    writes = []

    def __init__(self, path):
        self.path = path
        self.dev = self
        self.queue = list(type(self).initial.get(path, []))
        type(self).opened.append(path)

    @classmethod
    def reset(cls):
        cls.responders = {}
        cls.initial = {}
        cls.opened = []
        cls.writes = []

    def _reply(self, kind, data):
        type(self).writes.append((self.path, kind, bytes(data)))
        fn = type(self).responders.get(self.path)
        if fn is None:
            return
        out = fn(kind, bytes(data))
        if out is None:
            return
        if isinstance(out, (bytes, bytearray)):
            out = [bytes(out)]
        for item in out:
            self.queue.append(bytes(item))

    def write(self, data, pad=()):
        self._reply("write", data)
        return len(data)

    def send_feature_report(self, data):
        self._reply("feature", data)
        return len(data)

    def get_feature_report(self, rid, length):
        return self.queue.pop(0) if self.queue else b""

    def read(self, size=64, timeout_ms=0):
        return self.queue.pop(0) if self.queue else b""

    def close(self):
        pass


class GloriousParsersTest(unittest.TestCase):
    def test_request_e_resposta(self):
        req = brands.glorious_request(65)
        self.assertEqual(len(req), 65)
        self.assertEqual((req[3], req[4], req[6]), (2, 2, 0x83))
        self.assertEqual(len(brands.glorious_request(2)), 7)
        frame = _fill(65, {0: 0, 1: 0xA1, 6: 0x83, 7: 1, 8: 72})
        self.assertEqual(brands.parse_glorious_reply(frame), (72, True))
        frame = _fill(65, {1: 0xA1, 6: 0x83, 7: 0, 8: 100})
        self.assertEqual(brands.parse_glorious_reply(frame), (100, False))
        self.assertIsNone(brands.parse_glorious_reply(
            _fill(65, {1: 0xA1, 6: 0x83, 8: 101})))
        self.assertIsNone(brands.parse_glorious_reply(frame[:8]))
        self.assertIsNone(brands.parse_glorious_reply(
            _fill(65, {0: 1, 1: 0xA1, 6: 0x83, 8: 50})))
        self.assertTrue(brands.is_glorious_battery_frame(
            _fill(7, {0: 0, 6: 0x83})))
        self.assertFalse(brands.is_glorious_battery_frame(
            _fill(6, {0: 0})))
        self.assertFalse(brands.is_glorious_battery_frame(
            _fill(7, {0: 1, 6: 0x83})))
        self.assertIn(0x2022, brands.GLORIOUS_MODELS)
        self.assertIn(0x2035, brands.GLORIOUS_MODELS)


class ZowieParsersTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()

    def test_curva_e_pedidos(self):
        pares = ((4200, 100), (4000, 75), (3890, 50), (3760, 25),
                 (3680, 10), (3500, 0))
        for mv, pct in pares:
            self.assertEqual(brands.zowie_percent_for(mv), pct)
        self.assertEqual(brands.zowie_percent_for(4300), 100)
        self.assertEqual(brands.zowie_percent_for(3400), 0)
        self.assertEqual(brands.zowie_percent_for(3945), 62)   # 62.5 -> par
        self.assertEqual(brands.zowie_percent_for(3950), 64)
        cw = brands.zowie_cw_request()
        self.assertEqual(len(cw), 65)
        self.assertEqual((cw[1], cw[2]), (0xA5, 3))
        dw = brands.zowie_dw_request()
        self.assertEqual(len(dw), 16)
        self.assertEqual((dw[0], dw[1], dw[2]), (8, 0xB4, 0x15))

    def test_parse_cw(self):
        mv = 3890
        r = bytes([mv & 0xFF, mv >> 8, 50])
        self.assertEqual(brands.parse_zowie_cw_reply(r), (50, False, 3890))
        self.assertEqual(brands.parse_zowie_cw_reply(r, cable=True),
                         (50, True, 3890))
        r0 = bytearray(r)
        r0[2] = 0
        self.assertEqual(brands.parse_zowie_cw_reply(bytes(r0))[0], 50)
        r101 = bytearray(r)
        r101[2] = 101
        self.assertEqual(brands.parse_zowie_cw_reply(bytes(r101))[0], 50)
        self.assertIsNone(brands.parse_zowie_cw_reply(bytes([0, 0, 50])))
        self.assertIsNone(brands.parse_zowie_cw_reply(bytes([0xB7, 0x0B, 50])))
        self.assertIsNone(brands.parse_zowie_cw_reply(bytes([0x95, 0x11, 50])))
        self.assertIsNone(brands.parse_zowie_cw_reply(bytes([0, 0])))

    def test_parse_dw_e_tendencia(self):
        r = _fill(16, {0: 9, 1: 1, 2: 0x85, 4: 0xC8})  # 389 * 10 mV
        self.assertEqual(brands.parse_zowie_dw_reply(r), (50, 3890))
        self.assertIsNone(brands.parse_zowie_dw_reply(_fill(
            16, {0: 9, 1: 0xE6, 4: 0xC8})))
        self.assertIsNone(brands.parse_zowie_dw_reply(_fill(
            16, {0: 9, 1: 1, 2: 0x85, 4: 0xC7})))
        self.assertIsNone(brands.parse_zowie_dw_reply(_fill(
            16, {0: 9, 1: 0, 2: 0, 4: 0xC8})))
        self.assertIsNone(brands.parse_zowie_dw_reply(r[:4]))

        pid = 0x800A
        self.assertFalse(brands.zowie_trend(0x8007, 4249))  # abaixo de 4250
        self.assertTrue(brands.zowie_trend(pid, 4250))   # inicial carregando
        self.assertTrue(brands.zowie_trend(pid, 4260))   # pico sobe
        self.assertTrue(brands.zowie_trend(pid, 4241))   # ainda no pico-20
        self.assertFalse(brands.zowie_trend(pid, 4240))  # caiu 20 mV
        self.assertFalse(brands.zowie_trend(pid, 4270))  # falta 50 do vale
        self.assertFalse(brands.zowie_trend(pid, 4230))  # novo vale
        self.assertTrue(brands.zowie_trend(pid, 4280))   # subiu 50 do vale
        self.assertFalse(brands.zowie_trend(pid, 4260))  # pico 4280 - 20
        self.assertFalse(brands.zowie_trend(0x8008, 4200))
        self.assertTrue(brands.zowie_trend(0x8009, 4250))


class ScyroxParsersTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()

    def test_quadro_e_request(self):
        req = brands.scyrox_request()
        self.assertEqual(len(req), 64)
        self.assertEqual((req[0], req[1], req[63]), (8, 1, 9))
        self.assertEqual(brands.scyrox_frame(bytes([0, 8, 1, 2])), bytes([8, 1, 2]))
        self.assertEqual(brands.scyrox_frame(bytes([8, 1, 2])), bytes([8, 1, 2]))
        self.assertTrue(brands.scyrox_is_stream_end(
            _fill(64, {0: 8, 1: 1, 3: 0})))
        self.assertTrue(brands.scyrox_is_stream_end(
            _fill(65, {0: 0, 1: 8, 2: 1, 4: 0})))
        self.assertFalse(brands.scyrox_is_stream_end(
            _fill(64, {0: 8, 1: 1, 3: 1})))

    def test_perfil(self):
        base = {0: 8, 1: 1, 3: 1, 4: 1, 5: 1, 7: 1, 20: 66, 62: 0}
        frame = _fill(64, base)
        self.assertEqual(brands.parse_scyrox_profile(frame), 66)
        self.assertEqual(brands.parse_scyrox_profile(b"\x00" + frame), 66)
        self.assertIsNone(brands.parse_scyrox_profile(frame[:63]))
        for chave, valor in ((3, 0), (62, 1), (4, 4), (4, 2), (5, 2),
                             (7, 0), (7, 6), (20, 101)):
            bad = dict(base)
            bad[chave] = valor
            self.assertIsNone(brands.parse_scyrox_profile(_fill(64, bad)),
                              f"campo {chave}={valor}")
        self.assertEqual(brands.parse_scyrox_profile(
            _fill(64, {**base, 20: 100})), 100)


class MsiParsersTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()

    def test_pedidos(self):
        req = brands.msi_request(65)
        self.assertEqual(len(req), 65)
        self.assertEqual((req[1], req[2]), (0x0F, 0x20))
        self.assertEqual(len(brands.msi_request(2)), 3)
        pro = brands.msi_pro_request()
        self.assertEqual(len(pro), 65)
        self.assertEqual((pro[1], pro[2], pro[3], pro[7]),
                         (0x0D, 0xB0, 1, 5))

    def test_consulta_passivo_e_pro(self):
        self.assertEqual(brands.parse_msi_query(
            _fill(15, {0: 0x0F, 1: 0x20, 14: 66})), (66, False))
        self.assertEqual(brands.parse_msi_query(
            _fill(15, {0: 0x0F, 1: 0x20, 14: 0x80 | 50})), (50, True))
        self.assertEqual(brands.parse_msi_query(
            _fill(16, {0: 0, 1: 0x0F, 2: 0x20, 15: 70})), (70, False))
        self.assertIsNone(brands.parse_msi_query(
            _fill(16, {0: 0, 1: 0x0F, 2: 0x20, 15: 70})[:15]))
        self.assertIsNone(brands.parse_msi_query(
            _fill(15, {0: 0x0F, 1: 0x20, 14: 127})))
        self.assertIsNone(brands.parse_msi_query(
            _fill(15, {0: 0x0E, 1: 0x20, 14: 50})))
        self.assertIsNone(brands.parse_msi_query(bytes(14)))
        self.assertEqual(brands.parse_msi_query(
            _fill(15, {0: 0x0F, 1: 0x20, 14: 0})), (0, False))

        self.assertEqual(brands.msi_gm41_percent(0), 18)
        self.assertEqual(brands.msi_gm41_percent(100), 69)
        self.assertEqual(brands.msi_gm41_percent(255), 100)
        self.assertEqual(brands.parse_msi_passive(
            bytes([0xA0, 100, 7, 0])), (69, False))
        self.assertIsNone(brands.parse_msi_passive(bytes([0xA0, 100, 6, 0])))
        self.assertIsNone(brands.parse_msi_passive(bytes([0xA0, 100, 7])))

        self.assertEqual(brands.parse_msi_pro_reply(
            _fill(65, {7: 5, 9: 72, 10: 1})), (72, True))
        self.assertEqual(brands.parse_msi_pro_reply(
            _fill(64, {6: 5, 8: 44, 9: 2})), (44, False))
        self.assertIsNone(brands.parse_msi_pro_reply(
            _fill(65, {7: 4, 9: 72, 10: 1})))
        self.assertIsNone(brands.parse_msi_pro_reply(
            _fill(65, {7: 5, 9: 0, 10: 1})))
        self.assertIsNone(brands.parse_msi_pro_reply(
            _fill(65, {7: 5, 9: 72, 10: 3})))
        self.assertIsNone(brands.parse_msi_pro_reply(
            _fill(63, {7: 5, 9: 72, 10: 1})))


def _fm_reply(cmd, payload=b""):
    payload = bytes(payload)
    r = bytearray(64)
    r[0] = 5
    r[1] = 2 + len(payload)
    r[2] = int(cmd) & 0xFF
    r[3] = len(payload)
    r[4:4 + len(payload)] = payload
    return bytes(r)


def _star_frame(cmd, payload=b""):
    payload = bytes(payload)
    r = bytearray(64)
    r[0] = 2
    r[1] = 2 + len(payload)
    r[2] = int(cmd) & 0xFF
    r[3] = len(payload)
    r[4:4 + len(payload)] = payload
    return bytes(r)


def _kc_reply(values, size=64):
    b = bytearray(size)
    for index, value in values.items():
        b[index] = value
    return b"\x00" + bytes(b)


class FinalmouseParsersTest(unittest.TestCase):
    def test_request_e_frame(self):
        req = brands.finalmouse_request(5)
        self.assertEqual(len(req), 64)
        self.assertEqual(tuple(req[:4]), (4, 2, 0x85, 0))
        req = brands.finalmouse_request(38, b"\x01\x02")
        self.assertEqual((req[0], req[1], req[2], req[3]), (4, 4, 0x80 | 38, 2))
        self.assertEqual(req[4:6], b"\x01\x02")
        frame = _fm_reply(38, b"\x48\x10")
        self.assertEqual(brands.parse_finalmouse_frame(frame), (38, b"\x48\x10"))
        frame = bytearray(frame)
        frame[2] = 0x80 | 38
        self.assertEqual(brands.parse_finalmouse_frame(bytes(frame)),
                         (38, b"\x48\x10"))
        self.assertIsNone(brands.parse_finalmouse_frame(bytes([4, 4, 38, 1, 0])))
        self.assertIsNone(brands.parse_finalmouse_frame(bytes([5, 4, 38, 3, 0])))
        self.assertIsNone(brands.parse_finalmouse_frame(b""))

    def test_tensao_status_e_vbat(self):
        self.assertIsNone(brands.finalmouse_volts_to_percent(0))
        self.assertIsNone(brands.finalmouse_volts_to_percent(0xFFFF))
        self.assertEqual(brands.finalmouse_volts_to_percent(2500), 0)
        self.assertEqual(brands.finalmouse_volts_to_percent(3000), 0)
        self.assertEqual(brands.finalmouse_volts_to_percent(3620), 5)
        self.assertEqual(brands.finalmouse_volts_to_percent(3880), 50)
        self.assertEqual(brands.finalmouse_volts_to_percent(4025), 63)
        self.assertEqual(brands.finalmouse_volts_to_percent(4380), 100)
        self.assertEqual(brands.finalmouse_volts_to_percent(5000), 100)
        self.assertEqual(brands.parse_finalmouse_battery_status(
            bytes([55, 0, 0])), 55)
        self.assertEqual(brands.parse_finalmouse_battery_status(
            bytes([0, 0, 0])), 0)
        self.assertIsNone(brands.parse_finalmouse_battery_status(bytes([101, 0, 0])))
        self.assertIsNone(brands.parse_finalmouse_battery_status(bytes([55, 0])))
        self.assertEqual(brands.parse_finalmouse_vbat(bytes([0x28, 0x0F])), 50)
        self.assertIsNone(brands.parse_finalmouse_vbat(bytes([0, 0])))
        self.assertIsNone(brands.parse_finalmouse_vbat(bytes([1])))

    def test_starlight(self):
        self.assertEqual(brands.starlight_get(57), bytes([1, 2, 0x80 | 57, 0]))
        self.assertEqual(brands.starlight_new_state(),
                         {"soc": -1, "millivolts": -1, "charging": -1, "link": -1})
        st = brands.starlight_new_state()
        self.assertIs(brands.starlight_decode(bytes([1, 4, 5, 2, 0, 0]), st), st)
        self.assertEqual(st, brands.starlight_new_state())
        self.assertIs(brands.starlight_decode(bytes([2, 2, 5, 2]), st), st)

        st = brands.starlight_decode(_star_frame(5, bytes([0x28, 0x0F])))
        self.assertEqual(st["millivolts"], 3880)
        self.assertEqual(brands.starlight_level(st), 50)

        st = brands.starlight_decode(_star_frame(38, bytes([66, 0x28, 0x0F])))
        self.assertEqual((st["soc"], st["millivolts"]), (66, 3880))
        self.assertEqual(brands.starlight_level(st), 66)

        brands.starlight_decode(_star_frame(37, bytes([1])), st)
        brands.starlight_decode(_star_frame(36, bytes([0])), st)
        self.assertEqual((st["charging"], st["link"]), (1, 0))

        bad = brands.starlight_new_state()
        brands.starlight_decode(_star_frame(5, bytes([0, 0])), bad)
        brands.starlight_decode(_star_frame(38, bytes([101, 0, 0])), bad)
        self.assertEqual(bad, brands.starlight_new_state())
        self.assertIsNone(brands.starlight_level(bad))


class FinalmouseScanTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()
        _FakeDev.reset()

    def tearDown(self):
        _FakeDev.reset()
        brands.invalidate_brands_cache()
        _forget("Finalmouse UltralightX", "Finalmouse Starlight X")

    def test_scan_ulx_e_starlight(self):
        ulx = r"\\?\hid#vid_361d&pid_0100&mi_01#7&11111111&0&0000#{x}"
        star = r"\\?\hid#vid_361d&pid_0300&mi_01#7&22222222&0&0000#{x}"
        infos = [
            {"vendor_id": 0x361D, "product_id": 0x0100, "usage_page": 0xFF00,
             "usage": 2, "path": ulx + "&col02", "product_string": "Finalmouse UltralightX"},
            {"vendor_id": 0x361D, "product_id": 0x0100, "usage_page": 0xFF00,
             "usage": 1, "path": ulx, "product_string": "Finalmouse UltralightX"},
            {"vendor_id": 0x361D, "product_id": 0x0300, "usage_page": 0xFF00,
             "usage": 1, "path": star, "product_string": "Finalmouse Starlight X"},
        ]

        def ulx_responder(kind, data):
            if kind != "write":
                return None
            cmd = data[2] & 0x7F
            if cmd == 36:
                return _fm_reply(36, b"\x01")
            if cmd == 38:
                return _fm_reply(38, b"\x48\x00\x00")
            if cmd == 37:
                return _fm_reply(37, b"\x01")
            return None

        _FakeDev.responders = {ulx: ulx_responder}
        _FakeDev.initial = {star: [_star_frame(38, bytes([66, 0x28, 0x0F])),
                                   _star_frame(37, bytes([1]))]}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_finalmouse()
            diag = list(brands.BRANDS_DIAG)
        self.assertEqual(found, {
            "Finalmouse UltralightX": (72, True),
            "Finalmouse Starlight X": (66, True),
        })
        self.assertNotIn(ulx + "&col02", _FakeDev.opened)
        cmds = {data[2] & 0x7F for path, kind, data in _FakeDev.writes
                if path == ulx and kind == "write"}
        self.assertEqual(cmds, {36, 37, 38})
        self.assertEqual(core.device_identity("Finalmouse UltralightX")[0],
                         "finalmouse")
        self.assertEqual(core.PROTOCOL_NOTES["Finalmouse Starlight X"],
                         "Finalmouse Starlight X (57/96)")
        self.assertTrue(any("[OK] Finalmouse UltralightX: 72%" in line
                            for line in diag))
        self.assertTrue(any("[OK] Finalmouse Starlight X: 66%" in line
                            for line in diag))

    def test_mantem_ultimo_nivel_do_ulx(self):
        import time

        ulx = r"\\?\hid#vid_361d&pid_0100&mi_01#7&33333333&0&0000#{x}"
        infos = [{"vendor_id": 0x361D, "product_id": 0x0100,
                  "usage_page": 0xFF00, "usage": 1, "path": ulx}]
        brands._FINALMOUSE_LAST["finalmouse:0100"] = (77, False, time.time())
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos), \
                mock.patch.object(brands, "_finalmouse_ulx_read",
                                  return_value=(None, False, None)):
            found = brands.scan_finalmouse()
        self.assertEqual(found, {"Finalmouse UltralightX": (77, False)})
        self.assertTrue(any("mantido ultimo nivel 77%" in line
                            for line in brands.BRANDS_DIAG))


class KeychronParsersTest(unittest.TestCase):
    def test_tabelas_e_requests(self):
        self.assertEqual(brands.KEYCHRON_VID, 0x3434)
        self.assertEqual(brands.KEYCHRON_PIDS[0xD028], "Keychron Ultra-Link 8K")
        self.assertEqual(brands.KEYCHRON_PIDS[0xD048], "Keychron M5")
        self.assertEqual(brands.KEYCHRON_BRIDGE_RECEIVERS[0xD05A],
                         "Keychron TurboLink 8K")
        self.assertEqual(brands.KEYCHRON_FOUR_K, 0xD038)
        self.assertEqual(brands.KEYCHRON_LEGACY_PIDS, (0xD030, 0xD031))
        self.assertEqual(brands.KEYCHRON_NORDIC_MICE[0xD077], "Keychron G3 Air")
        self.assertEqual(brands.KEYCHRON_NORDIC_MICE[0x2801], "Keychron LM7 Air")
        req = brands.keychron_make_request()
        self.assertEqual(len(req), 64)
        self.assertEqual((req[0], req[1]), (0xB3, 6))
        wire = brands.keychron_make_4k_request(0x41, 0x02)
        self.assertEqual(len(wire), 65)
        self.assertEqual((wire[0], wire[1], wire[3], wire[4]),
                         (0, 0x41, 0x81, 0x02))
        self.assertEqual(sum(wire[1:]) & 0xFF, 0xA1)
        self.assertEqual(brands.keychron_keyboard_name(0x1260),
                         "Keychron Q6 Ultra 8K")
        self.assertEqual(brands.keychron_keyboard_name(0x0A50),
                         "Keychron K5 Max")
        self.assertEqual(brands.keychron_legacy_name(0xD032), "Keychron M3")
        self.assertEqual(brands.keychron_legacy_name(0x9999), "Keychron mouse")

    def test_b3_4k_nordic_e_legado(self):
        self.assertEqual(brands.keychron_strip_id(b"\x00" + bytes(64)),
                         bytes(64))
        self.assertEqual(brands.keychron_strip_id(bytes(64)), bytes(64))
        self.assertEqual(brands.keychron_strip_id(
            bytes([1]) + bytes(64)), bytes([1]) + bytes(64))

        self.assertEqual(brands.keychron_parse_level(
            _fill(21, {0: 0xB4, 1: 6, 20: 72})), (72, False))
        self.assertEqual(brands.keychron_parse_level(
            _fill(21, {0: 0xB4, 1: 6, 20: 0x80 | 55})), (55, True))
        self.assertIsNone(brands.keychron_parse_level(
            _fill(21, {0: 0xB4, 1: 6, 20: 0x80 | 101})))
        self.assertIsNone(brands.keychron_parse_level(
            _fill(21, {0: 0xB4, 1: 7, 20: 50})))
        self.assertIsNone(brands.keychron_parse_level(
            _fill(20, {0: 0xB4, 1: 6, 19: 50})))

        self.assertEqual(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x41, 3: 1, 5: 1, 6: 80})), (80, True, False))
        self.assertEqual(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x41, 3: 1, 5: 2, 6: 100})), (100, True, True))
        self.assertEqual(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x41, 3: 1, 5: 0, 6: 40})), (40, False, False))
        self.assertEqual(brands.keychron_parse_4k(
            _kc_reply({0: 0x41, 3: 1, 5: 3, 6: 60})), (60, True))
        self.assertIsNone(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x41, 3: 1, 5: 1, 6: 0})))
        self.assertIsNone(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x41, 3: 1, 5: 1, 6: 101})))
        self.assertIsNone(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x40, 3: 1, 5: 1, 6: 60})))
        self.assertIsNone(brands.keychron_parse_4k_state(
            _kc_reply({0: 0x41, 3: 0, 5: 1, 6: 60})))

        self.assertEqual(brands.keychron_parse_nordic(
            _kc_reply({0: 0x41, 3: 1, 10: 1, 11: 55}), True),
            (55, True, False))
        self.assertEqual(brands.keychron_parse_nordic(
            _kc_reply({0: 0x01, 3: 1, 10: 2, 11: 70}), False),
            (70, True, True))
        self.assertIsNone(brands.keychron_parse_nordic(
            _kc_reply({0: 0x01, 3: 1, 10: 1, 11: 55}), True))
        self.assertIsNone(brands.keychron_parse_nordic(
            _kc_reply({0: 0x41, 3: 1, 10: 1, 11: 0}), True))
        self.assertIsNone(brands.keychron_parse_nordic(
            _kc_reply({0: 0x41, 3: 1, 10: 1, 11: 101}), True))
        self.assertIsNone(brands.keychron_parse_nordic(
            _kc_reply({0: 0x41, 3: 0, 10: 1, 11: 55}), True))

        legacy = _kc_reply({0: 0x51, 1: 6, 2: 1, 4: 0x34, 5: 0x34,
                            6: 0x32, 7: 0xD0, 11: 60, 12: 1})
        self.assertEqual(brands.keychron_parse_legacy(legacy),
                         (0xD032, 60, True))
        self.assertIsNone(brands.keychron_parse_legacy(
            _kc_reply({0: 0x51, 1: 6, 2: 1, 4: 0x35, 5: 0x34,
                       6: 0x32, 7: 0xD0, 11: 60, 12: 1})))
        self.assertIsNone(brands.keychron_parse_legacy(
            _kc_reply({0: 0x51, 1: 6, 2: 0, 4: 0x34, 5: 0x34,
                       6: 0x32, 7: 0xD0, 11: 60, 12: 1})))
        self.assertIsNone(brands.keychron_parse_legacy(
            _kc_reply({0: 0x51, 1: 6, 2: 1, 4: 0x34, 5: 0x34,
                       6: 0x32, 7: 0xD0, 11: 101, 12: 1})))

    def test_teclados_crus_e_slots(self):
        self.assertEqual(brands.keychron_parse_raw_keyboard(
            _fill(33, {0: 0xA4, 1: 75, 4: 1}), 0x0A50), (75, True))
        self.assertEqual(brands.keychron_parse_raw_keyboard(
            bytes([0]) + _fill(32, {0: 0xA4, 1: 40}), 0x0A50), (40, False))
        self.assertIsNone(brands.keychron_parse_raw_keyboard(
            _fill(33, {0: 0xA4, 1: 101, 4: 1}), 0x0A50))
        self.assertIsNone(brands.keychron_parse_raw_keyboard(
            _fill(4, {0: 0xA4, 1: 50, 3: 1}), 0x0A50))
        self.assertEqual(brands.keychron_parse_raw_keyboard(
            _fill(33, {0: 0xA7, 1: 0x31, 2: 82, 3: 1}), 0x1260), (82, True))
        self.assertEqual(brands.keychron_parse_raw_keyboard(
            _fill(33, {0: 0xA7, 1: 0x31, 2: 0, 3: 0}), 0x1260), (0, False))
        self.assertIsNone(brands.keychron_parse_raw_keyboard(
            _fill(33, {0: 0xA7, 1: 0x30, 2: 82, 3: 1}), 0x1260))
        self.assertIsNone(brands.keychron_parse_raw_keyboard(
            _fill(33, {0: 0xA7, 1: 0x31, 2: 101, 3: 1}), 0x1260))

        slots = _fill(33, {0: 0xB2, 1: 2, 2: 0x34, 3: 0x34, 4: 0x50,
                           5: 0x0A, 6: 0, 7: 0x34, 8: 0x34, 9: 0x60,
                           10: 0x12, 11: 1})
        self.assertEqual(brands.keychron_slot_pid(
            slots, brands.KEYCHRON_RECEIVER_KEYBOARD_PIDS), 0x1260)
        slots2 = bytearray(slots)
        slots2[11] = 0
        self.assertIsNone(brands.keychron_slot_pid(
            bytes(slots2), brands.KEYCHRON_RECEIVER_KEYBOARD_PIDS))
        self.assertIsNone(brands.keychron_slot_pid(
            slots, {0x0A51}))
        self.assertIsNone(brands.keychron_slot_pid(
            _fill(33, {0: 0xB1}), brands.KEYCHRON_RECEIVER_KEYBOARD_PIDS))
        self.assertIsNone(brands.keychron_slot_pid(
            bytes([0, 0xB2, 1]), brands.KEYCHRON_RECEIVER_KEYBOARD_PIDS))

        self.assertTrue(brands._kc_battery_collection(
            {"usage_page": 0xFFC1, "usage": 1}))
        self.assertFalse(brands._kc_battery_collection(
            {"usage_page": 0xFFC1, "usage": 2}))
        self.assertTrue(brands._kc_battery_collection(
            {"usage_page": 0xFF00, "interface_number": 4}))
        self.assertFalse(brands._kc_battery_collection(
            {"usage_page": 0xFF60, "interface_number": 4}))


class KeychronScanTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()
        _FakeDev.reset()

    def tearDown(self):
        _FakeDev.reset()
        brands.invalidate_brands_cache()
        _forget("Keychron M5", "Keychron 4K mouse", "Keychron G3 Air",
                "Keychron LM7 Air", "Keychron M3", "Keychron K5 Max",
                "Keychron Q6 Ultra 8K")

    def test_scan_b3_e_4k(self):
        b3 = r"\\?\hid#vid_3434&pid_d048&mi_04#7&11111111&0&0000#{x}"
        f4k = r"\\?\hid#vid_3434&pid_d038&mi_02#7&22222222&0&0000#{x}"
        infos = [
            {"vendor_id": 0x3434, "product_id": 0xD048, "interface_number": 4,
             "usage_page": 0xFFC1, "usage": 1, "path": b3},
            {"vendor_id": 0x3434, "product_id": 0xD038,
             "usage_page": 0xFF0A, "usage": 1, "path": f4k},
        ]

        def b3_responder(kind, data):
            if kind == "feature" and data[:2] == bytes([0xB3, 6]):
                return _fill(64, {0: 0xB4, 1: 6, 20: 66})
            return None

        def f4k_responder(kind, data):
            if kind != "write":
                return None
            if data[1] == 0x01:
                return _kc_reply({0: 0x01, 3: 0x01, 6: 0x34, 7: 0x12})
            if data[1] == 0x41:
                return _kc_reply({0: 0x41, 3: 1, 5: 2, 6: 80})
            return None

        _FakeDev.responders = {b3: b3_responder, f4k: f4k_responder}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_keychron()
            diag = list(brands.BRANDS_DIAG)
        self.assertEqual(found, {
            "Keychron M5": (66, False),
            "Keychron 4K mouse": (80, True),
        })
        self.assertEqual(core.PROTOCOL_NOTES["Keychron M5"], "Keychron B3 06")
        self.assertEqual(core.PROTOCOL_NOTES["Keychron 4K mouse"],
                         "Keychron 4K (41 00 81 01)")
        self.assertTrue(any("[OK] Keychron M5: 66%" in line for line in diag))
        self.assertIn(f4k, _FakeDev.opened)
        self.assertEqual(
            {data[1] for path, kind, data in _FakeDev.writes
             if path == f4k and kind == "write"}, {0x01, 0x41})

    def test_scan_nordic_receptor_e_direto(self):
        recv = r"\\?\hid#vid_3434&pid_d05b&mi_01#7&33333333&0&0000#{x}"
        direct = r"\\?\hid#vid_3434&pid_2801&mi_01#7&44444444&0&0000#{x}"
        infos = [
            {"vendor_id": 0x3434, "product_id": 0xD05B, "usage_page": 0xFF0A,
             "usage": 1, "path": recv},
            {"vendor_id": 0x3434, "product_id": 0x2801, "usage_page": 0xFF0A,
             "usage": 1, "path": direct},
        ]

        def recv_responder(kind, data):
            if kind != "write":
                return None
            if data[1] == 0x01:
                return _kc_reply({0: 0x01, 3: 0x01, 6: 0x34, 7: 0x34,
                                  8: 0x77, 9: 0xD0})
            if data[1] == 0x41:
                return _kc_reply({0: 0x41, 3: 0x01, 10: 1, 11: 55})
            return None

        def direct_responder(kind, data):
            if kind == "write" and data[1] == 0x01:
                return _kc_reply({0: 0x01, 3: 0x01, 10: 2, 11: 70})
            return None

        _FakeDev.responders = {recv: recv_responder, direct: direct_responder}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_keychron()
        self.assertEqual(found, {
            "Keychron G3 Air": (55, True),
            "Keychron LM7 Air": (70, True),
        })
        self.assertEqual(core.PROTOCOL_NOTES["Keychron G3 Air"],
                         "Keychron 8K Nordic")

    def test_scan_teclados_e_legado(self):
        legacy = r"\\?\hid#vid_3434&pid_d030&mi_01#7&55555555&0&0000#{x}"
        raw = r"\\?\hid#vid_3434&pid_d030&mi_03#7&55555555&0&0000#{x}"
        q6 = r"\\?\hid#vid_3434&pid_1260&mi_03#7&66666666&0&0000#{x}"
        infos = [
            {"vendor_id": 0x3434, "product_id": 0xD030, "usage_page": 0x008C,
             "usage": 1, "path": legacy},
            {"vendor_id": 0x3434, "product_id": 0xD030, "usage_page": 0xFF60,
             "usage": 0x0061, "path": raw},
            {"vendor_id": 0x3434, "product_id": 0x1260, "usage_page": 0xFF60,
             "usage": 0x0061, "path": q6},
        ]

        def legacy_responder(kind, data):
            if kind == "feature":
                return _kc_reply({0: 0x51, 1: 6, 2: 1, 4: 0x34, 5: 0x34,
                                  6: 0x32, 7: 0xD0, 11: 60, 12: 1})
            return None

        def raw_responder(kind, data):
            if kind != "write":
                return None
            if data[1] == 0xB2:
                return _fill(33, {0: 0xB2, 1: 1, 2: 0x34, 3: 0x34,
                                  4: 0x50, 5: 0x0A, 6: 1})
            if data[1] == 0xA4:
                return _fill(33, {0: 0xA4, 1: 75, 4: 1})
            return None

        def q6_responder(kind, data):
            if kind == "write" and data[1] == 0xA7 and data[2] == 0x31:
                return _fill(33, {0: 0xA7, 1: 0x31, 2: 82, 3: 1})
            return None

        _FakeDev.responders = {legacy: legacy_responder, raw: raw_responder,
                               q6: q6_responder}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_keychron()
            diag = list(brands.BRANDS_DIAG)
        self.assertEqual(found, {
            "Keychron M3": (60, True),
            "Keychron K5 Max": (75, True),
            "Keychron Q6 Ultra 8K": (82, True),
        })
        self.assertEqual(core.KNOWN_KINDS["Keychron K5 Max"], "keyboard")
        self.assertEqual(core.KNOWN_KINDS["Keychron Q6 Ultra 8K"], "keyboard")
        self.assertEqual(core.device_identity("Keychron K5 Max")[0], "keychron")
        self.assertTrue(any("[OK] Keychron M3: 60%" in line for line in diag))
        self.assertTrue(any("[OK] Keychron K5 Max: 75%" in line for line in diag))
        self.assertTrue(any("[OK] Keychron Q6 Ultra 8K: 82%" in line
                            for line in diag))


class AsusParsersTest(unittest.TestCase):
    def test_tabelas_e_requests(self):
        self.assertEqual(brands.asus_mouse_interface(0x1A24), 2)
        self.assertEqual(brands.asus_mouse_interface(0x1CD3), 3)
        self.assertEqual(brands.asus_mouse_interface(0x18B4), 1)
        self.assertEqual(brands.asus_mouse_interface(0x9999), 0)
        self.assertEqual(brands.asus_direct_keyboard_level_at(0x193E), 10)
        self.assertEqual(brands.asus_direct_keyboard_level_at(0x1B04), 10)
        self.assertEqual(brands.asus_direct_keyboard_level_at(0x1A07), 5)
        self.assertEqual(brands.ASUS_MOUSE_MODELS[0x1A72],
                         ("ROG Gladius III Aimpoint", 1))
        self.assertEqual(brands.ASUS_OMNI_MICE[0x1B65], "ROG Harpe Ace Mini")
        self.assertEqual(brands.ASUS_OMNI_KEYBOARDS[0x1B06],
                         ("ROG Falchion RX Low Profile", 11))
        self.assertEqual(brands.ASUS_PELTA_HEADSETS[0x1AFA],
                         ("ROG Delta II", "asus:rog-delta-ii", True))
        self.assertEqual(brands.asus_mouse_request(),
                         brands._asus_pad([0, 0x12, 7], 65))
        self.assertEqual(brands.asus_omni_pairs_request(),
                         brands._asus_pad([1, 0xA0, 0, 0], 64))
        self.assertEqual(brands.asus_omni_mouse_request(),
                         brands._asus_pad([3, 0x12, 7], 64))
        self.assertEqual(brands.asus_omni_keyboard_request(),
                         brands._asus_pad([2, 0x12, 1], 64))
        self.assertEqual(brands.asus_direct_keyboard_request(),
                         brands._asus_pad([0, 0x12, 1], 65))
        self.assertEqual(brands.asus_pelta_request(7)[:3], bytes([0xCC, 0x12, 7]))
        self.assertEqual(len(brands.asus_pelta_request(7)), 64)
        self.assertEqual(brands.asus_headset_request(False)[:10],
                         bytes([0xFF, 8, 0, 0xFD, 4, 0x12, 0xF1, 3, 0x52, 1]))
        self.assertEqual(brands.asus_headset_request(True)[:9],
                         bytes([0xFF, 7, 0, 0xFD, 4, 0x0C, 0xF1, 2, 1]))

    def test_helpers_e_curva(self):
        self.assertEqual(brands.asus_offset(bytes([0x12, 7]), 0x12, 7), 0)
        self.assertEqual(brands.asus_offset(bytes([0, 0x12, 7]), 0x12, 7), 1)
        self.assertIsNone(brands.asus_offset(bytes([0x12, 8]), 0x12, 7))
        self.assertTrue(brands.asus_has_echo(_fill(10, {1: 0x12, 2: 7})))
        self.assertFalse(brands.asus_has_echo(_fill(10, {1: 0x12, 2: 8})))
        self.assertTrue(brands.asus_is_error(_fill(10, {0: 0xFF, 1: 0xAA})))
        self.assertTrue(brands.asus_is_error(_fill(10, {1: 0xFF, 2: 0xAA})))
        self.assertFalse(brands.asus_is_error(_fill(10, {0: 0xFF, 1: 0xBB})))
        self.assertEqual(brands.asus_request_body(bytes([1, 2, 3]), 0),
                         bytes([1, 2, 3]))
        self.assertEqual(brands.asus_request_body(bytes([1, 2, 3]), 1),
                         bytes([2, 3]))
        self.assertEqual(brands.asus_request_body(bytes([2, 2, 3]), 1),
                         bytes([2, 2, 3]))

        self.assertEqual(brands.asus_logitech_voltage_to_percent(4186), 100)
        self.assertEqual(brands.asus_logitech_voltage_to_percent(5000), 100)
        self.assertEqual(brands.asus_logitech_voltage_to_percent(4067), 90)
        self.assertEqual(brands.asus_logitech_voltage_to_percent(4000), 81)
        self.assertEqual(brands.asus_logitech_voltage_to_percent(3717), 20)
        self.assertEqual(brands.asus_logitech_voltage_to_percent(3500), 0)
        self.assertEqual(brands.asus_logitech_voltage_to_percent(3000), 0)

    def test_mouse_e_teclados(self):
        r = _fill(20, {0: 0x12, 1: 7, 4: 72, 9: 1})
        self.assertEqual(brands.parse_asus_reply(r, 1), (72, True, ""))
        r2 = _fill(20, {0: 0, 1: 0x12, 2: 7, 5: 44, 10: 0})
        self.assertEqual(brands.parse_asus_reply(r2, 1), (44, False, ""))
        self.assertIsNone(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 4: 101}), 1))
        self.assertIsNone(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 4: 0, 9: 0}), 1))
        self.assertEqual(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 4: 0, 9: 1}), 1), (0, True, ""))
        self.assertIsNone(brands.parse_asus_reply(
            _fill(9, {0: 0x12, 1: 7, 4: 50}), 1))
        self.assertEqual(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 4: 2, 9: 0}), 25),
            (50, False, "about 50%"))
        self.assertEqual(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 4: 2, 9: 1}), 25),
            (50, True, "about 50%, charging"))
        self.assertIsNone(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 4: 5}), 25))
        self.assertEqual(brands.parse_asus_reply(
            _fill(20, {0: 0x12, 1: 7, 6: 3, 9: 1}), 25, level_at=6, cells=True),
            (75, False, "about 75%"))

        pairs = _fill(20, {0: 1, 1: 0xA0, 5: 0x65, 6: 0x1B, 9: 0x85, 10: 0x1A})
        self.assertEqual(brands.parse_asus_pairs(pairs), [0x1B65, 0x1A85])
        self.assertEqual(brands.parse_asus_pairs(_fill(20, {0: 1, 1: 0xA0})), [])
        self.assertEqual(brands.parse_asus_pairs(bytes([0, 0xA0])), [])
        self.assertEqual(brands.parse_asus_pairs(b""), [])

        omni_mouse = _fill(20, {0: 3, 1: 0x12, 2: 7, 5: 63, 10: 0})
        self.assertTrue(brands.is_asus_omni_mouse_reply(omni_mouse))
        self.assertFalse(brands.is_asus_omni_mouse_reply(bytes([3, 0x12, 8])))
        self.assertEqual(brands.parse_asus_omni_mouse(omni_mouse),
                         (63, False, ""))
        self.assertIsNone(brands.parse_asus_omni_mouse(bytes([3, 0x12, 8])))

        omni_kb = _fill(20, {0: 2, 1: 0x12, 2: 1, 6: 77, 9: 0})
        self.assertTrue(brands.is_asus_omni_keyboard_reply(omni_kb))
        self.assertFalse(brands.is_asus_omni_keyboard_reply(bytes([2, 0x12, 2])))
        self.assertEqual(brands.parse_asus_omni_keyboard(omni_kb, 6),
                         (77, False, ""))
        self.assertEqual(brands.parse_asus_omni_keyboard(
            _fill(20, {0: 2, 1: 0x12, 2: 1, 6: 50, 9: 1}), 6),
            (50, True, ""))
        self.assertEqual(brands.parse_asus_omni_keyboard(
            _fill(20, {0: 2, 1: 0x12, 2: 1, 9: 1, 18: 60}), -2),
            (60, True, ""))
        self.assertIsNone(brands.parse_asus_omni_keyboard(omni_kb, 20))
        self.assertIsNone(brands.parse_asus_omni_keyboard(
            _fill(20, {0: 2, 1: 0x12, 2: 1, 6: 101}), 6))
        self.assertIsNone(brands.parse_asus_omni_keyboard(
            _fill(20, {0: 2, 1: 0x12, 2: 1, 6: 0, 9: 0}), 6))

        direct = _fill(30, {0: 0x12, 1: 1, 5: 65, 8: 1})
        self.assertTrue(brands.is_asus_direct_keyboard_reply(direct))
        self.assertEqual(brands.parse_asus_direct_keyboard(direct),
                         (65, True, ""))
        direct2 = _fill(30, {0: 0, 1: 0x12, 2: 1, 11: 40, 9: 0})
        self.assertEqual(brands.parse_asus_direct_keyboard(
            direct2, brands.asus_direct_keyboard_level_at(0x193E)),
            (40, False, ""))
        self.assertIsNone(brands.parse_asus_direct_keyboard(
            _fill(30, {0: 0x12, 1: 1, 5: 101})))
        self.assertIsNone(brands.parse_asus_direct_keyboard(
            _fill(8, {0: 0x12, 1: 1, 5: 50})))
        self.assertFalse(brands.is_asus_direct_keyboard_reply(bytes([1, 0x12, 1])))

    def test_pelta_e_heads_reply(self):
        r = _fill(20, {0: 0, 1: 0x12, 2: 7, 6: 68})
        self.assertEqual(brands.parse_asus_pelta_reply(r, 7), 68)
        r0 = _fill(20, {0: 0x12, 1: 7, 5: 55})
        self.assertEqual(brands.parse_asus_pelta_reply(r0, 7), 55)
        self.assertEqual(brands.parse_asus_pelta_reply(
            _fill(20, {0: 0, 1: 0x12, 2: 9, 5: 45}), 9), 45)
        self.assertEqual(brands.parse_asus_pelta_reply(
            _fill(20, {0: 0, 1: 0x12, 2: 8, 5: 1}), 8), 1)
        self.assertEqual(brands.parse_asus_pelta_reply(
            _fill(20, {0: 0, 1: 0x12, 2: 8, 5: 0}), 8), 0)
        self.assertIsNone(brands.parse_asus_pelta_reply(
            _fill(20, {0: 0, 1: 0xFF, 2: 0xAA}), 7))
        self.assertIsNone(brands.parse_asus_pelta_reply(
            _fill(20, {0: 0, 1: 0x12, 2: 7, 5: 0xFF, 6: 0xAA}), 7))
        self.assertIsNone(brands.parse_asus_pelta_reply(
            _fill(20, {0: 0, 1: 0x12, 2: 7, 6: 101}), 7))
        self.assertIsNone(brands.parse_asus_pelta_reply(bytes([0, 0x12]), 7))
        self.assertIsNone(brands.parse_asus_pelta_reply(b"", 7))

        tuf = _fill(20, {0: 0x12, 8: 5, 10: 0x46, 11: 0x0F})
        self.assertEqual(brands.parse_asus_tuf_h3_reply(tuf), (75, True))
        tuf3 = bytearray(tuf)
        tuf3[8] = 3
        self.assertEqual(brands.parse_asus_tuf_h3_reply(bytes(tuf3)), (75, False))
        tuf0 = bytearray(tuf)
        tuf0[8] = 0
        self.assertEqual(brands.parse_asus_tuf_h3_reply(bytes(tuf0)), (75, None))
        self.assertIsNone(brands.parse_asus_tuf_h3_reply(
            _fill(20, {0: 0x12, 8: 5, 10: 0, 11: 0x0A})))
        self.assertIsNone(brands.parse_asus_tuf_h3_reply(
            _fill(20, {0: 0xFF, 1: 0xFF, 2: 0xAA})))
        self.assertIsNone(brands.parse_asus_tuf_h3_reply(
            _fill(20, {0: 0xFF, 1: 0, 2: 0, 3: 0})))

        go = _fill(20, {0: 0x1B, 8: 0x0A, 10: 0x36, 11: 0x10})
        self.assertEqual(brands.parse_asus_headset_reply(go), (100, True))
        go2 = _fill(20, {0: 0x1B, 8: 0, 10: 0x90, 11: 0x0F})
        self.assertEqual(brands.parse_asus_headset_reply(go2), (75, False))
        go3 = _fill(20, {0: 0x1B, 8: 0, 10: 0xC0, 11: 0x0D})
        self.assertEqual(brands.parse_asus_headset_reply(go3), (25, False))
        go4 = _fill(20, {0: 0x1C, 8: 0, 10: 0x36, 11: 0x10})
        self.assertIsNone(brands.parse_asus_headset_reply(go4))
        pref = _fill(20, {0: 0xFF, 1: 0x1B, 9: 0, 11: 0x36, 12: 0x10})
        self.assertEqual(brands.parse_asus_headset_reply(pref), (100, False))


class AsusScanTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()
        _FakeDev.reset()

    def tearDown(self):
        _FakeDev.reset()
        brands.invalidate_brands_cache()
        _forget("ROG Gladius III Aimpoint", "ROG Falchion",
                "ROG Harpe Ace Mini", "ROG Azoth", "ROG Harpe II Ace",
                "ROG Pelta", "ROG Delta II", "TUF Gaming H3 Wireless",
                "ROG Strix Go 2.4")

    def test_scan_mouse_com_reenvio_apos_ffaa(self):
        path = r"\\?\hid#vid_0b05&pid_1a72&mi_01#7&11111111&0&0000#{x}"
        infos = [{"vendor_id": 0x0B05, "product_id": 0x1A72,
                  "interface_number": 0, "usage_page": 0xFF00, "usage": 1,
                  "path": path, "product_string": "ROG Gladius III Aimpoint"}]
        calls = []

        def responder(kind, data):
            if kind != "write":
                return None
            calls.append(bytes(data))
            if len(calls) == 1:
                return _fill(65, {0: 0, 1: 0xFF, 2: 0xAA})
            return _fill(65, {0: 0, 1: 0x12, 2: 7, 5: 72, 10: 0})

        _FakeDev.responders = {path: responder}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_asus()
            diag = list(brands.BRANDS_DIAG)
        self.assertEqual(found, {"ROG Gladius III Aimpoint": (72, False)})
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][:3], bytes([0, 0x12, 7]))
        self.assertEqual(len(calls[0]), 65)
        self.assertEqual(core.PROTOCOL_NOTES["ROG Gladius III Aimpoint"],
                         "ASUS ff00:0001")
        self.assertNotIn("ROG Gladius III Aimpoint", core.APPROX_NAMES)
        self.assertTrue(any("resposta FF AA (acordando?)" in line
                            for line in diag))

    def test_scan_teclado_direto_omni_e_harpe_cabo(self):
        direct = r"\\?\hid#vid_0b05&pid_193e&mi_01#7&20000000&0&0000#{x}"
        c69 = r"\\?\hid#vid_0b05&pid_1c69&mi_00#7&30000000&0&0000#{x}"
        ctrl = r"\\?\hid#vid_0b05&pid_1ace&mi_02&col01#7&aaaa1111&0&0000#{x}"
        mouse = r"\\?\hid#vid_0b05&pid_1ace&mi_02&col02#7&aaaa1111&0&0000#{x}"
        kb = r"\\?\hid#vid_0b05&pid_1ace&mi_02&col03#7&aaaa1111&0&0000#{x}"
        infos = [
            {"vendor_id": 0x0B05, "product_id": 0x193E, "usage_page": 0xFF00,
             "usage": 1, "path": direct, "product_string": "ROG Falchion"},
            {"vendor_id": 0x0B05, "product_id": 0x1C69, "interface_number": 0,
             "usage_page": 0xFF00, "usage": 1, "path": c69,
             "product_string": "ROG HARPE II ACE"},
            {"vendor_id": 0x0B05, "product_id": 0x1ACE, "interface_number": 2,
             "usage_page": 0xFF02, "usage": 1, "path": ctrl},
            {"vendor_id": 0x0B05, "product_id": 0x1ACE, "interface_number": 2,
             "usage_page": 0xFF01, "usage": 1, "path": mouse},
            {"vendor_id": 0x0B05, "product_id": 0x1ACE, "interface_number": 2,
             "usage_page": 0xFF00, "usage": 1, "path": kb},
        ]

        def direct_responder(kind, data):
            if kind == "write" and data[:3] == bytes([0, 0x12, 1]):
                return _fill(65, {0: 0, 1: 0x12, 2: 1, 9: 1, 11: 65})
            return None

        def c69_responder(kind, data):
            if kind == "write" and data[:3] == bytes([0, 0x12, 7]):
                return _fill(64, {0: 0, 1: 0x12, 2: 7, 5: 58, 10: 0})
            return None

        def ctrl_responder(kind, data):
            if kind == "write" and data[:2] == bytes([1, 0xA0]):
                return _fill(64, {0: 1, 1: 0xA0, 5: 0x65, 6: 0x1B,
                                  9: 0x85, 10: 0x1A})
            return None

        def mouse_responder(kind, data):
            if kind == "write" and data[:3] == bytes([3, 0x12, 7]):
                return _fill(64, {0: 3, 1: 0x12, 2: 7, 5: 63, 10: 0})
            return None

        def kb_responder(kind, data):
            if kind == "write" and data[:3] == bytes([2, 0x12, 1]):
                return _fill(64, {0: 2, 1: 0x12, 2: 1, 6: 77, 9: 0})
            return None

        _FakeDev.responders = {direct: direct_responder, c69: c69_responder,
                               ctrl: ctrl_responder, mouse: mouse_responder,
                               kb: kb_responder}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_asus()
            diag = list(brands.BRANDS_DIAG)
        self.assertEqual(found, {
            "ROG Falchion": (65, True),
            "ROG Harpe II Ace": (58, False),
            "ROG Harpe Ace Mini": (63, False),
            "ROG Azoth": (77, False),
        })
        self.assertEqual(core.KNOWN_KINDS["ROG Falchion"], "keyboard")
        self.assertEqual(core.KNOWN_KINDS["ROG Azoth"], "keyboard")
        self.assertEqual(core.KNOWN_KINDS["ROG Harpe II Ace"], "mouse")
        self.assertTrue(any("receptor ROG OMNI" in line for line in diag))
        self.assertTrue(any("pareados: 1b65 1a85" in line for line in diag))

    def test_scan_pelta_delta_e_heads(self):
        pelta = r"\\?\hid#vid_0b05&pid_1b84&mi_03#7&40000000&0&0000#{x}"
        delta = r"\\?\hid#vid_0b05&pid_1afa&mi_03#7&50000000&0&0000#{x}"
        tuf = r"\\?\hid#vid_0b05&pid_1963&mi_03#7&60000000&0&0000#{x}"
        go = r"\\?\hid#vid_0b05&pid_18d6&mi_03#7&70000000&0&0000#{x}"
        infos = [
            {"vendor_id": 0x0B05, "product_id": 0x1B84, "usage_page": 0xFF00,
             "usage": 1, "path": pelta, "product_string": "ROG Pelta"},
            {"vendor_id": 0x0B05, "product_id": 0x1AFA, "usage_page": 0xFF00,
             "usage": 1, "path": delta, "product_string": "ROG Delta II"},
            {"vendor_id": 0x0B05, "product_id": 0x1963, "usage_page": 0xFF00,
             "usage": 1, "path": tuf, "product_string": "TUF Gaming H3"},
            {"vendor_id": 0x0B05, "product_id": 0x18D6, "usage_page": 0xFF00,
             "usage": 1, "path": go, "product_string": "ROG Strix Go 2.4"},
        ]

        def pelta_responder(kind, data):
            if kind != "write" or len(data) < 3 or data[0] != 0xCC:
                return None
            if data[2] == 7:
                return _fill(64, {0: 0, 1: 0x12, 2: 7, 6: 64})
            if data[2] == 8:
                return _fill(64, {0: 0, 1: 0x12, 2: 8, 5: 1})
            return None

        def delta_responder(kind, data):
            if kind != "write" or len(data) < 3 or data[0] != 0xCC:
                return None
            if data[2] == 7:
                return _fill(64, {0: 0, 1: 0xFF, 2: 0xAA})
            if data[2] == 9:
                return _fill(64, {0: 0, 1: 0x12, 2: 9, 5: 55})
            if data[2] == 8:
                return _fill(64, {0: 0, 1: 0x12, 2: 8, 5: 0})
            return None

        def tuf_responder(kind, data):
            if kind == "feature":
                return _fill(64, {0: 0x12, 8: 5, 10: 0x46, 11: 0x0F})
            return None

        def go_responder(kind, data):
            if kind == "feature":
                return _fill(64, {0: 0x1B, 8: 0, 10: 0x36, 11: 0x10})
            return None

        _FakeDev.responders = {pelta: pelta_responder, delta: delta_responder,
                               tuf: tuf_responder, go: go_responder}
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            found = brands.scan_asus()
        self.assertEqual(found, {
            "ROG Pelta": (64, True),
            "ROG Delta II": (55, False),
            "TUF Gaming H3 Wireless": (75, True),
            "ROG Strix Go 2.4": (100, False),
        })
        for name in found:
            self.assertEqual(core.KNOWN_KINDS[name], "headset")
        self.assertEqual(core.device_identity("ROG Pelta")[0], "asus")


class OutrasMarcasScanTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()
        _FakeDev.reset()

    def tearDown(self):
        _FakeDev.reset()
        brands.invalidate_brands_cache()
        _forget("Glorious Model O Wireless", "MSI VERSA 300 ELITE WIRELESS",
                "MSI VERSA PRO WIRELESS", "ZOWIE EC-CW", "ZOWIE EC2-CW",
                "Scyrox V12M")

    def test_scan_glorious_msi_zowie_scyrox(self):
        gl = r"\\?\hid#vid_258a&pid_2022&mi_01#7&11111111&0&0000#{x}"
        msi = r"\\?\hid#vid_0db0&pid_9e22&mi_01#7&22222222&0&0000#{x}"
        pro = r"\\?\hid#vid_0db0&pid_1fc6&mi_01#7&33333333&0&0000#{x}"
        zw_cw = r"\\?\hid#vid_04a5&pid_8006&mi_01#7&44444444&0&0000#{x}"
        zw_out = r"\\?\hid#vid_04a5&pid_800a&mi_01&col01#7&55555555&0&0000#{x}"
        zw_in = r"\\?\hid#vid_04a5&pid_800a&mi_01&col02#7&55555555&0&0000#{x}"
        sx = r"\\?\hid#vid_395a&pid_0006&mi_02#7&66666666&0&0000#{x}"

        def gl_responder(kind, data):
            if kind == "feature":
                return _fill(65, {0: 0, 1: 0xA1, 6: 0x83, 7: 1, 8: 72})
            return None

        def msi_responder(kind, data):
            if kind == "write":
                return _fill(15, {0: 0x0F, 1: 0x20, 14: 66})
            return None

        def pro_responder(kind, data):
            if kind == "write":
                return _fill(65, {7: 5, 9: 72, 10: 1})
            return None

        def zow_responder(kind, data):
            if kind == "write":
                return bytes([0x32, 0x0F, 50])
            return None

        def sx_responder(kind, data):
            if kind == "write":
                return _fill(64, {0: 8, 1: 1, 3: 1, 4: 1, 5: 1, 7: 1,
                                  20: 66, 62: 0})
            return None

        _FakeDev.responders = {gl: gl_responder, msi: msi_responder,
                               pro: pro_responder, zw_cw: zow_responder,
                               sx: sx_responder}
        _FakeDev.initial = {zw_in: [_fill(16, {0: 9, 1: 1, 2: 0x85,
                                               4: 0xC8})]}
        infos = [
            {"vendor_id": 0x258A, "product_id": 0x2022, "usage_page": 0xFF00,
             "usage": 1, "path": gl},
            {"vendor_id": 0x0DB0, "product_id": 0x9E22, "interface_number": 1,
             "usage_page": 0xFF0D, "usage": 0x00B0, "path": msi},
            {"vendor_id": 0x0DB0, "product_id": 0x1FC6, "interface_number": 1,
             "usage_page": 0xFF, "usage": 1, "path": pro},
            {"vendor_id": 0x04A5, "product_id": 0x8006, "usage_page": 0xFF00,
             "usage": 1, "path": zw_cw},
            {"vendor_id": 0x04A5, "product_id": 0x800A,
             "usage_page": 0xFF03, "usage": 1, "path": zw_out,
             "product_string": "ZOWIE EC2-CW"},
            {"vendor_id": 0x04A5, "product_id": 0x800A,
             "usage_page": 0xFF04, "usage": 1, "path": zw_in,
             "product_string": "ZOWIE EC2-CW"},
            {"vendor_id": 0x395A, "product_id": 0x0006, "usage_page": 0xFF00,
             "usage": 2, "path": sx},
        ]
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "_Dev", _FakeDev), \
                mock.patch.object(brands.hid, "enumerate", return_value=infos):
            self.assertEqual(brands.scan_glorious(),
                             {"Glorious Model O Wireless": (72, True)})
            self.assertEqual(brands.scan_msi(), {
                "MSI VERSA 300 ELITE WIRELESS": (66, False),
                "MSI VERSA PRO WIRELESS": (72, True),
            })
            self.assertEqual(brands.scan_zowie(), {
                "ZOWIE EC-CW": (50, False),
                "ZOWIE EC2-CW": (50, False),
            })
            self.assertEqual(brands.scan_scyrox(), {"Scyrox V12M": (66, False)})
        self.assertEqual(core.KNOWN_KINDS["MSI VERSA PRO WIRELESS"], "mouse")
        self.assertEqual(core.device_identity("Scyrox V12M")[0], "scyrox")
        self.assertEqual(core.device_identity("ZOWIE EC2-CW")[0], "zowie")


class OutrasMarcasIntegracaoTest(unittest.TestCase):
    def setUp(self):
        brands.invalidate_brands_cache()
        _FakeDev.reset()

    def tearDown(self):
        _FakeDev.reset()
        brands.invalidate_brands_cache()

    def test_fontes_probe_e_cache(self):
        titles = [t for t, _ in ui.SOURCES]
        self.assertIn("Outras marcas", titles)
        self.assertLess(titles.index("GameSir"), titles.index("Outras marcas"))
        self.assertLess(titles.index("Outras marcas"), titles.index("Compx"))
        self.assertEqual(len(titles), 12)

        for transport in brands.BRAND_TRANSPORTS:
            nome = f"Aparelho {transport}"
            core.register_identity(nome, transport, "ancora-teste", "slot")
            scanner = mock.Mock(return_value={nome: (50, False)})
            try:
                with mock.patch.dict(ui.BRAND_SCANNERS, {transport: scanner}), \
                        mock.patch.object(ui, "invalidate_brands_cache") as inv:
                    title, fn = ui._probe_source(nome)
                    self.assertEqual(title, "Outras marcas")
                    self.assertEqual(fn(), {nome: (50, False)})
                    inv.assert_called_once()
                    scanner.assert_called_once()
            finally:
                core._DEVICE_IDS.pop(nome, None)

        with mock.patch.object(ui, "invalidate_hidpp_cache") as a, \
                mock.patch.object(ui, "invalidate_caches") as b, \
                mock.patch.object(ui, "invalidate_gamesir_cache") as c, \
                mock.patch.object(ui, "invalidate_brands_cache") as d:
            ui.invalidate_all_caches()
        a.assert_called_once()
        b.assert_called_once()
        c.assert_called_once()
        d.assert_called_once()

    def test_owns_hid_tabelas_e_brands(self):
        pares = [
            (brands.GLORIOUS_VID, 0x2022), (brands.ASUS_VID, 0x1A72),
            (brands.ASUS_VID, 0x1AD0), (brands.ASUS_VID, 0x1ACE),
            (brands.ASUS_VID, 0x1B84), (brands.ASUS_VID, 0x18D6),
            (brands.MSI_VID, 0x9E22), (brands.MSI_VID, 0x1FC6),
            (brands.ZOWIE_VID, 0x8005), (brands.ZOWIE_VID, 0x800A),
            (brands.KEYCHRON_VID, 0xD048), (brands.KEYCHRON_VID, 0xD038),
            (brands.KEYCHRON_VID, 0x0A50), (brands.FINALMOUSE_VID, 0x0100),
            (brands.FINALMOUSE_VID, 0x0300), (brands.SCYROX_VID, 0x0006),
        ]
        for vid, pid in pares:
            self.assertTrue(brands.owns_hid(vid, pid), f"{vid:04x}:{pid:04x}")
            self.assertTrue(hidstd._hid_owned({"vendor_id": vid,
                                               "product_id": pid}),
                            f"HID padrao {vid:04x}:{pid:04x}")
        self.assertFalse(brands.owns_hid(brands.ASUS_VID, 0x9999))
        self.assertFalse(brands.owns_hid(0x1234, 0x2022))
        self.assertFalse(hidstd._hid_owned({"vendor_id": 0x1234,
                                            "product_id": 0x2022}))
        self.assertEqual([n for n, _ in brands.BRAND_LIST],
                         ["Glorious", "ASUS", "MSI", "ZOWIE", "Keychron",
                          "Finalmouse", "Scyrox"])
        self.assertEqual(set(brands.BRAND_SCANNERS),
                         set(brands.BRAND_TRANSPORTS))
        self.assertTrue(all(callable(fn)
                            for fn in brands.BRAND_SCANNERS.values()))

    def test_scan_brands_diagnostico_e_invalidacao(self):
        def scan_glorious(clear=True):
            return {"Marca A": (40, True)}

        def scan_asus(clear=True):
            raise RuntimeError("boom")

        def vazio(clear=True):
            return {}

        lista = (("Glorious", scan_glorious), ("ASUS", scan_asus),
                 ("MSI", vazio), ("ZOWIE", vazio), ("Keychron", vazio),
                 ("Finalmouse", vazio), ("Scyrox", vazio))
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "BRAND_LIST", lista):
            found = brands.scan_brands()
            self.assertEqual(found, {"Marca A": (40, True)})
            self.assertTrue(any("scan_asus: falhou: boom" in line
                                for line in brands.BRANDS_DIAG))
            lines = brands.brands_diagnose()
        self.assertIn("  [OK] Marca A: 40% (carregando)", lines)
        self.assertFalse(any(line.count("Marca A") > 1 for line in lines))

        vazia = (("Glorious", vazio), ("ASUS", vazio), ("MSI", vazio),
                 ("ZOWIE", vazio), ("Keychron", vazio), ("Finalmouse", vazio),
                 ("Scyrox", vazio))
        with mock.patch.object(brands, "IS_WIN", True), \
                mock.patch.object(brands, "BRAND_LIST", vazia):
            lines = brands.brands_diagnose()
        self.assertTrue(any("nenhum aparelho Glorious/ASUS/MSI/ZOWIE/Keychron/"
                            "Finalmouse/Scyrox reconhecido presente" in line
                            for line in lines))
        with mock.patch.object(brands, "IS_WIN", False):
            self.assertEqual(brands.scan_brands(), {})
            self.assertEqual(brands.brands_diagnose(), ["  (somente Windows)"])

        brands._GLORIOUS_LAST[1] = (50, False, 0)
        brands._MSI_PRO_CACHE["x"] = ("p", 0, 50, False)
        brands._FINALMOUSE_LAST["x"] = (50, False, 0)
        brands._SCYROX_LAST["x"] = (50, 0)
        brands._ZOWIE_TREND[1] = (False, 1, 1)
        brands.invalidate_brands_cache()
        self.assertEqual(brands._GLORIOUS_LAST, {})
        self.assertEqual(brands._MSI_PRO_CACHE, {})
        self.assertEqual(brands._FINALMOUSE_LAST, {})
        self.assertEqual(brands._SCYROX_LAST, {})
        self.assertEqual(brands._ZOWIE_TREND, {})

    def test_compat_marca_fonte_e_relatorio(self):
        self.assertEqual(compat.BRANDS[brands.GLORIOUS_VID], "Glorious")
        self.assertEqual(compat.BRANDS[brands.ASUS_VID], "ASUS/ROG")
        self.assertEqual(compat.BRANDS[brands.MSI_VID], "MSI")
        self.assertEqual(compat.BRANDS[brands.ZOWIE_VID], "ZOWIE")
        self.assertEqual(compat.BRANDS[brands.KEYCHRON_VID], "Keychron")
        self.assertEqual(compat.BRANDS[brands.FINALMOUSE_VID], "Finalmouse")
        self.assertEqual(compat.BRANDS[brands.SCYROX_VID], "Scyrox")

        nomes_fontes = (
            "scan", "scan_hyperx", "scan_8bitdo", "scan_extra", "scan_gamesir",
            "scan_brands", "scan_compx", "scan_darmoshark", "scan_centurion",
            "scan_bluetooth", "scan_xinput", "scan_hid_battery")
        with contextlib.ExitStack() as st:
            for name in nomes_fontes:
                st.enter_context(mock.patch.object(compat, name, return_value={}))
            rep = compat.diagnostic_report()
        fontes = [s["name"] for s in rep["sources"]]
        self.assertEqual(len(fontes), len(nomes_fontes))
        self.assertIn("Outras marcas", fontes)
        self.assertEqual(fontes.index("Outras marcas"),
                         fontes.index("GameSir") + 1)
        self.assertEqual(rep["version"], core.APP_VERSION)

        def enum_hid(vid=None, *args):
            if vid is not None:
                return []
            return [{"vendor_id": 0x0B05, "product_id": 0x1A72,
                     "product_string": "ROG Gladius III Aimpoint"}]

        diag_vazios = (
            "hidpp10_diagnose", "centurion_diagnose", "hyperx_diagnose",
            "bitdo_diagnose", "attackshark_diagnose", "darmoshark_diagnose",
            "bluetooth_diagnose", "extra_diagnose", "wgi_diagnose",
            "gamesir_diagnose", "hid_battery_diagnose",
            "unknown_receivers_diagnose")
        with contextlib.ExitStack() as st:
            for name in ("scan", "scan_xinput", "bluetooth_all"):
                st.enter_context(mock.patch.object(compat, name, return_value={}))
            for name in diag_vazios:
                st.enter_context(mock.patch.object(compat, name, return_value=[]))
            st.enter_context(mock.patch.object(
                compat, "brands_diagnose",
                return_value=["  [OK] Aparelho X: 55%"]))
            st.enter_context(mock.patch.object(compat, "headset_dongle_present",
                                               return_value=False))
            st.enter_context(mock.patch.object(compat.hid, "enumerate",
                                               side_effect=enum_hid))
            texto = compat.compat_report()
        self.assertIn(f"Logi Bateria v{core.APP_VERSION}", texto)
        self.assertIn("== 9) Controles GameSir", texto)
        self.assertIn("== 10) Marcas adicionais: Glorious, ASUS/ROG/TUF, MSI, "
                      "ZOWIE, Keychron, Finalmouse e Scyrox", texto)
        self.assertIn("[OK] Aparelho X: 55%", texto)
        self.assertIn("== 11) Bateria por campo HID padrão", texto)
        self.assertIn("== 12) Outros dispositivos USB conectados", texto)
        self.assertIn("== 13) Receptores de outras marcas", texto)
        self.assertIn("ASUS/ROG: ROG Gladius III Aimpoint (VID 0b05 PID 1a72) "
                      "- protocolo próprio; veja a seção 10", texto)
        ordem = [texto.index(f"== {n})") for n in range(10, 14)]
        self.assertEqual(ordem, sorted(ordem))

    def test_versao(self):
        self.assertEqual(core.APP_VERSION, "2.19")
        self.assertTrue(callable(brands.scan_brands))
        self.assertTrue(callable(brands.brands_diagnose))
        self.assertTrue(callable(brands.invalidate_brands_cache))
        self.assertIn("2.19", ui.RELEASE_NOTES)


if __name__ == "__main__":
    unittest.main()

