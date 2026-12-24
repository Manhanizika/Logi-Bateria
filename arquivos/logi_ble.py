"""Logi Bateria: Bluetooth/BLE (PnP + GATT), QCY e controles WGI/XInput."""
import base64
import ctypes
import json
import re
import subprocess
import threading
import time

import logi_8bitdo as _bitdo
from logi_core import *  # noqa: F401,F403
from logi_core import _as_int, _coerce_pct, _coerce_charge, _powershell, _powershell_json


# --------------------------------------------------------------------------
# Outras marcas: Bluetooth/BLE (PnP + GATT), controles XInput e WGI
#
# O Windows já expõe a bateria de muitos aparelhos Bluetooth clássicos e BLE
# (inclusive estado de carga) pelas propriedades PnP. Para aparelhos BLE
# conectados que só respondem pelo GATT, lemos o Battery Service (0x180F/0x2A19)
# e, nos QCY, o serviço A001/1008 (esquerdo/direito/estojo). Tudo somente leitura,
# sem parear nem conectar a aparelho desligado; os endereços não vão para o log.
# --------------------------------------------------------------------------

BT_NOISE = ("enumerator", "generic", "service", "protocol", "rfcomm", "transport",
            "adapter", "radio", "microsoft bluetooth", "intel(r) wireless")
BT_BATTERY_KEY = "{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2"
BT_CHARGE_KEY = "{49CD1F76-5626-4B17-A4E8-18B4AA1A2213} 11"      # System.Devices.ChargingState
BLE_GATT_INTERVAL = 120
BLE_GATT_RETRY = 30
_BT_MAC_RE = re.compile(r"^(BTHENUM|BTHLE)\\DEV_([0-9A-Fa-f]{12})", re.I)
_BLE_SERVICE = "0000180f-0000-1000-8000-00805f9b34fb"
_BLE_LEVEL = "00002a19-0000-1000-8000-00805f9b34fb"
_QCY_SERVICE = "0000a001-0000-1000-8000-00805f9b34fb"
_QCY_BATTERY = "00001008-0000-1000-8000-00805f9b34fb"

_PS_BT_PNP = r"""
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$rows = @()
$devs = @(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match '^(BTHENUM|BTHLE)\\DEV_[0-9A-Fa-f]{12}' })
foreach ($d in $devs) {
  $id = $d.InstanceId
  $b = (Get-PnpDeviceProperty -InstanceId $id -KeyName '__BATTERY_KEY__' -ErrorAction SilentlyContinue).Data
  $c = (Get-PnpDeviceProperty -InstanceId $id -KeyName '__CHARGE_KEY__' -ErrorAction SilentlyContinue).Data
  $rows += [pscustomobject]@{ id = $id; name = [string]$d.FriendlyName; battery = $b; charging = $c; status = [string]$d.Status }
}
ConvertTo-Json -InputObject @($rows) -Compress -Depth 4
""".replace("__BATTERY_KEY__", BT_BATTERY_KEY).replace("__CHARGE_KEY__", BT_CHARGE_KEY)

_PS_WGI = r"""
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$rows = @()
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  [Windows.Gaming.Input.RawGameController, Windows.Gaming.Input, ContentType=WindowsRuntime] | Out-Null
  [Windows.Gaming.Input.IGameControllerBatteryInfo, Windows.Gaming.Input, ContentType=WindowsRuntime] | Out-Null
  $list = [Windows.Gaming.Input.RawGameController]::RawGameControllers
  foreach ($c in @($list)) {
    $rem = $null; $full = $null; $status = $null; $err = ''
    try {
      $bi = [Windows.Gaming.Input.IGameControllerBatteryInfo]$c
      $rep = $bi.TryGetBatteryReport()
      if ($null -ne $rep) {
        $rem = $rep.RemainingCapacityInMilliwattHours
        $full = $rep.FullChargeCapacityInMilliwattHours
        $status = [string]$rep.Status
      }
    } catch { $err = $_.Exception.Message }
    $rows += [pscustomobject]@{ name = [string]$c.DisplayName; vid = [int]$c.HardwareVendorId
      pid = [int]$c.HardwareProductId; remain = $rem; full = $full; status = $status; error = $err }
  }
} catch { }
ConvertTo-Json -InputObject @($rows) -Compress -Depth 4
"""

