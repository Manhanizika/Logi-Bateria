# -*- coding: utf-8 -*-
"""Testes da v2.18: controles GameSir (USB, receptor 2.4 GHz e Bluetooth LE).

Cobre os parsers dos protocolos SAPJoy, FF7A (Nova/Nova Vision/T3XS/Cyclone 3/N3S),
FFF0 (Cyclone 2/G7 Pro/G7 Pro 8K) e GATT BLE (8650/865F), a selecao de colecoes HID,
a retencao do ultimo percentual, a integracao nas fontes/relatorios e as guardas de
percentual ausente na interface.
"""
import contextlib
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
import logi_compat as compat
import logi_gamesir as gamesir
import logi_hidstd as hidstd
import logi_ui as ui


def _sapjoy_frame(level, mac="AABBCCDDEEFF", length=64, hdr=(0x06, 0x0F, 0x0A, 0x01)):
    r = bytearray(length)
    r[0], r[1], r[2], r[3] = hdr
    mac_b = bytes.fromhex(mac)
    r[7:13] = mac_b
    r[13] = level
    r[14] = 1
    return bytes(r)


def _nova_frame(level, length=64, report0=0x01):
    r = bytearray(length)
    r[0] = report0
    r[18] = level & 0xFF
    return bytes(r)


def _cyclone3_frame(pct, charging=0, length=64):
    r = bytearray(length)
    r[0], r[1], r[2] = 0x20, 0x00, 0x23
    r[21] = pct
    r[22] = charging
    return bytes(r)


def _fff0_frame(pct, charging=0, nonzero=False, length=64):
    r = bytearray(length)
    r[0] = 0x12
    if nonzero:
        r[1] = 0x01
    r[35] = charging
    r[36] = pct
    return bytes(r)


class _Cfg:
    def __init__(self):
        self.data = dict(ui.Config.DEFAULTS)
        self.data["notify_mode"] = "normal"
        self.data["low_threshold"] = 20
        self.data["quiet_enabled"] = False
        self.data["snooze_until"] = 0

    def display_name(self, name):
        return name

    def threshold(self, name):
        return self.data["low_threshold"]

    def enabled(self, name, kind):
        return True

    def is_hidden(self, name):
        return False


def _monitor():
    m = object.__new__(ui.Monitor)
    m.devices = {}
    m.alerted = set()
    m.prev_pct = {}
    m.on_alert = None
    m.charger = core.ChargeEstimator()
    m.config = _Cfg()
    return m


