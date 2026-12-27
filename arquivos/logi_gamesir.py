"""Logi Bateria: controles GameSir (VID 3537) - USB, receptor 2.4 GHz e Bluetooth LE.

Somente leitura: o programa apenas pergunta o nivel de bateria/estado (nunca
altera perfil, luz, firmware ou configuracao; tambem nao pareia nada). Os
protocolos vem de fatos documentados publicamente (BatteryHub / Wireless-Device-
Battery-Monitor, open-battery, GamesirBatteryTray, NovaBatteryReader,
cyclone2-linux) e foram implementados sem hardware de teste; se algum modelo
nao responder como esperado, o ajuste fica isolado no parser/frame
correspondente. Enderecos MAC aparecem sempre mascarados.

Familias atendidas:
  * SAPJoy (pagina 0xFFA0): Tarantula Pro, NovaPro/Super Nova/T4NPro
    (PIDs 100E cabo, 103E receptor compartilhado, 1050 receptor).
  * FF7A (pagina 0xFF7A): Nova/Nova 2/Nova 2 Lite/Nova Lite 2 (1098 receptor,
    100F cabo, 1040 receptor), Nova Vision (1141/10BD) e T3XS (105A/10BE),
    estes com bit 7 = carregando; Cyclone 3 (10ED/10EF) e N3S (10E8/10E9).
  * FF F0 / uso 0040: Cyclone 2 (100B) e G7 Pro / G7 Pro 8K (1022, 6700,
    6701, 10C5, 10C6, 10B8).
  * Bluetooth LE (servico 8650 / caracteristica 865F): Cyclone Pro (dongle
    1015) e G8+ pareado no Windows (GATT Win32, com notificacao e escrita
    somente leitura 01 01).
"""
import hashlib
import re
import threading
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_core import (APPROX_NAMES, KNOWN_KINDS, PROTOCOL_NOTES, mask_mac,
                       register_identity)
from logi_extra import _Dev, _anchor, _await


GAMESIR_VID = 0x3537
GAMESIR_BLE_SERVICE = "00008650-0000-1000-8000-00805f9b34fb"
GAMESIR_BLE_CHAR = "0000865f-0000-1000-8000-00805f9b34fb"
GAMESIR_BLE_SERVICE_SHORT = 0x8650
GAMESIR_BLE_CHAR_SHORT = 0x865F
GAMESIR_BLE_DONGLE_PID = 0x1015
GAMESIR_IDLE_RECEIVER_PID = 0x0575
GAMESIR_HOLD_SECONDS = 6 * 3600

GAMESIR_DIAG = []


def _note(line):
    GAMESIR_DIAG.append("  " + str(line))


# --------------------------------------------------------------------------
# Pedidos (somente leitura)
# --------------------------------------------------------------------------
GAMESIR_SAPJOY_REQUEST = bytes([0x07, 0x03, 0x0A, 0x01]) + bytes(28)   # 32 bytes
GAMESIR_NOVA_REQUEST = bytes([0x00, 0x01, 0x01])                        # 01 01 (ID 0)
GAMESIR_CYCLONE3_REQUEST = bytes([0x00, 0x20, 0x00, 0x04, 0x24])
GAMESIR_FFF0_CYCLONE2_REQUEST = bytes([0x0F, 0x03])
GAMESIR_FFF0_G7_REQUEST = bytes([0x0F, 0xF2])
GAMESIR_BLE_REQUEST = bytes([0x01, 0x01])


# --------------------------------------------------------------------------
# Tabelas de PIDs
# --------------------------------------------------------------------------
# SAPJoy: PID -> origem (o nome vem da product string, com reserva generica).
GAMESIR_SAPJOY = {
    0x100E: "USB cable",
    0x103E: "2.4 GHz receiver",
    0x1050: "2.4 GHz receiver",
}

# FF7A Nova: PID -> (nome fixo, origem, bits 0-6 = % e bit 7 = carregando?)
GAMESIR_NOVA = {
    0x1098: ("GameSir Nova", "2.4 GHz receiver", False),
    0x100F: ("GameSir Nova", "USB cable", False),
    0x1040: ("GameSir Nova", "2.4 GHz receiver", False),
    0x1141: ("GameSir Nova Vision", "USB cable", True),
    0x10BD: ("GameSir Nova Vision", "2.4 GHz receiver", True),
    0x105A: ("GameSir T3XS", "USB cable", True),
    0x10BE: ("GameSir T3XS", "2.4 GHz receiver", True),
}

# FF7A BaseInfo (Cyclone 3 / N3S)
GAMESIR_CYCLONE3 = {
    0x10ED: ("GameSir Cyclone 3", "USB cable"),
    0x10EF: ("GameSir Cyclone 3", "2.4 GHz receiver"),
    0x10E8: ("GameSir N3S", "USB cable"),
    0x10E9: ("GameSir N3S", "2.4 GHz receiver"),
}

# FFF0 / uso 0x0040: PID -> (nome fixo, familia G7?)
GAMESIR_FFF0 = {
    0x100B: ("GameSir Cyclone 2", False),
    0x10C5: ("GameSir G7 Pro 8K", True),
    0x10C6: ("GameSir G7 Pro 8K", True),
    0x10B8: ("GameSir G7 Pro 8K", True),
    0x1022: ("GameSir G7 Pro", True),
    0x6700: ("GameSir G7 Pro", True),
    0x6701: ("GameSir G7 Pro", True),
}