_PS_BLE_GATT = r"""
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'SilentlyContinue'
$macs = __MACS__
$rows = @()
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  [Windows.Devices.Bluetooth.BluetoothLEDevice, Windows.Devices.Bluetooth, ContentType=WindowsRuntime] | Out-Null
  [Windows.Devices.Bluetooth.BluetoothCacheMode, Windows.Devices.Bluetooth, ContentType=WindowsRuntime] | Out-Null
  [Windows.Devices.Bluetooth.GenericAttributeProfile.GattDeviceService, Windows.Devices.Bluetooth.GenericAttributeProfile, ContentType=WindowsRuntime] | Out-Null
  [Windows.Devices.Bluetooth.GenericAttributeProfile.GattDeviceServicesResult, Windows.Devices.Bluetooth.GenericAttributeProfile, ContentType=WindowsRuntime] | Out-Null
  [Windows.Devices.Bluetooth.GenericAttributeProfile.GattCharacteristicsResult, Windows.Devices.Bluetooth.GenericAttributeProfile, ContentType=WindowsRuntime] | Out-Null
  [Windows.Devices.Bluetooth.GenericAttributeProfile.GattReadResult, Windows.Devices.Bluetooth.GenericAttributeProfile, ContentType=WindowsRuntime] | Out-Null
  [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null
  $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($op, $type) {
    try {
      $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
      if (-not $task.Wait(3500)) { return $null }
      return $task.Result
    } catch { return $null }
  }
  $fromBuffer = [Windows.Storage.Streams.DataReader].GetMethod('FromBuffer')
  function ToHex($buf) {
    if ($null -eq $buf) { return $null }
    try {
      $reader = $fromBuffer.Invoke($null, @($buf))
      $len = [int]$reader.UnconsumedBufferLength
      if ($len -le 0 -or $len -gt 512) { return $null }
      $bytes = New-Object byte[] $len
      $reader.ReadBytes($bytes)
      return ([BitConverter]::ToString($bytes) -replace '-', '')
    } catch { return $null }
  }
  function Read-Gatt($dev, $svcUuid, $charUuid) {
    $res = Await ($dev.GetGattServicesForUuidAsync([guid]$svcUuid, [Windows.Devices.Bluetooth.BluetoothCacheMode]::Uncached)) ([Windows.Devices.Bluetooth.GenericAttributeProfile.GattDeviceServicesResult])
    if ($null -eq $res -or [string]$res.Status -ne 'Success') { return $null }
    $svc = $null
    foreach ($s in @($res.Services)) { $svc = $s; break }
    if ($null -eq $svc) { return $null }
    $cres = Await ($svc.GetCharacteristicsForUuidAsync([guid]$charUuid, [Windows.Devices.Bluetooth.BluetoothCacheMode]::Uncached)) ([Windows.Devices.Bluetooth.GenericAttributeProfile.GattCharacteristicsResult])
    if ($null -eq $cres -or [string]$cres.Status -ne 'Success') { return $null }
    $ch = $null
    foreach ($c in @($cres.Characteristics)) { $ch = $c; break }
    if ($null -eq $ch) { return $null }
    $val = Await ($ch.ReadValueAsync([Windows.Devices.Bluetooth.BluetoothCacheMode]::Uncached)) ([Windows.Devices.Bluetooth.GenericAttributeProfile.GattReadResult])
    if ($null -eq $val -or [string]$val.Status -ne 'Success') { return $null }
    return (ToHex $val.Value)
  }
  foreach ($mac in @($macs)) {
    $status = ''; $bs = $null; $qcy = $null
    try {
      $addr = [Convert]::ToUInt64([string]$mac, 16)
      $dev = Await ([Windows.Devices.Bluetooth.BluetoothLEDevice]::FromBluetoothAddressAsync([uint64]$addr)) ([Windows.Devices.Bluetooth.BluetoothLEDevice])
      if ($null -eq $dev) { $status = 'sem objeto' }
      elseif ([string]$dev.ConnectionStatus -ne 'Connected') { $status = 'desconectado' }
      else {
        $bs = Read-Gatt $dev '__SVC__' '__CHAR__'
        $qcy = Read-Gatt $dev '__QSVC__' '__QCHAR__'
        $status = 'ok'
      }
    } catch { $status = 'erro' }
    $rows += [pscustomobject]@{ mac = [string]$mac; bs = $bs; qcy = $qcy; status = $status }
  }
} catch { }
ConvertTo-Json -InputObject @($rows) -Compress -Depth 4
""".replace("__SVC__", _BLE_SERVICE).replace("__CHAR__", _BLE_LEVEL) \
   .replace("__QSVC__", _QCY_SERVICE).replace("__QCHAR__", _QCY_BATTERY)

