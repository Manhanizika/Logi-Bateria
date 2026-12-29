# -*- coding: utf-8 -*-
"""Testes da v2.20: HyperX Cloud Alpha Wireless, Cloud Flight Wireless e
Pulsefire Dart + Logitech G435 LIGHTSPEED, somente leitura.

Cobre os parsers puros, os leitores com HID simulado, o piso de 900 s do
G435, a integracao nas fontes/relatorios e a guarda HID padrao. Nada foi
validado em hardware real.
"""
import contextlib
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_compat as compat
import logi_core as core
import logi_hidpp as hidpp
import logi_hidstd as hidstd
import logi_hyperx as hyperx
import logi_ui as ui


NAMES = ("Logitech G435 LIGHTSPEED", "HyperX Cloud Alpha Wireless",
         "HyperX Cloud Flight Wireless", "HyperX Pulsefire Dart")


def _forget(*names):
    for name in names:
        core.KNOWN_KINDS.pop(name, None)
        core.PROTOCOL_NOTES.pop(name, None)
        core.APPROX_NAMES.discard(name)
        core._DEVICE_IDS.pop(name, None)


def _reset():
    hyperx.invalidate_hyperx_cache()
    hyperx.HX_TRACE.clear()
    hyperx._hyperx_mode = None
    hidpp.invalidate_g435_cache()


def _pad(data, length=64):
    r = bytes(data)
    return r + bytes(max(0, length - len(r)))


def _hx_frame(hex_text, length=64):
    return _pad(bytes.fromhex(hex_text), length)


class _FakeTime:
    """Relogio acelerado para os lacos de leitura dos leitores HyperX."""

    def __init__(self, start=1000.0, step=0.01):
        self.t = start
        self.step = step

    def time(self):
        self.t += self.step
        return self.t

    def sleep(self, seconds):
        self.t += seconds


class _HxDev:
    """HID simulado: respostas sao enfileiradas quando o pedido e escrito."""

    def __init__(self, responder=None, write_result=None, write_error=None,
                 read_error=None, queue=None):
        self.responder = responder
        self.write_result = write_result
        self.write_error = write_error
        self.read_error = read_error
        self.queue = list(queue or [])
        self.writes = []
        self.reads = []
        self.closed = False

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if self.write_error is not None:
            raise self.write_error
        if self.write_result is not None:
            return self.write_result
        if self.responder is not None:
            out = self.responder(data)
            if out is not None:
                if isinstance(out, (bytes, bytearray)):
                    out = [out]
                self.queue.extend(bytes(x) for x in out)
        return len(data)

    def read(self, size=64, timeout_ms=0):
        self.reads.append((size, timeout_ms))
        if self.read_error is not None:
            raise self.read_error
        if self.queue:
            return self.queue.pop(0)
        return b""

    def close(self):
        self.closed = True


class _G435Clock:
    def __init__(self, start=1000.0):
        self.t = start

    def now(self):
        self.t += 0.01
        return self.t

    def delay(self, seconds):
        self.t += seconds


class _G435Dev:
    def __init__(self, factory):
        self.factory = factory
        self.sent = []
        self.get_calls = []
        self.opened_path = None
        self.closed = False

    def open_path(self, path):
        self.opened_path = path
        if self.factory.open_error is not None:
            raise self.factory.open_error

    def send_feature_report(self, frame):
        frame = bytes(frame)
        self.sent.append(frame)
        if self.factory.results:
            res = self.factory.results.pop(0)
            if isinstance(res, BaseException):
                raise res
            return res
        return len(frame)

    def get_feature_report(self, rid, length):
        self.get_calls.append((rid, length))
        if self.factory.replies:
            res = self.factory.replies.pop(0)
            if isinstance(res, BaseException):
                raise res
            return res
        return b""

    def close(self):
        self.closed = True


class _G435Factory:
    """Fabrica de hids simulados; as filas valem entre sessoes."""

    def __init__(self, replies=None, results=None, open_error=None):
        self.replies = list(replies or [])
        self.results = list(results or [])
        self.open_error = open_error
        self.devices = []

    def __call__(self):
        dev = _G435Dev(self)
        self.devices.append(dev)
        return dev


def _g435_info(path=b"\\\\?\\hid#vid_046d&pid_0acb#g435", page=0xFFC0):
    return {"vendor_id": 0x046D, "product_id": 0x0ACB,
            "usage_page": page, "usage": 0x0002, "interface_number": 2,
            "path": path, "product_string": "G435 LIGHTSPEED"}


class _Base(unittest.TestCase):
    def setUp(self):
        _reset()
        _forget(*NAMES)
        self.clock = _FakeTime()
        p = mock.patch.object(hyperx, "time", self.clock)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        _reset()
        _forget(*NAMES)


class _G435Base(_Base):
    def setUp(self):
        super().setUp()
        self.gclock = _G435Clock()
        p1 = mock.patch.object(hidpp, "_g435_now", self.gclock.now)
        p2 = mock.patch.object(hidpp, "_g435_delay", self.gclock.delay)
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def _open(self, factory):
        return mock.patch.object(hidpp.hid, "device", factory)


# --------------------------------------------------------------------------
# HyperX Cloud Alpha Wireless: parsers e leitor
# --------------------------------------------------------------------------

class AlphaWirelessParsersTest(_Base):
    def test_frames_e_limites(self):
        for cmd in (0x03, 0x0C, 0x0B):
            frame = hyperx.alpha_wireless_frame(cmd)
            self.assertEqual(len(frame), 31)
            self.assertEqual(frame[:3], bytes([0x21, 0xBB, cmd]))
            self.assertEqual(frame[3:], bytes(28))

    def test_link(self):
        self.assertTrue(hyperx.parse_alpha_wireless_link(
            _hx_frame("21 bb 03 00")))
        self.assertFalse(hyperx.parse_alpha_wireless_link(
            _hx_frame("21 bb 03 01")))
        self.assertIsNone(hyperx.parse_alpha_wireless_link(
            _hx_frame("21 bb 0b 00")))
        self.assertIsNone(hyperx.parse_alpha_wireless_link(b"\x21\xbb\x03"))
        self.assertIsNone(hyperx.parse_alpha_wireless_link(None))

    def test_charging(self):
        self.assertTrue(hyperx.parse_alpha_wireless_charging(
            _hx_frame("21 bb 0c 01")))
        self.assertFalse(hyperx.parse_alpha_wireless_charging(
            _hx_frame("21 bb 0c 00")))
        self.assertIsNone(hyperx.parse_alpha_wireless_charging(
            _hx_frame("21 bb 0c 02")))
        self.assertIsNone(hyperx.parse_alpha_wireless_charging(
            _hx_frame("21 bb 0c 07")))
        self.assertIsNone(hyperx.parse_alpha_wireless_charging(
            _hx_frame("21 bb 0b 01")))
        self.assertIsNone(hyperx.parse_alpha_wireless_charging(b""))

    def test_level(self):
        self.assertEqual(hyperx.parse_alpha_wireless_level(
            _hx_frame("21 bb 0b 40")), 64)
        self.assertEqual(hyperx.parse_alpha_wireless_level(
            _hx_frame("21 bb 0b 00")), 0)
        self.assertEqual(hyperx.parse_alpha_wireless_level(
            _hx_frame("21 bb 0b 64")), 100)
        self.assertIsNone(hyperx.parse_alpha_wireless_level(
            _hx_frame("21 bb 0b 65")))
        self.assertIsNone(hyperx.parse_alpha_wireless_level(
            _hx_frame("21 bb 0b ff")))
        self.assertIsNone(hyperx.parse_alpha_wireless_level(
            _hx_frame("21 bb 03 40")))
        self.assertIsNone(hyperx.parse_alpha_wireless_level(b"\x21\xbb"))


