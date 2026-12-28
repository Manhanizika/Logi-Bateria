"""Logi Bateria: campo de bateria HID padrão (qualquer marca; somente leitura)."""
import ctypes
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_hyperx import HYPERX_VIDS, HYPERX_KNOWN_PIDS
from logi_8bitdo import EIGHTBITDO_DINPUT_PIDS, EIGHTBITDO_XINPUT_DONGLES, EIGHTBITDO_3C_DONGLE
from logi_mice import DARMOSHARK_VID, DARMOSHARK_NAMES


# --------------------------------------------------------------------------
# Campo de bateria HID padrão (qualquer marca): parser do próprio Windows
#
# Só abre coleções cujo top-level é um usage padrão de nível de bateria:
#   página 0x06 (Generic Device Controls) uso 0x20 (Battery Strength)
#   página 0x85 (Battery System) uso 0x65 (Relative State of Charge)
# Carga: página 0x85 usos 0x44 (charging), 0x45 (discharging), 0x46 (full),
# 0xD0 (AC present). Só lê feature/input reports; nunca escreve. O layout vem de
# HidP_GetValueCaps/HidP_GetUsageValue, nunca é adivinhado. Fatos de protocolo e
# lista de usages: HaloBattery/StandardHidBattery.cs (MIT) e HID Usage Tables.
# --------------------------------------------------------------------------

HIDP_SUCCESS = 0x00110000
_HID_LEVEL_USAGES = ((0x06, 0x20), (0x85, 0x65))
_HID_CHARGE_USAGES = (0x44, 0x45, 0x46, 0xD0)
_HID_DIAG = []
_HID_NATIVE = None


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                ("InputReportByteLength", ctypes.c_ushort), ("OutputReportByteLength", ctypes.c_ushort),
                ("FeatureReportByteLength", ctypes.c_ushort), ("Reserved", ctypes.c_ushort * 17),
                ("NumberLinkCollectionNodes", ctypes.c_ushort),
                ("NumberInputButtonCaps", ctypes.c_ushort), ("NumberInputValueCaps", ctypes.c_ushort),
                ("NumberInputDataIndices", ctypes.c_ushort),
                ("NumberOutputButtonCaps", ctypes.c_ushort), ("NumberOutputValueCaps", ctypes.c_ushort),
                ("NumberOutputDataIndices", ctypes.c_ushort),
                ("NumberFeatureButtonCaps", ctypes.c_ushort), ("NumberFeatureValueCaps", ctypes.c_ushort),
                ("NumberFeatureDataIndices", ctypes.c_ushort)]


class _HIDP_RANGE(ctypes.Structure):
    _fields_ = [("UsageMin", ctypes.c_ushort), ("UsageMax", ctypes.c_ushort),
                ("StringMin", ctypes.c_ushort), ("StringMax", ctypes.c_ushort),
                ("DesignatorMin", ctypes.c_ushort), ("DesignatorMax", ctypes.c_ushort),
                ("DataIndexMin", ctypes.c_ushort), ("DataIndexMax", ctypes.c_ushort)]


class _HIDP_NOTRANGE(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("Reserved1", ctypes.c_ushort),
                ("StringIndex", ctypes.c_ushort), ("Reserved2", ctypes.c_ushort),
                ("DesignatorIndex", ctypes.c_ushort), ("Reserved3", ctypes.c_ushort),
                ("DataIndex", ctypes.c_ushort), ("Reserved4", ctypes.c_ushort)]


class _HIDP_UNION(ctypes.Union):
    _fields_ = [("Range", _HIDP_RANGE), ("NotRange", _HIDP_NOTRANGE)]