GAMESIR_SAPJOY_PIDS = set(GAMESIR_SAPJOY)
GAMESIR_NOVA_PIDS = set(GAMESIR_NOVA)
GAMESIR_CYCLONE3_PIDS = set(GAMESIR_CYCLONE3)
GAMESIR_FFF0_PIDS = set(GAMESIR_FFF0)
GAMESIR_KNOWN_PIDS = (GAMESIR_SAPJOY_PIDS | GAMESIR_NOVA_PIDS
                      | GAMESIR_CYCLONE3_PIDS | GAMESIR_FFF0_PIDS
                      | {GAMESIR_BLE_DONGLE_PID, GAMESIR_IDLE_RECEIVER_PID})


def gamesir_owns_hid(vid, pid):
    """PIDs GameSir com leitor proprio (o fallback HID padrao nao os consulta)."""
    return vid == GAMESIR_VID and pid in GAMESIR_KNOWN_PIDS


owns_hid = gamesir_owns_hid


# --------------------------------------------------------------------------
# Parsers puros (testaveis sem hardware)
# --------------------------------------------------------------------------
def parse_gamesir_sapjoy(r):
    """Resposta GetDeviceInfo (SAPJoy) -> (pct|None, carregando, mac) ou None.

    Quadro: 06 <len> 0A 01 ... [7..12]=MAC [13]=nivel (0..100, FF=carga) [14]=tipo.
    Acima de 100 (e diferente de FF) o app da GameSir limita a 100.
    """
    b = bytes(r or b"")
    if len(b) < 15 or b[0] != 0x06:
        return None
    if b[2] != 0x0A or b[3] != 0x01:
        return None
    if b[1] < 14 or b[1] + 1 > len(b):
        return None
    mac = b[7:13].hex().upper()
    level = b[13]
    if level == 0xFF:
        return None, True, mac
    return (100 if level > 100 else level), False, mac


def parse_gamesir_nova(r, bit7=False):
    """Resposta do pedido 01 01 (FF7A) -> (pct|None, carregando) ou None."""
    b = bytes(r or b"")
    if len(b) < 19 or b[0] != 0x01:
        return None
    level = b[18]
    if bit7:
        pct = level & 0x7F
        if pct > 100:
            return None
        return pct, bool(level & 0x80)
    if level == 0xFF:
        return None, True
    if level > 100:
        return None
    return level, False


def parse_gamesir_cyclone3(r):
    """Resposta BaseInfo (Cyclone 3 / N3S) -> (pct, carregando) ou None."""
    b = bytes(r or b"")
    if len(b) < 35 or b[0] != 0x20 or b[1] != 0x00 or b[2] != 0x23:
        return None
    if b[21] > 100:
        return None
    return b[21], b[22] == 1


def parse_gamesir_fff0(r, g7=False):
    """Resposta do report 12 (Cyclone 2 / G7 Pro / 8K) -> (pct, carregando) ou None."""
    b = bytes(r or b"")
    if len(b) < 37 or b[0] != 0x12 or b[36] > 100:
        return None
    if g7 and not any(b[1:]):
        return None                                    # receptor ocioso: so zeros
    charging = bool(b[35] & 1) if g7 else b[35] == 1
    return b[36], charging


def parse_gamesir_ble(r):
    """Notificacao base-info (GATT 865F) -> (pct|None, carregando) ou None.

    Aceita 19 bytes, ou 20 quando o firmware prefixa C9. Ultimo byte: 0..100
    ou FF = carregando sem percentual.
    """
    b = bytes(r or b"")
    if len(b) == 20 and b[0] == 0xC9:
        b = b[1:]
    if len(b) != 19:
        return None
    level = b[18]
    if level == 0xFF:
        return None, True
    if level > 100:
        return None
    return level, False


# --------------------------------------------------------------------------
# Auxiliares HID / nomes / retencao do ultimo percentual
# --------------------------------------------------------------------------
_LAST_PCT = {}                   # chave estavel -> (pct, instante)
_LAST_PCT_LOCK = threading.Lock()
_BLE_CACHE = {}                  # chave do pad -> (instante, leitura|None)
_BLE_CACHE_LOCK = threading.Lock()
_BLE_QUERY_LOCK = threading.Lock()

_BLE_OK_TTL = 120.0
_BLE_FAIL_TTL = 60.0


def invalidate_gamesir_cache():
    """Esquece o cache das consultas Bluetooth LE (testar leitura/hotplug)."""
    with _BLE_CACHE_LOCK:
        _BLE_CACHE.clear()


def _hold_pct(key, pct, charging):
    """Mantem o ultimo % conhecido enquanto o controle so informa 'carregando'."""
    now = time.time()
    with _LAST_PCT_LOCK:
        if pct is None:
            prev = _LAST_PCT.get(key)
            if prev is not None and now - prev[1] <= GAMESIR_HOLD_SECONDS:
                return prev[0], charging
            return None, charging
        _LAST_PCT[key] = (pct, now)
        return pct, charging


def _path_text(info):
    path = info.get("path")
    if isinstance(path, bytes):
        return path.decode("utf-8", "ignore")
    return str(path or "")


def _instance(info):
    """Instancia do dispositivo no path (sem numero de colecao nem MAC)."""
    text = _path_text(info)
    parts = text.split("#")
    if len(parts) <= 2:
        return text.lower()
    inst = parts[2].lower()
    end = inst.rfind("&")
    return inst if end < 0 else inst[:end]