class AlphaWirelessReaderTest(_Base):
    def _run(self, dev, table=None, infos=None):
        if infos is None:
            infos = [{"vendor_id": 0x03F0, "product_id": 0x098D,
                      "usage_page": 0xFF43, "usage": 0x0202,
                      "interface_number": 3, "path": "alpha"}]
        opened = []

        def fake_open(info):
            opened.append(info)
            if table is None:
                return dev, {"in": {}, "out": {}}
            val = table.get(info.get("path"))
            if val is None:
                return None
            if isinstance(val, tuple):
                return val
            return val, {"in": {}, "out": {}}

        with mock.patch.object(hyperx, "_hyperx_open", side_effect=fake_open):
            res = hyperx._hx_alpha_wireless(infos, 0x03F0, 0x098D,
                                            "HyperX Cloud Alpha Wireless")
        return res, opened

    def test_conectado_leitura_e_ordem_dos_pedidos(self):
        def responder(data):
            cmd = data[2]
            if cmd == 0x03:
                return _hx_frame("21 bb 03 00")
            if cmd == 0x0C:
                return _hx_frame("21 bb 0c 00")
            if cmd == 0x0B:
                return _hx_frame("21 bb 0b 40")
            return None

        dev = _HxDev(responder)
        res, opened = self._run(dev)
        self.assertEqual(res, (64, False))
        self.assertTrue(dev.closed)
        self.assertEqual([i["path"] for i in opened], ["alpha"])
        self.assertEqual([w[:3] for w in dev.writes], [
            bytes([0x21, 0xBB, 0x03]),
            bytes([0x21, 0xBB, 0x0C]),
            bytes([0x21, 0xBB, 0x0B])])
        self.assertTrue(all(len(w) == 31 for w in dev.writes))

    def test_so_a_colecao_vendor_e_aberta(self):
        dev = _HxDev(lambda data: {
            0x03: _hx_frame("21 bb 03 00"),
            0x0C: _hx_frame("21 bb 0c 01"),
            0x0B: _hx_frame("21 bb 0b 28"),
        }[data[2]])
        infos = [
            {"vendor_id": 0x03F0, "product_id": 0x098D, "usage_page": 0xFF00,
             "usage": 0x0001, "interface_number": 3, "path": "padrao"},
            {"vendor_id": 0x03F0, "product_id": 0x098D, "usage_page": 0xFF43,
             "usage": 0x0202, "interface_number": 3, "path": "vendor"},
        ]
        opened = []

        def fake_open(info):
            opened.append(info)
            return (dev, {"in": {}, "out": {}}) if info["path"] == "vendor" else None

        with mock.patch.object(hyperx, "_hyperx_open", side_effect=fake_open):
            res = hyperx._hx_alpha_wireless(infos, 0x03F0, 0x098D,
                                            "HyperX Cloud Alpha Wireless")
        self.assertEqual(res, (40, True))
        self.assertEqual([i["path"] for i in opened], ["vendor"])

    def test_carga_sem_nivel_mantem_online(self):
        def responder(data):
            cmd = data[2]
            if cmd == 0x03:
                return _hx_frame("21 bb 03 00")
            if cmd == 0x0C:
                return _hx_frame("21 bb 0c 01")
            if cmd == 0x0B:
                return _hx_frame("21 bb 0b 65")
            return None

        res, _ = self._run(_HxDev(responder))
        self.assertEqual(res, (None, True))

    def test_carga_fora_de_0_1_e_nao_carregando(self):
        def responder(data):
            cmd = data[2]
            if cmd == 0x03:
                return _hx_frame("21 bb 03 00")
            if cmd == 0x0C:
                return _hx_frame("21 bb 0c 07")
            if cmd == 0x0B:
                return _hx_frame("21 bb 0b 37")
            return None

        res, _ = self._run(_HxDev(responder))
        self.assertEqual(res, (55, False))

    def test_nivel_acima_de_100_e_recusado(self):
        def responder(data):
            cmd = data[2]
            if cmd == 0x03:
                return _hx_frame("21 bb 03 00")
            if cmd == 0x0C:
                return _hx_frame("21 bb 0c 00")
            if cmd == 0x0B:
                return _hx_frame("21 bb 0b 65")
            return None

        res, _ = self._run(_HxDev(responder))
        self.assertIsNone(res)

    def test_desconectado_encerra_cedo(self):
        dev = _HxDev(lambda data: _hx_frame("21 bb 03 01"))
        res, _ = self._run(dev)
        self.assertIsNone(res)
        self.assertEqual(len(dev.writes), 1)
        self.assertTrue(dev.closed)
        self.assertTrue(any("desconectado" in line for line in hyperx.HX_TRACE))

    def test_quadros_nao_solicitados_sao_ignorados(self):
        def responder(data):
            cmd = data[2]
            if cmd == 0x03:
                return [_hx_frame("21 bb 25 00"), _hx_frame("21 bb 26 00"),
                        _hx_frame("21 bb 23 00"), _hx_frame("21 bb 03 00")]
            if cmd == 0x0C:
                return _hx_frame("21 bb 0c 00")
            if cmd == 0x0B:
                return [_hx_frame("21 bb 25 00"), _hx_frame("21 bb 0b 4d")]
            return None

        res, _ = self._run(_HxDev(responder))
        self.assertEqual(res, (77, False))

    def test_resposta_com_report_id_na_frente(self):
        def responder(data):
            cmd = data[2]
            if cmd == 0x03:
                return _pad(bytes([0x00, 0x21, 0xBB, 0x03, 0x00]))
            if cmd == 0x0C:
                return _pad(bytes([0x00, 0x21, 0xBB, 0x0C, 0x00]))
            if cmd == 0x0B:
                return _pad(bytes([0x00, 0x21, 0xBB, 0x0B, 0x37]))
            return None

        res, _ = self._run(_HxDev(responder))
        self.assertEqual(res, (55, False))

    def test_sem_resposta_e_falha_de_escrita(self):
        dev = _HxDev()
        res, _ = self._run(dev)
        self.assertIsNone(res)
        self.assertTrue(dev.closed)
        self.assertTrue(any("sem resposta de conexao" in line
                            for line in hyperx.HX_TRACE))

        for kwargs in ({"write_result": -1},
                       {"write_error": OSError("falhou")},
                       {"write_result": 0, "read_error": OSError("leitura")}):
            hyperx.HX_TRACE.clear()
            dev = _HxDev(**kwargs)
            res, _ = self._run(dev)
            self.assertIsNone(res)
            self.assertTrue(dev.closed)
            self.assertEqual(len(dev.writes), 1)

    def test_sem_colecao_vendor_nao_escreve(self):
        dev = _HxDev()
        infos = [{"vendor_id": 0x03F0, "product_id": 0x098D,
                  "usage_page": 0xFF00, "usage": 0x0202,
                  "interface_number": 3, "path": "padrao"}]
        opened = []
        with mock.patch.object(hyperx, "_hyperx_open", side_effect=opened.append):
            res = hyperx._hx_alpha_wireless(infos, 0x03F0, 0x098D,
                                            "HyperX Cloud Alpha Wireless")
        self.assertIsNone(res)
        self.assertEqual(opened, [])
        self.assertEqual(dev.writes, [])

    def test_abertura_falha_tenta_proxima_interface(self):
        dev = _HxDev(lambda data: {
            0x03: _hx_frame("21 bb 03 00"),
            0x0C: _hx_frame("21 bb 0c 00"),
            0x0B: _hx_frame("21 bb 0b 40"),
        }[data[2]])
        infos = [
            {"vendor_id": 0x03F0, "product_id": 0x098D, "usage_page": 0xFF43,
             "usage": 0x0202, "interface_number": 3, "path": "a"},
            {"vendor_id": 0x03F0, "product_id": 0x098D, "usage_page": 0xFF43,
             "usage": 0x0202, "interface_number": 3, "path": "b"},
        ]
        res, opened = self._run(None, table={"a": None, "b": dev},
                                infos=infos)
        self.assertEqual(res, (64, False))
        self.assertEqual([i["path"] for i in opened], ["a", "b"])