class GameSirParsersTest(unittest.TestCase):
    def test_sapjoy(self):
        frame = _sapjoy_frame(96)
        self.assertEqual(gamesir.parse_gamesir_sapjoy(frame),
                         (96, False, "AABBCCDDEEFF"))
        self.assertEqual(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(0)),
                         (0, False, "AABBCCDDEEFF"))
        self.assertEqual(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(0xFF)),
                         (None, True, "AABBCCDDEEFF"))
        self.assertEqual(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(120)),
                         (100, False, "AABBCCDDEEFF"))          # app limita a 100
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(96)[:14]))
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(bytes(64)))  # cabecalho errado
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(96, hdr=(0x07, 0x0F, 0x0A, 0x01))))
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(96, hdr=(0x06, 0x0F, 0x0B, 0x01))))
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(96, hdr=(0x06, 0x0F, 0x0A, 0x02))))
        # b[1] precisa ser >= 14 e caber no buffer
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(96, hdr=(0x06, 0x0D, 0x0A, 0x01))))
        self.assertIsNone(gamesir.parse_gamesir_sapjoy(_sapjoy_frame(96, hdr=(0x06, 0x40, 0x0A, 0x01))))

    def test_nova(self):
        self.assertEqual(gamesir.parse_gamesir_nova(_nova_frame(55)), (55, False))
        self.assertEqual(gamesir.parse_gamesir_nova(_nova_frame(0)), (0, False))
        self.assertEqual(gamesir.parse_gamesir_nova(_nova_frame(0xFF)), (None, True))
        self.assertIsNone(gamesir.parse_gamesir_nova(_nova_frame(101)))
        self.assertIsNone(gamesir.parse_gamesir_nova(_nova_frame(55, report0=0xF4)))
        self.assertIsNone(gamesir.parse_gamesir_nova(_nova_frame(55)[:18]))

    def test_nova_bit7(self):
        self.assertEqual(gamesir.parse_gamesir_nova(_nova_frame(42), bit7=True), (42, False))
        self.assertEqual(gamesir.parse_gamesir_nova(_nova_frame(0x80 | 42), bit7=True), (42, True))
        self.assertEqual(gamesir.parse_gamesir_nova(_nova_frame(0x80 | 100), bit7=True),
                         (100, True))
        self.assertIsNone(gamesir.parse_gamesir_nova(_nova_frame(0x80 | 101), bit7=True))
        self.assertIsNone(gamesir.parse_gamesir_nova(_nova_frame(0xFF), bit7=True))
        self.assertIsNone(gamesir.parse_gamesir_nova(_nova_frame(0x00)[:18], bit7=True))

    def test_cyclone3_e_n3s(self):
        self.assertEqual(gamesir.parse_gamesir_cyclone3(_cyclone3_frame(88, 1)), (88, True))
        self.assertEqual(gamesir.parse_gamesir_cyclone3(_cyclone3_frame(88, 0)), (88, False))
        self.assertIsNone(gamesir.parse_gamesir_cyclone3(_cyclone3_frame(101, 0)))
        self.assertIsNone(gamesir.parse_gamesir_cyclone3(_cyclone3_frame(88)[:34]))
        bad = bytearray(_cyclone3_frame(88))
        bad[0], bad[1], bad[2] = 0x21, 0, 0x23
        self.assertIsNone(gamesir.parse_gamesir_cyclone3(bad))
        bad = bytearray(_cyclone3_frame(88))
        bad[1] = 1
        self.assertIsNone(gamesir.parse_gamesir_cyclone3(bad))
        bad = bytearray(_cyclone3_frame(88))
        bad[2] = 0x24
        self.assertIsNone(gamesir.parse_gamesir_cyclone3(bad))

    def test_fff0_cyclone2_e_g7(self):
        self.assertEqual(gamesir.parse_gamesir_fff0(_fff0_frame(80, 1)), (80, True))
        self.assertEqual(gamesir.parse_gamesir_fff0(_fff0_frame(80, 0)), (80, False))
        self.assertIsNone(gamesir.parse_gamesir_fff0(_fff0_frame(101)))
        self.assertIsNone(gamesir.parse_gamesir_fff0(_fff0_frame(80)[:36]))
        bad = bytearray(_fff0_frame(80))
        bad[0] = 0x10
        self.assertIsNone(gamesir.parse_gamesir_fff0(bad))

        self.assertEqual(gamesir.parse_gamesir_fff0(_fff0_frame(90, 3, nonzero=True), g7=True),
                         (90, True))
        self.assertEqual(gamesir.parse_gamesir_fff0(_fff0_frame(90, 2, nonzero=True), g7=True),
                         (90, False))
        self.assertEqual(gamesir.parse_gamesir_fff0(_fff0_frame(0, 0, nonzero=True), g7=True),
                         (0, False))
        self.assertIsNone(gamesir.parse_gamesir_fff0(_fff0_frame(0, 0, nonzero=False), g7=True))
        self.assertIsNone(gamesir.parse_gamesir_fff0(_fff0_frame(101, 0, nonzero=True), g7=True))
        # Cyclone 2 nao exige bytes nao-zero (receptor pode mandar zeros)
        self.assertEqual(gamesir.parse_gamesir_fff0(_fff0_frame(0, 0, nonzero=False)), (0, False))

    def test_ble(self):
        base = bytes(18) + bytes([59])
        self.assertEqual(gamesir.parse_gamesir_ble(base), (59, False))
        self.assertEqual(gamesir.parse_gamesir_ble(bytes(18) + bytes([0xFF])), (None, True))
        self.assertEqual(gamesir.parse_gamesir_ble(bytes(18) + bytes([0])), (0, False))
        self.assertIsNone(gamesir.parse_gamesir_ble(bytes(18) + bytes([101])))
        self.assertEqual(gamesir.parse_gamesir_ble(b"\xC9" + base), (59, False))
        self.assertIsNone(gamesir.parse_gamesir_ble(b"\x00" + base))
        self.assertEqual(len(base), 19)
        self.assertIsNone(gamesir.parse_gamesir_ble(base[:18]))
        self.assertIsNone(gamesir.parse_gamesir_ble(base + b"\x00"))