def _is_xinput(info):
    """Colecao XInput/IG do controle: nunca abrir (nao e o canal vendor)."""
    if info.get("usage_page") == 0x01:
        return True
    return "&ig_" in _path_text(info).lower()


def _candidates(infos, pid, page=None, usage=None, allow_mi02=False):
    """Uma entrada por instancia fisica entre as colecoes HID do PID."""
    cands = [i for i in infos if i.get("product_id") == pid and not _is_xinput(i)
             and (page is None or i.get("usage_page") == page)
             and (usage is None or i.get("usage") == usage)]
    if not cands and allow_mi02:
        cands = [i for i in infos if i.get("product_id") == pid and not _is_xinput(i)
                 and "mi_02" in _path_text(i).lower()]
    out, seen = [], set()
    for info in cands:
        key = _instance(info) or _path_text(info)
        if key in seen:
            continue
        seen.add(key)
        out.append(info)
    return out


def _exchange(dev, request, accept, timeout, size=65, pad=()):
    """Limpa o buffer, envia o pedido (com padding opcional) e le ate `accept`."""
    try:
        dev.drain(size=size)
    except Exception:
        pass
    if dev.write(request, pad=pad) < 0:
        return None
    return _await(dev, accept, timeout, size=size, drain=False)


def _unique_name(base, used):
    base = str(base or "").strip() or "GameSir controller"
    if base not in used:
        used.add(base)
        return base
    n = 2
    while f"{base} #{n}" in used:
        n += 1
    name = f"{base} #{n}"
    used.add(name)
    return name


def _record(found, used, base, pct, charging, key, proto, pid, info,
            slot="", anchor=None, via=""):
    name = _unique_name(base, used)
    pct, charging = _hold_pct(key, pct, charging)
    found[name] = (pct, charging)
    APPROX_NAMES.discard(name)
    KNOWN_KINDS[name] = "gamepad"
    PROTOCOL_NOTES[name] = proto
    register_identity(name, "gamesir",
                      anchor or _anchor(info, f"gs-{pid:04x}"), slot)
    level = "--" if pct is None else f"{pct}%"
    _note(f"GameSir: [OK] {name}: {level}"
          + (" (carregando)" if charging else "")
          + (f" via {via}" if via else ""))
    return name