_BT_PNP_CACHE = (0.0, [])
_WGI_CACHE = (0.0, [])
_BLE_CACHE = {}                 # MAC -> (instante, {"bs": int|None, "qcy": [(rótulo, pct, carga)]})
_BLE_IO = threading.Lock()


def _bt_quiet(name):
    return not name or any(w in name.lower() for w in BT_NOISE)


def invalidate_caches():
    """Limpa caches das fontes Windows (hotplug USB/BLE e retomada da suspensão)."""
    global _BT_PNP_CACHE, _WGI_CACHE
    _BT_PNP_CACHE = (0.0, [])
    _WGI_CACHE = (0.0, [])
    with _BLE_IO:
        _BLE_CACHE.clear()


def _bt_pnp_rows():
    global _BT_PNP_CACHE
    now = time.time()
    if now - _BT_PNP_CACHE[0] < 3:
        return _BT_PNP_CACHE[1]
    rows = _powershell_json(_PS_BT_PNP, timeout=12) if IS_WIN else []
    rows = [r for r in rows if isinstance(r, dict)]
    _BT_PNP_CACHE = (now, rows)
    trace("bluetooth/PnP", f"{len(rows)} nó(s) em {time.time() - now:.2f}s")
    return rows


def _bt_groups(rows):
    """Agrupa os nós PnP (BTHENUM/BTHLE) por endereço; uma linha por aparelho."""
    groups = {}
    for row in rows:
        m = _BT_MAC_RE.match(str(row.get("id") or ""))
        if not m:
            continue
        transport, mac = m.group(1).upper(), m.group(2).upper()
        g = groups.setdefault(mac, {"mac": mac, "le": False, "classic": False,
                                    "names": [], "name": "", "battery": None,
                                    "charging": None, "nodes": 0})
        g["le"] = g["le"] or transport == "BTHLE"
        g["classic"] = g["classic"] or transport == "BTHENUM"
        g["nodes"] += 1
        name = str(row.get("name") or "").strip()
        if not _bt_quiet(name):
            root = bool(re.fullmatch(r"(BTHENUM|BTHLE)\\DEV_[0-9A-Fa-f]{12}", str(row.get("id")), re.I))
            g["names"].append((root, name))
        b = _coerce_pct(row.get("battery"))
        if b is not None and g["battery"] is None:
            g["battery"] = b
            c = _coerce_charge(row.get("charging"))
            g["charging"] = bool(c) if c is not None else False
    for g in groups.values():
        roots = [n for root, n in g["names"] if root]
        others = [n for root, n in g["names"] if not root]
        g["name"] = (roots or others or [""])[0] or f"Bluetooth {g['mac'][-4:]}"
        g.pop("names", None)
    return groups