class GameSirTabelasTest(unittest.TestCase):
    def test_pids_e_nomes(self):
        self.assertEqual(gamesir.GAMESIR_NOVA[0x1098][0], "GameSir Nova")
        self.assertEqual(gamesir.GAMESIR_NOVA[0x100F][0], "GameSir Nova")
        self.assertEqual(gamesir.GAMESIR_NOVA[0x1040][0], "GameSir Nova")
        self.assertEqual(gamesir.GAMESIR_NOVA[0x1141][0], "GameSir Nova Vision")
        self.assertTrue(gamesir.GAMESIR_NOVA[0x1141][2])
        self.assertTrue(gamesir.GAMESIR_NOVA[0x10BD][2])
        self.assertEqual(gamesir.GAMESIR_NOVA[0x105A][0], "GameSir T3XS")
        self.assertTrue(gamesir.GAMESIR_NOVA[0x10BE][2])
        self.assertEqual(gamesir.GAMESIR_CYCLONE3[0x10ED][0], "GameSir Cyclone 3")
        self.assertEqual(gamesir.GAMESIR_CYCLONE3[0x10EF][0], "GameSir Cyclone 3")
        self.assertEqual(gamesir.GAMESIR_CYCLONE3[0x10E8][0], "GameSir N3S")
        self.assertEqual(gamesir.GAMESIR_CYCLONE3[0x10E9][0], "GameSir N3S")
        self.assertEqual(gamesir.GAMESIR_FFF0[0x100B], ("GameSir Cyclone 2", False))
        self.assertEqual(gamesir.GAMESIR_FFF0[0x1022], ("GameSir G7 Pro", True))
        self.assertEqual(gamesir.GAMESIR_FFF0[0x10C5], ("GameSir G7 Pro 8K", True))
        self.assertEqual(gamesir.GAMESIR_FFF0[0x10C6], ("GameSir G7 Pro 8K", True))
        self.assertEqual(gamesir.GAMESIR_FFF0[0x10B8], ("GameSir G7 Pro 8K", True))

    def test_owns_hid(self):
        self.assertIs(gamesir.owns_hid, gamesir.gamesir_owns_hid)
        for pid in (0x100E, 0x103E, 0x1050, 0x1098, 0x1141, 0x10ED, 0x100B, 0x10C6,
                    0x0575, 0x1015):
            self.assertTrue(gamesir.owns_hid(0x3537, pid), hex(pid))
        self.assertFalse(gamesir.owns_hid(0x046D, 0x100E))
        self.assertFalse(gamesir.owns_hid(0x3537, 0x9999))
        self.assertTrue(hidstd._hid_owned({"vendor_id": 0x3537, "product_id": 0x1098}))
        self.assertFalse(hidstd._hid_owned({"vendor_id": 0x1234, "product_id": 0x1098}))

    def test_candidatos_ignoram_xinput_e_deduplicam_instancia(self):
        base = r"\\?\hid#vid_3537&pid_1098&mi_02#7&11111111&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
        infos = [
            {"vendor_id": 0x3537, "product_id": 0x1098, "usage_page": 0x01, "usage": 0x05,
             "path": r"\\?\hid#vid_3537&pid_1098&ig_00#7&22222222&0&0000#{x}"},
            {"vendor_id": 0x3537, "product_id": 0x1098, "usage_page": 0x01, "usage": 0x05,
             "path": base},
            {"vendor_id": 0x3537, "product_id": 0x1098, "usage_page": 0xFF7A, "usage": 0x01,
             "path": base},
            {"vendor_id": 0x3537, "product_id": 0x1098, "usage_page": 0xFF7A, "usage": 0x02,
             "path": base.replace("mi_02", "mi_03")},
        ]
        cands = gamesir._candidates(infos, 0x1098, page=0xFF7A)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["path"], base)
        # fallback mi_02 sem pagina FF7A tambem ignora XInput/IG
        cands = gamesir._candidates(infos[1:2] + infos, 0x1098, page=0xFF7A, allow_mi02=True)
        self.assertTrue(cands)
        self.assertTrue(all(not gamesir._is_xinput(i) for i in cands))

        detection = [
            {"vendor_id": 0x3537, "product_id": 0x10ED, "usage_page": 0x01,
             "path": r"\\?\hid#vid_3537&pid_10ed&ig_00#7&1&0&0000#{x}"},
            {"vendor_id": 0x3537, "product_id": 0x10ED, "usage_page": 0x00,
             "path": r"\\?\hid#vid_3537&pid_10ed&mi_02#7&1&0&0000#{x}"},
        ]
        cands = gamesir._candidates(detection, 0x10ED, page=0xFF7A, allow_mi02=True)
        self.assertEqual(len(cands), 1)
        self.assertIn("mi_02", cands[0]["path"])

    def test_hold_e_registro(self):
        key = "teste-hold-v218"
        with gamesir._LAST_PCT_LOCK:
            gamesir._LAST_PCT.pop(key, None)
        try:
            self.assertEqual(gamesir._hold_pct(key, None, True), (None, True))
            self.assertEqual(gamesir._hold_pct(key, 77, False), (77, False))
            self.assertEqual(gamesir._hold_pct(key, None, True), (77, True))
            with gamesir._LAST_PCT_LOCK:
                gamesir._LAST_PCT[key] = (77, time.time() - gamesir.GAMESIR_HOLD_SECONDS - 1)
            self.assertEqual(gamesir._hold_pct(key, None, True), (None, True))
        finally:
            with gamesir._LAST_PCT_LOCK:
                gamesir._LAST_PCT.pop(key, None)

        used = set()
        self.assertEqual(gamesir._unique_name("", used), "GameSir controller")
        self.assertEqual(gamesir._unique_name("GameSir X", used), "GameSir X")
        self.assertEqual(gamesir._unique_name("GameSir X", used), "GameSir X #2")
        self.assertEqual(gamesir._unique_name("GameSir X", used), "GameSir X #3")

        nome = "GameSir Teste V218"
        core.KNOWN_KINDS.pop(nome, None)
        core.PROTOCOL_NOTES.pop(nome, None)
        core._DEVICE_IDS.pop(nome, None)
        found = {}
        rkey = "teste-registro-v218"
        with gamesir._LAST_PCT_LOCK:
            gamesir._LAST_PCT.pop(rkey, None)
        try:
            used = set()
            got = gamesir._record(found, used, nome, 55, False, rkey,
                                  "GameSir Teste", 0x1098, {"path": "x"})
            self.assertEqual(got, nome)
            self.assertEqual(found[nome], (55, False))
            self.assertEqual(core.KNOWN_KINDS[nome], "gamepad")
            self.assertEqual(core.PROTOCOL_NOTES[nome], "GameSir Teste")
            self.assertEqual(core.device_identity(nome)[0], "gamesir")
            got2 = gamesir._record(found, used, nome, None, True, rkey,
                                   "GameSir Teste", 0x1098, {"path": "x"})
            self.assertEqual(got2, nome + " #2")
            self.assertEqual(found[nome + " #2"], (55, True))
        finally:
            for n in (nome, nome + " #2"):
                core.KNOWN_KINDS.pop(n, None)
                core.PROTOCOL_NOTES.pop(n, None)
                core._DEVICE_IDS.pop(n, None)
            with gamesir._LAST_PCT_LOCK:
                gamesir._LAST_PCT.pop(rkey, None)