class _HIDP_BUTTON_CAPS(ctypes.Structure):
    _fields_ = [("UsagePage", ctypes.c_ushort), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte),
                ("BitField", ctypes.c_ushort), ("LinkCollection", ctypes.c_ushort),
                ("LinkUsage", ctypes.c_ushort), ("LinkUsagePage", ctypes.c_ushort),
                ("IsRange", ctypes.c_ubyte), ("IsStringRange", ctypes.c_ubyte),
                ("IsDesignatorRange", ctypes.c_ubyte), ("IsAbsolute", ctypes.c_ubyte),
                ("Reserved", ctypes.c_ulong * 10), ("u", _HIDP_UNION)]


class _HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [("UsagePage", ctypes.c_ushort), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte),
                ("BitField", ctypes.c_ushort), ("LinkCollection", ctypes.c_ushort),
                ("LinkUsage", ctypes.c_ushort), ("LinkUsagePage", ctypes.c_ushort),
                ("IsRange", ctypes.c_ubyte), ("IsStringRange", ctypes.c_ubyte),
                ("IsDesignatorRange", ctypes.c_ubyte), ("IsAbsolute", ctypes.c_ubyte),
                ("HasNull", ctypes.c_ubyte), ("Reserved", ctypes.c_ubyte),
                ("BitSize", ctypes.c_ushort), ("ReportCount", ctypes.c_ushort),
                ("Reserved2", ctypes.c_ushort * 5), ("UnitsExp", ctypes.c_ulong),
                ("Units", ctypes.c_ulong), ("LogicalMin", ctypes.c_long), ("LogicalMax", ctypes.c_long),
                ("PhysicalMin", ctypes.c_long), ("PhysicalMax", ctypes.c_long), ("u", _HIDP_UNION)]


def _hid_layout_ok():
    return (ctypes.sizeof(_HIDP_CAPS) == 64 and ctypes.sizeof(_HIDP_VALUE_CAPS) == 72
            and ctypes.sizeof(_HIDP_BUTTON_CAPS) == 72)


def _hid_native():
    global _HID_NATIVE
    if _HID_NATIVE is not None:
        return _HID_NATIVE
    h = ctypes.WinDLL("hid")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    h.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    h.HidD_GetPreparsedData.restype = ctypes.c_ubyte
    h.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    h.HidD_FreePreparsedData.restype = ctypes.c_ubyte
    h.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    h.HidD_GetFeature.restype = ctypes.c_ubyte
    h.HidD_GetInputReport.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    h.HidD_GetInputReport.restype = ctypes.c_ubyte
    h.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
    h.HidP_GetCaps.restype = ctypes.c_ulong
    h.HidP_GetValueCaps.argtypes = [ctypes.c_int, ctypes.POINTER(_HIDP_VALUE_CAPS),
                                    ctypes.POINTER(ctypes.c_ushort), ctypes.c_void_p]
    h.HidP_GetValueCaps.restype = ctypes.c_ulong
    h.HidP_GetButtonCaps.argtypes = [ctypes.c_int, ctypes.POINTER(_HIDP_BUTTON_CAPS),
                                     ctypes.POINTER(ctypes.c_ushort), ctypes.c_void_p]
    h.HidP_GetButtonCaps.restype = ctypes.c_ulong
    h.HidP_GetUsageValue.argtypes = [ctypes.c_int, ctypes.c_ushort, ctypes.c_ushort, ctypes.c_ushort,
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p,
                                     ctypes.POINTER(ctypes.c_ubyte), ctypes.c_ulong]
    h.HidP_GetUsageValue.restype = ctypes.c_ulong
    h.HidP_GetUsages.argtypes = [ctypes.c_int, ctypes.c_ushort, ctypes.c_ushort,
                                 ctypes.POINTER(ctypes.c_ushort), ctypes.POINTER(ctypes.c_ulong),
                                 ctypes.c_void_p, ctypes.POINTER(ctypes.c_ubyte), ctypes.c_ulong]
    h.HidP_GetUsages.restype = ctypes.c_ulong
    h.HidP_MaxUsageListLength.argtypes = [ctypes.c_int, ctypes.c_ushort, ctypes.c_void_p]
    h.HidP_MaxUsageListLength.restype = ctypes.c_ulong
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                              ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.CreateFileW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.CloseHandle.restype = ctypes.c_int
    _HID_NATIVE = (h, k)
    return _HID_NATIVE