def _scan_sapjoy(infos, found, used, seen_macs):
    for pid in (0x100E, 0x103E, 0x1050):
        via = GAMESIR_SAPJOY[pid]
        for info in _candidates(infos, pid, page=0xFFA0):
            dev, got = None, None
            try:
                dev = _Dev(info["path"])
                got = _exchange(dev, GAMESIR_SAPJOY_REQUEST,
                                parse_gamesir_sapjoy, 0.9, size=64,
                                pad=(32,))
            except Exception as e:
                _note(f"GameSir {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is None:
                _note(f"GameSir {pid:04x}: sem resposta ao pedido SAPJoy")
                continue
            pct, charging, mac = got
            concrete = mac not in ("", "0" * 12, "F" * 12)
            if concrete:
                if mac in seen_macs:
                    _note(f"GameSir {pid:04x}: mesmo endereco de outro vinculo; ignorado")
                    continue
                seen_macs.add(mac)
            base = (info.get("product_string") or "").strip() or "GameSir controller"
            key = f"sapjoy:{mac}" if concrete else f"sapjoy:{pid:04x}"
            anchor = f"gs-{mask_mac(mac)}" if concrete else None
            _record(found, used, base, pct, charging, key,
                    "GameSir SAPJoy (FFA0)", pid, info,
                    slot="cabo" if pid == 0x100E else "recv",
                    anchor=anchor, via=f"SAPJoy/{via}")


def _scan_nova(infos, found, used):
    for pid, (base, via, bit7) in GAMESIR_NOVA.items():
        for info in _candidates(infos, pid, page=0xFF7A, allow_mi02=True):
            dev, got = None, None
            try:
                dev = _Dev(info["path"])
                got = _exchange(dev, GAMESIR_NOVA_REQUEST,
                                lambda r, b=bit7: parse_gamesir_nova(r, b),
                                0.8, size=65, pad=(65, 64))
            except Exception as e:
                _note(f"GameSir {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is None:
                _note(f"GameSir {pid:04x}: sem resposta ao pedido 01 01")
                continue
            proto = ("GameSir FF7A (bit 7 = carga)" if bit7
                     else "GameSir FF7A (consulta 01 01)")
            _record(found, used, base, got[0], got[1],
                    key=f"nova:{pid:04x}:{_instance(info)}", proto=proto, pid=pid,
                    info=info, slot="cabo" if "cable" in via else "recv",
                    via=f"FF7A/{via}")


def _scan_cyclone3(infos, found, used):
    for pid, (base, via) in GAMESIR_CYCLONE3.items():
        for info in _candidates(infos, pid, page=0xFF7A, allow_mi02=True):
            dev, got = None, None
            try:
                dev = _Dev(info["path"])
                got = _exchange(dev, GAMESIR_CYCLONE3_REQUEST,
                                parse_gamesir_cyclone3, 0.8, size=65,
                                pad=(65, 64))
            except Exception as e:
                _note(f"GameSir {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is None:
                _note(f"GameSir {pid:04x}: sem resposta BaseInfo")
                continue
            _record(found, used, base, got[0], got[1],
                    key=f"cy3:{pid:04x}:{_instance(info)}",
                    proto="GameSir FF7A (BaseInfo Cyclone 3/N3S)",
                    pid=pid, info=info,
                    slot="cabo" if "cable" in via else "recv",
                    via=f"FF7A BaseInfo/{via}")


def _scan_fff0(infos, found, used):
    for pid, (base, g7) in GAMESIR_FFF0.items():
        for info in _candidates(infos, pid, page=0xFFF0, usage=0x0040):
            dev, got = None, None
            req = GAMESIR_FFF0_G7_REQUEST if g7 else GAMESIR_FFF0_CYCLONE2_REQUEST
            try:
                dev = _Dev(info["path"])
                got = _exchange(dev, req,
                                lambda r, g=g7: parse_gamesir_fff0(r, g),
                                1.5, size=65, pad=(65, 3, 64))
            except Exception as e:
                _note(f"GameSir {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is None:
                _note(f"GameSir {pid:04x}: sem resposta no report 12")
                continue
            _record(found, used, base, got[0], got[1],
                    key=f"fff0:{pid:04x}:{_instance(info)}",
                    proto="GameSir FFF0 (report 12)", pid=pid, info=info,
                    slot="g7" if g7 else "cy2",
                    via=f"FFF0/{'G7' if g7 else 'Cyclone 2'}")


# --------------------------------------------------------------------------
# Bluetooth LE (Cyclone Pro / G8+ pareado): GATT Win32 somente leitura
# --------------------------------------------------------------------------
_GATT_API = None
_GATT_INVALID_HANDLE = None


def _gatt_api():
    """Carrega (uma vez) as estruturas e funcoes Win32 do GATT via ctypes."""
    global _GATT_API, _GATT_INVALID_HANDLE
    if _GATT_API is not None:
        return _GATT_API
    import ctypes
    import uuid
    from ctypes import wintypes
    from types import SimpleNamespace

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        @classmethod
        def from_str(cls, text):
            u = uuid.UUID(text)
            g = cls()
            g.Data1, g.Data2, g.Data3 = u.fields[0], u.fields[1], u.fields[2]
            for i, byte in enumerate(u.bytes[8:]):
                g.Data4[i] = byte
            return g

    class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID),
                    ("Flags", wintypes.DWORD), ("Reserved", ctypes.c_void_p)]

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", GUID),
                    ("DevInst", wintypes.DWORD), ("Reserved", ctypes.c_void_p)]

    class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("DevicePath", ctypes.c_wchar * 1)]

    class DEVPROPKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.ULONG)]

    class BTH_LE_UUID_UNION(ctypes.Union):
        _fields_ = [("ShortUuid", wintypes.WORD), ("LongUuid", GUID)]

    class BTH_LE_UUID(ctypes.Structure):
        _fields_ = [("IsShortUuid", ctypes.c_ubyte), ("Value", BTH_LE_UUID_UNION)]

    class BTH_LE_GATT_SERVICE(ctypes.Structure):
        _fields_ = [("ServiceUuid", BTH_LE_UUID), ("AttributeHandle", wintypes.USHORT)]

    class BTH_LE_GATT_CHARACTERISTIC(ctypes.Structure):
        _fields_ = [
            ("ServiceHandle", wintypes.USHORT),
            ("CharacteristicUuid", BTH_LE_UUID),
            ("AttributeHandle", wintypes.USHORT),
            ("CharacteristicValueHandle", wintypes.USHORT),
            ("IsBroadcastable", ctypes.c_ubyte), ("IsReadable", ctypes.c_ubyte),
            ("IsWritable", ctypes.c_ubyte), ("IsWritableWithoutResponse", ctypes.c_ubyte),
            ("IsSignedWritable", ctypes.c_ubyte), ("IsNotifiable", ctypes.c_ubyte),
            ("IsIndicatable", ctypes.c_ubyte), ("HasExtendedProperties", ctypes.c_ubyte)]

    class BTH_LE_GATT_CHARACTERISTIC_VALUE(ctypes.Structure):
        _fields_ = [("DataSize", wintypes.ULONG), ("Data", ctypes.c_ubyte * 1)]

    class BTH_LE_GATT_CHARACTERISTIC_VALUE_WRITE(ctypes.Structure):
        _fields_ = [("DataSize", wintypes.ULONG), ("Data", ctypes.c_ubyte * 8)]

    class BTH_LE_GATT_DESCRIPTOR(ctypes.Structure):
        _fields_ = [("ServiceHandle", wintypes.USHORT),
                    ("CharacteristicHandle", wintypes.USHORT),
                    ("DescriptorType", ctypes.c_int),
                    ("DescriptorUuid", BTH_LE_UUID),
                    ("AttributeHandle", wintypes.USHORT)]

    class BTH_LE_GATT_DESCRIPTOR_VALUE(ctypes.Structure):
        _fields_ = [("DescriptorType", ctypes.c_int), ("DescriptorUuid", BTH_LE_UUID),
                    ("Payload", ctypes.c_ubyte * 48), ("DataSize", wintypes.ULONG),
                    ("Data", ctypes.c_ubyte * 1)]

    class BLUETOOTH_GATT_VALUE_CHANGED_EVENT(ctypes.Structure):
        _fields_ = [("ChangedAttributeHandle", wintypes.USHORT),
                    ("CharacteristicValueDataSize", ctypes.c_size_t),
                    ("CharacteristicValue",
                     ctypes.POINTER(BTH_LE_GATT_CHARACTERISTIC_VALUE))]

    class BLUETOOTH_GATT_VALUE_CHANGED_EVENT_REGISTRATION(ctypes.Structure):
        _fields_ = [("NumCharacteristics", wintypes.USHORT),
                    ("Characteristics", BTH_LE_GATT_CHARACTERISTIC * 1)]

    CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    cfgmgr = ctypes.WinDLL("cfgmgr32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ble = ctypes.WinDLL("BluetoothApis", use_last_error=True)

    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wintypes.LPCWSTR,
                                              ctypes.c_void_p, wintypes.DWORD]
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), wintypes.DWORD,
        ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    setupapi.SetupDiCreateDeviceInfoList.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p]
    setupapi.SetupDiCreateDeviceInfoList.restype = ctypes.c_void_p
    setupapi.SetupDiOpenDeviceInfoW.argtypes = [
        ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiGetDevicePropertyW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVINFO_DATA), ctypes.POINTER(DEVPROPKEY),
        ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p, wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG), wintypes.ULONG]

    cfgmgr.CM_Get_Parent.argtypes = [ctypes.POINTER(wintypes.ULONG), wintypes.ULONG,
                                     wintypes.ULONG]
    cfgmgr.CM_Get_Parent.restype = wintypes.ULONG
    cfgmgr.CM_Get_Device_IDW.argtypes = [wintypes.ULONG, wintypes.LPWSTR,
                                         wintypes.ULONG, wintypes.ULONG]
    cfgmgr.CM_Get_Device_IDW.restype = wintypes.ULONG

    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]

    ble.BluetoothGATTGetServices.argtypes = [
        ctypes.c_void_p, wintypes.USHORT, ctypes.c_void_p,
        ctypes.POINTER(wintypes.USHORT), wintypes.ULONG]
    ble.BluetoothGATTGetServices.restype = ctypes.c_long
    ble.BluetoothGATTGetCharacteristics.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, wintypes.USHORT, ctypes.c_void_p,
        ctypes.POINTER(wintypes.USHORT), wintypes.ULONG]
    ble.BluetoothGATTGetCharacteristics.restype = ctypes.c_long
    ble.BluetoothGATTGetDescriptors.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, wintypes.USHORT, ctypes.c_void_p,
        ctypes.POINTER(wintypes.USHORT), wintypes.ULONG]
    ble.BluetoothGATTGetDescriptors.restype = ctypes.c_long
    ble.BluetoothGATTSetDescriptorValue.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(BTH_LE_GATT_DESCRIPTOR), ctypes.c_void_p,
        wintypes.ULONG]
    ble.BluetoothGATTSetDescriptorValue.restype = ctypes.c_long
    ble.BluetoothGATTSetCharacteristicValue.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(BTH_LE_GATT_CHARACTERISTIC), ctypes.c_void_p,
        ctypes.c_ulonglong, wintypes.ULONG]
    ble.BluetoothGATTSetCharacteristicValue.restype = ctypes.c_long
    ble.BluetoothGATTRegisterEvent.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, CALLBACK, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p), wintypes.ULONG]
    ble.BluetoothGATTRegisterEvent.restype = ctypes.c_long
    ble.BluetoothGATTUnregisterEvent.argtypes = [ctypes.c_void_p, wintypes.ULONG]
    ble.BluetoothGATTUnregisterEvent.restype = ctypes.c_long

    friendly = DEVPROPKEY()
    friendly.fmtid = GUID.from_str("a45c254e-df1c-4efd-8020-67d146a850e0")
    friendly.pid = 14
    invalid_handle = ctypes.c_void_p(-1).value
    service_guid = GUID.from_str(GAMESIR_BLE_SERVICE)
    _GATT_INVALID_HANDLE = invalid_handle
    _GATT_API = SimpleNamespace(
        ctypes=ctypes, wintypes=wintypes, GUID=GUID, DEVPROPKEY=DEVPROPKEY,
        SP_DEVICE_INTERFACE_DATA=SP_DEVICE_INTERFACE_DATA,
        SP_DEVINFO_DATA=SP_DEVINFO_DATA,
        SP_DEVICE_INTERFACE_DETAIL_DATA_W=SP_DEVICE_INTERFACE_DETAIL_DATA_W,
        BTH_LE_UUID=BTH_LE_UUID, BTH_LE_GATT_SERVICE=BTH_LE_GATT_SERVICE,
        BTH_LE_GATT_CHARACTERISTIC=BTH_LE_GATT_CHARACTERISTIC,
        BTH_LE_GATT_CHARACTERISTIC_VALUE=BTH_LE_GATT_CHARACTERISTIC_VALUE,
        BTH_LE_GATT_CHARACTERISTIC_VALUE_WRITE=BTH_LE_GATT_CHARACTERISTIC_VALUE_WRITE,
        BTH_LE_GATT_DESCRIPTOR=BTH_LE_GATT_DESCRIPTOR,
        BTH_LE_GATT_DESCRIPTOR_VALUE=BTH_LE_GATT_DESCRIPTOR_VALUE,
        BLUETOOTH_GATT_VALUE_CHANGED_EVENT=BLUETOOTH_GATT_VALUE_CHANGED_EVENT,
        BLUETOOTH_GATT_VALUE_CHANGED_EVENT_REGISTRATION=
        BLUETOOTH_GATT_VALUE_CHANGED_EVENT_REGISTRATION,
        CALLBACK=CALLBACK, setupapi=setupapi, cfgmgr=cfgmgr, kernel=kernel,
        ble=ble, friendly=friendly, service_guid=service_guid,
        invalid_handle=invalid_handle)
    return _GATT_API


