# -*- coding: utf-8 -*-
"""Fixtures de regressão de protocolo (quadros dourados, descritor HID e transporte simulado)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_bateria as lb
import logi_hidpp as hidpp
import logi_hyperx as hyperx
import logi_ble as ble
import logi_8bitdo as bitdo
import logi_mice as mice


class FakeTransport:
    """Transporte HID simulado reutilizável: respostas enfileiradas por writes."""

    def __init__(self, responder):
        self.responder = responder          # write(bytes) -> lista de respostas
        self.pending = []
        self.sent = []
        self.closed = False

    def write(self, frame):
        frame = bytes(frame)
        self.sent.append(frame)
        self.pending.extend(self.responder(frame))
        return len(frame)

    def read(self, size, timeout_ms=0):
        return self.pending.pop(0) if self.pending else []

    def close(self):
        self.closed = True


class DescritorHidTest(unittest.TestCase):
    def test_input_output_com_report_id(self):
        desc = bytes([0x85, 0x01, 0x75, 0x08, 0x95, 0x02, 0x81, 0x02,
                      0x85, 0x02, 0x75, 0x08, 0x95, 0x04, 0x91, 0x02])
        self.assertEqual(hidpp.parse_report_descriptor(desc),
                         {"in": {1: 2}, "out": {2: 4}})

    def test_relatorio_sem_id_e_varios_globais(self):
        desc = bytes([0x75, 0x08, 0x95, 0x03, 0x81, 0x02,      # 3 bytes sem ID
                      0x85, 0x05, 0x75, 0x10, 0x95, 0x01, 0x91, 0x02,  # saída ID 5: 2 bytes
                      0x75, 0x08, 0x95, 0x01, 0x81, 0x02])     # entrada ID 5: 1 byte
        self.assertEqual(hidpp.parse_report_descriptor(desc),
                         {"in": {0: 3, 5: 1}, "out": {5: 2}})

    def test_item_longo_e_ignorado(self):
        desc = bytes([0xFE, 0x02, 0x01, 0xAA, 0xBB,          # item longo, 2 bytes
                      0x75, 0x08, 0x95, 0x01, 0x81, 0x02])
        self.assertEqual(hidpp.parse_report_descriptor(desc), {"in": {0: 1}, "out": {}})


class QuadrosDouradosTest(unittest.TestCase):
    def test_centurion_frame(self):
        self.assertEqual(hidpp.centurion_frame(0x51, bytes([0x00, 0x01, 0x01, 0x04])),
                         bytes([0x51, 0x05, 0x00, 0x00, 0x01, 0x01, 0x04]) + bytes(57))
        ponte = hidpp.centurion_bridge_frame(0x50, 3, bytes([0x02, 0x0A]))
        self.assertEqual(ponte[:9], bytes([0x50, 0x08, 0x00, 0x03, 0x1A, 0x00, 0x03, 0x00, 0x02]))
        self.assertEqual(hidpp.centurion_parse(bytes([0x51, 0x03, 0x00, 0xAA, 0xBB]), 0x51),
                         (0x00, bytes([0xAA, 0xBB])))
        self.assertIsNone(hidpp.centurion_parse(bytes([0x52, 0x03, 0x00, 0xAA]), 0x51))

    def test_compx_pergunta(self):
        frame = mice.compx_query_frame()
        self.assertEqual(len(frame), 17)
        self.assertEqual(frame[:4], bytes([0x08, 0x04, 0x00, 0x00]))
        self.assertEqual(frame[16], 0x49)
        self.assertEqual(frame[16], (0x55 - sum(frame[:16])) & 0xFF)

    def test_8bitdo_3c_quadro_dourado(self):
        v1 = bytes.fromhex("66 20 00 00 64 00 00 00 d6 02 4c ad f8 50" + " 00" * 32)
        self.assertEqual(bitdo.crc16_modbus(v1), 11994)
        # Resposta válida montada a partir dos mesmos campos do golden
        payload = bytearray(46)
        payload[0], payload[1], payload[3] = 0x69, 0x20, 57
        crc = bitdo.crc16_modbus(bytes(payload))
        frame = bytearray(64)
        frame[0], frame[1], frame[4], frame[6] = 0x02, 0x05, 0xC0, 46
        frame[8], frame[9] = crc & 0xFF, crc >> 8
        frame[18:18 + 46] = payload
        self.assertEqual(bitdo.parse_8bitdo_3c_answer(bytes(frame)), 57)

    def test_hidpp_resposta_dourada_1004(self):
        def responder(frame):
            if frame[2] == 0x00 and (frame[3] >> 4) == 1:      # ping (protocolo)
                return [bytes([0x11, frame[1], 0x00, frame[3], 0x02, 0x01, 0x01]) + bytes(14)]
            if frame[2] == 0x00 and (frame[3] >> 4) == 0 and frame[4:6] == b"\x10\x04":
                return [bytes([0x11, frame[1], 0x00, frame[3], 0x01]) + bytes(15)]   # feature index 1
            if frame[2] == 0x00 and (frame[3] >> 4) == 1:
                return [bytes([0x11, frame[1], 0x00, frame[3], 0x02, 0x01, 0x01]) + bytes(14)]
            if frame[2] == 0x01 and (frame[3] >> 4) == 0:
                return [bytes([0x11, frame[1], 0x01, frame[3], 0x00, 0x02, 0x00, 0x00]) + bytes(12)]
            if frame[2] == 0x01 and (frame[3] >> 4) == 1:
                return [bytes([0x11, frame[1], 0x01, frame[3], 82, 4, 0, 0]) + bytes(12)]
            return [bytes([0x11, frame[1], 0xFF, frame[3], 0x02]) + bytes(14)]

        dev = FakeTransport(responder)
        hidpp.LAST_BATTERY_SOURCE = None
        self.assertEqual(hidpp.read_battery(dev, 1, {}), (82, False))
        self.assertEqual(hidpp.LAST_BATTERY_SOURCE, "1004")
        self.assertEqual(dev.sent[0][:4], bytes([0x11, 0x01, 0x00, 0x1A]))   # ping (função 1)
        self.assertEqual(dev.sent[1], bytes([0x11, 0x01, 0x00, 0x0A, 0x10, 0x04]) + bytes(14))

    def test_transporte_simulado_ping_falha(self):
        dev = FakeTransport(lambda frame: [])
        hidpp.LAST_BATTERY_SOURCE = None
        self.assertIsNone(hidpp.read_battery(dev, 2, {}))
        self.assertIsNone(hidpp.LAST_BATTERY_SOURCE)

    def test_roundtrip_fake_transport_hyperx(self):
        # Resposta NGENUITY: 51 02 <nível> <estado>
        dev = FakeTransport(lambda frame: [b"\x53\x01\x01\x00", b"\x51\x02\x37\x01" + bytes(16)])
        info = {"vendor_id": 0x03F0, "product_id": 0x08BE, "usage_page": 0xFF13,
                "usage": 0xFF00, "interface_number": 2, "path": b"x"}
        orig = hyperx._hyperx_open
        hyperx._hyperx_mode = None
        hyperx._hyperx_open = lambda i: (dev, {"in": {0: 64}, "out": {0: 64}})
        try:
            self.assertEqual(hyperx._hx_ngenuity([info], 0x03F0, 0x08BE, "Alpha",
                                                 0xFF13, 0xFF00, 0xFF00), (55, True))
        finally:
            hyperx._hyperx_open = orig


if __name__ == "__main__":
    unittest.main(verbosity=2)