# --------------------------------------------------------------------------
# HyperX Cloud Flight Wireless: parsers e leitor
# --------------------------------------------------------------------------

class CloudFlightParsersTest(_Base):
    def test_curva_e_bordas(self):
        self.assertEqual(len(hyperx.HYPERX_FLIGHT_CURVE), 327)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(3648), 5)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(3649), 5)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(3800), 55)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(3975), 100)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(3976), 100)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(4107), 100)
        self.assertIsNone(hyperx.hyperx_cloud_flight_percent(4108))
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(3500), 4)
        self.assertEqual(hyperx.hyperx_cloud_flight_percent(0), 0)
        self.assertIsNone(hyperx.hyperx_cloud_flight_percent("x"))

    def test_pedido(self):
        req = hyperx.cloud_flight_request()
        self.assertEqual(len(req), 20)
        self.assertEqual(req[:3], bytes([0x21, 0xFF, 0x05]))
        self.assertEqual(req[3:], bytes(17))
        self.assertEqual(len(hyperx.cloud_flight_request(15)), 15)

    def test_resposta_15_e_20_bytes(self):
        reply15 = _pad(bytes.fromhex("00 00 00 0e d8"), 15)
        reply20 = _pad(bytes.fromhex("00 00 00 0e d8"), 20)
        self.assertEqual(hyperx.parse_hyperx_cloud_flight(reply15),
                         (55, False, 3800))
        self.assertEqual(hyperx.parse_hyperx_cloud_flight(reply20),
                         (55, False, 3800))
        self.assertEqual(hyperx.parse_hyperx_cloud_flight(
            _pad(bytes.fromhex("00 00 00 0f 87"), 15)), (100, False, 3975))
        self.assertEqual(hyperx.parse_hyperx_cloud_flight(
            _pad(bytes.fromhex("00 00 00 10 0c"), 15)),
            (None, True, 4108))
        self.assertEqual(hyperx.parse_hyperx_cloud_flight(
            _pad(bytes.fromhex("00 00 00 10 0c"), 20)),
            (None, True, 4108))
        for length in (0, 14, 16, 19, 21, 64):
            self.assertIsNone(hyperx.parse_hyperx_cloud_flight(
                _pad(bytes.fromhex("00 00 00 0e d8"), length)))
        self.assertIsNone(hyperx.parse_hyperx_cloud_flight(None))


class CloudFlightReaderTest(_Base):
    def _run(self, dev, infos):
        opened = []

        def fake_open(info):
            opened.append(info)
            if dev is None:
                return None
            return dev, {"in": {}, "out": {}}

        with mock.patch.object(hyperx, "_hyperx_open", side_effect=fake_open):
            res = hyperx._hx_cloud_flight(infos, 0x03F0, 0x16C4,
                                          "HyperX Cloud Flight Wireless")
        return res, opened

    def test_leitura_e_pedido_de_20_bytes(self):
        dev = _HxDev(lambda data: _pad(bytes.fromhex("00 00 00 0e d8"), 15)
                     if data == hyperx.cloud_flight_request() else None)
        infos = [{"vendor_id": 0x03F0, "product_id": 0x16C4,
                  "usage_page": 0xFF53, "usage": 0x0303,
                  "interface_number": 3, "path": "flight"}]
        res, opened = self._run(dev, infos)
        self.assertEqual(res, (55, False))
        self.assertEqual([i["path"] for i in opened], ["flight"])
        self.assertEqual(len(dev.writes), 1)
        self.assertEqual(dev.writes[0], hyperx.cloud_flight_request())
        self.assertTrue(dev.closed)

    def test_colecao_errada_nao_escreve(self):
        dev = _HxDev()
        infos = [{"vendor_id": 0x03F0, "product_id": 0x16C4,
                  "usage_page": 0xFF00, "usage": 0x0303,
                  "interface_number": 3, "path": "errada"}]
        res, opened = self._run(dev, infos)
        self.assertIsNone(res)
        self.assertEqual(opened, [])
        self.assertEqual(dev.writes, [])
        self.assertEqual(hyperx.HX_TRACE, [])

    def test_resposta_invalida_antes_da_valida(self):
        valid = _pad(bytes.fromhex("00 00 00 0e d8"), 15)
        dev = _HxDev(lambda data: [b"\x01" * 10, valid])
        infos = [{"vendor_id": 0x03F0, "product_id": 0x16C4,
                  "usage_page": 0xFF90, "usage": 0x0303,
                  "interface_number": 3, "path": "novo"}]
        res, _ = self._run(dev, infos)
        self.assertEqual(res, (55, False))
        self.assertEqual(len([r for r in dev.reads if r == (20, 200)]), 2)

    def test_resposta_carregando_sem_nivel(self):
        dev = _HxDev(lambda data: _pad(bytes.fromhex("00 00 00 10 0c"), 15))
        infos = [{"vendor_id": 0x03F0, "product_id": 0x16C4,
                  "usage_page": 0xFF53, "usage": 0x0303,
                  "interface_number": 3, "path": "flight"}]
        res, _ = self._run(dev, infos)
        self.assertEqual(res, (None, True))

    def test_sem_resposta_e_falha_de_escrita(self):
        infos = [{"vendor_id": 0x03F0, "product_id": 0x16C4,
                  "usage_page": 0xFF53, "usage": 0x0303,
                  "interface_number": 3, "path": "flight"}]
        dev = _HxDev()
        res, _ = self._run(dev, infos)
        self.assertIsNone(res)
        self.assertTrue(dev.closed)
        self.assertTrue(any("sem resposta valida" in line
                            for line in hyperx.HX_TRACE))
        for kwargs in ({"write_result": -1},
                       {"write_error": OSError("falhou")},
                       {"write_result": 0, "read_error": OSError("leitura")}):
            hyperx.HX_TRACE.clear()
            dev = _HxDev(**kwargs)
            res, _ = self._run(dev, infos)
            self.assertIsNone(res)
            self.assertTrue(dev.closed)
            self.assertEqual(len(dev.writes), 1)

    def test_prefere_colecao_antiga_e_tenta_segunda(self):
        good = _HxDev(lambda data: _pad(bytes.fromhex("00 00 00 0e d8"), 15))
        infos = [
            {"vendor_id": 0x03F0, "product_id": 0x16C4, "usage_page": 0xFF90,
             "usage": 0x0303, "interface_number": 3, "path": "nova"},
            {"vendor_id": 0x03F0, "product_id": 0x16C4, "usage_page": 0xFF53,
             "usage": 0x0303, "interface_number": 3, "path": "antiga"},
        ]
        opened = []

        def fake_open(info):
            opened.append(info["path"])
            if info["path"] == "antiga":
                return None
            return good, {"in": {}, "out": {}}

        with mock.patch.object(hyperx, "_hyperx_open", side_effect=fake_open):
            res = hyperx._hx_cloud_flight(infos, 0x03F0, 0x16C4,
                                          "HyperX Cloud Flight Wireless")
        self.assertEqual(res, (55, False))
        self.assertEqual(opened, ["antiga", "nova"])
        self.assertEqual(len(good.writes), 1)