def _gatt_parent_name(api, devinst):
    """Nome amigavel do dispositivo pai do no BTHLEDEVICE (ex.: GameSir-G8+)."""
    ctypes, wintypes = api.ctypes, api.wintypes
    parent = wintypes.ULONG()
    if api.cfgmgr.CM_Get_Parent(ctypes.byref(parent), devinst, 0) != 0:
        return ""
    buf = ctypes.create_unicode_buffer(512)
    if api.cfgmgr.CM_Get_Device_IDW(parent.value, buf, 512, 0) != 0:
        return ""
    di = api.setupapi.SetupDiCreateDeviceInfoList(None, None)
    if not di or di == api.invalid_handle:
        return ""
    try:
        dd = api.SP_DEVINFO_DATA()
        dd.cbSize = ctypes.sizeof(dd)
        if not api.setupapi.SetupDiOpenDeviceInfoW(di, buf.value, None, 0, ctypes.byref(dd)):
            return ""
        out = ctypes.create_unicode_buffer(256)
        prop_type = wintypes.ULONG()
        need = wintypes.ULONG()
        ok = api.setupapi.SetupDiGetDevicePropertyW(
            di, ctypes.byref(dd), ctypes.byref(api.friendly), ctypes.byref(prop_type),
            out, ctypes.sizeof(out), ctypes.byref(need), 0)
        return out.value if ok else ""
    finally:
        api.setupapi.SetupDiDestroyDeviceInfoList(di)


