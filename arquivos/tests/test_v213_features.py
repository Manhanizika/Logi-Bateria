# -*- coding: utf-8 -*-
"""Testes da v2.13: serializa��o do hidapi e assinaturas HIDP."""
import ctypes
import os
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_8bitdo as bitdo
import logi_compat as compat
import logi_core as core
import logi_extra as extra
import logi_hid
import logi_hidpp as hidpp
import logi_hidstd as hidstd
import logi_hyperx as hyperx
import logi_mice as mice
import logi_ui as ui


class _Concorrencia:
    """Mede quantas chamadas nativas ficam ativas ao mesmo tempo."""

    def __init__(self):
        self.lock = threading.Lock()
        self.ativos = 0
        self.maximo = 0
        self.chamadas = 0

    def entrar(self):
        with self.lock:
            self.ativos += 1
            self.chamadas += 1
            if self.ativos > self.maximo:
                self.maximo = self.ativos

    def sair(self):
        with self.lock:
            self.ativos -= 1


class SerializacaoHidV213Test(unittest.TestCase):
    def test_enumeracoes_concorrentes_sao_serializadas(self):
        estado = _Concorrencia()

        class FakeHid:
            def enumerate(self, vendor_id=0, product_id=0):
                estado.entrar()
                try:
                    time.sleep(0.004)
                    return [{"vendor_id": vendor_id, "product_id": product_id}]
                finally:
                    estado.sair()

        def worker(i):
            for _ in range(8):
                logi_hid.enumerate(0x1000 + i, 0)

        with mock.patch.object(logi_hid, "_hid", FakeHid()):
            threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        self.assertEqual(estado.chamadas, 48)
        self.assertEqual(estado.maximo, 1)

    def test_abertura_e_enumeracao_usam_o_mesmo_lock(self):
        estado = _Concorrencia()

        class FakeDev:
            def __init__(self):
                self.fechado = False
                self.valores = ["ok", [1, 2, 3]]

            def open_path(self, path):
                estado.entrar()
                try:
                    time.sleep(0.004)
                    self.path = path
                finally:
                    estado.sair()

            def read(self, size, timeout_ms=0):
                return [size, timeout_ms]

            def write(self, data):
                return len(data)

            def error(self):
                return "ok"

            def close(self):
                self.fechado = True

        class FakeHid:
            def enumerate(self, vendor_id=0, product_id=0):
                estado.entrar()
                try:
                    time.sleep(0.004)
                    return []
                finally:
                    estado.sair()

            def device(self):
                return FakeDev()

        resultados = []

        def worker(i):
            try:
                if i % 2:
                    logi_hid.enumerate(i, 0)
                    resultados.append(("enum", i))
                else:
                    dev = logi_hid.device()
                    dev.open_path(b"path")
                    resultados.append(("dev", dev.read(64, 25), dev.write(b"abc")))
                    dev.close()
            except Exception as e:                       # aparece na falha do teste
                resultados.append(("erro", repr(e)))

        with mock.patch.object(logi_hid, "_hid", FakeHid()):
            threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        self.assertEqual(estado.chamadas, 6)
        self.assertEqual(estado.maximo, 1)
        self.assertIn(("dev", [64, 25], 3), resultados)
        self.assertFalse([r for r in resultados if r[0] == "erro"], resultados)

    def test_device_encaminha_metodos_e_fecha(self):
        class FakeDev:
            def __init__(self):
                self.fechado = False

            def open_path(self, path):
                self.path = path

            def get_feature_report(self, report_id, size):
                return [report_id, size]

            def close(self):
                self.fechado = True

        criados = []

        class FakeHid:
            def device(self):
                dev = FakeDev()
                criados.append(dev)
                return dev

        with mock.patch.object(logi_hid, "_hid", FakeHid()):
            dev = logi_hid.device()
            dev.open_path(b"abc")
            with self.assertRaises(RuntimeError):
                dev.open_path(b"outro")
            self.assertEqual(dev.get_feature_report(0x08, 17), [0x08, 17])
            dev.close()
            dev.close()
            with self.assertRaises(AttributeError):
                _ = dev.write
        self.assertTrue(criados[0].fechado)
        self.assertEqual(criados[0].path, b"abc")

    def test_modulos_do_app_usam_o_wrapper(self):
        for mod in (bitdo, compat, extra, hidpp, hidstd, hyperx, mice, ui):
            self.assertIs(mod.hid, logi_hid, mod.__name__)

    @unittest.skipUnless(core.IS_WIN, "HIDP nativo somente no Windows")
    def test_assinatura_dos_caps_usa_ushort(self):
        h, _ = hidstd._hid_native()
        for fn in (h.HidP_GetValueCaps, h.HidP_GetButtonCaps):
            self.assertIs(fn.argtypes[2]._type_, ctypes.c_ushort)


if __name__ == "__main__":
    unittest.main()