def _hid_open(path):
    h, k = _hid_native()
    text = path.decode("utf-8", "ignore") if isinstance(path, bytes) else str(path)
    handle = k.CreateFileW(text, 0x80000000, 3, None, 3, 0, None)   # GENERIC_READ, compartilhado
    if not handle or handle == ctypes.c_void_p(-1).value:
        return None
    return handle


def _hid_fetch(handle, h, report_type, rid, length):
    if length <= 0 or length > 4096:
        return None
    buf = (ctypes.c_ubyte * length)()
    buf[0] = rid
    fn = h.HidD_GetFeature if report_type == 2 else h.HidD_GetInputReport
    if not fn(handle, buf, length):
        return None
    return bytes(buf)


def _hid_signed(raw, bits, logical_min):
    if logical_min < 0 and 0 < bits < 32 and (raw & (1 << (bits - 1))):
        return raw - (1 << bits)
    if logical_min < 0 and bits == 32 and (raw & 0x80000000):
        return raw - (1 << 32)
    return raw


def _hid_scale(value, cap, vid):
    lo, hi = cap.LogicalMin, cap.LogicalMax
    if value < 0:
        return None
    if vid == 0x05AC and value <= 100:           # Apple declara 0-255 mas manda %
        return value
    if hi > lo:
        if not lo <= value <= hi:
            return None
        return max(0, min(100, int((value - lo) * 100.0 / (hi - lo))))
    return value if value <= 100 else None


def _hid_charge_usages(h, pre, report_type, vcaps, bcaps, report_len, get_report):
    """Usos da página 0x85 presentes nos relatórios (valores e botões)."""
    found, known = set(), False
    for vc in vcaps:
        if vc.UsagePage != 0x85:
            continue
        lo = hi = None
        if vc.IsRange:
            lo, hi = vc.u.Range.UsageMin, vc.u.Range.UsageMax
        else:
            lo = hi = vc.u.NotRange.Usage
        for usage in _HID_CHARGE_USAGES:
            if not lo <= usage <= hi:
                continue
            known = True
            report = get_report(vc.ReportID)
            if not report:
                continue
            buf = (ctypes.c_ubyte * len(report)).from_buffer_copy(report)
            val = ctypes.c_ulong()
            if h.HidP_GetUsageValue(report_type, 0x85, vc.LinkCollection, usage, ctypes.byref(val),
                                    pre, buf, len(report)) == HIDP_SUCCESS and val.value:
                found.add(usage)
    for bc in bcaps:
        if bc.UsagePage != 0x85:
            continue
        lo = bc.u.Range.UsageMin if bc.IsRange else bc.u.NotRange.Usage
        hi = bc.u.Range.UsageMax if bc.IsRange else lo
        if not any(lo <= u <= hi for u in _HID_CHARGE_USAGES):
            continue
        known = True
        report = get_report(bc.ReportID)
        if not report:
            continue
        maxlen = max(8, h.HidP_MaxUsageListLength(report_type, 0x85, pre))
        arr = (ctypes.c_ushort * maxlen)()
        n = ctypes.c_ulong(maxlen)
        buf = (ctypes.c_ubyte * len(report)).from_buffer_copy(report)
        if h.HidP_GetUsages(report_type, 0x85, bc.LinkCollection, arr, ctypes.byref(n),
                            pre, buf, len(report)) == HIDP_SUCCESS:
            for usage in list(arr[:min(n.value, maxlen)]):
                if usage in _HID_CHARGE_USAGES:
                    found.add(usage)
    return found, known


