# -*- coding: utf-8 -*-
"""Testes lógicos (sem hardware) do Logi Bateria (v2.7+).

Executar:  python -m unittest discover -s tests -v   ou   executar_testes.bat
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_bateria as lb
import logi_hidpp as hidpp
import logi_ble as ble
import logi_hyperx as hyperx
import logi_8bitdo as bitdo
import logi_mice as mice
import logi_hidstd as hidstd

def _run_all():
    SW = lb.SW_ID


    class FakeDev:
        """Simula um receptor/device HID++ 2.0 com recursos e respostas configuráveis."""

        def __init__(self, features, answers):
            self.features = features              # feature_id -> index
            self.answers = answers                # (index, fn) -> bytes (params)
            self.pending = []
            self.pong = True

        def write(self, pkt):
            pkt = bytes(pkt)
            assert pkt[0] == 0x11
            idx, feat, fn = pkt[1], pkt[2], pkt[3] >> 4
            expected = pkt[3]
            if feat == 0 and fn == 0:
                fid = (pkt[4] << 8) | pkt[5]
                fi = self.features.get(fid, 0)
                self.pending.append(bytes([0x11, idx, 0x00, expected, fi, 0, 0]) + bytes(15))
                return len(pkt)
            if feat == 0 and fn == 1:
                if self.pong:
                    self.pending.append(bytes([0x11, idx, 0x00, expected, 0x02, 0x01, 0x01]) + bytes(14))
                return len(pkt)
            ans = self.answers.get((feat, fn))
            if ans is None:
                self.pending.append(bytes([0x11, idx, 0xFF, 0x00, 0x8F, expected, 0x02]) + bytes(13))
            else:
                self.pending.append(bytes([0x11, idx, feat, expected]) + ans + bytes(16 - len(ans)))
            return len(pkt)

        def read(self, size, timeout_ms=0):
            if self.pending:
                return self.pending.pop(0)
            return []


    def mk(features, answers, pong=True):
        d = FakeDev(features, answers)
        d.pong = pong
        return d


    def run(name, features, answers, expect, pong=True):
        d = mk(features, answers, pong)
        hidpp.LAST_BATTERY_SOURCE = None
        hidpp.LAST_BATTERY_APPROX = False
        got = lb.read_battery(d, 1, {})
        ok = got == expect[0] and hidpp.LAST_BATTERY_SOURCE == expect[1] and hidpp.LAST_BATTERY_APPROX == expect[2]
        print(("OK  " if ok else "FAIL"), name, "->", got, hidpp.LAST_BATTERY_SOURCE, hidpp.LAST_BATTERY_APPROX,
              "" if ok else f"(esperado {expect})")
        return ok


    fails = 0
    # 0x1004: capabilities byte1 bit1 = tem percentual
    caps_pct = b"\x00\x02\x00\x00"
    caps_nopct = b"\x0f\x00\x00\x00"
    FEAT = {0x1004: 1}
    A = {(1, 0): caps_pct}

    fails += not run("1004 status1 soc80 pct", FEAT, {**A, (1, 1): bytes([80, 4, 1, 0])}, ((80, True), "1004", False))
    fails += not run("1004 status1 soc0 level4 -> 50 aprox", FEAT, {**A, (1, 1): bytes([0, 4, 1, 0])}, ((50, True), "1004", True))
    fails += not run("1004 status4 soc0 level2 -> 20 aprox", FEAT, {**A, (1, 1): bytes([0, 2, 4, 0])}, ((20, True), "1004", True))
    fails += not run("1004 status3 -> 100 full", FEAT, {**A, (1, 1): bytes([0, 8, 3, 0])}, ((100, False), "1004", False))
    fails += not run("1004 status0 soc0 level0 -> 0", FEAT, {**A, (1, 1): bytes([0, 0, 0, 0])}, ((0, False), "1004", False))
    fails += not run("1004 sem medidor: usa nivel", {0x1004: 1}, {(1, 0): caps_nopct, (1, 1): bytes([77, 4, 0, 0])},
                     ((50, False), "1004", True))
    fails += not run("1004 status5 (erro) -> sem carga, nivel vale", FEAT, {**A, (1, 1): bytes([50, 4, 5, 0])}, ((50, False), "1004", False))
    fails += not run("1004 status7 soc0 level1 -> 5 aprox sem carga", FEAT, {**A, (1, 1): bytes([0, 1, 7, 0])}, ((5, False), "1004", True))
    # 0x1000
    F0 = {0x1000: 1}
    fails += not run("1000 status1 level0 -> pendente None/True", F0, {(1, 0): bytes([0, 0, 1])}, ((None, True), "1000", True))
    fails += not run("1000 status3 level0 -> 100/False", F0, {(1, 0): bytes([0, 0, 3])}, ((100, False), "1000", False))
    fails += not run("1000 status4 level45 -> 45/True", F0, {(1, 0): bytes([45, 0, 4])}, ((45, True), "1000", False))
    fails += not run("1000 status0 level0 -> 0/False", F0, {(1, 0): bytes([0, 0, 0])}, ((0, False), "1000", False))
    fails += not run("1000 status0 level30 -> 30/False", F0, {(1, 0): bytes([30, 0, 0])}, ((30, False), "1000", False))
    fails += not run("1000 status6 level30 -> nivel vale, sem carga", F0, {(1, 0): bytes([30, 0, 6])}, ((30, False), "1000", False))
    # 0x1001
    F1 = {0x1001: 1}


    def mv1(mv, flags):
        return bytes([mv >> 8, mv & 0xFF, flags])


    fails += not run("1001 3900mV ext st0 -> carga", F1, {(1, 0): mv1(3900, 0x80)}, ((66, True), "1001", True))
    fails += not run("1001 4200mV ext st1 -> 100 full", F1, {(1, 0): mv1(4200, 0x81)}, ((100, False), "1001", True))
    fails += not run("1001 3900mV ext st2 -> nao carrega", F1, {(1, 0): mv1(3900, 0x82)}, ((66, False), "1001", True))
    fails += not run("1001 3900mV ext st3 -> desconhecido", F1, {(1, 0): mv1(3900, 0x83)}, ((66, False), "1001", True))
    fails += not run("1001 3900mV sem ext -> descarrega", F1, {(1, 0): mv1(3900, 0x00)}, ((66, False), "1001", True))
    fails += not run("1001 100mV -> rejeita", F1, {(1, 0): mv1(100, 0x80)}, (None, None, False))
    # 0x1F20 (curva propria: 3800 mV -> 80%? curva[20]=3820, curva[21]=3812...)
    F2 = {0x1F20: 1}
    exp_3800 = 100 - next(i for i, v in enumerate(lb.ADC_VOLTAGE_CURVE) if 3800 >= v)
    fails += not run("1F20 3800mV flags03 -> carga", F2, {(1, 0): mv1(3800, 0x03)}, ((exp_3800, True), "1f20", True))
    fails += not run("1F20 3800mV flags07 -> cheio, sem animar", F2, {(1, 0): mv1(3800, 0x07)}, ((exp_3800, False), "1f20", True))
    fails += not run("1F20 3800mV flags01 -> descarrega", F2, {(1, 0): mv1(3800, 0x01)}, ((exp_3800, False), "1f20", True))
    fails += not run("1F20 3800mV flags0F -> desconhecido", F2, {(1, 0): mv1(3800, 0x0F)}, (None, None, False))
    fails += not run("1F20 100mV flags03 -> rejeita", F2, {(1, 0): mv1(100, 0x03)}, (None, None, False))
    # ping falha (slot vazio)
    fails += not run("ping falha -> None", FEAT, {**A, (1, 1): bytes([80, 4, 1, 0])}, (None, None, False), pong=False)
    # prioridade 1004 sobre 1000/1001
    fails += not run("1004 pct vence 1000/1001", {0x1004: 1, 0x1000: 2, 0x1001: 3},
                     {(1, 0): caps_pct, (1, 1): bytes([60, 4, 0, 0]), (2, 0): bytes([70, 0, 0]), (3, 0): mv1(4000, 0x80)},
                     ((60, False), "1004", False))
    # 1000 pendente + 1001 tensao: usa tensao (aprox) e charging do 1001
    fails += not run("1000 pendente + 1001 tensao", {0x1000: 1, 0x1001: 2},
                     {(1, 0): bytes([0, 0, 1]), (2, 0): mv1(3900, 0x80)}, ((66, True), "1001", True))

    # _hold_reading
    hidpp._LAST_KNOWN_PCT.clear()
    assert hidpp._hold_reading("X", 30, False, False) == (30, False)
    assert hidpp._hold_reading("X", 50, True, True) == (30, False), "deve manter o % real anterior"
    assert hidpp._hold_reading("X", None, True, True) == (30, False), "deve manter o % real anterior (None)"
    assert hidpp._hold_reading("X", 0, False, False) == (0, False)
    assert hidpp._hold_reading("Y", 50, True, True) == (50, True)   # sem leitura real anterior: usa o aproximado
    assert hidpp._hold_reading("Y", None, True, True) == (50, True)
    assert hidpp._hold_reading("X", None, True, True) == (0, False)
    assert hidpp._hold_reading("X", 50, False, True) == (50, True)    # fora da carga mostra o aproximado...
    assert hidpp._hold_reading("X", 50, True, True) == (0, False)     # ...e guarda o real para a carga
    assert hidpp._hold_reading("X", 80, False, False) == (80, False)

    # hidpp10_battery
    def fake_req10(answers):
        def req(short_dev, long_dev, idx, sub, register, params=(0, 0, 0), timeout=0.5):
            return answers.get(register)
        return req


    orig_req10 = hidpp._request10
    try:
        hidpp._request10 = fake_req10({0x0D: bytes([75, 0, 0x50]) + bytes(10)})
        r = lb.hidpp10_battery(None, None, 1)
        print("hidpp10 0D 0x50:", r, "OK" if r == (75, True, False, 0x0D) else "FAIL")
        fails += r != (75, True, False, 0x0D)
        hidpp._request10 = fake_req10({0x0D: bytes([100, 0, 0x90]) + bytes(10)})
        r = lb.hidpp10_battery(None, None, 1)
        print("hidpp10 0D 0x90:", r, "OK" if r == (100, False, False, 0x0D) else "FAIL")
        fails += r != (100, False, False, 0x0D)
        hidpp._request10 = fake_req10({0x0D: bytes([75, 0, 0x30]) + bytes(10)})
        r = lb.hidpp10_battery(None, None, 1)
        print("hidpp10 0D 0x30:", r, "OK" if r == (75, False, False, 0x0D) else "FAIL")
        fails += r != (75, False, False, 0x0D)
        hidpp._request10 = fake_req10({0x0D: bytes([75, 0, 0xC0]) + bytes(10), 0x07: bytes([5, 0x24]) + bytes(10)})
        r = lb.hidpp10_battery(None, None, 1)
        print("hidpp10 0D erro -> 07 carga:", r, "OK" if r == (50, True, True, 0x07) else "FAIL")
        fails += r != (50, True, True, 0x07)
        hidpp._request10 = fake_req10({0x07: bytes([7, 0x22]) + bytes(10)})
        r = lb.hidpp10_battery(None, None, 1)
        print("hidpp10 07 cheio:", r, "OK" if r == (100, False, False, 0x07) else "FAIL")
        fails += r != (100, False, False, 0x07)
    finally:
        hidpp._request10 = orig_req10

    # parse_headset_battery (G325)
    base = bytearray(64)
    base[0], base[1], base[2] = 0x50, 0x23, 0x0B
    base[3:7] = bytes([0x00, 0x03, 0x10, 0x00])
    base[8], base[9], base[10] = 0x00, 0x07, 0x0A
    base[12], base[13] = 70, 0x00
    assert lb.parse_headset_battery(bytes(base)) == (70, False)
    base[13] = 0x02
    assert lb.parse_headset_battery(bytes(base)) == (70, True)
    base[13] = 0x01
    assert lb.parse_headset_battery(bytes(base)) == (70, False)
    base[12] = 101
    assert lb.parse_headset_battery(bytes(base)) is None
    print("G325 parse: OK")

    # Attack Shark
    assert lb.parse_attackshark_report(b"\x03\x07\x40\x01\x5c") == (0x07, 1, 92)
    assert lb.parse_attackshark_report(b"\x03\x10\x40\x01\x0a") == (0x10, 1, 100)
    assert lb.parse_attackshark_report(b"\x03\x10\x50\x00\x04") is None      # ACK do X6: ignora
    assert lb.parse_attackshark_report(b"\x03\x07\x40\x03\x00") == (0x07, 3, 0)
    assert lb.parse_attackshark_report(b"\x03\x4d\x41\x02\x64") == (0x4D, 2, 100)
    assert lb.attackshark_reading(3, 45, 60) == (45, True)
    assert lb.attackshark_reading(3, 0, 60) == (60, True)
    assert lb.attackshark_reading(3, 0, None) is None
    assert lb.attackshark_reading(2, 98, 60) == (100, False)
    assert lb.attackshark_reading(1, 0, None) == (0, False)
    assert lb.attackshark_reading(0, 0, None) is None
    print("Attack Shark: OK")

    # Compx
    okf = lb.compx_query_frame()
    r = bytearray(17)
    r[0], r[1], r[2], r[5] = 0x08, 0x04, 0, 2
    r[6], r[7], r[8], r[9] = 55, 0, 0x0F, 0x3C
    r[16] = (0x55 - sum(r[:16])) & 0xFF
    assert lb.parse_compx_response(bytes(r)) == (55, False, 3900)
    r[6], r[7] = 95, 1
    r[16] = (0x55 - sum(r[:16])) & 0xFF
    assert lb.parse_compx_response(bytes(r)) == (95, True, 3900)
    assert lb.parse_compx_response(bytes(r), tenths=True) is None or lb.parse_compx_response(bytes(r), tenths=True)[0] == 100
    r[6] = 10
    r[16] = (0x55 - sum(r[:16])) & 0xFF
    assert lb.parse_compx_response(bytes(r), tenths=True) == (100, True, 3900)
    r[5] = r[6] = r[7] = 0
    r[16] = (0x55 - sum(r[:16])) & 0xFF
    assert lb.parse_compx_response(bytes(r)) == "asleep"
    legacy = bytes([0x04, 0, 0, 0, 0, 0x37, 0x01, 0, 0, 0])
    assert lb.parse_compx_response(legacy) == (55, True, None)
    legacy2 = bytes([0x04, 0, 0, 0, 0x2a, 0x00, 0, 0, 0])
    assert lb.parse_compx_response(legacy2) == (42, False, None)
    print("Compx: OK")

    # Darmoshark
    d = bytearray(21); d[0], d[1], d[2], d[11] = 0x51, 0x06, 1, 82
    assert lb.parse_darmoshark_response(bytes(d)) == 82
    d[2] = 0
    assert lb.parse_darmoshark_response(bytes(d)) is None
    d[2], d[11] = 1, 0
    assert lb.parse_darmoshark_response(bytes(d)) == "asleep"
    d[11] = 101
    assert lb.parse_darmoshark_response(bytes(d)) is None
    print("Darmoshark: OK")

    # ---- v2.6: 8BitDo, QCY/BLE, WGI, HyperX, HID padrão ----
    # 8BitDo D-input
    d = bytearray(34); d[0] = 0x01; d[14] = 92
    assert lb.parse_8bitdo_dinput(bytes(d)) == (92, False)
    d[14] = 0x80 | 47
    assert lb.parse_8bitdo_dinput(bytes(d)) == (47, True)
    d[14] = 0; assert lb.parse_8bitdo_dinput(bytes(d)) is None
    d[14] = 101; assert lb.parse_8bitdo_dinput(bytes(d)) is None
    d[14] = 50; d[0] = 0x02; assert lb.parse_8bitdo_dinput(bytes(d)) is None
    d[0] = 0x04; assert lb.parse_8bitdo_dinput(bytes(d)) == (50, False)
    assert lb.parse_8bitdo_dinput(bytes(d[:14])) is None
    # Resposta do receptor Ultimate 2 (XInput)
    a = bytearray(64); a[:6] = b"\x02\x04\x04\x00\x21\x01"; a[18] = 73
    assert lb.parse_8bitdo_dongle_answer(bytes(a)) == 73
    a[18] = 0; assert lb.parse_8bitdo_dongle_answer(bytes(a)) is None
    a[18] = 101; assert lb.parse_8bitdo_dongle_answer(bytes(a)) is None
    a[18] = 50; a[5] = 0; assert lb.parse_8bitdo_dongle_answer(bytes(a)) is None
    print("8BitDo: OK")

    # QCY e GATT BLE
    q = ble._parse_qcy("5a5f1e")
    assert q == [("esquerdo", 90, False), ("direito", 95, False), ("estojo", 30, False)]
    assert ble._parse_qcy("8000d5") == [("esquerdo", 0, True), ("estojo", 85, True)]
    assert ble._parse_qcy("000000") == []
    assert ble._parse_qcy("00002a") == [("estojo", 42, False)]
    assert ble._parse_qcy("ff") == [("esquerdo", 100, True)]       # 0x7f=127 limitado a 100; bit 7 = carga
    assert ble._parse_qcy("xyz") == []
    p = ble._parse_ble_payload({"bs": "5f", "qcy": "5a5f1e"})
    assert p["bs"] == 95 and len(p["qcy"]) == 3
    assert ble._parse_ble_payload({"bs": "ff", "qcy": None}) == {"bs": None, "qcy": []}
    # Agrupamento PnP: uma linha por endereço, nome raiz preferido, carga 0/1
    rows = [
        {"id": "BTHENUM\\DEV_AABBCCDDEEFF\\7&1", "name": "Headphones (WH-CH720N)", "battery": 80, "charging": 1},
        {"id": "BTHENUM\\DEV_AABBCCDDEEFF", "name": "WH-CH720N", "battery": 70, "charging": 0},
        {"id": "BTHLE\\DEV_AABBCCDDEEFF\\8&2", "name": "service", "battery": None, "charging": None},
        {"id": "BTHLE\\DEV_112233445566", "name": "QCY MeloBuds", "battery": None, "charging": None},
    ]
    g = ble._bt_groups(rows)
    assert set(g) == {"AABBCCDDEEFF", "112233445566"}
    assert g["AABBCCDDEEFF"]["name"] == "WH-CH720N" and g["AABBCCDDEEFF"]["battery"] == 80
    assert g["AABBCCDDEEFF"]["charging"] is True and g["AABBCCDDEEFF"]["le"] and g["AABBCCDDEEFF"]["classic"]
    assert g["112233445566"]["le"] and not g["112233445566"]["classic"]
    print("QCY/BLE: OK")

    # WGI: percentual por mWh e rejeição do placeholder 1000/1000
    orig_wgi = ble._wgi_raw
    ble._wgi_raw = lambda: [
        {"name": "Controle bom", "remain": 75, "full": 100, "status": "Charging", "vid": 1, "pid": 2},
        {"name": "Placeholder", "remain": 1000, "full": 1000, "status": "Discharging", "vid": 1, "pid": 3},
        {"name": "Impossível", "remain": 900, "full": 100, "status": "Discharging", "vid": 1, "pid": 4},
        {"name": "Sem total", "remain": 50, "full": 0, "status": "Idle", "vid": 1, "pid": 5},
    ]
    try:
        w = ble._wgi_readings()
        assert len(w) == 1 and w[0]["name"] == "Controle bom" and w[0]["pct"] == 75 and w[0]["charging"]
        # Um XInput + um WGI = usa o WGI exato
        orig_xi, orig_w = ble._xinput_slots, ble._wgi_readings
        ble._xinput_slots = lambda: [(2, 60)]
        ble._wgi_readings = lambda: [{"name": "Xbox Wireless Controller", "pct": 73, "charging": False, "vid": 0x45e, "pid": 0xb13}]
        try:
            r = lb.scan_xinput(); assert r == {"Xbox Wireless Controller": (73, False)}, r
            # Dois XInput + um WGI = fallback aproximado, sem misturar
            ble._xinput_slots = lambda: [(1, 25), (2, 60)]
            r = lb.scan_xinput(); assert r == {"Controle 1": (25, False), "Controle 2": (60, False)}, r
            assert "Controle 1" in lb.APPROX_NAMES
        finally:
            ble._xinput_slots, ble._wgi_readings = orig_xi, orig_w
    finally:
        ble._wgi_raw = orig_wgi
    print("WGI/XInput: OK")

    # HyperX: curva do Cloud Core e parsers auxiliares
    assert hyperx._hyperx_core_percent(3970) == 100
    assert hyperx._hyperx_core_percent(3850) == 70
    assert hyperx._hyperx_core_percent(3859) == 70       # ainda abaixo de 3860
    assert hyperx._hyperx_core_percent(3860) == 75
    assert hyperx._hyperx_core_percent(3300) == 5
    # _hid_scale: faixa lógica e exceção Apple 0-255
    cap = hidstd._HIDP_VALUE_CAPS(); cap.LogicalMin, cap.LogicalMax = 0, 200
    assert hidstd._hid_scale(100, cap, 0x1234) == 50
    assert hidstd._hid_scale(201, cap, 0x1234) is None
    cap.LogicalMin, cap.LogicalMax = 0, 255
    assert hidstd._hid_scale(87, cap, 0x05AC) == 87
    assert hidstd._hid_scale(87, cap, 0x1234) == 34
    cap.LogicalMin, cap.LogicalMax = 0, 0
    assert hidstd._hid_scale(80, cap, 0x1234) == 80 and hidstd._hid_scale(101, cap, 0x1234) is None
    assert hidstd._hid_layout_ok() if lb.IS_WIN else True
    print("HyperX/HID padrão: OK")

    # HyperX: trocas completas com dispositivos HID simulados
    class FakeHxDev:
        def __init__(self, answers=None, feature_answers=None, descriptor=b""):
            self.answers = list(answers or [])
            self.feature_answers = list(feature_answers or [])
            self.descriptor = descriptor
            self.sent = False
            self.closed = False
        def write(self, frame):
            self.sent = True
            return len(frame)
        def send_feature_report(self, frame):
            self.sent = True
            return len(frame)
        def read(self, size, timeout=0):
            if timeout <= 25:            # drenagem/leitura curta: nada pendente na simulação
                return []
            if not self.sent or not self.answers:
                return []
            return self.answers.pop(0)
        def get_feature_report(self, rid, size):
            if not self.sent or not self.feature_answers:
                return b""
            return self.feature_answers.pop(0)
        def get_report_descriptor(self):
            return self.descriptor
        def close(self):
            self.closed = True

    orig_open = hyperx._hyperx_open
    try:
        # NGENUITY universal (Alpha 2 / Haste 2 / Haste 2 S)
        hyperx._hyperx_mode = None
        dev = FakeHxDev([b"\x53\x01\x01\x00", b"\x51\x02\x37\x01" + bytes(16)])
        hyperx._hyperx_open = lambda info, d=dev: (d, {"in": {0: 64}, "out": {0: 64}})
        info = {"vendor_id": 0x03F0, "product_id": 0x08BE, "usage_page": 0xFF13, "usage": 0xFF00,
                "interface_number": 2, "path": b"x"}
        assert hyperx._hx_ngenuity([info], 0x03F0, 0x08BE, "Alpha", 0xFF13, 0xFF00, 0xFF00) == (55, True)
        # estado 2 (cheio no carregador) também conta como carregando; estado 3 (erro) não
        hyperx._hyperx_mode = None
        dev = FakeHxDev([b"\x53\x01\x01\x00", b"\x51\x02\x64\x02" + bytes(16)])
        hyperx._hyperx_open = lambda info, d=dev: (d, {"in": {0: 64}, "out": {0: 64}})
        assert hyperx._hx_ngenuity([info], 0x03F0, 0x08BE, "Alpha", 0xFF13, 0xFF00, 0xFF00) == (100, True)
        hyperx._hyperx_mode = None
        dev = FakeHxDev([b"\x53\x01\x01\x00", b"\x51\x02\x2f\x03" + bytes(16)])
        hyperx._hyperx_open = lambda info, d=dev: (d, {"in": {0: 64}, "out": {0: 64}})
        assert hyperx._hx_ngenuity([info], 0x03F0, 0x08BE, "Alpha", 0xFF13, 0xFF00, 0xFF00) == (47, False)
        # Cloud Alpha 2: carga = bit 7 do byte 6 (independe do byte 3 de estado)
        hyperx._hyperx_mode = None
        dev = FakeHxDev([b"\x53\x01\x01\x00", b"\x51\x02\x37\x00\x00\x00\x80" + bytes(9)])
        hyperx._hyperx_open = lambda info, d=dev: (d, {"in": {0: 64}, "out": {0: 64}})
        assert hyperx._hx_ngenuity([info], 0x03F0, 0x08BE, "Alpha", 0xFF13, 0xFF00, 0xFF00, charge="bit6") == (55, True)
        hyperx._hyperx_mode = None
        dev = FakeHxDev([b"\x53\x01\x01\x00", b"\x51\x02\x37\x01\x00\x00\x00" + bytes(9)])
        hyperx._hyperx_open = lambda info, d=dev: (d, {"in": {0: 64}, "out": {0: 64}})
        assert hyperx._hx_ngenuity([info], 0x03F0, 0x08BE, "Alpha", 0xFF13, 0xFF00, 0xFF00, charge="bit6") == (55, False)

        # Família 66 (Cloud III Wireless / Cloud II Core)
        r1 = bytes([0x66, 0x0D, 0x0E, 0xD7, 73]) + bytes(57)  # nível só vale se byte 2/3 != 0
        r1_zeros = bytes([0x66, 0x0D, 0, 0, 73]) + bytes(57)
        dev = FakeHxDev([r1, bytes([0x66, 0x0C, 1]) + bytes(59)])
        hyperx._hyperx_open = lambda info, d=dev: (d, {"in": {}, "out": {0x66: 61}})
        info66 = {"vendor_id": 0x03F0, "product_id": 0x05B7, "usage_page": 0xFF13, "usage": 0x0001,
                  "interface_number": 3, "path": b"x"}
        assert hyperx._hx_family66([info66], 0x03F0, 0x05B7, "CIII") == (73, True)
        # Sem os bytes 2/3 não aceita nível
        hyperx._hyperx_open = lambda info: (FakeHxDev([r1_zeros]), {"in": {}, "out": {0x66: 61}})
        assert hyperx._hx_family66([info66], 0x03F0, 0x05B7, "CIII") is None

        # Cloud II Wireless (06 ff bb)
        c2a = bytes([0x06, 0xFF, 0xBB, 0x02, 0x00, 0, 0, 48]) + bytes(12)
        c2b = bytes([0x06, 0xFF, 0xBB, 0x03, 0x02]) + bytes(14)
        dev = FakeHxDev([c2a, c2b])
        hyperx._hyperx_open = lambda info: (dev, {"in": {}, "out": {0x06: 51}})
        infoc2 = {"vendor_id": 0x03F0, "product_id": 0x0696, "usage_page": 0xFF90, "usage": 0x0303,
                  "interface_number": 0, "path": b"x"}
        assert hyperx._hx_cloud2([infoc2], 0x03F0, 0x0696, "CII") == (48, True)

        # Kingston 0951:1718
        k1 = bytes([0x0B, 0x00, 0xBB, 0x02, 0, 0, 0, 64]) + bytes(20)
        k2 = bytes([0x0B, 0x00, 0xBB, 0x03, 0x01]) + bytes(22)
        dev = FakeHxDev([k1, k2])
        hyperx._hyperx_open = lambda info: (dev, {"in": {}, "out": {0x06: 61}})
        infok = {"vendor_id": 0x0951, "product_id": 0x1718, "usage_page": 0xFF13, "usage": 0x0001,
                 "interface_number": 3, "path": b"x"}
        assert hyperx._hx_kingston([infok], 0x0951, 0x1718, "CIIK") == (64, True)

        # Cloud III S (saída 0C 02 03 01 00 cmd; resposta com cmd no byte 5)
        s1 = bytes([0x0C, 0, 0, 0, 0, 0x06, 86]) + bytes(10)
        s2 = bytes([0x0C, 0, 0, 0, 0, 0x48, 0x01]) + bytes(10)
        dev = FakeHxDev([s1, s2])
        hyperx._hyperx_open = lambda info: (dev, {"in": {0x0C: 64}, "out": {0x0C: 63}})
        infos3 = {"vendor_id": 0x03F0, "product_id": 0x02CC, "usage_page": 0xFF00, "usage": 0x0001,
                  "interface_number": 3, "path": b"x"}
        assert hyperx._hx_cloud3s([infos3], 0x03F0, 0x02CC, "CIIIS") == (86, True)
        # Cloud III S / Cloud Stinger 3 (0x03c6) com a resposta alternativa 0D (01 bateria, 0A carga)
        s1 = bytes([0x0D, 0, 0, 0, 0x01, 68]) + bytes(10)
        s2 = bytes([0x0D, 0, 0, 0, 0x0A, 2]) + bytes(10)
        dev = FakeHxDev([s1, s2])
        hyperx._hyperx_open = lambda info: (dev, {"in": {0x0C: 64}, "out": {0x0C: 63}})
        assert hyperx._hx_cloud3s([dict(infos3, product_id=0x03C6)], 0x03F0, 0x03C6, "Stinger") == (68, True)
        # Estado de carga 0/desconhecido não marca carregando
        dev = FakeHxDev([s1, bytes([0x0D, 0, 0, 0, 0x0A, 0]) + bytes(10)])
        hyperx._hyperx_open = lambda info: (dev, {"in": {0x0C: 64}, "out": {0x0C: 63}})
        assert hyperx._hx_cloud3s([dict(infos3, product_id=0x03C6)], 0x03F0, 0x03C6, "Stinger") == (68, False)

        # Cloud Core Wireless: feature FF 07..., resposta FF 12, tensão LE e estado
        core = bytearray(64); core[0], core[1], core[9] = 0xFF, 0x12, 5; core[11], core[12] = 3860 & 0xFF, 3860 >> 8
        dev = FakeHxDev(feature_answers=[bytes(core)])
        hyperx._hyperx_open = lambda info: (dev, {"in": {}, "out": {}})
        infocore = {"vendor_id": 0x0951, "product_id": 0x173F, "usage_page": 0xFF00, "usage": 0x0001,
                    "interface_number": 3, "path": b"x"}
        hyperx._HYPERX_CORE_HISTORY.clear(); hyperx._HYPERX_CORE_CACHE = (0.0, None)
        assert hyperx._hx_cloud_core([infocore], 0x0951, 0x173F, "Core") == (75, True)
        # Tensão fora de 2500..4500 ou estado desconhecido é rejeitada
        core[11], core[12] = 4501 & 0xFF, 4501 >> 8
        hyperx._HYPERX_CORE_CACHE = (0.0, None)
        hyperx._hyperx_open = lambda info: (FakeHxDev(feature_answers=[bytes(core)]), {"in": {}, "out": {}})
        assert hyperx._hx_cloud_core([infocore], 0x0951, 0x173F, "Core") is None
        hyperx._HYPERX_CORE_CACHE = (0.0, None)

        # Pulsefire Haste original: resposta 51 00 00 03 <nível> <estado> (com ou sem o ID 00 na frente)
        sz = {"in": {0: 64}, "out": {0: 64}}
        h = bytearray(65); h[0], h[1], h[4], h[5], h[6] = 0x00, 0x51, 0x03, 62, 1
        hyperx._hyperx_open = lambda info: (FakeHxDev([bytes(h)]), sz)
        infoh = {"vendor_id": 0x03F0, "product_id": 0x028E, "usage_page": 0xFF00, "usage": 0x0001,
                 "interface_number": 2, "path": b"x"}
        assert hyperx._hx_haste1([infoh], "Haste") == (62, True)
        h[5] = 0
        hyperx._hyperx_open = lambda info: (FakeHxDev([bytes(h)]), sz)
        assert hyperx._hx_haste1([infoh], "Haste") is None
        h2 = bytearray(65); h2[0], h2[3], h2[4], h2[5] = 0x51, 0x03, 75, 2
        hyperx._hyperx_open = lambda info: (FakeHxDev([bytes(h2)]), sz)
        infoh2 = dict(infoh, product_id=0x048E)
        assert hyperx._hx_haste1([infoh2], "Haste") == (75, True)
        # Relatório de saída declarado curto demais: ignora sem abrir (o cabo é tentado antes do receptor)
        opened = []
        hyperx._hyperx_open = lambda info: (opened.append(info["product_id"]), (FakeHxDev([bytes(h2)]), {"in": {}, "out": {0: 32}}))[1]
        assert hyperx._hx_haste1([infoh, infoh2], "Haste") is None and opened == [0x048E, 0x028E]
    finally:
        hyperx._hyperx_open = orig_open
        hyperx._HYPERX_CORE_HISTORY.clear(); hyperx._HYPERX_CORE_CACHE = (0.0, None)
    print("HyperX protocolos: OK")

    # ---- v2.6: refinamentos 8BitDo (relatório esperado, XInput-facing, 3C+, dongle) ----
    # Regras de report ID por PID e conexão
    assert bitdo._8bitdo_expected_report(0x6009, True) == 0x04 and bitdo._8bitdo_expected_report(0x6009, False) == 0x04
    assert bitdo._8bitdo_expected_report(0x6012, True) == 0x01 and bitdo._8bitdo_expected_report(0x6012, False) == 0x01
    assert bitdo._8bitdo_expected_report(0x6006, True) == 0x01 and bitdo._8bitdo_expected_report(0x6006, False) == 0x04
    assert lb.parse_8bitdo_dinput(bytes(d), 0x04, either=False) == (50, False)       # d = report 0x04, 50%
    assert lb.parse_8bitdo_dinput(bytes(d), 0x01, either=False) is None
    assert lb.parse_8bitdo_dinput(bytes(d), 0x01, either=True) == (50, False)
    # Caminho Bluetooth e coleção XInput-facing
    assert bitdo._8bitdo_is_bluetooth({"path": b"\\\\?\\hid#{00001124-0000-1000-8000-00805f9b34fb}_vid&00022dc8_pid&6006#9"})
    assert bitdo._8bitdo_is_bluetooth({"path": b"\\\\?\\hid#vid&00022dc8_pid&6006#9"})
    assert not bitdo._8bitdo_is_bluetooth({"path": b"\\\\?\\hid#vid_2dc8&pid_6006#9"})
    assert bitdo._8bitdo_xinput_facing({"path": b"\\\\?\\hid#vid_2dc8&pid_310a&IG_00#9"})
    assert bitdo._8bitdo_xinput_facing({"path": b"x", "manufacturer_string": "Microsoft"})
    assert not bitdo._8bitdo_xinput_facing({"path": b"\\\\?\\hid#vid_2dc8&pid_6006#9", "manufacturer_string": "8BitDo"})
    assert bitdo._8bitdo_name({"product_id": 0x3106, "product_string": "8BitDo Retro 87"}) == "8BitDo Retro 87"
    assert bitdo._8bitdo_name({"product_id": 0x3106, "product_string": ""}) == "8BitDo controller"
    assert bitdo._8bitdo_name({"product_id": 0x6000, "product_string": "qualquer"}) == "8BitDo SF30 Pro"
    # Ultimate 2: resposta precisa ter mais de 23 bytes
    u2 = bytearray(64); u2[:6] = b"\x02\x04\x04\x00\x21\x01"; u2[18] = 66
    assert lb.parse_8bitdo_dongle_answer(bytes(u2[:23])) is None
    assert lb.parse_8bitdo_dongle_answer(bytes(u2[:24])) == 66
    # Ultimate 3C+: CRC-16/MODBUS (vetores do golden do HaloBattery) e regras do quadro
    v1 = bytes.fromhex("66 20 00 00 64 00 00 00 d6 02 4c ad f8 50" + " 00" * 32)
    v2 = bytes.fromhex("66 20 00 39 64 00 00 00 d6 02 4c ad f8 50" + " 00" * 32)
    assert len(v1) == 46 and lb.crc16_modbus(v1) == 11994 and lb.crc16_modbus(v2) == 1407
    def mk3c(level=57, pad_pid=0x2069, fw=142, resp=0x05, length=46, crc_ok=True, b4=0xC0):
        payload = bytearray(46)
        payload[0], payload[1] = pad_pid & 0xFF, pad_pid >> 8
        payload[3] = level
        payload[4], payload[5] = fw & 0xFF, fw >> 8
        for i in range(6, 46):
            payload[i] = (i * 7) & 0xFF
        crc = lb.crc16_modbus(bytes(payload[:length]))
        if not crc_ok:
            crc ^= 0xFFFF
        frame = bytearray(64)
        frame[0], frame[1], frame[4], frame[6] = 0x02, resp, b4, length
        frame[8], frame[9] = crc & 0xFF, crc >> 8
        frame[18:18 + length] = payload[:length]
        return bytes(frame)
    assert lb.parse_8bitdo_3c_answer(mk3c(57)) == 57
    assert lb.parse_8bitdo_3c_answer(mk3c(57, resp=0x04)) == 57
    assert lb.parse_8bitdo_3c_answer(mk3c(57, resp=0x06)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(57, b4=0xC1)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(57, crc_ok=False)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(57, length=5)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(57, length=47)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(57, length=10)) == 57          # payload menor, mas cobre 18..23
    assert lb.parse_8bitdo_3c_answer(mk3c(57, length=10)[:27]) is None   # leitura curta: len < 18+tamanho
    assert lb.parse_8bitdo_3c_answer(mk3c(57)[:23]) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(0)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(101)) is None
    assert lb.parse_8bitdo_3c_answer(mk3c(57)[:64]) == 57

    # Simulador de hid.device para 8BitDo: roteiro de leituras por path
    class FakeBitdoHid:
        def __init__(self, scripts):
            self.scripts = scripts
            self.opened, self.writes, self.queue, self.path = [], [], [], None
        def enumerate(self, vid=0, pid=0):
            return list(self.info)
        def device(self):
            outer = self
            class Dev:
                def open_path(self, path):
                    outer.opened.append(path)
                    outer.path = path
                    outer.queue = list(outer.scripts.get(path, []))
                def write(self, data):
                    outer.writes.append((outer.path, bytes(data)))
                    return len(data)
                def read(self, size, timeout_ms=0):
                    return outer.queue.pop(0) if outer.queue else []
                def close(self):
                    pass
            return Dev()

    def bitdo_info(pid, page, usage, key, **kw):
        d = {"vendor_id": 0x2DC8, "product_id": pid, "usage_page": page, "usage": usage,
             "interface_number": 0, "product_string": "", "serial_number": "", "path": key}
        d.update(kw)
        return d

    def dinput_report(rid, pct, charging=False, size=34):
        r = bytearray(size); r[0] = rid; r[14] = pct | (0x80 if charging else 0)
        return bytes(r)

    orig_hid = bitdo.hid
    try:
        # (a) PID da BatteryHub sem coleção de gamepad (receptor do Retro 87): ignorado, nada aberto
        fake = FakeBitdoHid({})
        fake.info = [bitdo_info(0x202E, 0x0001, 0x0006, b"kb", product_string="Retro 87 Receiver")]
        bitdo.hid = fake
        assert lb.scan_8bitdo() == {} and fake.opened == [] and fake.writes == []

        # (b) Pro 3 (0x6009) em USB: ignora a interface &IG_ e lê a gamepad normal (report 04)
        fake = FakeBitdoHid({b"ig": [dinput_report(0x04, 90)], b"ok": [dinput_report(0x04, 64)]})
        fake.info = [bitdo_info(0x6009, 0x0001, 0x0005, b"ig",
                                path=b"\\\\?\\hid#vid_2dc8&pid_6009&ig_01#x"),
                     bitdo_info(0x6009, 0x0001, 0x0005, b"ok")]
        bitdo.hid = fake
        res = lb.scan_8bitdo()
        assert res == {"8BitDo Pro 3": (64, False)}, res
        assert fake.opened == [b"ok"], fake.opened          # a interface &IG_ nunca é aberta

        # (c) Pro 3 em Bluetooth: espera report 0x04 (ignora o 0x01 com nível)
        bt = b"\\\\?\\hid#{00001124-0000-1000-8000-00805f9b34fb}_vid&00022dc8_pid&6009#9"
        fake = FakeBitdoHid({bt: [dinput_report(0x01, 88), dinput_report(0x04, 77, True)]})
        fake.info = [bitdo_info(0x6009, 0x0001, 0x0005, bt, path=bt)]
        bitdo.hid = fake
        res = lb.scan_8bitdo()
        assert res == {"8BitDo Pro 3": (77, True)}, res

        # (d) Pro 2 USB: espera 0x04; report 0x01 com nível é ignorado
        fake = FakeBitdoHid({b"u": [dinput_report(0x01, 99), dinput_report(0x04, 55)]})
        fake.info = [bitdo_info(0x6006, 0x0001, 0x0005, b"u", path=b"u")]
        bitdo.hid = fake
        assert lb.scan_8bitdo() == {"8BitDo Pro 2": (55, False)}

        # (e) BatteryHub 0x301B: aceita report 0x01 ou 0x04; nome fixo
        fake = FakeBitdoHid({b"b": [dinput_report(0x04, 81), dinput_report(0x01, 42, True)]})
        fake.info = [bitdo_info(0x301B, 0x0001, 0x0004, b"b", path=b"b")]
        bitdo.hid = fake
        res = lb.scan_8bitdo()
        assert res == {"8BitDo Ultimate 2C Wireless": (81, False)}, res

        # (f) Ultimate 2C 0x310a em XInput (só &IG_): não abre, não consulta, não envia nada
        fake = FakeBitdoHid({})
        fake.info = [bitdo_info(0x310A, 0x0001, 0x0005, b"ig", path=b"\\\\?\\hid#vid_2dc8&pid_310a&ig_00#x"),
                     bitdo_info(0x310A, 0xFF7A, 0x0001, b"vend", path=b"vend")]
        bitdo.hid = fake
        assert lb.scan_8bitdo() == {} and fake.opened == [] and fake.writes == []

        # (g) Receptor do Ultimate 2 (0x310b): info (PID) + consulta; a coleção XInput não é aberta
        info_ans = bytearray(64); info_ans[:6] = b"\x02\x04\x04\x00\x00\x01"; info_ans[22], info_ans[23] = 0x13, 0x60
        pad_ans = bytearray(64); pad_ans[:6] = b"\x02\x04\x04\x00\x21\x01"; pad_ans[18] = 73
        fake = FakeBitdoHid({b"v": [[], bytes(info_ans), [], bytes(pad_ans)]})
        fake.info = [bitdo_info(0x310B, 0xFF7A, 0x0001, b"v", path=b"v"),
                     bitdo_info(0x310B, 0x0001, 0x0005, b"xi", path=b"xi")]
        bitdo.hid = fake
        res = lb.scan_8bitdo()
        assert res == {"8BitDo Ultimate 2": (73, False)}, res
        assert fake.opened == [b"v"] and len(fake.writes) == 2
        assert fake.writes[0][1][:4] == b"\x81\x04\x00\x01" and len(fake.writes[0][1]) == 64
        assert fake.writes[1][1][:7] == b"\x81\x04\x21\x01\x00\x00\x06" and len(fake.writes[1][1]) == 64
        assert bitdo._8BITDO_DONGLE_READ is True
        assert any("6013" in line for line in bitdo._8BITDO_TRACE)

        # (h) Receptor do Ultimate 3C+ (0x2069): só a coleção 0xFFA0:0x0001; CRC válido; escrita 81 85 C0
        fake = FakeBitdoHid({b"c": [[], mk3c(57, pad_pid=0x2069, fw=138)]})
        fake.info = [bitdo_info(0x2069, 0xFFA0, 0x0001, b"c", path=b"c"),
                     bitdo_info(0x2069, 0x0001, 0x0005, b"xi", path=b"xi")]
        bitdo.hid = fake
        res = lb.scan_8bitdo()
        assert res == {"8BitDo Ultimate 3C+": (57, False)}, res
        assert fake.opened == [b"c"] and len(fake.writes) == 1
        assert fake.writes[0][1][:3] == b"\x81\x85\xC0" and len(fake.writes[0][1]) == 64
        assert bitdo._8BITDO_DONGLE_READ is True and any("controle 2069" in s for s in bitdo._8BITDO_TRACE)

        # (i) Ultimate 3C+: CRC inválido / quadro curto → nada (e nunca inventa leitura)
        fake = FakeBitdoHid({b"c": [[], mk3c(57, crc_ok=False), bytearray(mk3c(57)[:20])]})
        fake.info = [bitdo_info(0x2069, 0xFFA0, 0x0001, b"c", path=b"c")]
        bitdo.hid = fake
        assert lb.scan_8bitdo() == {} and bitdo._8BITDO_DONGLE_READ is False

        # (j) bitdo_diagnose lista interfaces, marca &IG_ e mostra o resultado
        fake = FakeBitdoHid({b"d": [dinput_report(0x04, 61)]})
        fake.info = [bitdo_info(0x6009, 0x0001, 0x0005, b"d", path=b"d", product_string="8BitDo Pro 3"),
                     bitdo_info(0x2069, 0x0001, 0x0005, b"ig", path=b"\\\\?\\hid#vid_2dc8&pid_2069&ig_01#x")]
        bitdo.hid = fake
        dl = lb.bitdo_diagnose()
        assert any("[OK] 8BitDo Pro 3: 61%" in s for s in dl), dl
        assert any("voltada ao XInput: nunca aberta" in s for s in dl), dl
        assert any("espera report 0x04" in s for s in dl), dl
    finally:
        bitdo.hid = orig_hid

    # (k) Placeholder WGI do 8BitDo em XInput só é suprimido quando o nível exato foi lido
    orig_xi, orig_wgi_raw, orig_wgi_read = ble._xinput_slots, ble._wgi_raw, ble._wgi_readings
    orig_flag = bitdo._8BITDO_DONGLE_READ
    try:
        ble._xinput_slots = lambda: [(1, 50)]
        ble._wgi_readings = lambda: []
        ble._wgi_raw = lambda: [{"name": "8BitDo Ultimate 2", "vid": 0x2DC8, "pid": 0x310B, "remain": 1000, "full": 1000}]
        bitdo._8BITDO_DONGLE_READ = True
        assert lb.scan_xinput() == {}
        bitdo._8BITDO_DONGLE_READ = False
        assert lb.scan_xinput() == {"Controle 1": (50, False)}
        bitdo._8BITDO_DONGLE_READ = True
        ble._wgi_raw = lambda: [{"name": "8BitDo Ultimate 2C", "vid": 0x2DC8, "pid": 0x310A, "remain": 1000, "full": 1000}]
        assert lb.scan_xinput() == {"Controle 1": (50, False)}       # 0x310a nunca é consultado
    finally:
        ble._xinput_slots, ble._wgi_raw, ble._wgi_readings = orig_xi, orig_wgi_raw, orig_wgi_read
        bitdo._8BITDO_DONGLE_READ = orig_flag
        lb.APPROX_NAMES.discard("Controle 1")
    print("8BitDo refinamentos: OK")

    assert fails == 0, f"{fails} falha(s) lógica(s)"




class LogiBateriaLogicaTest(unittest.TestCase):
    def test_regressao_completa(self):
        """Executa toda a bateria de regressão lógica (protocolos, parsers e simulações)."""
        _run_all()


if __name__ == "__main__":
    unittest.main(verbosity=2)