def _gatt_service_paths():
    """Interfaces GATT do servico 8650 presentes: [(path, nome_pai, mac)]."""
    if not IS_WIN:
        return []
    try:
        api = _gatt_api()
    except Exception as e:
        _note(f"GameSir BLE: GATT indisponivel: {e}")
        return []
    ctypes, wintypes = api.ctypes, api.wintypes
    h = api.setupapi.SetupDiGetClassDevsW(
        ctypes.byref(api.service_guid), None, None, 0x0002 | 0x0010)
    if not h or h == api.invalid_handle:
        return []
    out = []
    try:
        idx = 0
        while True:
            ifd = api.SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(ifd)
            if not api.setupapi.SetupDiEnumDeviceInterfaces(
                    h, None, ctypes.byref(api.service_guid), idx, ctypes.byref(ifd)):
                break
            idx += 1
            need = wintypes.DWORD()
            api.setupapi.SetupDiGetDeviceInterfaceDetailW(
                h, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            if not need.value:
                continue
            buf = ctypes.create_string_buffer(need.value)
            dd = api.SP_DEVINFO_DATA()
            dd.cbSize = ctypes.sizeof(dd)
            detail = ctypes.cast(
                buf, ctypes.POINTER(api.SP_DEVICE_INTERFACE_DETAIL_DATA_W))
            detail.contents.cbSize = ctypes.sizeof(
                api.SP_DEVICE_INTERFACE_DETAIL_DATA_W)
            ok = api.setupapi.SetupDiGetDeviceInterfaceDetailW(
                h, ctypes.byref(ifd), buf, need.value, ctypes.byref(need),
                ctypes.byref(dd))
            if not ok:
                continue
            path = ctypes.wstring_at(
                ctypes.addressof(buf)
                + api.SP_DEVICE_INTERFACE_DETAIL_DATA_W.DevicePath.offset)
            parent = _gatt_parent_name(api, dd.DevInst)
            m = re.search(r"_([0-9A-Fa-f]{12})(?=#)", path)
            mac = m.group(1).upper() if m else ""
            out.append((path, parent, mac))
    finally:
        api.setupapi.SetupDiDestroyDeviceInfoList(h)
    return out


def _gatt_uuid_is(api, uuid_obj, short):
    if uuid_obj.IsShortUuid:
        return uuid_obj.Value.ShortUuid == short
    want = api.GUID.from_str(GAMESIR_BLE_SERVICE)
    want.Data1 = short
    got = uuid_obj.Value.LongUuid
    return (got.Data1 == want.Data1 and got.Data2 == want.Data2
            and got.Data3 == want.Data3
            and bytes(got.Data4) == bytes(want.Data4))


def _gatt_get_services(api, handle):
    ctypes, wintypes = api.ctypes, api.wintypes
    n = wintypes.USHORT()
    api.ble.BluetoothGATTGetServices(handle, 0, None, ctypes.byref(n), 0)
    if not n.value:
        return []
    arr = (api.BTH_LE_GATT_SERVICE * n.value)()
    hr = api.ble.BluetoothGATTGetServices(handle, n.value, arr, ctypes.byref(n), 0)
    if (hr & 0xFFFFFFFF) != 0:
        return []
    return list(arr[:n.value])


def _gatt_get_characteristics(api, handle, service):
    ctypes, wintypes = api.ctypes, api.wintypes
    n = wintypes.USHORT()
    api.ble.BluetoothGATTGetCharacteristics(handle, ctypes.byref(service), 0, None,
                                            ctypes.byref(n), 0)
    if not n.value:
        return []
    arr = (api.BTH_LE_GATT_CHARACTERISTIC * n.value)()
    hr = api.ble.BluetoothGATTGetCharacteristics(handle, ctypes.byref(service),
                                                 n.value, arr, ctypes.byref(n), 0)
    if (hr & 0xFFFFFFFF) != 0:
        return []
    return list(arr[:n.value])


def _gatt_get_descriptors(api, handle, characteristic):
    ctypes, wintypes = api.ctypes, api.wintypes
    n = wintypes.USHORT()
    api.ble.BluetoothGATTGetDescriptors(handle, ctypes.byref(characteristic), 0, None,
                                        ctypes.byref(n), 0)
    if not n.value:
        return []
    arr = (api.BTH_LE_GATT_DESCRIPTOR * n.value)()
    hr = api.ble.BluetoothGATTGetDescriptors(handle, ctypes.byref(characteristic),
                                             n.value, arr, ctypes.byref(n), 0)
    if (hr & 0xFFFFFFFF) != 0:
        return []
    return list(arr[:n.value])


def _gatt_query_once(path, timeout=3.0):
    """Pergunta a base-info 01 01 no GATT (notifica; depois desliga) - leitura."""
    try:
        api = _gatt_api()
    except Exception:
        return None
    ctypes = api.ctypes
    handle = api.kernel.CreateFileW(
        path, 0x80000000 | 0x40000000, 0x00000001 | 0x00000002, None, 3, 0, None)
    if not handle or handle == api.invalid_handle:
        return None
    event_handle = ctypes.c_void_p()
    registered = False
    cccd = None
    cb = None
    try:
        service = next((s for s in _gatt_get_services(api, handle)
                        if _gatt_uuid_is(api, s.ServiceUuid,
                                         GAMESIR_BLE_SERVICE_SHORT)), None)
        if service is None:
            return None
        info = next((c for c in _gatt_get_characteristics(api, handle, service)
                     if _gatt_uuid_is(api, c.CharacteristicUuid,
                                      GAMESIR_BLE_CHAR_SHORT) and c.IsNotifiable), None)
        if info is None:
            return None
        cccd = next((d for d in _gatt_get_descriptors(api, handle, info)
                     if d.DescriptorType == 2), None)   # ClientCharacteristicConfiguration
        if cccd is None:
            return None

        done = threading.Event()
        box = {}

        def on_value(event_type, param, _context):
            try:
                if event_type != 0 or not param:
                    return
                ev = ctypes.cast(
                    param, ctypes.POINTER(api.BLUETOOTH_GATT_VALUE_CHANGED_EVENT)
                ).contents
                if not ev.CharacteristicValue:
                    return
                val = ev.CharacteristicValue.contents
                size = int(val.DataSize)
                if size <= 0 or size > 64:
                    return
                raw = ctypes.string_at(
                    ctypes.addressof(val)
                    + api.BTH_LE_GATT_CHARACTERISTIC_VALUE.Data.offset, size)
                parsed = parse_gamesir_ble(raw)
                if parsed is not None:
                    box["reading"] = parsed
                    done.set()
            except Exception:
                pass

        cb = api.CALLBACK(on_value)
        reg = api.BLUETOOTH_GATT_VALUE_CHANGED_EVENT_REGISTRATION()
        reg.NumCharacteristics = 1
        reg.Characteristics[0] = info
        hr = api.ble.BluetoothGATTRegisterEvent(
            handle, 0, ctypes.byref(reg), cb, None, ctypes.byref(event_handle), 0)
        if (hr & 0xFFFFFFFF) != 0:
            return None
        registered = True

        on = api.BTH_LE_GATT_DESCRIPTOR_VALUE()
        on.DescriptorType = 2
        on.Payload[0] = 1                       # IsSubscribeToNotification
        hr = api.ble.BluetoothGATTSetDescriptorValue(
            handle, ctypes.byref(cccd), ctypes.byref(on), 0)
        if (hr & 0xFFFFFFFF) != 0:
            return None

        value = api.BTH_LE_GATT_CHARACTERISTIC_VALUE_WRITE()
        value.DataSize = 2
        value.Data[0] = GAMESIR_BLE_REQUEST[0]
        value.Data[1] = GAMESIR_BLE_REQUEST[1]
        flags = 0x20 if info.IsWritableWithoutResponse else 0
        hr = api.ble.BluetoothGATTSetCharacteristicValue(
            handle, ctypes.byref(info), ctypes.byref(value), 0, flags)
        if (hr & 0xFFFFFFFF) != 0:
            return None
        if done.wait(timeout) and box.get("reading") is not None:
            return box["reading"]
        return None
    except Exception:
        return None
    finally:
        if registered:
            try:
                off = api.BTH_LE_GATT_DESCRIPTOR_VALUE()
                off.DescriptorType = 2
                off.Payload[0] = 0              # desliga a notificacao
                api.ble.BluetoothGATTSetDescriptorValue(
                    handle, ctypes.byref(cccd), ctypes.byref(off), 0)
            except Exception:
                pass
            try:
                api.ble.BluetoothGATTUnregisterEvent(event_handle, 0)
            except Exception:
                pass
        try:
            api.kernel.CloseHandle(handle)
        except Exception:
            pass


def _gatt_query(path, deadline=None):
    """Tenta a consulta; o primeiro acesso depois do vinculo as vezes falha.

    `deadline` (time.time()) limita o total para caber no orcamento das fontes.
    """
    with _BLE_QUERY_LOCK:
        if deadline is None:
            deadline = time.time() + 8.0
        left = deadline - time.time()
        if left <= 0.3:
            return None
        got = _gatt_query_once(path, timeout=min(3.0, left))
        if got is not None:
            return got
        left = deadline - time.time()
        wait = min(1.5, max(0.0, left - 0.5))
        if wait <= 0:
            return None
        time.sleep(wait)
        left = deadline - time.time()
        if left <= 0.3:
            return None
        return _gatt_query_once(path, timeout=min(3.0, left))


def _is_gamesir_ble_parent(parent):
    low = str(parent or "").strip().lower()
    return (low.startswith("gamesir-cyclone") or low.startswith("gamesir cyclone")
            or low.startswith("gamesir-g8") or low.startswith("gamesir g8"))


def _gamesir_ble_name(parent, dongle_present):
    low = str(parent or "").strip().lower()
    if low.startswith("gamesir-cyclone") or low.startswith("gamesir cyclone"):
        return "GameSir Cyclone Pro"
    if low.startswith("gamesir-g8") or low.startswith("gamesir g8"):
        return "GameSir G8+"
    if "cyclone" in low:
        return "GameSir Cyclone Pro"
    if "g8" in low:
        return "GameSir G8+"
    if low:
        return str(parent).strip()
    return "GameSir Cyclone Pro" if dongle_present else "GameSir G8+"


def _scan_gamesir_ble(found, used, infos, deadline=None):
    if not IS_WIN:
        return
    try:
        pads = _gatt_service_paths()
    except Exception as e:
        _note(f"GameSir BLE: enumeracao falhou: {e}")
        return
    pads = [(p, parent, mac) for p, parent, mac in pads
            if _is_gamesir_ble_parent(parent)]
    if not pads:
        return
    dongle_present = any(i.get("product_id") == GAMESIR_BLE_DONGLE_PID for i in infos)
    seen = set()
    if deadline is None:
        deadline = time.time() + 7.0
    for path, parent, mac in pads:
        key = mac or hashlib.sha1(path.encode("utf-8", "ignore")).hexdigest()[:12]
        if key in seen:
            continue
        seen.add(key)
        now = time.time()
        with _BLE_CACHE_LOCK:
            cached = _BLE_CACHE.get(key)
        if cached is None or now - cached[0] >= (_BLE_OK_TTL if cached[1] is not None
                                                 else _BLE_FAIL_TTL):
            if time.time() >= deadline - 0.3:
                break                                   # sem orcamento para mais um pad
            got = _gatt_query(path, deadline)
            if got is not None or time.time() < deadline - 0.2:
                with _BLE_CACHE_LOCK:
                    _BLE_CACHE[key] = (time.time(), got)
        else:
            got = cached[1]
        base = _gamesir_ble_name(parent, dongle_present)
        if got is None:
            _note(f"GameSir BLE: {base}: sem resposta (pareado e ligado?)")
            continue
        anchor = f"gs-ble-{mask_mac(mac)}" if mac else f"gs-ble-{key}"
        name = _unique_name(base, used)
        pct, charging = _hold_pct(f"ble:{key}", got[0], got[1])
        found[name] = (pct, charging)
        APPROX_NAMES.discard(name)
        KNOWN_KINDS[name] = "gamepad"
        PROTOCOL_NOTES[name] = "GameSir BLE (GATT 8650/865F)"
        register_identity(name, "gamesir", anchor, "ble")
        level = "--" if pct is None else f"{pct}%"
        _note(f"GameSir: [OK] {name}: {level}"
              + (" (carregando)" if charging else "")
              + " via Bluetooth LE (GATT 8650/865F)")


# --------------------------------------------------------------------------
# Entrada unica e diagnostico
# --------------------------------------------------------------------------
def scan_gamesir():
    """Le controles GameSir por USB/receptor 2.4 GHz e Bluetooth LE (somente leitura)."""
    if not IS_WIN:
        return {}
    del GAMESIR_DIAG[:]
    deadline = time.time() + 8.0
    found, used = {}, set()
    infos = []
    try:
        infos = [i for i in hid.enumerate(GAMESIR_VID) if isinstance(i, dict)]
    except Exception as e:
        _note(f"GameSir: enumeracao HID falhou: {e}")
    pids = {i.get("product_id") for i in infos}
    for pid in sorted(p for p in pids if isinstance(p, int)):
        if pid == GAMESIR_IDLE_RECEIVER_PID:
            _note("GameSir 0575: receptor ocioso (sem controle conectado); ignorado")
        elif pid == GAMESIR_BLE_DONGLE_PID:
            _note("GameSir 1015: dongle do Cyclone Pro (bateria por Bluetooth LE)")
        elif pid not in GAMESIR_KNOWN_PIDS:
            _note(f"GameSir {pid:04x}: modelo ainda nao mapeado")
    if infos:
        for label, fn in (("SAPJoy", lambda: _scan_sapjoy(infos, found, used, set())),
                          ("Nova", lambda: _scan_nova(infos, found, used)),
                          ("Cyclone 3/N3S", lambda: _scan_cyclone3(infos, found, used)),
                          ("FFF0", lambda: _scan_fff0(infos, found, used))):
            try:
                fn()
            except Exception as e:
                _note(f"GameSir {label}: falhou: {e}")
    try:
        _scan_gamesir_ble(found, used, infos, deadline)
    except Exception as e:
        _note(f"GameSir BLE: falhou: {e}")
    return found


def gamesir_diagnose():
    """Linhas do relatorio de compatibilidade/diagnostico GameSir."""
    if not IS_WIN:
        return ["  (somente Windows)"]
    res = safe(scan_gamesir) or {}
    lines = list(GAMESIR_DIAG)
    for n, (pct, ch) in res.items():
        if not any(f"[OK] {n}:" in line for line in lines):
            level = "--" if pct is None else f"{pct}%"
            lines.append(f"  [OK] {n}: {level}" + (" (carregando)" if ch else ""))
    if not lines:
        lines.append("  nenhum controle GameSir encontrado (VID 3537 ou BLE 0x8650)")
    return lines