def _parse_qcy(raw_hex):
    """Bytes 0/1/2 = esquerdo/direito/estojo; bit 7 = carregando; bits 0-6 = %."""
    if not raw_hex:
        return []
    try:
        b = bytes.fromhex(raw_hex)
    except ValueError:
        return []
    out = []
    for idx, label in ((0, "esquerdo"), (1, "direito"), (2, "estojo")):
        if idx >= len(b):
            continue
        lvl, charging = b[idx] & 0x7F, bool(b[idx] & 0x80)
        if lvl == 0 and not charging:
            continue                       # bud/estojo ausente ou desligado
        out.append((label, min(lvl, 100), charging))
    return out


def _parse_ble_payload(data):
    """Converte a saída do script GATT (hex) em {"bs": pct|None, "qcy": [...]}."""
    if not isinstance(data, dict):
        return {"bs": None, "qcy": []}
    bs = None
    raw = data.get("bs")
    if isinstance(raw, str):
        try:
            b = bytes.fromhex(raw)
            if b and b[0] <= 100:
                bs = b[0]
        except ValueError:
            pass
    qcy = _parse_qcy(data.get("qcy") if isinstance(data.get("qcy"), str) else None)
    return {"bs": bs, "qcy": qcy}


def _ble_gatt_refresh(groups):
    """Atualiza o cache GATT dos aparelhos BLE presentes (fora da thread da interface)."""
    if not IS_WIN:
        return
    now = time.time()
    due = []
    with _BLE_IO:
        for mac, g in groups.items():
            if not g["le"]:
                continue
            gatt = _BLE_CACHE.get(mac)
            qcy = "qcy" in g["name"].lower()
            if g["battery"] is not None and not qcy:
                continue
            if gatt is None:
                due.append((0 if qcy else 1, mac))
            else:
                ts, data = gatt
                interval = BLE_GATT_INTERVAL if (data.get("bs") is not None or data.get("qcy")) else BLE_GATT_RETRY
                if now - ts >= interval:
                    due.append((0 if qcy else 1, mac))
        due = [mac for _, mac in sorted(due)[:8]]
        if not due:
            return
        t0 = time.time()
        script = _PS_BLE_GATT.replace("__MACS__", json.dumps(due))
        rows = _powershell_json(script, timeout=12)
        got = {}
        for row in rows:
            if isinstance(row, dict) and row.get("mac"):
                got[str(row["mac"]).upper()] = row
        for mac in due:
            parsed = _parse_ble_payload(got.get(mac))
            _BLE_CACHE[mac] = (now, parsed)
        for mac in [m for m, (ts, _) in _BLE_CACHE.items() if now - ts > 3600]:
            _BLE_CACHE.pop(mac, None)
        trace("bluetooth/GATT", f"{len(due)} endereço(s) em {time.time() - t0:.2f}s")


def _bluetooth_found():
    """Lê PnP + GATT e devolve {nome: (pct, carregando)} com componentes QCY."""
    if not IS_WIN:
        return {}
    groups = _bt_groups(_bt_pnp_rows())
    _ble_gatt_refresh(groups)
    found = {}
    with _BLE_IO:
        cache = {m: data for m, (ts, data) in _BLE_CACHE.items() if time.time() - ts <= 600}
    for mac, g in groups.items():
        base = g["name"]
        masked = mask_mac(mac)
        transport = "ble+classic" if (g["le"] and g["classic"]) else ("ble" if g["le"] else "classic")
        gatt = cache.get(mac) or {}
        qcy = list(gatt.get("qcy") or [])
        if qcy:
            for label, pct, ch in qcy:
                name = f"{base} ({label})"
                found[name] = (pct, ch)
                register_identity(name, transport, masked, label)
            continue                              # leitura real do QCY substitui o agregado
        pct, ch = g["battery"], bool(g["charging"])
        if pct is None and gatt.get("bs") is not None:
            pct, ch = gatt["bs"], False
        if pct is not None:
            found[base] = (pct, ch)
            register_identity(base, transport, masked, "")
    return found


def scan_bluetooth():
    """Bluetooth clássico/BLE: bateria do Windows e, se preciso, GATT somente leitura."""
    return _bluetooth_found()