# --------------------------------------------------------------------------
# HyperX Pulsefire Dart: parsers e leitor
# --------------------------------------------------------------------------

class DartParsersTest(_Base):
    def test_pedido(self):
        req = hyperx.dart_request()
        self.assertEqual(len(req), 65)
        self.assertEqual((req[0], req[1]), (0x00, 0x51))
        self.assertEqual(req[2:], bytes(63))

    def test_heartbeat(self):
        self.assertEqual(hyperx.parse_dart_heartbeat(
            _pad(bytes.fromhex("51 00 00 03 45 01"), 64)),
            (69, True))
        self.assertEqual(hyperx.parse_dart_heartbeat(
            _pad(bytes.fromhex("00 51 00 00 03 32 00"), 65)), (50, False))
        self.assertEqual(hyperx.parse_dart_heartbeat(
            bytes.fromhex("51 00 00 03 32 02")), (50, False))
        self.assertIsNone(hyperx.parse_dart_heartbeat(
            bytes.fromhex("51 00 02 ec 05")))
        self.assertIsNone(hyperx.parse_dart_heartbeat(
            bytes.fromhex("51 00 00 03 65 01")))
        self.assertIsNone(hyperx.parse_dart_heartbeat(
            bytes.fromhex("51 00 00 03 ff 00")))
        self.assertIsNone(hyperx.parse_dart_heartbeat(
            bytes.fromhex("51 00 00 03 32")))
        self.assertIsNone(hyperx.parse_dart_heartbeat(
            bytes.fromhex("50 00 00 03 32 00")))
        self.assertIsNone(hyperx.parse_dart_heartbeat(None))


class DartReaderTest(_Base):
    def _info(self, path="dart", pid=0x16E1, iface=2,
              vid=0x0951):
        return {"vendor_id": vid, "product_id": pid,
                "usage_page": 0xFF00, "usage": 0x0001,
                "interface_number": iface, "path": path}

    def _run(self, infos, table):
        opened = []

        def fake_open(info):
            opened.append(info)
            val = table.get(info.get("path"))
            if val is None:
                return None
            return val

        with mock.patch.object(hyperx, "_hyperx_open", side_effect=fake_open):
            res = hyperx._hx_dart(infos, "HyperX Pulsefire Dart")
        return res, opened

    def test_leitura_e_cache_por_path(self):
        dev = _HxDev(lambda data: _pad(bytes.fromhex("00 51 00 00 03 45 01"))
                     if data == hyperx.dart_request() else None)
        info = self._info()
        res, opened = self._run([info], {"dart": (dev, {"in": {}, "out": {0: 65}})})
        self.assertEqual(res, (69, True))
        self.assertEqual([i["path"] for i in opened], ["dart"])
        self.assertEqual(len(dev.writes), 1)
        self.assertEqual(dev.writes[0], hyperx.dart_request())
        self.assertTrue(dev.closed)
        key = (0x0951, 0x16E1, "dart")
        self.assertIn(key, hyperx._HYPERX_DART_CACHE)
        self.assertEqual(hyperx._HYPERX_DART_CACHE[key][:2], (69, True))

        # dentro dos 300 s: sem nivel agora, mantem o ultimo valor
        cached_at = hyperx._HYPERX_DART_CACHE[key][2]
        self.clock.t = cached_at + 200.0
        silent = _HxDev()
        res, _ = self._run([info], {"dart": (silent, {"in": {}, "out": {0: 65}})})
        self.assertEqual(res, (69, True))
        self.assertTrue(any("mantendo 69%" in line for line in hyperx.HX_TRACE))

        # depois de 300 s: expira
        self.clock.t = cached_at + 300.0
        silent = _HxDev()
        res, _ = self._run([info], {"dart": (silent, {"in": {}, "out": {0: 65}})})
        self.assertIsNone(res)
        self.assertTrue(any("sem resposta com nivel" in line
                            for line in hyperx.HX_TRACE))

    def test_sem_resposta_valida_e_reply_heartbeat(self):
        for reply in (b"", None):
            hyperx.invalidate_hyperx_cache()
            dev = _HxDev(lambda data, r=reply: r)
            info = self._info()
            res, _ = self._run([info], {"dart": (dev, {"in": {}, "out": {}})})
            self.assertIsNone(res)
            self.assertTrue(dev.closed)

        hyperx.invalidate_hyperx_cache()
        dev = _HxDev(lambda data: bytes.fromhex("51 00 02 ec 05"))
        info = self._info()
        res, _ = self._run([info], {"dart": (dev, {"in": {}, "out": {}})})
        self.assertIsNone(res)
        self.assertTrue(any("sem resposta com nivel" in line
                            for line in hyperx.HX_TRACE))

    def test_cache_nao_vaza_para_outro_path(self):
        dev = _HxDev(lambda data: bytes.fromhex("00 51 00 00 03 45 01"))
        info_a = self._info("a")
        info_b = self._info("b")
        table = {"a": (dev, {"in": {}, "out": {}})}
        res, _ = self._run([info_a], table)
        self.assertEqual(res, (69, True))
        silent = _HxDev()
        res, _ = self._run([info_b], {"b": (silent, {"in": {}, "out": {}})})
        self.assertIsNone(res)
        self.assertTrue(any("sem resposta com nivel" in line
                            for line in hyperx.HX_TRACE))

    def test_prioriza_interface_2_e_ignora_cabo_16e2(self):
        dev = _HxDev(lambda data: bytes.fromhex("00 51 00 00 03 32 00"))
        infos = [self._info("i5", iface=5), self._info("i2", iface=2)]
        res, opened = self._run(infos, {
            "i5": (dev, {"in": {}, "out": {}}),
            "i2": (dev, {"in": {}, "out": {}}),
        })
        self.assertEqual(res, (50, False))
        self.assertEqual([i["path"] for i in opened], ["i2"])
        res, opened = self._run([self._info("cabo", pid=0x16E2)],
                                {"cabo": (dev, {"in": {}, "out": {}})})
        self.assertIsNone(res)
        self.assertEqual(opened, [])

    def test_reporte_de_saida_curto_e_escrita_recusada(self):
        info = self._info()
        dev = _HxDev()
        res, _ = self._run([info], {"dart": (dev, {"in": {}, "out": {0: 1}})})
        self.assertIsNone(res)
        self.assertEqual(dev.writes, [])
        self.assertTrue(dev.closed)
        self.assertTrue(any("relatorio de saida curto" in line
                            for line in hyperx.HX_TRACE))

        hyperx.HX_TRACE.clear()
        dev = _HxDev(write_result=-1)
        res, _ = self._run([info], {"dart": (dev, {"in": {}, "out": {0: 65}})})
        self.assertIsNone(res)
        self.assertEqual(len(dev.writes), 1)
        self.assertFalse(any(size == 64 for size, _ in dev.reads))
        self.assertTrue(dev.closed)
        self.assertTrue(any("envio recusado" in line
                            for line in hyperx.HX_TRACE))

    def test_erro_de_leitura_e_abertura(self):
        info = self._info()
        dev = _HxDev(read_error=OSError("leitura"))
        res, _ = self._run([info], {"dart": (dev, {"in": {}, "out": {0: 65}})})
        self.assertIsNone(res)
        self.assertTrue(dev.closed)
        res, opened = self._run([info], {"dart": None})
        self.assertIsNone(res)
        self.assertEqual([i["path"] for i in opened], ["dart"])

    def test_invalidate_hyperx_cache(self):
        hyperx._HYPERX_DART_CACHE[(1, 2, "x")] = (50, False, 1.0)
        hyperx._HYPERX_CORE_CACHE = (123.0, 50)
        hyperx._HYPERX_CORE_HISTORY.append(3800)
        hyperx.invalidate_hyperx_cache()
        self.assertEqual(hyperx._HYPERX_DART_CACHE, {})
        self.assertEqual(hyperx._HYPERX_CORE_CACHE, (0.0, None))
        self.assertEqual(len(hyperx._HYPERX_CORE_HISTORY), 0)