def _hid_read_standard(handle, vid, trace):
    h, _ = _hid_native()
    pre = ctypes.c_void_p()
    if not h.HidD_GetPreparsedData(handle, ctypes.byref(pre)):
        return None
    try:
        caps = _HIDP_CAPS()
        if h.HidP_GetCaps(pre, ctypes.byref(caps)) != HIDP_SUCCESS:
            return None
        if (caps.UsagePage, caps.Usage) not in _HID_LEVEL_USAGES:
            return None
        trace.append(f"caps: página {caps.UsagePage:#04x} uso {caps.Usage:#04x}; "
                     f"feature {caps.FeatureReportByteLength}B, input {caps.InputReportByteLength}B")
        types = ((2, "feature", caps.FeatureReportByteLength, caps.NumberFeatureValueCaps,
                  caps.NumberFeatureButtonCaps),
                 (0, "input", caps.InputReportByteLength, caps.NumberInputValueCaps,
                  caps.NumberInputButtonCaps))
        for report_type, kind, report_len, vcount, bcount in types:
            if report_len <= 0:
                continue
            vcaps, bcaps = [], []
            if vcount:
                arr = (_HIDP_VALUE_CAPS * vcount)()
                count = ctypes.c_ushort(vcount)
                if h.HidP_GetValueCaps(report_type, arr, ctypes.byref(count), pre) == HIDP_SUCCESS:
                    vcaps = list(arr[:min(count.value, vcount)])
            if bcount:
                arr = (_HIDP_BUTTON_CAPS * bcount)()
                count = ctypes.c_ushort(bcount)
                if h.HidP_GetButtonCaps(report_type, arr, ctypes.byref(count), pre) == HIDP_SUCCESS:
                    bcaps = list(arr[:min(count.value, bcount)])
            cache = {}

            def get_report(rid):
                if rid not in cache:
                    cache[rid] = _hid_fetch(handle, h, report_type, rid, report_len)
                return cache[rid]

            for page, usage in _HID_LEVEL_USAGES:
                cap = None
                for vc in vcaps:
                    if vc.UsagePage != page:
                        continue
                    if vc.IsRange:
                        if vc.u.Range.UsageMin <= usage <= vc.u.Range.UsageMax:
                            cap = vc
                            break
                    elif vc.u.NotRange.Usage == usage:
                        cap = vc
                        break
                if cap is None:
                    continue
                report = get_report(cap.ReportID)
                if not report:
                    trace.append(f"{kind}: sem relatório id {cap.ReportID} para {page:#04x}:{usage:#04x}")
                    continue
                buf = (ctypes.c_ubyte * len(report)).from_buffer_copy(report)
                raw = ctypes.c_ulong()
                st = h.HidP_GetUsageValue(report_type, page, cap.LinkCollection, usage, ctypes.byref(raw),
                                          pre, buf, len(report))
                if st != HIDP_SUCCESS:
                    continue
                value = _hid_signed(raw.value, cap.BitSize, cap.LogicalMin)
                pct = _hid_scale(value, cap, vid)
                if pct is None:
                    trace.append(f"{kind} id {cap.ReportID}: valor {value} fora de {cap.LogicalMin}..{cap.LogicalMax}")
                    continue
                usages, known = _hid_charge_usages(h, pre, report_type, vcaps, bcaps, report_len, get_report)
                charging = (0x44 in usages or 0x46 in usages
                            or (0xD0 in usages and 0x45 not in usages))
                trace.append(f"{kind} id {cap.ReportID}: {page:#04x}:{usage:#04x} valor {value} "
                             f"({cap.LogicalMin}..{cap.LogicalMax}) -> {pct}%"
                             + (f"; carga usos {sorted(hex(u) for u in usages)}" if known else "; sem campo de carga"))
                return pct, charging
        return None
    finally:
        h.HidD_FreePreparsedData(pre)