def bluetooth_all():
    """Todos os dispositivos Bluetooth vistos: lista de (nome, pct ou None)."""
    if not IS_WIN:
        return []
    groups = _bt_groups(_bt_pnp_rows())
    found = _bluetooth_found()
    rows, seen = [], set()
    for g in groups.values():
        base = g["name"]
        if base in found:
            rows.append((base, found[base][0]))
            seen.add(base)
        elif any(n.startswith(base + " (") for n in found):
            for n, (p, _) in found.items():
                if n.startswith(base + " (") and n not in seen:
                    rows.append((n, p))
                    seen.add(n)
        else:
            rows.append((base, None))
            seen.add(base)
    return rows


def bluetooth_diagnose():
    """Linhas do relatório: nós PnP agrupados e tentativas GATT."""
    if not IS_WIN:
        return ["  (somente Windows)"]
    groups = _bt_groups(_bt_pnp_rows())
    _ble_gatt_refresh(groups)
    if not groups:
        return ["  nenhum nó Bluetooth/BLE presente"]
    lines = []
    with _BLE_IO:
        cache = {m: data for m, (ts, data) in _BLE_CACHE.items()}
    for mac, g in groups.items():
        mac_hidden = mask_mac(mac)                                # não gravar o endereço completo
        tr = ("clássico" if g["classic"] else "") + ("+BLE" if g["le"] and g["classic"] else ("BLE" if g["le"] else ""))
        extra = []
        if g["battery"] is not None:
            extra.append(f"PnP {g['battery']}%" + (" carregando" if g["charging"] else ""))
        gatt = cache.get(mac)
        if gatt is not None:
            if gatt.get("bs") is not None:
                extra.append(f"GATT BS {gatt['bs']}%")
            if gatt.get("qcy"):
                extra.append("QCY " + ", ".join(f"{lab} {pct}%{' (carga)' if ch else ''}"
                                               for lab, pct, ch in gatt["qcy"]))
            if gatt.get("bs") is None and not gatt.get("qcy") and g["le"]:
                extra.append("GATT sem Battery Service legível")
        elif g["le"] and g["battery"] is None:
            extra.append("GATT ainda não consultado")
        lines.append(f"  {g['name']} [{mac_hidden} {tr}]: " + ("; ".join(extra) if extra else "sem bateria"))
    return lines


def _xinput_slots():
    """Níveis aproximados do XInput: lista de (slot, pct)."""
    if not IS_WIN:
        return []

    class BatteryInfo(ctypes.Structure):
        _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]

    try:
        xinput = ctypes.WinDLL("xinput1_4")
    except OSError:
        return []
    fn = xinput.XInputGetBatteryInformation
    fn.restype = ctypes.c_uint
    fn.argtypes = [ctypes.c_uint, ctypes.c_ubyte, ctypes.POINTER(BatteryInfo)]
    levels = {0: 5, 1: 25, 2: 60, 3: 100}
    rows = []
    for i in range(4):
        info = BatteryInfo()
        if fn(i, 0, ctypes.byref(info)) == 0 and info.BatteryType in (2, 3, 0xFF):
            pct = levels.get(info.BatteryLevel)
            if pct is not None:
                rows.append((i + 1, pct))
    return rows


def _wgi_raw():
    """Relatórios do Windows.Gaming.Input para todos os controles (cache curto)."""
    global _WGI_CACHE
    now = time.time()
    if now - _WGI_CACHE[0] < 8:
        return _WGI_CACHE[1]
    rows = _powershell_json(_PS_WGI, timeout=8) if IS_WIN else []
    rows = [r for r in rows if isinstance(r, dict)]
    _WGI_CACHE = (now, rows)
    trace("WGI", f"{len(rows)} controle(s) em {time.time() - now:.2f}s")
    return rows