# --------------------------------------------------------------------------
# HyperX: integracao (scan, diagnostico, PIDs)
# --------------------------------------------------------------------------

class HyperXIntegrationTest(_Base):
    def test_scan_hyperx_libera_os_tres_novos(self):
        infos = [
            {"vendor_id": 0x03F0, "product_id": 0x098D, "usage_page": 0xFF43,
             "usage": 0x0202, "interface_number": 3, "path": "alpha"},
            {"vendor_id": 0x03F0, "product_id": 0x16C4, "usage_page": 0xFF53,
             "usage": 0x0303, "interface_number": 3, "path": "flight"},
            {"vendor_id": 0x0951, "product_id": 0x16E1, "usage_page": 0xFF00,
             "usage": 0x0001, "interface_number": 2, "path": "dart"},
        ]

        def alpha_responder(data):
            return {
                0x03: _hx_frame("21 bb 03 00"),
                0x0C: _hx_frame("21 bb 0c 01"),
                0x0B: _hx_frame("21 bb 0b 40"),
            }[data[2]]

        alpha = _HxDev(alpha_responder)
        flight = _HxDev(lambda data: _pad(
            bytes.fromhex("00 00 00 0e d8"), 15))
        dart = _HxDev(lambda data: bytes.fromhex("00 51 00 00 03 45 01"))
        table = {"alpha": alpha, "flight": flight, "dart": dart}
        opened = []
        sizes = {"in": {}, "out": {0: 65}}

        def fake_open(info):
            opened.append(info["path"])
            return table[info["path"]], sizes

        with mock.patch.object(hyperx, "IS_WIN", True), \
                mock.patch.object(hyperx.hid, "enumerate", return_value=infos), \
                mock.patch.object(hyperx, "_hyperx_open", side_effect=fake_open):
            found = hyperx.scan_hyperx()
        self.assertEqual(found, {
            "HyperX Cloud Alpha Wireless": (64, True),
            "HyperX Cloud Flight Wireless": (55, False),
            "HyperX Pulsefire Dart": (69, True),
        })
        self.assertEqual(sorted(opened), ["alpha", "dart", "flight"])
        self.assertTrue(alpha.closed and flight.closed and dart.closed)
        for name in NAMES[1:]:
            ident = core.device_identity(name)
            self.assertIsNotNone(ident)
            self.assertEqual(ident[0], "hyperx")
            self.assertEqual(ident[2], "usb")

    def test_pids_novos_e_guarda_hid_padrao(self):
        self.assertEqual(hyperx.HYPERX_ALPHA_WIRELESS_PIDS,
                         {0x03F0: (0x098D,), 0x0951: (0x1743, 0x1765)})
        self.assertEqual(hyperx.HYPERX_CLOUD_FLIGHT_PIDS,
                         {0x03F0: (0x16C4, 0x1723, 0x0E90),
                          0x0951: (0x1749,)})
        self.assertEqual(hyperx.HYPERX_DART_VID, 0x0951)
        self.assertEqual(hyperx.HYPERX_DART_PID, 0x16E1)
        pares = [
            (0x03F0, 0x098D), (0x0951, 0x1743), (0x0951, 0x1765),
            (0x03F0, 0x16C4), (0x03F0, 0x1723), (0x03F0, 0x0E90),
            (0x0951, 0x1749), (0x0951, 0x16E1),
        ]
        for vid, pid in pares:
            self.assertIn(pid, hyperx.HYPERX_KNOWN_PIDS)
            self.assertTrue(hidstd._hid_owned({"vendor_id": vid,
                                               "product_id": pid}),
                            f"HID padrao {vid:04x}:{pid:04x}")
        self.assertFalse(hidstd._hid_owned({"vendor_id": 0x03F0,
                                            "product_id": 0x9999}))
        self.assertFalse(hidstd._hid_owned({"vendor_id": 0x1234,
                                            "product_id": 0x098D}))
        self.assertFalse(hidstd._hid_owned({"vendor_id": 0x0951,
                                            "product_id": 0x16E2}))

    def test_hyperx_diagnose_formata_nivel_none(self):
        infos = [{"vendor_id": 0x03F0, "product_id": 0x098D,
                  "usage_page": 0xFF43, "usage": 0x0202,
                  "interface_number": 3, "path": "alpha",
                  "product_string": "Cloud Alpha Wireless"}]
        with mock.patch.object(hyperx.hid, "enumerate", return_value=infos), \
                mock.patch.object(hyperx, "scan_hyperx",
                                  return_value={"HyperX Cloud Alpha Wireless":
                                                (None, True)}):
            lines = hyperx.hyperx_diagnose()
        self.assertTrue(any("[OK] HyperX Cloud Alpha Wireless: -- (carregando)"
                            in line for line in lines), lines)
        self.assertTrue(any("Fone / headset" in line for line in lines), lines)

    def test_kinds_dos_novos_aparelhos(self):
        self.assertEqual(core.device_kind("HyperX Cloud Alpha Wireless"),
                         "headset")
        self.assertEqual(core.device_kind("HyperX Cloud Flight Wireless"),
                         "headset")
        self.assertEqual(core.device_kind("HyperX Pulsefire Dart"), "mouse")
        _forget("Logitech G435 LIGHTSPEED")
        self.assertEqual(core.device_kind("Logitech G435 LIGHTSPEED"),
                         "headset")