class _FakeDev:
    frames = {}
    opened = []
    writes = {}

    def __init__(self, path):
        self.path = path
        self.queue = list(type(self).frames.get(path, []))
        type(self).opened.append(path)

    def drain(self, limit=32, size=65):
        pass

    def write(self, data, pad=()):
        type(self).writes.setdefault(self.path, []).append((bytes(data), tuple(pad)))
        return len(data)

    def read(self, size=65, timeout_ms=0):
        return self.queue.pop(0) if self.queue else b""

    def close(self):
        pass


class GameSirScanTest(unittest.TestCase):
    def test_scan_completo_e_deduplicacao(self):
        sap_cable = r"\\?\hid#vid_3537&pid_100e&mi_01#7&11111111&0&0000#{x}"
        sap_recv = r"\\?\hid#vid_3537&pid_103e&mi_01#7&22222222&0&0000#{x}"
        nova_path = r"\\?\hid#vid_3537&pid_1098&mi_02#7&33333333&0&0000#{x}"
        nova_ig = r"\\?\hid#vid_3537&pid_1098&ig_00#7&44444444&0&0000#{x}"
        cy2_path = r"\\?\hid#vid_3537&pid_100b&mi_02#7&55555555&0&0000#{x}"
        idle_path = r"\\?\hid#vid_3537&pid_0575&ig_00#7&66666666&0&0000#{x}"
        dongle_path = r"\\?\hid#vid_3537&pid_1015&mi_00#7&77777777&0&0000#{x}"
        unknown_path = r"\\?\hid#vid_3537&pid_9999&mi_01#7&88888888&0&0000#{x}"

        infos = [
            {"vendor_id": 0x3537, "product_id": 0x100E, "usage_page": 0xFFA0,
             "usage": 0x01, "path": sap_cable, "product_string": "GameSir Tarantula Pro"},
            {"vendor_id": 0x3537, "product_id": 0x103E, "usage_page": 0xFFA0,
             "usage": 0x01, "path": sap_recv, "product_string": "GameSir Tarantula Pro"},
            {"vendor_id": 0x3537, "product_id": 0x1098, "usage_page": 0x01,
             "usage": 0x05, "path": nova_ig, "product_string": "GameSir Nova"},
            {"vendor_id": 0x3537, "product_id": 0x1098, "usage_page": 0xFF7A,
             "usage": 0x01, "path": nova_path, "product_string": "GameSir Nova"},
            {"vendor_id": 0x3537, "product_id": 0x100B, "usage_page": 0xFFF0,
             "usage": 0x0040, "path": cy2_path, "product_string": "GameSir Cyclone 2"},
            {"vendor_id": 0x3537, "product_id": 0x0575, "usage_page": 0x01,
             "usage": 0x05, "path": idle_path, "product_string": "GameSir receiver"},
            {"vendor_id": 0x3537, "product_id": 0x1015, "usage_page": 0x01,
             "usage": 0x05, "path": dongle_path, "product_string": "GameSir dongle"},
            {"vendor_id": 0x3537, "product_id": 0x9999, "usage_page": 0xFF00,
             "usage": 0x01, "path": unknown_path, "product_string": "GameSir desconhecido"},
        ]
        f4 = _nova_frame(0, report0=0xF4)
        _FakeDev.frames = {
            sap_cable: [_sapjoy_frame(95, "AABBCCDDEEFF")],
            sap_recv: [_sapjoy_frame(50, "AABBCCDDEEFF")],
            nova_path: [f4, _nova_frame(66)],
            cy2_path: [_fff0_frame(90, charging=0)],
        }
        _FakeDev.opened = []
        _FakeDev.writes = {}

        nomes = ["GameSir Tarantula Pro", "GameSir Nova", "GameSir Cyclone 2"]
        keys = ["sapjoy:AABBCCDDEEFF", "nova:1098:", "cyc"]
        with mock.patch.object(gamesir, "IS_WIN", True), \
                mock.patch.object(gamesir, "_Dev", _FakeDev), \
                mock.patch.object(gamesir.hid, "enumerate", return_value=infos), \
                mock.patch.object(gamesir, "_gatt_service_paths", return_value=[]):
            with gamesir._LAST_PCT_LOCK:
                for k in ("sapjoy:AABBCCDDEEFF",):
                    gamesir._LAST_PCT.pop(k, None)
                for k in list(gamesir._LAST_PCT):
                    if k.startswith("nova:1098:") or k.startswith("fff0:100b:"):
                        gamesir._LAST_PCT.pop(k, None)
            found = gamesir.scan_gamesir()
            diag = list(gamesir.GAMESIR_DIAG)

        self.assertEqual(set(found), set(nomes))
        self.assertEqual(found["GameSir Tarantula Pro"], (95, False))   # cabo vence receptor
        self.assertEqual(found["GameSir Nova"], (66, False))
        self.assertEqual(found["GameSir Cyclone 2"], (90, False))
        self.assertNotIn(nova_ig, _FakeDev.opened)
        self.assertNotIn(idle_path, _FakeDev.opened)
        self.assertNotIn(dongle_path, _FakeDev.opened)
        self.assertNotIn(unknown_path, _FakeDev.opened)
        self.assertIn(nova_path, _FakeDev.opened)
        self.assertIn(cy2_path, _FakeDev.opened)
        self.assertEqual(_FakeDev.writes[sap_cable],
                         [(gamesir.GAMESIR_SAPJOY_REQUEST, (32,))])
        self.assertEqual(_FakeDev.writes[nova_path],
                         [(gamesir.GAMESIR_NOVA_REQUEST, (65, 64))])
        self.assertEqual(_FakeDev.writes[cy2_path],
                         [(gamesir.GAMESIR_FFF0_CYCLONE2_REQUEST, (65, 3, 64))])
        texto = "\n".join(diag)
        self.assertIn("[OK] GameSir Tarantula Pro: 95%", texto)
        self.assertIn("mesmo endereco de outro vinculo; ignorado", texto)
        self.assertIn("GameSir 0575", texto)
        self.assertIn("GameSir 1015", texto)
        self.assertIn("GameSir 9999: modelo ainda nao mapeado", texto)
        self.assertEqual(core.device_identity("GameSir Nova")[0], "gamesir")
        self.assertEqual(core.KNOWN_KINDS["GameSir Nova"], "gamepad")
        self.assertEqual(core.APPROX_NAMES & set(nomes), set())

        for n in nomes:
            core.KNOWN_KINDS.pop(n, None)
            core.PROTOCOL_NOTES.pop(n, None)
            core._DEVICE_IDS.pop(n, None)
        with gamesir._LAST_PCT_LOCK:
            for k in list(gamesir._LAST_PCT):
                if (k.startswith("sapjoy:") or k.startswith("nova:1098:")
                        or k.startswith("fff0:100b:")):
                    gamesir._LAST_PCT.pop(k, None)

    def test_nova_vision_bit7_pelo_scan(self):
        path = r"\\?\hid#vid_3537&pid_1141&mi_02#7&99999999&0&0000#{x}"
        infos = [{"vendor_id": 0x3537, "product_id": 0x1141, "usage_page": 0xFF7A,
                  "usage": 0x01, "path": path, "product_string": "GameSir Nova Vision"}]
        _FakeDev.frames = {path: [_nova_frame(0x80 | 42)]}
        _FakeDev.opened = []
        _FakeDev.writes = {}
        with mock.patch.object(gamesir, "IS_WIN", True), \
                mock.patch.object(gamesir, "_Dev", _FakeDev), \
                mock.patch.object(gamesir.hid, "enumerate", return_value=infos), \
                mock.patch.object(gamesir, "_scan_gamesir_ble") as ble:
            with gamesir._LAST_PCT_LOCK:
                for k in list(gamesir._LAST_PCT):
                    if k.startswith("nova:1141:"):
                        gamesir._LAST_PCT.pop(k, None)
            found = gamesir.scan_gamesir()
        ble.assert_called_once()
        self.assertEqual(found, {"GameSir Nova Vision": (42, True)})
        self.assertEqual(core.PROTOCOL_NOTES.get("GameSir Nova Vision"),
                         "GameSir FF7A (bit 7 = carga)")
        core.KNOWN_KINDS.pop("GameSir Nova Vision", None)
        core.PROTOCOL_NOTES.pop("GameSir Nova Vision", None)
        core._DEVICE_IDS.pop("GameSir Nova Vision", None)
        with gamesir._LAST_PCT_LOCK:
            for k in list(gamesir._LAST_PCT):
                if k.startswith("nova:1141:"):
                    gamesir._LAST_PCT.pop(k, None)

    def test_diagnostico(self):
        with mock.patch.object(gamesir, "IS_WIN", True), \
                mock.patch.object(gamesir, "scan_gamesir",
                                  return_value={"GameSir Nova": (72, False)}):
            gamesir.GAMESIR_DIAG[:] = []
            linhas = gamesir.gamesir_diagnose()
        self.assertIn("  [OK] GameSir Nova: 72%", linhas)
        with mock.patch.object(gamesir, "IS_WIN", True), \
                mock.patch.object(gamesir, "scan_gamesir", return_value={}):
            gamesir.GAMESIR_DIAG[:] = []
            linhas = gamesir.gamesir_diagnose()
        self.assertTrue(any("nenhum controle GameSir encontrado" in l for l in linhas))
        with mock.patch.object(gamesir, "IS_WIN", False):
            self.assertEqual(gamesir.gamesir_diagnose(), ["  (somente Windows)"])
            self.assertEqual(gamesir.scan_gamesir(), {})