def _hid_owned(info):
    """Aparelhos cujo protocolo proprietário já é lido por outro leitor do app.
    Só PIDs atendidos: marcas/modelos desconhecidos com campo HID padrão continuam valendo
    (o Attack Shark, por exemplo, só escuta a coleção 0x000a, que não é de bateria padrão)."""
    vid, pid = info["vendor_id"], info["product_id"]
    if vid == LOGITECH_VID:                               # HID++ (receptores, Bolt, G325, Centurion)
        return True
    if vid == EIGHTBITDO_VID and (pid in EIGHTBITDO_DINPUT_PIDS or pid in EIGHTBITDO_XINPUT_DONGLES
                                  or pid == EIGHTBITDO_3C_DONGLE):
        return True
    if vid in HYPERX_VIDS and pid in HYPERX_KNOWN_PIDS:
        return True
    if vid == DARMOSHARK_VID and pid in DARMOSHARK_NAMES:
        return True
    try:
        import logi_extra
        if logi_extra.owns_hid(vid, pid):
            return True
    except Exception:
        pass
    try:
        import logi_gamesir
        if logi_gamesir.owns_hid(vid, pid):
            return True
    except Exception:
        pass
    try:
        import logi_brands
        if logi_brands.owns_hid(vid, pid):
            return True
    except Exception:
        pass
    return False


def scan_hid_battery():
    """Fallback HID padrão: bateria e carga de qualquer aparelho que use os usages padrão."""
    if not IS_WIN or not _hid_layout_ok():
        return {}
    del _HID_DIAG[:]
    try:
        infos = hid.enumerate()
    except Exception as e:
        _HID_DIAG.append(f"  enumeração HID falhou: {e}")
        return {}
    found, done = {}, set()
    for info in infos:
        if (info.get("usage_page"), info.get("usage")) not in _HID_LEVEL_USAGES:
            continue
        name = (info.get("product_string") or info.get("manufacturer_string")
                or f"Dispositivo HID {info['vendor_id']:04x}:{info['product_id']:04x}").strip()
        key = (info["vendor_id"], info["product_id"])
        if (info["vendor_id"], info["product_id"]) == (0x352F, 0x040E) or "PD200W" in name.upper():
            _HID_DIAG.append(f"  {name}: ignorado (receptor MAONO PD200W: campo padrão enganoso)")
            continue
        if _hid_owned(info):
            _HID_DIAG.append(f"  {name} ({info['vendor_id']:04x}:{info['product_id']:04x}): "
                             "tem leitor próprio; fallback padrão não consulta")
            continue
        if key in done:
            continue
        trace = []
        handle = _hid_open(info["path"])
        res = None
        if handle is None:
            trace.append("não abriu (em uso ou sem permissão)")
        else:
            try:
                res = _hid_read_standard(handle, info["vendor_id"], trace)
            except Exception as e:
                trace.append(f"erro: {e}")
            finally:
                _, k = _hid_native()
                k.CloseHandle(handle)
        _HID_DIAG.append(f"  {name} ({info['vendor_id']:04x}:{info['product_id']:04x}) "
                         f"top-level {info['usage_page']:#04x}:{info['usage']:#04x}: "
                         + ("; ".join(trace) if trace else "sem campos de bateria"))
        if res is not None:
            found[name] = res
            register_identity(name, f"hid-{info['vendor_id']:04x}",
                              mask_serial(info.get("serial_number")) or f"{info['vendor_id']:04x}:{info['product_id']:04x}",
                              "")
            done.add(key)
    return found


def hid_battery_diagnose():
    """Relatório do fallback HID padrão (inclui as coleções de bateria encontradas)."""
    if not IS_WIN:
        return ["  (somente Windows)"]
    if not _hid_layout_ok():
        return ["  [--] layout HIDP inesperado nesta arquitetura; leitor padrão desativado"]
    res = safe(scan_hid_battery) or {}
    lines = list(_HID_DIAG)
    for n, (pct, ch) in res.items():
        lines.append(f"  [OK] {n}: {pct}%" + (" (carregando)" if ch else ""))
    if not lines:
        lines.append("  nenhuma coleção HID com top-level de bateria (0x06:0x20 ou 0x85:0x65)")
    return lines

