# -*- coding: utf-8 -*-
"""Testes da v2.11: início automático grava o script principal (logi_bateria.py)."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import logi_ui as ui


class _FakeKey:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeWinreg:
    HKEY_CURRENT_USER = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self):
        self.values = {}

    def OpenKey(self, root, path, *args):
        return _FakeKey()

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, typ, value):
        self.values[name] = value

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class AutostartV211Test(unittest.TestCase):
    def test_comando_aponta_para_logi_bateria_py(self):
        exe = r"C:\Python313\pythonw.exe"
        esperado = os.path.join(os.path.dirname(os.path.abspath(ui.__file__)),
                                "logi_bateria.py")
        with mock.patch.object(ui, "FROZEN", False), \
                mock.patch.object(ui.sys, "executable", exe):
            cmd = ui._autostart_command()
        self.assertIn("logi_bateria.py", cmd)
        self.assertNotIn("logi_ui.py", cmd)
        self.assertEqual(cmd, f'"{exe}" "{esperado}"')

    def test_comando_frozen_usa_o_executavel(self):
        with mock.patch.object(ui, "FROZEN", True), \
                mock.patch.object(ui.sys, "executable", r"C:\Apps\LogiBateria.exe"):
            cmd = ui._autostart_command()
        self.assertEqual(cmd, r'"C:\Apps\LogiBateria.exe"')

    def test_registro_legado_ui_e_corrigido_ao_ativar(self):
        fake = _FakeWinreg()
        fake.values[ui.RUN_NAME] = r'"C:\Python313\pythonw.exe" "C:\App\logi_ui.py"'
        with mock.patch.dict(sys.modules, {"winreg": fake}), \
                mock.patch.object(ui, "IS_WIN", True), \
                mock.patch.object(ui, "FROZEN", False), \
                mock.patch.object(ui.sys, "executable", r"C:\Python313\pythonw.exe"):
            self.assertFalse(ui.autostart_enabled())
            ui.set_autostart(True)
            self.assertTrue(ui.autostart_enabled())
            self.assertIn("logi_bateria.py", fake.values[ui.RUN_NAME])
            self.assertNotIn("logi_ui.py", fake.values[ui.RUN_NAME])
            ui.set_autostart(False)
            self.assertNotIn(ui.RUN_NAME, fake.values)
            self.assertFalse(ui.autostart_enabled())


if __name__ == "__main__":
    unittest.main()