class GameSirBleTest(unittest.TestCase):
    def tearDown(self):
        gamesir.invalidate_gamesir_cache()
        for n in ("GameSir G8+", "GameSir Cyclone Pro"):
            core.KNOWN_KINDS.pop(n, None)
            core.PROTOCOL_NOTES.pop(n, None)
            core._DEVICE_IDS.pop(n, None)
        with gamesir._LAST_PCT_LOCK:
            for k in list(gamesir._LAST_PCT):
                if k.startswith("ble:"):
                    gamesir._LAST_PCT.pop(k, None)

    def test_nomes_e_filtro(self):
        self.assertTrue(gamesir._is_gamesir_ble_parent("GameSir-G8+"))
        self.assertTrue(gamesir._is_gamesir_ble_parent("GameSir-Cyclone Pro"))
        self.assertTrue(gamesir._is_gamesir_ble_parent("GameSir G8+"))
        self.assertFalse(gamesir._is_gamesir_ble_parent("Outro"))
        self.assertFalse(gamesir._is_gamesir_ble_parent(""))
        self.assertEqual(gamesir._gamesir_ble_name("GameSir-G8+", True), "GameSir G8+")
        self.assertEqual(gamesir._gamesir_ble_name("GameSir-Cyclone Pro", False),
                         "GameSir Cyclone Pro")
        self.assertEqual(gamesir._gamesir_ble_name("", True), "GameSir Cyclone Pro")
        self.assertEqual(gamesir._gamesir_ble_name("", False), "GameSir G8+")

    def test_scan_ble_cache_e_falha(self):
        p1 = r"\\?\bthledevice#{00008650-0000-1000-8000-00805f9b34fb}_dev_vid&00003537&pid&0001_0a1b2c3d4e5f#a&0&0#{x}"
        p2 = r"\\?\bthledevice#{00008650-0000-1000-8000-00805f9b34fb}_dev_vid&00003537&pid&0002_112233445566#a&0&0#{x}"
        p3 = r"\\?\bthledevice#{00008650-0000-1000-8000-00805f9b34fb}_dev_vid&9999&pid&0003_deadbeefcafe#a&0&0#{x}"
        pads = [(p1, "GameSir-G8+", "0A1B2C3D4E5F"),
                (p2, "GameSir-Cyclone Pro", "112233445566"),
                (p3, "Outro Aparelho", "DEADBEEFCAFE")]
        gamesir.invalidate_gamesir_cache()

        def fake_query(path, deadline=None):
            if path == p1:
                return 59, False
            return None, True

        with mock.patch.object(gamesir, "IS_WIN", True), \
                mock.patch.object(gamesir, "_gatt_service_paths", return_value=pads), \
                mock.patch.object(gamesir, "_gatt_query", side_effect=fake_query) as q:
            found, used = {}, set()
            gamesir._scan_gamesir_ble(found, used, [])
            self.assertEqual(found, {"GameSir G8+": (59, False),
                                     "GameSir Cyclone Pro": (None, True)})
            self.assertEqual(q.call_count, 2)
            self.assertTrue(all(c.args[0] in (p1, p2) for c in q.call_args_list))
            self.assertEqual(core.device_identity("GameSir G8+")[0], "gamesir")
            self.assertTrue(core.device_identity("GameSir G8+")[1].startswith("gs-ble-"))
            self.assertNotIn("0A1B2C3D4E5F", core.device_identity("GameSir G8+")[1])
            # cache evita nova consulta enquanto o prazo vale
            found2, used2 = {}, set()
            gamesir._scan_gamesir_ble(found2, used2, [{"product_id": 0x1015}])
            self.assertEqual(q.call_count, 2)
            self.assertEqual(found2["GameSir G8+"], (59, False))
            # cache vencido dispara nova consulta
            with gamesir._BLE_CACHE_LOCK:
                for k in list(gamesir._BLE_CACHE):
                    gamesir._BLE_CACHE[k] = (time.time() - 999.0, (77, False))
            found3, used3 = {}, set()
            gamesir._scan_gamesir_ble(found3, used3, [])
            self.assertEqual(q.call_count, 4)
            self.assertEqual(found3["GameSir G8+"], (59, False))

        gamesir.invalidate_gamesir_cache()
        self.assertEqual(gamesir._BLE_CACHE, {})

    def test_gatt_query_retry_e_prazo(self):
        with mock.patch.object(gamesir, "_gatt_query_once",
                               side_effect=[None, (50, False)]) as once, \
                mock.patch.object(gamesir.time, "sleep") as dorme:
            got = gamesir._gatt_query("p", deadline=time.time() + 5)
        self.assertEqual(got, (50, False))
        self.assertEqual(once.call_count, 2)
        dorme.assert_called_once()
        self.assertTrue(0 < dorme.call_args.args[0] <= 1.5)

        with mock.patch.object(gamesir, "_gatt_query_once") as once:
            self.assertIsNone(gamesir._gatt_query("p", deadline=time.time() - 1))
        once.assert_not_called()

        with mock.patch.object(gamesir, "_gatt_query_once", return_value=None) as once:
            self.assertIsNone(gamesir._gatt_query("p", deadline=time.time() + 0.4))
        self.assertEqual(once.call_count, 1)          # sem tempo util para retry

    @unittest.skipUnless(gamesir.IS_WIN, "somente Windows")
    def test_estruturas_gatt_win32(self):
        api = gamesir._gatt_api()
        ctypes = api.ctypes
        self.assertEqual(ctypes.sizeof(api.BTH_LE_GATT_SERVICE), 24)
        self.assertEqual(ctypes.sizeof(api.BTH_LE_GATT_CHARACTERISTIC), 36)
        self.assertEqual(ctypes.sizeof(api.BTH_LE_GATT_DESCRIPTOR), 32)
        self.assertEqual(ctypes.sizeof(api.BTH_LE_GATT_DESCRIPTOR_VALUE), 80)
        u = api.BTH_LE_UUID()
        u.IsShortUuid = 1
        u.Value.ShortUuid = gamesir.GAMESIR_BLE_SERVICE_SHORT
        self.assertTrue(gamesir._gatt_uuid_is(api, u, gamesir.GAMESIR_BLE_SERVICE_SHORT))
        self.assertFalse(gamesir._gatt_uuid_is(api, u, gamesir.GAMESIR_BLE_CHAR_SHORT))
        u2 = api.BTH_LE_UUID()
        u2.IsShortUuid = 0
        u2.Value.LongUuid = api.GUID.from_str(gamesir.GAMESIR_BLE_CHAR)
        self.assertTrue(gamesir._gatt_uuid_is(api, u2, gamesir.GAMESIR_BLE_CHAR_SHORT))
        self.assertFalse(gamesir._gatt_uuid_is(api, u2, gamesir.GAMESIR_BLE_SERVICE_SHORT))