# --------------------------------------------------------------------------
# Logitech G435 LIGHTSPEED: parsers, frames e sessao
# --------------------------------------------------------------------------

class G435ParsersTest(_Base):
    def test_frames_de_64_bytes(self):
        self.assertEqual(hidpp.G435_PID, 0x0ACB)
        self.assertEqual(hidpp.G435_PAGE, 0xFFC0)
        for frame in (hidpp.G435_ENTER, hidpp.G435_EXIT,
                      hidpp.G435_REMOTE_ON, hidpp.G435_REMOTE_OFF,
                      hidpp.G435_BATTERY):
            self.assertEqual(len(frame), 64)
        self.assertEqual(hidpp.G435_ENTER[:3], bytes([0x06, 0x01, 0x03]))
        self.assertEqual(hidpp.G435_EXIT[:3], bytes([0x06, 0x08, 0x03]))
        self.assertEqual(hidpp.G435_REMOTE_ON[:12], bytes.fromhex(
            "06 04 03 00 07 50 41 0e 00 02 e1 01"))
        self.assertEqual(hidpp.G435_REMOTE_OFF[:12], bytes.fromhex(
            "06 04 03 00 07 50 41 0e 00 02 e1 00"))
        self.assertEqual(hidpp.G435_BATTERY[:12], bytes.fromhex(
            "06 04 03 00 07 50 41 06 00 01 00 31"))
        self.assertEqual(hidpp.g435_frame([1, 2])[:3], bytes([1, 2, 0]))
        self.assertEqual(len(hidpp.g435_frame([1, 2])), 64)
        self.assertEqual(len(hidpp.g435_frame([0xFF] * 80)), 64)

    def test_marcador_e_faixa(self):
        measured = bytes.fromhex("06 06 80 00 00 0f 00 00")
        self.assertEqual(hidpp.g435_parse_millivolts(measured), 3840)
        self.assertEqual(hidpp.g435_parse_millivolts(
            bytes.fromhex("50 49 06 80 00 00 0f 00")), 3840)
        self.assertEqual(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\xb8\x0b"), 3000)
        self.assertIsNone(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\xb7\x0b"))
        self.assertEqual(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\xcc\x10"), 4300)
        self.assertIsNone(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\xcd\x10"))
        self.assertIsNone(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\x66\x00"))
        self.assertIsNone(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\xb7\x0b\x06\x80\x00\x00\x0f"))
        self.assertIsNone(hidpp.g435_parse_millivolts(
            b"\x06\x80\x00\xb8"))
        self.assertIsNone(hidpp.g435_parse_millivolts(b"garbage"))
        self.assertIsNone(hidpp.g435_parse_millivolts(None))

    def test_curva(self):
        self.assertEqual(hidpp.g435_volts_to_percent(3840), 56)
        self.assertEqual(hidpp.g435_volts_to_percent(4000), 80)
        self.assertEqual(hidpp.g435_volts_to_percent(4200), 100)
        self.assertEqual(hidpp.g435_volts_to_percent(4300), 100)
        self.assertEqual(hidpp.g435_volts_to_percent(5000), 100)
        self.assertEqual(hidpp.g435_volts_to_percent(3900), 65)
        self.assertEqual(hidpp.g435_volts_to_percent(3800), 50)
        self.assertEqual(hidpp.g435_volts_to_percent(3500), 5)
        self.assertEqual(hidpp.g435_volts_to_percent(3300), 0)
        self.assertEqual(hidpp.g435_volts_to_percent(3000), 0)
        self.assertEqual(hidpp.g435_volts_to_percent(0), 0)

    def test_send_aceita_zero_e_recusa_negativo_none_excecao(self):
        class Dummy:
            def __init__(self, result):
                self.result = result

            def send_feature_report(self, frame):
                if isinstance(self.result, BaseException):
                    raise self.result
                return self.result

        self.assertTrue(hidpp._g435_send(Dummy(0), b"\x00"))
        self.assertTrue(hidpp._g435_send(Dummy(64), b"\x00"))
        self.assertFalse(hidpp._g435_send(Dummy(None), b"\x00"))
        self.assertFalse(hidpp._g435_send(Dummy(-1), b"\x00"))
        self.assertFalse(hidpp._g435_send(Dummy(OSError("x")), b"\x00"))


class G435ScanTest(_G435Base):
    def test_sessao_completa_e_cache_de_900s(self):
        # 0x1068 = 4200 mV no drain (ignorado) e 0x0f00 = 3840 mV no poll
        replies = [b"\x06\x80\x00\x68\x10", b"\x00" * 8,
                   b"\x06\x80\x00\x00\x0f\x00\x00"]
        factory = _G435Factory(replies=replies)
        info = _g435_info()
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        self.assertEqual(len(factory.devices), 1)
        dev = factory.devices[0]
        self.assertEqual(dev.opened_path, info["path"])
        self.assertTrue(dev.closed)
        self.assertEqual(dev.sent, [
            hidpp.G435_ENTER, hidpp.G435_REMOTE_ON, hidpp.G435_BATTERY,
            hidpp.G435_REMOTE_OFF, hidpp.G435_EXIT])
        self.assertTrue(all(len(f) == 64 for f in dev.sent))
        self.assertEqual(len(dev.get_calls), 3)
        self.assertTrue(all(c == (6, 64) for c in dev.get_calls))
        self.assertEqual(core.KNOWN_KINDS[hidpp.G435_NAME], "headset")
        self.assertIn(hidpp.G435_NAME, core.APPROX_NAMES)
        self.assertIn(hidpp.G435_NAME, core.PROTOCOL_NOTES)
        self.assertEqual(core.device_identity(hidpp.G435_NAME)[0], "logitech")
        self.assertEqual(core.device_identity(hidpp.G435_NAME)[1], "0acb")
        self.assertEqual(core.device_identity(hidpp.G435_NAME)[2], "usb")
        self.assertEqual(hidpp._G435_STATE["level"], 56)
        self.assertTrue(hidpp._G435_STATE["online"])

        # Dentro do piso: devolve o cache sem abrir o HID
        when = hidpp._G435_STATE["when"]
        self.gclock.t = when + 400.0
        factory2 = _G435Factory()
        with self._open(factory2):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        self.assertEqual(factory2.devices, [])

        # invalidate_hidpp_cache nao apaga o piso nem o cache do G435
        hidpp.invalidate_hidpp_cache()
        factory3 = _G435Factory()
        with self._open(factory3):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        self.assertEqual(factory3.devices, [])

        # Depois de 900 s: nova sessao completa
        self.gclock.t = when + 901.0
        factory4 = _G435Factory(replies=[
            b"\x06\x06\x80\x00", b"\x06\x80\x00\xa0\x0f"])  # 4000 mV
        with self._open(factory4):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (80, False)})
        self.assertEqual(len(factory4.devices), 1)
        self.assertEqual(len(factory4.devices[0].sent), 5)

    def test_falha_ao_abrir_ou_enter_nao_arma_piso(self):
        info = _g435_info()
        factory = _G435Factory(open_error=OSError("sumiu"))
        with self._open(factory):
            self.assertEqual(hidpp.scan_g435([info]), {})
        self.assertIsNone(hidpp._G435_STATE["when"])
        self.assertEqual(len(factory.devices), 1)

        for bad in (-1, None, OSError("feature")):
            hidpp.invalidate_g435_cache()
            factory = _G435Factory(results=[bad])
            with self._open(factory):
                self.assertEqual(hidpp.scan_g435([info]), {})
            dev = factory.devices[0]
            self.assertEqual(dev.sent, [hidpp.G435_ENTER])
            self.assertTrue(dev.closed)
            self.assertIsNone(hidpp._G435_STATE["when"])
            self.assertFalse(hidpp._G435_STATE["online"])

        # Sem piso armado, a proxima chamada faz a sessao completa
        factory = _G435Factory(replies=[b"", b"\x06\x80\x00\x00\x0f"])
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        self.assertEqual(len(factory.devices), 1)

    def test_sessao_sem_tensao_arma_piso_e_omite(self):
        info = _g435_info()
        factory = _G435Factory(replies=[])
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {})
        self.assertFalse(hidpp._G435_STATE["online"])
        self.assertIsNone(hidpp._G435_STATE["level"])
        self.assertIsNotNone(hidpp._G435_STATE["when"])
        dev = factory.devices[0]
        self.assertEqual(dev.sent, [
            hidpp.G435_ENTER, hidpp.G435_REMOTE_ON, hidpp.G435_BATTERY,
            hidpp.G435_REMOTE_OFF, hidpp.G435_EXIT])
        self.assertTrue(dev.closed)

        # Dentro do piso nao tenta de novo
        when = hidpp._G435_STATE["when"]
        self.gclock.t = when + 100.0
        factory2 = _G435Factory()
        with self._open(factory2):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {})
        self.assertEqual(factory2.devices, [])
        self.assertNotIn(hidpp.G435_NAME, core.PROTOCOL_NOTES)

    def test_exit_tem_um_retry(self):
        info = _g435_info()
        # A primeira leitura e o drain (vazio); a segunda traz 3840 mV
        factory = _G435Factory(
            replies=[b"", b"\x06\x80\x00\x00\x0f"],
            results=[64, 64, 64, 64, -1, 64])
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        dev = factory.devices[0]
        self.assertEqual(len(dev.sent), 6)
        self.assertEqual(dev.sent[-2:], [hidpp.G435_EXIT, hidpp.G435_EXIT])
        self.assertTrue(dev.closed)

        hidpp.invalidate_g435_cache()
        factory = _G435Factory(
            replies=[b"", b"\x06\x80\x00\x00\x0f"],
            results=[64, 64, 64, 64, OSError("exit"), 64])
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        self.assertEqual(len(factory.devices[0].sent), 6)

    def test_falha_de_leitura_ainda_sai_do_remote_e_bootloader(self):
        info = _g435_info()
        factory = _G435Factory(
            replies=[b"", OSError("leitura")])
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {})
        dev = factory.devices[0]
        self.assertEqual(dev.sent, [
            hidpp.G435_ENTER, hidpp.G435_REMOTE_ON, hidpp.G435_BATTERY,
            hidpp.G435_REMOTE_OFF, hidpp.G435_EXIT])
        self.assertTrue(dev.closed)
        self.assertFalse(hidpp._G435_STATE["online"])

    def test_troca_de_path_esquece_cache_e_receptor_ausente_esquece(self):
        info_a = _g435_info(path=b"path-a")
        info_b = _g435_info(path=b"path-b")
        factory = _G435Factory(replies=[b"", b"\x06\x80\x00\x00\x0f"])
        with self._open(factory):
            res = hidpp.scan_g435([info_a])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        when = hidpp._G435_STATE["when"]

        self.gclock.t = when + 100.0
        factory2 = _G435Factory(replies=[b"", b"\x06\x80\x00\xa0\x0f"])
        with self._open(factory2):
            res = hidpp.scan_g435([info_b])
        self.assertEqual(res, {hidpp.G435_NAME: (80, False)})
        self.assertEqual(len(factory2.devices), 1)
        self.assertEqual(factory2.devices[0].opened_path, b"path-b")

        # Receptor ausente: devolve {} e esquece tudo
        self.assertEqual(hidpp.scan_g435([]), {})
        self.assertIsNone(hidpp._G435_STATE["path"])
        self.assertIsNone(hidpp._G435_STATE["when"])
        self.assertIsNone(hidpp._G435_STATE["level"])
        self.assertFalse(hidpp._G435_STATE["online"])

        # Sem cache, a mesma interface faz sessao nova
        factory3 = _G435Factory(replies=[b"", b"\x06\x80\x00\xa0\x0f"])
        with self._open(factory3):
            res = hidpp.scan_g435([info_b])
        self.assertEqual(res, {hidpp.G435_NAME: (80, False)})
        self.assertEqual(len(factory3.devices), 1)

    def test_invalidate_g435_cache_esquece_nivel(self):
        info = _g435_info()
        factory = _G435Factory(replies=[b"", b"\x06\x80\x00\x00\x0f"])
        with self._open(factory):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        hidpp.invalidate_g435_cache()
        self.assertIsNone(hidpp._G435_STATE["when"])
        factory2 = _G435Factory(replies=[b"", b"\x06\x80\x00\xa0\x0f"])
        with self._open(factory2):
            res = hidpp.scan_g435([info])
        self.assertEqual(res, {hidpp.G435_NAME: (80, False)})
        self.assertEqual(len(factory2.devices), 1)

    def test_sem_interface_ffc0_nao_abre(self):
        factory = _G435Factory()
        with self._open(factory):
            res = hidpp.scan_g435([_g435_info(page=0xFF00)])
        self.assertEqual(res, {})
        self.assertEqual(factory.devices, [])

    def test_enumeracao_propria_e_falha(self):
        info = _g435_info()
        factory = _G435Factory(replies=[b"", b"\x06\x80\x00\x00\x0f"])
        with mock.patch.object(hidpp.hid, "enumerate",
                               return_value=[info]) as enum, \
                self._open(factory):
            res = hidpp.scan_g435()
        self.assertEqual(res, {hidpp.G435_NAME: (56, False)})
        enum.assert_called_once_with(hidpp.G435_VID, hidpp.G435_PID)

        hidpp.invalidate_g435_cache()
        with mock.patch.object(hidpp.hid, "enumerate",
                               side_effect=OSError("enumeracao")):
            self.assertEqual(hidpp.scan_g435(), {})


class G435IntegrationTest(_G435Base):
    def test_scan_logitech_integra_g435_e_nunca_toca_0adf(self):
        g435 = _g435_info(path=b"pathG435")
        holtek = {"vendor_id": 0x046D, "product_id": 0x0ADF,
                  "usage_page": 0xFFC0, "usage": 0x0002,
                  "interface_number": 2, "path": b"path0ADF",
                  "product_string": "G435 Holtek"}
        factory = _G435Factory(replies=[b"", b"\x06\x80\x00\x00\x0f"])
        with mock.patch.object(hidpp.hid, "enumerate",
                               return_value=[holtek, g435]), \
                self._open(factory):
            found = hidpp.scan()
        self.assertEqual(found, {hidpp.G435_NAME: (56, False)})
        opened = [d.opened_path for d in factory.devices]
        self.assertEqual(opened, [b"pathG435"])
        self.assertNotIn(b"path0ADF", opened)
        self.assertTrue(all(d.closed for d in factory.devices))

    def test_scan_so_com_0adf_nao_abre_nada(self):
        holtek = {"vendor_id": 0x046D, "product_id": 0x0ADF,
                  "usage_page": 0xFFC0, "usage": 0x0002,
                  "interface_number": 2, "path": b"path0ADF",
                  "product_string": "G435 Holtek"}
        factory = _G435Factory()
        with mock.patch.object(hidpp.hid, "enumerate",
                               return_value=[holtek]), \
                self._open(factory):
            found = hidpp.scan()
        self.assertEqual(found, {})
        self.assertEqual(factory.devices, [])

    def test_scan_nao_quebra_se_g435_falhar(self):
        with mock.patch.object(hidpp.hid, "enumerate", return_value=[]), \
                mock.patch.object(hidpp, "scan_g435",
                                  side_effect=RuntimeError("boom")):
            self.assertEqual(hidpp.scan(), {})


# --------------------------------------------------------------------------
# Integracao: relatorios, UI e fontes
# --------------------------------------------------------------------------

class CompatUiIntegrationTest(_Base):
    def test_compat_report_tolera_pct_none_e_mostra_g435(self):
        nomes_fontes = (
            "scan", "scan_hyperx", "scan_8bitdo", "scan_extra",
            "scan_gamesir", "scan_brands", "scan_compx", "scan_darmoshark",
            "scan_centurion", "scan_bluetooth", "scan_xinput",
            "scan_hid_battery")
        diag_vazios = (
            "hidpp10_diagnose", "centurion_diagnose", "hyperx_diagnose",
            "bitdo_diagnose", "attackshark_diagnose", "darmoshark_diagnose",
            "bluetooth_diagnose", "extra_diagnose", "wgi_diagnose",
            "gamesir_diagnose", "hid_battery_diagnose",
            "unknown_receivers_diagnose", "brands_diagnose")
        with contextlib.ExitStack() as st:
            for name in nomes_fontes:
                st.enter_context(mock.patch.object(compat, name,
                                                   return_value={}))
            for name in diag_vazios:
                st.enter_context(mock.patch.object(compat, name,
                                                   return_value=[]))
            st.enter_context(mock.patch.object(compat, "bluetooth_all",
                                               return_value=[]))
            st.enter_context(mock.patch.object(compat, "headset_dongle_present",
                                               return_value=False))
            st.enter_context(mock.patch.object(compat.hid, "enumerate",
                                               return_value=[]))
            compat.scan.return_value = {
                "Fone Teste": (None, True),
                hidpp.G435_NAME: (56, False),
            }
            texto = compat.compat_report()
        self.assertIn("== 1) Logitech", texto)
        self.assertIn("[OK] Fone Teste: -- (carregando)", texto)
        self.assertIn(f"[OK] {hidpp.G435_NAME}: 56%", texto)
        self.assertIn("== 3) HyperX", texto)
        self.assertIn("== 13) Receptores de outras marcas", texto)

    def test_diagnostic_report_aceita_pct_none(self):
        with contextlib.ExitStack() as st:
            for name in (
                    "scan", "scan_hyperx", "scan_8bitdo", "scan_extra",
                    "scan_gamesir", "scan_brands", "scan_compx",
                    "scan_darmoshark", "scan_centurion", "scan_bluetooth",
                    "scan_xinput", "scan_hid_battery"):
                st.enter_context(mock.patch.object(compat, name,
                                                   return_value={}))
            compat.scan.return_value = {"Fone Teste": (None, True)}
            rep = compat.diagnostic_report()
        self.assertEqual(rep["version"], core.APP_VERSION)
        self.assertEqual(rep["devices"][0]["percent"], None)
        self.assertTrue(rep["devices"][0]["charging"])

    def test_ui_sources_e_probe_source(self):
        fontes = list(ui.SOURCES)
        self.assertIn(("HyperX", hyperx.scan_hyperx), fontes)
        self.assertTrue(any(title == "Logitech" for title, _ in fontes))

        with mock.patch.object(ui, "device_identity",
                               return_value=("hyperx", "hyperx:test", "usb")), \
                mock.patch.object(ui, "invalidate_hyperx_cache") as inv, \
                mock.patch.object(ui, "scan_hyperx",
                                  return_value={"HyperX Cloud Flight Wireless":
                                                (55, False)}) as scan:
            title, fn = ui._probe_source("HyperX Cloud Flight Wireless")
            self.assertEqual(title, "HyperX")
            self.assertEqual(fn(), {"HyperX Cloud Flight Wireless": (55, False)})
        inv.assert_called_once()
        scan.assert_called_once()

        with mock.patch.object(ui, "device_identity",
                               return_value=("logitech", "0acb", "usb")), \
                mock.patch.object(ui, "invalidate_hidpp_cache") as inv, \
                mock.patch.object(ui, "scan",
                                  return_value={hidpp.G435_NAME: (56, False)}) as scan, \
                mock.patch.object(ui, "scan_centurion", return_value={}) as cent:
            title, fn = ui._probe_source(hidpp.G435_NAME)
            self.assertEqual(title, "Logitech")
            self.assertEqual(fn(), {hidpp.G435_NAME: (56, False)})
        inv.assert_called_once()
        scan.assert_called_once()
        cent.assert_called_once()

    def test_invalidate_all_caches_limpa_hyperx(self):
        with mock.patch.object(ui, "invalidate_hidpp_cache") as a, \
                mock.patch.object(ui, "invalidate_caches") as b, \
                mock.patch.object(ui, "invalidate_gamesir_cache") as c, \
                mock.patch.object(ui, "invalidate_brands_cache") as d, \
                mock.patch.object(ui, "invalidate_hyperx_cache") as e:
            ui.invalidate_all_caches()
        for fn in (a, b, c, d, e):
            fn.assert_called_once()

    def test_versao(self):
        self.assertEqual(core.APP_VERSION, "2.20")
        self.assertTrue(callable(hidpp.scan_g435))
        self.assertTrue(callable(hidpp.invalidate_g435_cache))
        self.assertTrue(callable(hyperx.invalidate_hyperx_cache))
        self.assertIn("2.20", ui.RELEASE_NOTES)


if __name__ == "__main__":
    unittest.main()