def _wgi_readings():
    """Percentual exato a partir de RemainingCapacity/FullChargeCapacity (mWh)."""
    out = []
    for r in _wgi_raw():
        rem, full = _as_int(r.get("remain")), _as_int(r.get("full"))
        if rem is None or full is None or full <= 0 or rem < 0:
            continue
        if rem == 1000 and full == 1000:          # placeholder de vários controles Xbox
            continue
        if rem > full:
            if rem - full > max(50, full // 20):
                continue
            rem = full
        pct = max(0, min(100, int(round(rem * 100.0 / full))))
        name = str(r.get("name") or "").strip() or f"Controle {int(r.get('vid') or 0):04x}:{int(r.get('pid') or 0):04x}"
        out.append({"name": name, "pct": pct, "charging": str(r.get("status") or "") == "Charging",
                    "vid": _as_int(r.get("vid")) or 0, "pid": _as_int(r.get("pid")) or 0,
                    "remain": rem, "full": full, "status": str(r.get("status") or "")})
    return out


def _wgi_8bitdo_placeholder():
    """O WGI vê o placeholder 1000/1000 de um receptor 8BitDo em XInput que já deu o nível exato?
    (O 2C 0x310a nunca é consultado: fica com o nível aproximado do XInput.)"""
    if not _bitdo._8BITDO_DONGLE_READ:
        return False
    for r in _wgi_raw():
        if (_as_int(r.get("vid")) == EIGHTBITDO_VID
                and _as_int(r.get("pid")) in _bitdo.EIGHTBITDO_DONGLE_NAMES
                and _as_int(r.get("remain")) == 1000 and _as_int(r.get("full")) == 1000):
            return True
    return False


def wgi_diagnose():
    lines = []
    for r in _wgi_raw():
        lines.append(f"  WGI \"{r.get('name') or '?'}\" (VID {_as_int(r.get('vid')) or 0:04x} "
                     f"PID {_as_int(r.get('pid')) or 0:04x}): restante={r.get('remain')} "
                     f"total={r.get('full')} estado={r.get('status') or '?'}"
                     + (f" erro={r.get('error')}" if r.get("error") else ""))
    if not lines:
        lines.append("  nenhum controle visível no Windows.Gaming.Input")
    return lines


def _wgi_found(wgi_rows, slot_of=None):
    """Monta {nome: (pct, carregando)} dos controles WGI, sem repetir nomes iguais."""
    found, counts = {}, {}
    for i, w in enumerate(wgi_rows):
        base = w["name"]
        counts[base] = counts.get(base, 0) + 1
        name = base if counts[base] == 1 else f"{base} #{counts[base]}"
        found[name] = (w["pct"], w["charging"])
        APPROX_NAMES.discard(name)
        vp = f"{w['vid']:04x}:{w['pid']:04x}"
        if slot_of is not None:
            register_identity(name, "xinput", f"slot{slot_of[i]}", vp)
        else:
            register_identity(name, "wgi", vp, f"#{counts[base]}")
    return found


def scan_xinput():
    """Controles: WGI dá % exato; XInput dá 4 níveis aproximados.

    Com vários controles, o WGI só é correlacionado ao XInput quando as duas
    listas têm o mesmo tamanho (emparelhamento por ordem de slot/lista); se não,
    usa-se o XInput aproximado, sem inventar associação.
    """
    if not IS_WIN:
        return {}
    xi = sorted(_xinput_slots())
    wgi = _wgi_readings()
    if not wgi and len(xi) == 1 and _wgi_8bitdo_placeholder():
        return {}       # receptor 8BitDo em XInput: o nível exato já veio de scan_8bitdo
    if wgi and (not xi or len(xi) == len(wgi)):
        found = _wgi_found(wgi, [s for s, _ in xi] if xi else None)
        trace("controles", f"WGI: {found}")
        return found
    found = {}
    for slot, pct in xi:
        name = f"Controle {slot}"
        APPROX_NAMES.add(name)
        found[name] = (pct, False)
        register_identity(name, "xinput", name, f"slot{slot}")
    trace("controles", f"XInput aproximado: {found}"
          + (f" (WGI com {len(wgi)} controle(s), XInput com {len(xi)})" if wgi else ""))
    return found


