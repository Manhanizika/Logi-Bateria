# -*- coding: utf-8 -*-
"""Testes da v2.12: comparação normalizada do início automático."""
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


class AutostartNormalizadoV212Test(unittest.TestCase):
    def test_caixa_e_barras_diferentes_contam_como_ligado(self):
        fake = _FakeWinreg()
        exe = r"C:\Python313\pythonw.exe"
        with mock.patch.dict(sys.modules, {"winreg": fake}), \
                mock.patch.object(ui, "IS_WIN", True), \
                mock.patch.object(ui, "FROZEN", False), \
                mock.patch.object(ui.sys, "executable", exe):
            cmd = ui._autostart_command()
            fake.values[ui.RUN_NAME] = cmd.replace("\\", "/").upper()
            self.assertTrue(ui.autostart_enabled())

    def test_executavel_sem_aspas_no_registro_conta_como_ligado(self):
        fake = _FakeWinreg()
        exe = r"C:\Program Files\Logi Bateria\LogiBateria.exe"
        with mock.patch.dict(sys.modules, {"winreg": fake}), \
                mock.patch.object(ui, "IS_WIN", True), \
                mock.patch.object(ui, "FROZEN", True), \
                mock.patch.object(ui.sys, "executable", exe):
            fake.values[ui.RUN_NAME] = exe
            self.assertTrue(ui.autostart_enabled())

    def test_outro_script_continua_desligado(self):
        fake = _FakeWinreg()
        fake.values[ui.RUN_NAME] = r'"C:\Python313\pythonw.exe" "C:\App\logi_ui.py"'
        with mock.patch.dict(sys.modules, {"winreg": fake}), \
                mock.patch.object(ui, "IS_WIN", True), \
                mock.patch.object(ui, "FROZEN", False), \
                mock.patch.object(ui.sys, "executable", r"C:\Python313\pythonw.exe"):
            self.assertFalse(ui.autostart_enabled())


if __name__ == "__main__":
    unittest.main()