class GameSirIntegracaoTest(unittest.TestCase):
    def test_fontes_probe_e_cache(self):
        titles = [t for t, _ in ui.SOURCES]
        self.assertIn("GameSir", titles)
        self.assertLess(titles.index("Extras"), titles.index("GameSir"))
        self.assertLess(titles.index("GameSir"), titles.index("Compx"))
        self.assertLess(titles.index("GameSir"), titles.index("Bluetooth"))
        self.assertLess(titles.index("GameSir"), titles.index("Controles"))
        self.assertLess(titles.index("GameSir"), titles.index("HID padrão"))

        nome = "GameSir Probe Teste"
        core.register_identity(nome, "gamesir", "gs-teste", "recv")
        try:
            with mock.patch.object(ui, "invalidate_gamesir_cache") as inv, \
                    mock.patch.object(ui, "scan_gamesir",
                                      return_value={"GameSir Nova": (80, False)}) as scan:
                title, fn = ui._probe_source(nome)
                self.assertEqual(title, "GameSir")
                self.assertEqual(fn(), {"GameSir Nova": (80, False)})
                inv.assert_called_once()
                scan.assert_called_once()
        finally:
            core._DEVICE_IDS.pop(nome, None)

        with mock.patch.object(ui, "invalidate_hidpp_cache") as a, \
                mock.patch.object(ui, "invalidate_caches") as b, \
                mock.patch.object(ui, "invalidate_gamesir_cache") as c:
            ui.invalidate_all_caches()
        a.assert_called_once()
        b.assert_called_once()
        c.assert_called_once()

    def test_compat_marca_fonte_e_relatorio(self):
        self.assertEqual(compat.BRANDS[gamesir.GAMESIR_VID], "GameSir")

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
        self.assertIn("GameSir", fontes)
        self.assertIn("Outras marcas", fontes)
        self.assertLess(fontes.index("Extras"), fontes.index("GameSir"))
        self.assertLess(fontes.index("GameSir"), fontes.index("Outras marcas"))
        self.assertLess(fontes.index("Outras marcas"), fontes.index("Compx"))

        diag_vazios = (
            "hidpp10_diagnose", "centurion_diagnose", "hyperx_diagnose",
            "bitdo_diagnose", "attackshark_diagnose", "darmoshark_diagnose",
            "bluetooth_diagnose", "extra_diagnose", "wgi_diagnose",
            "brands_diagnose", "hid_battery_diagnose",
            "unknown_receivers_diagnose")
        with contextlib.ExitStack() as st:
            for name in ("scan", "scan_xinput", "bluetooth_all"):
                st.enter_context(mock.patch.object(compat, name, return_value={}))
            for name in diag_vazios:
                st.enter_context(mock.patch.object(compat, name, return_value=[]))
            st.enter_context(mock.patch.object(compat, "headset_dongle_present",
                                               return_value=False))
            st.enter_context(mock.patch.object(
                compat, "gamesir_diagnose", return_value=["  [OK] GameSir Nova: 72%"]))
            st.enter_context(mock.patch.object(compat.hid, "enumerate", return_value=[]))
            texto = compat.compat_report()
        self.assertIn("== 9) Controles GameSir", texto)
        self.assertIn("[OK] GameSir Nova: 72%", texto)
        self.assertIn("== 10) Marcas adicionais", texto)
        self.assertIn("== 11) Bateria por campo HID padrão", texto)
        self.assertIn("== 13) Receptores de outras marcas", texto)
        self.assertIn("G8+ sem pareamento BLE", texto)

    def test_ui_pct_none(self):
        agora = time.time()
        devices = [("GameSir Sem Nivel", core.Reading(None, True, agora)),
                   ("GameSir Nova", core.Reading(40, False, agora)),
                   ("GameSir Cheio", core.Reading(90, False, agora))]
        ordenado = ui.sort_devices(devices, "pct")
        self.assertEqual([n for n, _ in ordenado],
                         ["GameSir Nova", "GameSir Cheio", "GameSir Sem Nivel"])
        # tambem nao pode estourar em modo icone (None nao e comparavel)
        por_icone = ui.sort_devices(devices, "icon")
        self.assertEqual(len(por_icone), 3)

        m = _monitor()
        alertas = []
        m.on_alert = lambda t, msg, pct: alertas.append((t, msg, pct))
        m.devices = {n: r for n, r in devices}
        m.check_alerts(agora)                    # nao pode levantar TypeError
        self.assertEqual(alertas, [])
        r_none = core.Reading(None, True, agora)
        texto = m.label("GameSir Sem Nivel", r_none, agora)
        self.assertIn("--", texto)
        self.assertIn("carregando", texto)
        self.assertNotIn("None%", texto)
        # alerta normal continua funcionando
        m.devices = {"GameSir Baixo": core.Reading(10, False, agora)}
        m.check_alerts(agora)
        self.assertEqual(len(alertas), 1)
        self.assertEqual(alertas[0][0], "Bateria baixa")

        # mini-guarda do widget: pct None vira "--" e nao e "baixo"
        status = ui.device_status_entries(
            types.SimpleNamespace(
                ordered_devices=lambda: [("GameSir Sem Nivel", r_none)],
                display=lambda n: n, kind_of=lambda n: "gamepad",
                threshold=lambda n: 20), agora)
        self.assertEqual(status[0]["pct"], None)
        self.assertFalse(status[0]["low"])
        self.assertIn("GameSir Sem Nivel", ui.status_panel_key(status)[0][1])

    def test_versao_e_modulo(self):
        self.assertEqual(core.APP_VERSION, "2.19")
        self.assertEqual(core.device_kind("GameSir Algo"), "gamepad")
        self.assertTrue(callable(gamesir.invalidate_gamesir_cache))
        self.assertTrue(callable(gamesir.gamesir_diagnose))


if __name__ == "__main__":
    unittest.main()
