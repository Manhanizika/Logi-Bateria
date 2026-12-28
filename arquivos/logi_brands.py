"""Logi Bateria: marcas adicionais - Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron,
Finalmouse e Scyrox (somente leitura).

Implementacao independente baseada em fatos de protocolo documentados por
projetos abertos (HaloBattery / Wireless-Device-Battery-Monitor, G-Helper,
BatteryTray, OpenMouse, BatteryHub). Nenhum perfil, luz, firmware, pareamento ou
configuracao e alterado: apenas as consultas de leitura documentadas sao
enviadas. Implementado sem hardware de teste; cada modelo tem seu parser
isolado para facilitar ajustes.

Familias:
  * Glorious (258a): feature report 0, pedido 00 00 00 02 02 00 83..., resposta
    00 a1 ... 83 ... com nivel no byte 8 e carga no byte 7; cabo conhecido
    marca carregando.
  * ASUS ROG/TUF (0b05): mouses 00 12 07 (escala 1 ou 25), teclados diretos
    00 12 01, receptores OMNI (1ace) e SpeedNova (1ad0), Harpe II (1ad0/1c69),
    headsets Pelta/Delta II (CC 12 07/08/09) e TUF H3 / Strix Go 2.4.
  * MSI (0db0): consulta 00 00 0f 20..., GM41 passivo A0 .. 07 e VERSA/STRIKE
    PRO 00 00 0d b0 ... 05.
  * ZOWIE (04a5): EC-CW (00 a5 03), DW/U2 (08 b4 15 -> resposta 09 .. c8) e
    carga inferida por tendencia de tensao.
  * Keychron (3434): B3 06, Link 4K D038, Nordic 8K, legado 51 06, teclados
    A4/A7 e receptores com slots B2.
  * Finalmouse (361d): UltralightX (link 36, status 38, tensao 5, carga 37) e
    Starlight X (GET 57/96 e rajada de status no report 2).
  * Scyrox (395a:0006): leitura de perfil 08 01 ... 09 com nivel no byte 20.
"""
import threading
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_core import (APPROX_NAMES, IS_WIN, KNOWN_KINDS, PROTOCOL_NOTES,
                       register_identity)
from logi_extra import _Dev, _anchor, _instance


BRANDS_DIAG = []

BRAND_TRANSPORTS = ("glorious", "asus", "msi", "zowie", "keychron",
                    "finalmouse", "scyrox")


def _note(line):
    BRANDS_DIAG.append("  " + str(line))


def _path_text(info):
    path = info.get("path")
    if isinstance(path, bytes):
        return path.decode("utf-8", "ignore")
    return str(path or "")


def _unique_name(base, used):
    base = str(base or "").strip() or "Periferico"
    if base not in used:
        used.add(base)
        return base
    n = 2
    while f"{base} #{n}" in used:
        n += 1
    name = f"{base} #{n}"
    used.add(name)
    return name


def _record(found, used, base, pct, charging, proto, pid, info, transport,
            kind="mouse", slot="", anchor=None, via="", approx=False):
    name = _unique_name(base, used)
    found[name] = (pct, bool(charging))
    if approx:
        APPROX_NAMES.add(name)
    else:
        APPROX_NAMES.discard(name)
    KNOWN_KINDS[name] = kind
    PROTOCOL_NOTES[name] = proto
    register_identity(name, transport,
                      anchor or _anchor(info, f"{transport[:2]}-{pid:04x}"), slot)
    level = "--" if pct is None else f"{pct}%"
    _note(f"{transport.capitalize()}: [OK] {name}: {level}"
          + (" (carregando)" if charging else "")
          + (f" via {via}" if via else ""))
    return name


def _wait_for(dev, accept, timeout, size=64, poll=0.01):
    """Le reports (nao bloqueante) ate accept(r) devolver algo ou estourar timeout."""
    end = time.time() + timeout
    while time.time() < end:
        r = dev.read(size, 0)
        if r:
            got = accept(r)
            if got is not None:
                return got
        else:
            time.sleep(poll)
    return None


def _first_reply(dev, timeout, size=64, poll=0.005):
    end = time.time() + timeout
    while time.time() < end:
        r = dev.read(size, 0)
        if r:
            return r
        time.sleep(poll)
    return b""


def _find_infos(vid, diag_name):
    try:
        return [i for i in hid.enumerate(vid) if isinstance(i, dict)]
    except Exception as e:
        _note(f"{diag_name}: enumeracao HID falhou: {e}")
        return []


# --------------------------------------------------------------------------
# Glorious (VID 258A) - feature report 0, pedido ... 83 ...
# --------------------------------------------------------------------------
GLORIOUS_VID = 0x258A

GLORIOUS_MODELS = {
    0x2022: ("Glorious Model O Wireless", {0x2011: "Model O"}),
    0x2024: ("Glorious Model O- Wireless", {0x2013: "Model O-"}),
    0x2023: ("Glorious Model D Wireless", {0x2012: "Model D"}),
    0x2025: ("Glorious Model D- Wireless", {0x2014: "Model D-"}),
    0x2033: ("Glorious Model O 2 Wireless", {0x2019: "Model O 2 PRO"}),
    0x2034: ("Glorious Model D 2 PRO", {0x201A: "Model D 2 PRO"}),
    0x2036: ("Glorious Model D 2 PRO", {0x201A: "Model D 2 PRO",
                                      0x201C: "Model D 2 PRO 4K/8KHz"}),
    0x2027: ("Glorious Model O PRO Wireless", {0x2015: "Model O PRO"}),
    0x2031: ("Glorious Series One PRO Wireless", {0x2018: "Series One PRO"}),
    0x2039: ("Glorious Series 2 PRO", {0x201D: "Series 2 PRO"}),
    0x2035: ("Glorious Model O 2 PRO 4K/8KHz", {0x201B: "Model O 2 PRO 4K/8KHz"}),
}

_GLORIOUS_LOCK = threading.Lock()
_GLORIOUS_LAST = {}                    # pid -> (nivel, carregando, quando)


def glorious_request(length=65):
    frame = bytearray(max(int(length), 7))
    frame[3] = 2
    frame[4] = 2
    frame[6] = 0x83
    return bytes(frame)


def parse_glorious_reply(response):
    """(nivel, carregando) da resposta ao pedido 83, ou None."""
    r = bytes(response or b"")
    if (len(r) > 8 and r[0] == 0 and r[1] == 0xA1 and r[6] == 0x83
            and r[8] <= 100):
        return r[8], r[7] != 0
    return None


def is_glorious_battery_frame(response):
    r = bytes(response or b"")
    return len(r) > 6 and r[0] == 0 and r[6] == 0x83


def _glorious_ask(dev, length=65):
    request = glorious_request(length)
    for _attempt in range(2):
        try:
            sent = dev.dev.send_feature_report(request)
        except Exception as e:
            _note(f"Glorious: feature report recusado: {e}")
            return None
        if not sent or sent < 0:
            _note(f"Glorious: feature report incompleto ({sent})")
            return None
        time.sleep(0.10)
        try:
            response = bytes(dev.dev.get_feature_report(0, length) or b"")
        except Exception as e:
            _note(f"Glorious: get_feature_report falhou: {e}")
            response = b""
        got = parse_glorious_reply(response)
        if got is not None:
            return got
        if response:
            if is_glorious_battery_frame(response):
                _note("Glorious: quadro de bateria presente, mas nivel fora da faixa")
            else:
                _note(f"Glorious: resposta inesperada {response[:12].hex()}")
    return None


def scan_glorious(clear=True):
    """Mouses Glorious (VID 258A) via feature report 0. {nome: (pct, carregando)}."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = _find_infos(GLORIOUS_VID, "Glorious")
    if not infos:
        return found
    pids_present = {i.get("product_id") for i in infos}
    now = time.time()
    for pid in sorted(p for p in GLORIOUS_MODELS if p in pids_present):
        model_name, wired = GLORIOUS_MODELS[pid]
        mine = [i for i in infos if i.get("product_id") == pid]
        candidates = [i for i in mine if (i.get("usage_page") or 0) >= 0xFF00]
        if not candidates:
            _note(f"Glorious: pid {pid:04x} '{model_name}' sem colecao vendor")
            continue
        _note(f"Glorious: pid {pid:04x} '{model_name}'")
        parsed = None
        for info in candidates:
            dev = None
            try:
                dev = _Dev(info["path"])
                parsed = _glorious_ask(dev)
            except Exception as e:
                _note(f"Glorious {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if parsed is not None:
                break
        cable = bool(pids_present & set(wired))
        if parsed is None:
            with _GLORIOUS_LOCK:
                prev = _GLORIOUS_LAST.get(pid)
            if prev and (cable or now - prev[2] < 300):
                level, charging = prev[0], cable
                _note(f"Glorious {pid:04x}: sem resposta; mantido {level}%")
            else:
                _note(f"Glorious {pid:04x}: sem resposta de bateria")
                continue
        else:
            level, charging = parsed[0], bool(parsed[1] or cable)
            with _GLORIOUS_LOCK:
                _GLORIOUS_LAST[pid] = (level, charging, now)
        _record(found, used, model_name, level, charging,
                "Glorious report 0 (83)", pid, mine[0], "glorious",
                slot="cabo" if cable else "recv",
                via="cabo" if cable else "receptor 2.4 GHz")
    return found


# --------------------------------------------------------------------------
# ZOWIE (VID 04A5) - EC-CW 00 A5 03 e DW/U2 08 B4 15
# --------------------------------------------------------------------------
ZOWIE_VID = 0x04A5
ZOWIE_CW_CABLE = 0x8005
ZOWIE_CW_RECEIVER = 0x8006
ZOWIE_DW_RECEIVER = 0x800A
ZOWIE_U2_RECEIVER = 0x8008
ZOWIE_CW_PIDS = (ZOWIE_CW_CABLE, ZOWIE_CW_RECEIVER)
ZOWIE_DW_PIDS = (ZOWIE_DW_RECEIVER, ZOWIE_U2_RECEIVER)
ZOWIE_VOLTAGES = (4200, 4000, 3890, 3760, 3680, 3500)
ZOWIE_PERCENTS = (100, 75, 50, 25, 10, 0)

_ZOWIE_LOCK = threading.Lock()
_ZOWIE_TREND = {}                      # pid -> (carregando, pico, vale)


def zowie_percent_for(mv):
    """Curva de tensao do ZOWIE (interpolacao com arredondamento bancario)."""
    if mv >= ZOWIE_VOLTAGES[0]:
        return 100
    if mv <= ZOWIE_VOLTAGES[-1]:
        return 0
    for i in range(len(ZOWIE_VOLTAGES) - 1):
        lo, hi = ZOWIE_VOLTAGES[i + 1], ZOWIE_VOLTAGES[i]
        if lo <= mv <= hi:
            value = (ZOWIE_PERCENTS[i + 1]
                     + (mv - lo) * (ZOWIE_PERCENTS[i] - ZOWIE_PERCENTS[i + 1])
                     / (hi - lo))
            return int(round(value))
    return 0


def zowie_cw_request():
    r = bytearray(65)
    r[1] = 0xA5
    r[2] = 3
    return bytes(r)


def zowie_dw_request():
    r = bytearray(16)
    r[0] = 8
    r[1] = 0xB4
    r[2] = 0x15
    return bytes(r)


def parse_zowie_cw_reply(reply, cable=False):
    """(nivel, carregando, mV) da resposta 00 A5 / EC-CW, ou None."""
    r = bytes(reply or b"")
    if len(r) < 3:
        return None
    mv = r[0] | (r[1] << 8)
    if mv == 0:
        return None                        # mouse desconectado do receptor
    if mv < 3000 or mv > 4500:
        return None
    level = r[2] if 1 <= r[2] <= 100 else zowie_percent_for(mv)
    return level, bool(cable), mv


def parse_zowie_dw_reply(reply):
    """(nivel, mV) da resposta 09 .. C8 de DW/U2, ou None."""
    r = bytes(reply or b"")
    if len(r) < 5 or r[0] != 9 or r[1] == 0xE6 or r[4] != 0xC8:
        return None
    mv = ((r[1] << 8) | r[2]) * 10
    if mv == 0:
        return None
    return zowie_percent_for(mv), mv


def zowie_trend(pid, mv):
    """Carregando por tendencia de tensao do DW/U2, por PID."""
    with _ZOWIE_LOCK:
        state = _ZOWIE_TREND.get(pid)
        if state is None:
            initial = mv >= 4250
            _ZOWIE_TREND[pid] = (initial, mv, mv)
            return initial
        charging, peak, trough = state
        if charging:
            peak = max(peak, mv)
            if mv <= peak - 20:
                charging = False
                trough = mv
        else:
            trough = min(trough, mv)
            if mv >= trough + 50:
                charging = True
                peak = mv
        _ZOWIE_TREND[pid] = (charging, peak, trough)
        return charging


def _zowie_usage_ok(info):
    page = info.get("usage_page") or 0
    return page == 0xFF or page >= 0xFF00


def scan_zowie(clear=True):
    """Mouses ZOWIE EC-CW / DW / U2 (VID 04A5). {nome: (pct, carregando)}."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = _find_infos(ZOWIE_VID, "ZOWIE")
    if not infos:
        return found
    for pid in ZOWIE_CW_PIDS:
        mine = [i for i in infos if i.get("product_id") == pid
                and _zowie_usage_ok(i)]
        if not mine:
            continue
        got = None
        for info in mine:
            dev = None
            try:
                dev = _Dev(info["path"])
                dev.write(zowie_cw_request(), pad=(65,))
                got = _wait_for(dev, lambda r, cable=(pid == ZOWIE_CW_CABLE):
                                parse_zowie_cw_reply(r, cable), 1.0, size=64)
            except Exception as e:
                _note(f"ZOWIE {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is not None:
                break
        if got is None:
            _note(f"ZOWIE {pid:04x}: sem resposta ao pedido 00 A5 03")
            continue
        level, charging, mv = got
        _note(f"ZOWIE {pid:04x}: {level}% charging={charging} mv={mv}")
        _record(found, used, "ZOWIE EC-CW", level, charging,
                "ZOWIE EC-CW (00 A5 03)", pid, mine[0], "zowie",
                slot="cabo" if pid == ZOWIE_CW_CABLE else "recv",
                via="cabo" if pid == ZOWIE_CW_CABLE else "receptor 2.4 GHz")
    for pid in ZOWIE_DW_PIDS:
        cmd = [i for i in infos if i.get("product_id") == pid
               and i.get("usage_page") == 0xFF03]
        rep = [i for i in infos if i.get("product_id") == pid
               and i.get("usage_page") == 0xFF04]
        if not cmd or not rep:
            if any(i.get("product_id") == pid for i in infos):
                _note(f"ZOWIE {pid:04x}: colecoes FF03/FF04 nao encontradas")
            continue
        out_dev = in_dev = None
        got = None
        try:
            out_dev = _Dev(cmd[0]["path"])
            in_dev = _Dev(rep[0]["path"])
            out_dev.write(zowie_dw_request(), pad=(16,))
            got = _wait_for(in_dev, parse_zowie_dw_reply, 1.0, size=16)
        except Exception as e:
            _note(f"ZOWIE {pid:04x}: {e}")
        finally:
            if out_dev:
                out_dev.close()
            if in_dev:
                in_dev.close()
        if got is None:
            _note(f"ZOWIE {pid:04x}: sem resposta ao pedido 08 B4 15")
            continue
        level, mv = got
        charging = zowie_trend(pid, mv)
        first_info = next(i for i in infos if i.get("product_id") == pid)
        name = ("ZOWIE U2" if pid == ZOWIE_U2_RECEIVER
                else (first_info.get("product_string") or "ZOWIE DW mouse").strip())
        _note(f"ZOWIE {pid:04x}: {level}% charging={charging} mv={mv}")
        _record(found, used, name, level, charging,
                "ZOWIE DW/U2 (08 B4 15)", pid, cmd[0], "zowie",
                slot="recv", via="receptor 2.4 GHz")
    return found


# --------------------------------------------------------------------------
# Scyrox V12M (VID 395A, PID 0006) - leitura de perfil 08 01 ... 09
# --------------------------------------------------------------------------
SCYROX_VID = 0x395A
SCYROX_PID = 0x0006
SCYROX_REPORT_LENGTH = 64
SCYROX_KEEP_SECONDS = 1800

_SCYROX_LOCK = threading.Lock()
_SCYROX_LAST = {}                      # "scyrox:v12m" -> (nivel, quando)


def scyrox_request():
    r = bytearray(SCYROX_REPORT_LENGTH)
    r[0] = 0x08
    r[1] = 0x01
    r[63] = 0x09
    return bytes(r)


def scyrox_frame(report):
    r = bytes(report or b"")
    if len(r) > 1 and r[0] == 0 and r[1] == 0x08:
        return r[1:]
    return r


def scyrox_is_stream_end(report):
    b = scyrox_frame(report)
    return len(b) >= SCYROX_REPORT_LENGTH and b[0] == 0x08 and b[1] == 0x01 and b[3] == 0


def parse_scyrox_profile(report):
    """Nivel da bateria do perfil ativo do Scyrox V12M, ou None."""
    b = scyrox_frame(report)
    if len(b) < SCYROX_REPORT_LENGTH or b[0] != 0x08 or b[1] != 0x01:
        return None
    if b[3] == 0:
        return None                        # fim da lista de perfis
    if b[62] == 1 or b[4] > 3 or b[4] != b[5] or not (1 <= b[7] <= 5):
        return None
    level = b[20]
    return level if level <= 100 else None


def scan_scyrox(clear=True):
    """Mouse Scyrox V12M (395A:0006). {nome: (pct, False)}."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = _find_infos(SCYROX_VID, "Scyrox")
    cand = [i for i in infos if i.get("product_id") == SCYROX_PID
            and i.get("usage_page") == 0xFF00 and i.get("usage") == 0x0002]
    if not cand:
        return found
    info = cand[0]
    level = None
    dev = None
    try:
        dev = _Dev(info["path"])
        for _ in range(4):                 # descarta reports antigos
            if not dev.read(SCYROX_REPORT_LENGTH, 30):
                break
        dev.write(scyrox_request(), pad=(SCYROX_REPORT_LENGTH,))
        end = time.time() + 1.5
        while time.time() < end:
            reply = dev.read(SCYROX_REPORT_LENGTH, 0)
            if not reply:
                time.sleep(0.005)
                continue
            got = parse_scyrox_profile(reply)
            if got is not None:
                level = got
                break
            if scyrox_is_stream_end(reply):
                break
    except Exception as e:
        _note(f"Scyrox: {e}")
    finally:
        if dev:
            dev.close()
    now = time.time()
    if level is None:
        with _SCYROX_LOCK:
            prev = _SCYROX_LAST.get("scyrox:v12m")
        if prev and now - prev[1] <= SCYROX_KEEP_SECONDS:
            level = prev[0]
            _note(f"Scyrox: sem perfil ativo; mantido ultimo nivel {level}%")
        else:
            _note("Scyrox: sem quadro de perfil ativo")
            return found
    else:
        with _SCYROX_LOCK:
            _SCYROX_LAST["scyrox:v12m"] = (level, now)
    _record(found, used, "Scyrox V12M", level, False,
            "Scyrox perfil (08 01 ... 09)", SCYROX_PID, info, "scyrox",
            slot="recv", via="receptor 2.4 GHz")
    return found


# --------------------------------------------------------------------------
# MSI (VID 0DB0) - consulta 00 00 0F 20, GM41 passivo e VERSA/STRIKE PRO
# --------------------------------------------------------------------------
MSI_VID = 0x0DB0

MSI_MODELS = {
    0x9E22: ("msi:9e22", "MSI VERSA 300 ELITE WIRELESS", False, "query", 0xFF0D, 0x00B0),
    0x0D3C: ("msi:0d31", "MSI Clutch GM31 Lightweight Wireless", False, "query", 0xFF00, 0x0001),
    0x0D3B: ("msi:0d31", "MSI Clutch GM31 Lightweight Wireless", True, "query", 0xFF00, 0x0001),
    0x0D4C: ("msi:0d41", "MSI Clutch GM41 Lightweight Wireless", False, "passive", 0xFF10, 0x0006),
    0x0D4B: ("msi:0d41", "MSI Clutch GM41 Lightweight Wireless", True, "passive", 0xFF10, 0x0006),
}

MSI_PRO_MODELS = {
    0x1FC6: ("msi:1fc6", "MSI VERSA PRO WIRELESS", "mouse"),
    0x1620: ("msi:1620", "MSI STRIKE PRO WIRELESS", "keyboard"),
}

_MSI_PRO_LOCK = threading.Lock()
_MSI_PRO_CACHE = {}                    # chave -> (path, quando, nivel, carregando)


def msi_request(length=65):
    r = bytearray(max(int(length), 3))
    r[1] = 0x0F
    r[2] = 0x20
    return bytes(r)


def msi_pro_request():
    r = bytearray(65)
    r[1] = 0x0D
    r[2] = 0xB0
    r[3] = 1
    r[7] = 5
    return bytes(r)


def parse_msi_query(response):
    """(nivel, carregando) da consulta 0F 20, ou None."""
    r = bytes(response or b"")
    if len(r) < 15:
        return None
    if r[0] == 0 and r[1] == 0x0F:
        r = r[1:]
    if len(r) < 15 or r[0] != 0x0F or r[1] != 0x20:
        return None
    level = r[14] & 0x7F
    if level > 100:
        return None
    return level, (r[14] & 0x80) != 0


def msi_gm41_percent(raw):
    value = (int(raw) * 51 + 1810) // 100
    return max(0, min(100, value))


def parse_msi_passive(response):
    """(nivel, False) do GM41 passivo A0 .. 07, ou None."""
    r = bytes(response or b"")
    if len(r) >= 4 and r[0] == 0xA0 and r[2] == 7:
        return msi_gm41_percent(r[1]), False
    return None


def parse_msi_pro_reply(response):
    """(nivel, carregando) da resposta do VERSA/STRIKE PRO, ou None."""
    r = bytes(response or b"")
    if len(r) < 64:
        return None
    shift = -1 if len(r) == 64 else 0
    if r[7 + shift] != 5:
        return None
    level = r[9 + shift]
    state = r[10 + shift]
    if level == 0 or level > 100 or state not in (1, 2):
        return None
    return level, state == 1


def _msi_query(info, mode):
    dev = None
    try:
        dev = _Dev(info["path"])
        if mode == "query":
            dev.write(msi_request(65), pad=(65,))
            return _wait_for(dev, parse_msi_query, 1.0, size=64)
        return _wait_for(dev, parse_msi_passive, 2.0, size=64)
    except Exception as e:
        _note(f"MSI {info.get('product_id', 0):04x}: {e}")
        return None
    finally:
        if dev:
            dev.close()


def _msi_query_pro(info):
    dev = None
    try:
        dev = _Dev(info["path"])
        dev.write(msi_pro_request(), pad=(65,))
        return _wait_for(dev, parse_msi_pro_reply, 1.0, size=65)
    except Exception as e:
        _note(f"MSI PRO {info.get('product_id', 0):04x}: {e}")
        return None
    finally:
        if dev:
            dev.close()


def scan_msi(clear=True):
    """Mouses/teclados MSI (VID 0DB0). {nome: (pct, carregando)}."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = [i for i in _find_infos(MSI_VID, "MSI")
             if i.get("vendor_id", MSI_VID) == MSI_VID]
    if not infos:
        return found
    seen_keys = set()
    for pid, model in MSI_MODELS.items():
        key, name, cable, mode, page, usage = model
        if key in seen_keys:
            continue
        for info in infos:
            if (info.get("product_id") != pid
                    or info.get("interface_number") != 1
                    or info.get("usage_page") != page
                    or info.get("usage") != usage):
                continue
            got = _msi_query(info, mode)
            if got is None:
                _note(f"MSI {pid:04x} '{name}': sem resposta ({mode})")
                continue
            seen_keys.add(key)
            level, charging = got
            _note(f"MSI {pid:04x} '{name}': {level}% charging={charging}")
            _record(found, used, name, level, charging,
                    f"MSI {mode} ({pid:04x})", pid, info, "msi",
                    slot="cabo" if cable else "recv",
                    via="cabo" if cable else "receptor 2.4 GHz")
            break
    now = time.time()
    present = set()
    for pid, (key, name, kind) in MSI_PRO_MODELS.items():
        mine = [i for i in infos if i.get("product_id") == pid]
        endpoint = next((i for i in mine
                         if i.get("interface_number") == 1
                         and i.get("usage_page") == 0xFF
                         and i.get("usage") == 1), None)
        with _MSI_PRO_LOCK:
            cached = _MSI_PRO_CACHE.get(key)
        if endpoint is None:
            _note(f"{name}: nenhuma interface HID correspondente")
            if mine:
                present.add(key)
                if cached and now - cached[1] <= 300:
                    level, charging = cached[2], cached[3]
                    _note(f"{name}: sem interface agora; mantido {level}%")
                else:
                    with _MSI_PRO_LOCK:
                        _MSI_PRO_CACHE.pop(key, None)
                    continue
            else:
                with _MSI_PRO_LOCK:
                    _MSI_PRO_CACHE.pop(key, None)
                continue
        else:
            present.add(key)
            path_text = _path_text(endpoint)
            if cached and cached[0] != path_text:
                with _MSI_PRO_LOCK:
                    _MSI_PRO_CACHE.pop(key, None)
                cached = None
            got = _msi_query_pro(endpoint)
            if got is None:
                if cached and now - cached[1] <= 300:
                    level, charging = cached[2], cached[3]
                    _note(f"{name}: sem resposta; mantido {level}%")
                else:
                    continue
            else:
                level, charging = got
                with _MSI_PRO_LOCK:
                    _MSI_PRO_CACHE[key] = (path_text, now, level, charging)
        _record(found, used, name, level, charging, "MSI PRO (0D B0 ... 05)",
                pid, endpoint or mine[0], "msi", kind=kind, slot="recv",
                via="receptor 2.4 GHz")
    for key in list(_MSI_PRO_CACHE):
        if key not in present:
            with _MSI_PRO_LOCK:
                _MSI_PRO_CACHE.pop(key, None)
    return found


# --------------------------------------------------------------------------
# Finalmouse (VID 361D) - UltralightX e Starlight X
# --------------------------------------------------------------------------
FINALMOUSE_VID = 0x361D
FINALMOUSE_DONGLES = {0x0100: "Finalmouse UltralightX"}
FINALMOUSE_STARLIGHT = {0x0300: "Finalmouse Starlight X",
                        0x0301: "Finalmouse Starlight X"}
FINALMOUSE_VOLTS = (3.0, 3.62, 3.66, 3.74, 3.88, 4.17, 4.38)
FINALMOUSE_PERCENT = (0.2, 5, 10, 25, 50, 75, 100)
FINALMOUSE_VOLTAGE_CMD = 5
FINALMOUSE_LINK_CMD = 36
FINALMOUSE_CHARGING_CMD = 37
FINALMOUSE_STATUS_CMD = 38
FINALMOUSE_ROSTER_CMD = 57
FINALMOUSE_WAKE_ALL_CMD = 96

_FINALMOUSE_LOCK = threading.Lock()
_FINALMOUSE_LAST = {}                  # "finalmouse:pid" -> (nivel, carregando, quando)


def finalmouse_request(command, payload=()):
    payload = bytes(payload or b"")
    count = len(payload)
    frame = bytearray(max(64, 4 + count))
    frame[0] = 4
    frame[1] = (2 + count) & 0xFF
    frame[2] = (0x80 | int(command)) & 0xFF
    frame[3] = count & 0xFF
    frame[4:4 + count] = payload
    return bytes(frame)


def parse_finalmouse_frame(data):
    """(comando, payload) de uma resposta do UltralightX, ou None."""
    r = bytes(data or b"")
    if len(r) < 4 or r[0] != 5 or len(r) < 4 + r[3]:
        return None
    return r[2] & 0x7F, r[4:4 + r[3]]


def finalmouse_volts_to_percent(mv):
    """Curva de tensao do UltralightX/Starlight X, ou None se invalida."""
    if mv == 0 or mv == 0xFFFF:
        return None
    volts = mv / 1000.0
    if volts > FINALMOUSE_VOLTS[-1]:
        return 100
    if volts < FINALMOUSE_VOLTS[0]:
        return 0
    for i in range(len(FINALMOUSE_VOLTS) - 1):
        lo, hi = FINALMOUSE_VOLTS[i], FINALMOUSE_VOLTS[i + 1]
        if lo <= volts <= hi:
            value = (FINALMOUSE_PERCENT[i]
                     + (FINALMOUSE_PERCENT[i + 1] - FINALMOUSE_PERCENT[i])
                     * (volts - lo) / (hi - lo))
            return int(value + 0.5)
    return 100


def parse_finalmouse_battery_status(payload):
    p = bytes(payload or b"")
    if len(p) >= 3 and p[0] <= 100:
        return p[0]
    return None


def parse_finalmouse_vbat(payload):
    p = bytes(payload or b"")
    if len(p) < 2:
        return None
    return finalmouse_volts_to_percent(p[0] | (p[1] << 8))


def starlight_get(command):
    return bytes([1, 2, (0x80 | int(command)) & 0xFF, 0])


def starlight_new_state():
    return {"soc": -1, "millivolts": -1, "charging": -1, "link": -1}


def starlight_decode(report, state=None):
    """Interpreta um report de entrada 02 da rajada do Starlight X."""
    st = state if state is not None else starlight_new_state()
    r = bytes(report or b"")
    if len(r) < 4 or r[0] != 2:
        return st
    inner = min(r[1], len(r) - 2)
    if inner < 2:
        return st
    n = min(r[3], inner - 2)
    p = r[4:]

    def valid(mv):
        return 0 < mv < 5000

    cmd = r[2]
    if cmd == FINALMOUSE_VOLTAGE_CMD:
        if n >= 2:
            mv = p[0] | (p[1] << 8)
            if valid(mv):
                st["millivolts"] = mv
    elif cmd == FINALMOUSE_STATUS_CMD:
        if n >= 3 and p[0] <= 100:
            st["soc"] = p[0]
            mv = p[1] | (p[2] << 8)
            if valid(mv):
                st["millivolts"] = mv
    elif cmd == FINALMOUSE_CHARGING_CMD:
        if n >= 1:
            st["charging"] = p[0]
    elif cmd == FINALMOUSE_LINK_CMD:
        if n >= 1:
            st["link"] = p[0]
    return st


def starlight_level(state):
    if state["soc"] >= 0:
        return state["soc"]
    if state["millivolts"] > 0:
        return finalmouse_volts_to_percent(state["millivolts"])
    return None


def _finalmouse_ask(dev, command):
    try:
        if dev.write(finalmouse_request(command), pad=(64,)) < 0:
            return None
    except Exception as e:
        _note(f"Finalmouse cmd {command}: write falhou: {e}")
        return None

    def accept(r):
        frame = parse_finalmouse_frame(r)
        if frame is not None and frame[0] == command:
            return frame[1]
        return None

    return _wait_for(dev, accept, 0.5, size=64)


def _finalmouse_ulx_read(info):
    """(nivel, carregando, vinculado) do UltralightX."""
    dev = None
    try:
        dev = _Dev(info["path"])
        link = _finalmouse_ask(dev, FINALMOUSE_LINK_CMD)
        linked = None if not link else (link[0] != 0)
        if linked is False:
            return None, False, False
        payload = _finalmouse_ask(dev, FINALMOUSE_STATUS_CMD)
        level = parse_finalmouse_battery_status(payload) if payload is not None else None
        if level is None:
            payload = _finalmouse_ask(dev, FINALMOUSE_VOLTAGE_CMD)
            if payload is not None:
                level = parse_finalmouse_vbat(payload)
        if level is None:
            return None, False, linked
        charging_payload = _finalmouse_ask(dev, FINALMOUSE_CHARGING_CMD)
        charging = bool(charging_payload and charging_payload[0] == 1)
        return level, charging, True
    except Exception as e:
        _note(f"Finalmouse ULX: {e}")
        return None, False, None
    finally:
        if dev:
            dev.close()


def _finalmouse_starlight_read(info):
    dev = None
    try:
        dev = _Dev(info["path"])
        for cmd in (FINALMOUSE_ROSTER_CMD, FINALMOUSE_WAKE_ALL_CMD):
            if dev.write(starlight_get(cmd), pad=(64,)) < 0:
                _note(f"Finalmouse Starlight: cmd {cmd}: write recusado")
                return None
        state = starlight_new_state()
        end = time.time() + 1.0
        shortened = False
        while True:
            if state["soc"] >= 0 and state["charging"] >= 0:
                break
            if state["soc"] >= 0 and not shortened:
                end = min(end, time.time() + 0.15)
                shortened = True
            left = int(round((end - time.time()) * 1000))
            if left <= 0:
                break
            report = dev.read(64, min(left, 100))
            if report:
                starlight_decode(report, state)
            else:
                time.sleep(0.005)
        return state
    except Exception as e:
        _note(f"Finalmouse Starlight: {e}")
        return None
    finally:
        if dev:
            dev.close()


def _finalmouse_vendor(mine):
    vendor = [i for i in mine if i.get("usage_page") == 0xFF00]
    vendor.sort(key=lambda i: 0 if i.get("usage") == 1 else 1)
    return vendor


def scan_finalmouse(clear=True):
    """Mouses Finalmouse UltralightX e Starlight X (VID 361D)."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = [i for i in _find_infos(FINALMOUSE_VID, "Finalmouse")
             if i.get("vendor_id", FINALMOUSE_VID) == FINALMOUSE_VID]
    if not infos:
        return found
    now = time.time()
    for pid, model in FINALMOUSE_DONGLES.items():
        mine = [i for i in infos if i.get("product_id") == pid]
        if not mine:
            continue
        vendor = _finalmouse_vendor(mine)
        if not vendor:
            _note(f"Finalmouse {pid:04x}: nenhuma colecao FF00")
            continue
        _note(f"Finalmouse {pid:04x} '{model}'")
        level, charging, linked = _finalmouse_ulx_read(vendor[0])
        key = f"finalmouse:{pid:04x}"
        if level is not None:
            with _FINALMOUSE_LOCK:
                _FINALMOUSE_LAST[key] = (level, charging, now)
            _record(found, used, model, level, charging,
                    "Finalmouse ULX (36/38/5/37)", pid, vendor[0],
                    "finalmouse", slot="recv", via="receptor 2.4 GHz")
            continue
        if linked is False:
            _note("Finalmouse: mouse nao conectado ao receptor (desligado ou dormindo)")
        with _FINALMOUSE_LOCK:
            prev = _FINALMOUSE_LAST.get(key)
        if prev and now - prev[2] < 300:
            _note(f"Finalmouse {pid:04x}: mantido ultimo nivel {prev[0]}%")
            _record(found, used, model, prev[0], prev[1],
                    "Finalmouse ULX (36/38/5/37)", pid, vendor[0],
                    "finalmouse", slot="recv", via="receptor 2.4 GHz")
    for pid, model in FINALMOUSE_STARLIGHT.items():
        mine = [i for i in infos if i.get("product_id") == pid]
        if not mine:
            continue
        vendor = _finalmouse_vendor(mine)
        if not vendor:
            _note(f"Finalmouse {pid:04x}: nenhuma colecao FF00")
            continue
        _note(f"Finalmouse {pid:04x} '{model}'")
        key = f"finalmouse:{pid:04x}"
        got = None
        for info in vendor:
            state = _finalmouse_starlight_read(info)
            if state is None:
                continue
            level = starlight_level(state)
            if level is not None:
                got = (level, state["charging"] == 1, info)
                break
            if state["link"] == 0:
                _note("Finalmouse: mouse nao conectado ao receptor (desligado ou dormindo)")
                break
        if got is not None:
            level, charging, info = got
            with _FINALMOUSE_LOCK:
                _FINALMOUSE_LAST[key] = (level, charging, now)
            _record(found, used, model, level, charging,
                    "Finalmouse Starlight X (57/96)", pid, info,
                    "finalmouse", slot="recv", via="receptor 2.4 GHz")
            continue
        with _FINALMOUSE_LOCK:
            prev = _FINALMOUSE_LAST.get(key)
        if prev and now - prev[2] < 300:
            _note(f"Finalmouse {pid:04x}: mantido ultimo nivel {prev[0]}%")
            _record(found, used, model, prev[0], prev[1],
                    "Finalmouse Starlight X (57/96)", pid, vendor[0],
                    "finalmouse", slot="recv", via="receptor 2.4 GHz")
    return found


# --------------------------------------------------------------------------
# Keychron (VID 3434) - B3 06, Link 4K, Nordic 8K, legado 51 06 e teclados
# --------------------------------------------------------------------------
KEYCHRON_VID = 0x3434

KEYCHRON_PIDS = {
    0xD028: "Keychron Ultra-Link 8K",
    0xD048: "Keychron M5",
    0xD026: "Keychron Nape Pro",
    0xD029: "Keychron Link-KM mouse",
    0xD049: "Keychron M6 8K",
    0xD050: "Keychron M3 8K",
    0xD051: "Keychron M3 Mini 8K",
    0xD052: "Keychron M2 8K",
    0xD053: "Keychron M4 8K",
    0xD054: "Keychron M1 8K",
    0xD055: "Keychron M2 Mini 8K",
    0xD056: "Keychron M7 8K",
    0xD060: "Keychron M6",
}

KEYCHRON_BRIDGE_RECEIVERS = {
    0xD05A: "Keychron TurboLink 8K",
    0xD027: "Keychron Receiver",
    0xD024: "CANDYSIGN Link",
}

KEYCHRON_FOUR_K = 0xD038
KEYCHRON_LEGACY_PIDS = (0xD030, 0xD031)
KEYCHRON_KEYBOARD_PIDS = (0x0A50, 0x1260)
KEYCHRON_NORDIC_RECEIVERS = (0xD05B, 0xD078)
KEYCHRON_NORDIC_MICE = {0xD077: "Keychron G3 Air", 0x2801: "Keychron LM7 Air"}
KEYCHRON_RAW_PAGE = 0xFF60
KEYCHRON_RAW_USAGE = 0x0061
KEYCHRON_RECEIVER_KEYBOARD_PIDS = frozenset(range(0x0A50, 0x0A59)) | {0x1260}

KEYCHRON_LEGACY_NAMES = {
    0xD032: "Keychron M3", 0xD033: "Keychron M3", 0xD035: "Keychron M1",
    0xD036: "Keychron M3 mini", 0xD03E: "Keychron M3 mini",
    0xD03B: "Keychron M2", 0xD03D: "Keychron M2 mini",
    0xD03F: "Keychron M6", 0xD044: "Keychron M7",
}


def keychron_make_request():
    r = bytearray(64)
    r[0] = 0xB3
    r[1] = 6
    return bytes(r)


def keychron_parse_level(reply):
    """(nivel, carregando) da resposta B4 06, ou None."""
    r = bytes(reply or b"")
    if len(r) <= 20 or r[0] != 0xB4 or r[1] != 6:
        return None
    if (r[20] & 127) > 100:
        return None
    return r[20] & 127, (r[20] & 128) != 0


def keychron_strip_id(report):
    r = bytes(report or b"")
    if len(r) == 65 and r[0] == 0:
        return r[1:]
    return r


def keychron_make_4k_request(command, sub=0x01):
    wire = bytearray(65)
    wire[1] = int(command) & 0xFF
    wire[3] = 0x81
    wire[4] = int(sub) & 0xFF
    total = sum(wire[1:64])
    wire[64] = (0xA1 - total) & 0xFF
    return bytes(wire)


def keychron_parse_4k_state(reply):
    """(nivel, carregando, cheio) da resposta 41 00 81 01, ou None."""
    b = keychron_strip_id(reply)
    if len(b) < 13 or b[0] != 0x41 or b[3] != 0x01:
        return None
    if b[6] < 1 or b[6] > 100:
        return None
    return b[6], b[5] in (1, 2, 3), b[5] == 2


def keychron_parse_4k(reply):
    state = keychron_parse_4k_state(reply)
    return (state[0], state[1]) if state else None


def keychron_parse_nordic(reply, routed):
    """(nivel, carregando, cheio) do 8K Nordic (resposta 41 ou 01), ou None."""
    b = keychron_strip_id(reply)
    expected = 0x41 if routed else 0x01
    if len(b) < 12 or b[0] != expected or b[3] != 0x01:
        return None
    if b[11] < 1 or b[11] > 100:
        return None
    return b[11], b[10] in (1, 2), b[10] == 2


def keychron_parse_legacy(reply):
    """(mouse_pid, nivel, carregando) da resposta 51 06, ou None."""
    b = keychron_strip_id(reply)
    if len(b) < 13 or b[0] != 0x51 or b[1] != 6 or b[2] != 1:
        return None
    if (b[4] | (b[5] << 8)) != 0x3434 or b[11] > 100:
        return None
    return b[6] | (b[7] << 8), b[11], b[12] == 0x01


def keychron_parse_raw_keyboard(reply, pid):
    """(nivel, carregando) da resposta crua do teclado A4/A7, ou None."""
    b = bytes(reply or b"")
    if b and b[0] == 0:
        b = b[1:]
    if pid == 0x1260:
        if len(b) < 4 or b[0] != 0xA7 or b[1] != 0x31 or b[2] > 100:
            return None
        return b[2], b[3] != 0
    if len(b) < 5 or b[0] != 0xA4 or b[1] > 100:
        return None
    return b[1], b[4] == 1


def keychron_keyboard_name(pid):
    return "Keychron Q6 Ultra 8K" if pid == 0x1260 else "Keychron K5 Max"


def keychron_legacy_name(pid):
    return KEYCHRON_LEGACY_NAMES.get(pid, "Keychron mouse")


def keychron_slot_pid(reply, wanted):
    """PID de teclado conhecido nos slots B2 do receptor, ou None."""
    b = bytes(reply or b"")
    if b and b[0] == 0:
        b = b[1:]
    if len(b) < 2 or b[0] != 0xB2:
        return None
    slots = min(b[1], 5)
    for i in range(slots):
        off = 2 + 5 * i
        if off + 4 >= len(b):
            break
        vid = b[off] | (b[off + 1] << 8)
        pid = b[off + 2] | (b[off + 3] << 8)
        if vid == 0x3434 and pid in wanted and b[off + 4] == 1:
            return pid
    return None


def _kc_battery_collection(info):
    page = info.get("usage_page") or 0
    if page == 0xFFC1 and info.get("usage") == 1:
        return True
    return (info.get("interface_number") == 4 and page >= 0xFF00
            and page != KEYCHRON_RAW_PAGE)


def _kc_picks(mine, bridge=False):
    if bridge:
        cands = [i for i in mine if i.get("usage_page") == 0xFFC1
                 and i.get("usage") == 1]
    else:
        vendor4 = [i for i in mine if i.get("interface_number") == 4
                   and _kc_battery_collection(i)]
        cands = vendor4 or [i for i in mine if _kc_battery_collection(i)]
    out, seen = [], set()
    for info in cands:
        key = _instance(_path_text(info)) or _path_text(info)
        if key in seen:
            continue
        seen.add(key)
        out.append(info)
    return out


def _kc_query_b3(dev, output_ok):
    request = keychron_make_request()
    for attempt in range(3):
        if attempt:
            time.sleep(0.1)
        reply = b""
        try:
            sent = dev.dev.send_feature_report(request)
        except Exception as e:
            _note(f"Keychron: feature recusado: {e}")
            sent = -1
        feature_ok = sent is not None and sent >= 0
        if feature_ok:
            reply = _first_reply(dev, 0.5, size=64)
        if feature_ok and not reply and output_ok:
            _note("Keychron: feature aceito sem resposta; tentando output")
            feature_ok = False
        if not feature_ok:
            if not output_ok:
                continue
            try:
                sent = dev.write(request)
            except Exception as e:
                _note(f"Keychron: output recusado: {e}")
                continue
            if sent is None or sent < 0:
                continue
            reply = _first_reply(dev, 0.5, size=64)
        if not reply:
            continue
        got = keychron_parse_level(reply)
        if got is not None:
            return got
    return None


def _kc_drain(dev, limit=4, size=64, timeout_ms=30):
    for _ in range(limit):
        if not dev.read(size, timeout_ms):
            break


def _kc_read_4k(info):
    dev = None
    try:
        dev = _Dev(info["path"])
        _kc_drain(dev)
        dev.write(keychron_make_4k_request(0x01))
        first = _first_reply(dev, 0.6, size=64)
        b = keychron_strip_id(first)
        if len(b) < 8 or b[0] != 0x01 or b[3] != 0x01:
            _note("Keychron 4K: sem resposta 01")
            return None
        tag = b[6] | (b[7] << 8)
        if tag in (0x3434, 0x362D):
            _note("Keychron 4K: receptor respondeu como 8K; nao e o layout 4K")
            return None
        dev.write(keychron_make_4k_request(0x41))
        got = _wait_for(dev, keychron_parse_4k_state, 0.6, size=64)
        if got is None:
            _note("Keychron 4K: sem resposta 41")
            return None
        return got[0], got[1], "Keychron 4K mouse"
    except Exception as e:
        _note(f"Keychron 4K: {e}")
        return None
    finally:
        if dev:
            dev.close()


def _kc_read_nordic(info, receiver):
    dev = None
    try:
        dev = _Dev(info["path"])
        _kc_drain(dev)
        name = KEYCHRON_NORDIC_MICE.get(info.get("product_id"),
                                        "Keychron 8K mouse")
        if receiver:
            dev.write(keychron_make_4k_request(0x01))
            hello = b""
            end = time.time() + 0.5
            while time.time() < end and not hello:
                r = dev.read(64, 0)
                if r:
                    b = keychron_strip_id(r)
                    if len(b) >= 10 and b[0] == 0x01 and b[3] == 0x01:
                        hello = b
                else:
                    time.sleep(0.005)
            if not hello:
                _note("Keychron 8K Nordic: sem resposta 01")
                return None
            tag = hello[6] | (hello[7] << 8)
            mouse = hello[8] | (hello[9] << 8)
            if tag not in (0x3434, 0x362D):
                _note(f"Keychron 8K Nordic: receptor sem mouse pareado (tag {tag:04x})")
                return None
            name = KEYCHRON_NORDIC_MICE.get(mouse, "Keychron 8K mouse")
        command = 0x41 if receiver else 0x01
        sends = 4 if receiver else 1
        for _ in range(sends):
            dev.write(keychron_make_4k_request(command))
            got = _wait_for(
                dev, lambda r, routed=receiver: keychron_parse_nordic(r, routed),
                0.5, size=64)
            if got is not None:
                return got[0], got[1], name
        _note(f"Keychron 8K Nordic: sem status {command:02x} apos {sends} envio(s)")
        return None
    except Exception as e:
        _note(f"Keychron 8K Nordic: {e}")
        return None
    finally:
        if dev:
            dev.close()


def _kc_read_legacy(info):
    dev = None
    try:
        dev = _Dev(info["path"])
        try:
            dev.dev.send_feature_report(bytes([0x51, 0x06]))
        except Exception as e:
            _note(f"Keychron 1K: feature recusado: {e}")
            return None
        reply = b""
        for _ in range(5):
            time.sleep(0.04)
            for length in (1001, 65):
                try:
                    reply = bytes(dev.dev.get_feature_report(0x51, length) or b"")
                except Exception:
                    reply = b""
                if reply:
                    break
            if reply:
                break
        got = keychron_parse_legacy(reply) if reply else None
        if got is None:
            _note("Keychron 1K: sem resposta 51 06")
            return None
        return got
    except Exception as e:
        _note(f"Keychron 1K: {e}")
        return None
    finally:
        if dev:
            dev.close()


def _kc_raw_query(dev, command, timeout):
    command = bytes(command)
    _kc_drain(dev, limit=4, size=33, timeout_ms=30)
    request = bytearray(33)
    request[1:1 + len(command)] = command
    try:
        dev.write(bytes(request))
    except Exception:
        pass
    reads = max(2, int(timeout / 0.1))
    end = time.time() + reads * 0.1
    while time.time() < end:
        b = dev.read(33, 0)
        if b:
            if b.startswith(command) or (len(b) > len(command)
                                         and b[1:1 + len(command)] == command):
                return b
        else:
            time.sleep(0.005)
    return None


def _kc_read_keyboard(info, pid, via_receiver):
    dev = None
    try:
        dev = _Dev(info["path"])
        kb = pid
        if via_receiver:
            slots = _kc_raw_query(dev, bytes([0xB2]), 0.3)
            kb = (keychron_slot_pid(slots, KEYCHRON_RECEIVER_KEYBOARD_PIDS)
                  if slots else None)
            if kb is None:
                _note("Keychron teclado: nenhum teclado nos slots do receptor")
                return None
        command = bytes([0xA7, 0x31]) if kb == 0x1260 else bytes([0xA4])
        reply = _kc_raw_query(dev, command, 0.4)
        if reply is None and kb != 0x1260:
            reply = _kc_raw_query(dev, command, 0.4)   # primeira tentativa acorda o link
        got = keychron_parse_raw_keyboard(reply, kb) if reply else None
        if got is None:
            _note(f"Keychron teclado {kb:04x}: sem resposta")
            return None
        return kb, got[0], got[1]
    except Exception as e:
        _note(f"Keychron teclado: {e}")
        return None
    finally:
        if dev:
            dev.close()


def scan_keychron(clear=True):
    """Mouses, receptores e teclados Keychron (VID 3434)."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = [i for i in _find_infos(KEYCHRON_VID, "Keychron")
             if i.get("vendor_id", KEYCHRON_VID) == KEYCHRON_VID]
    if not infos:
        return found

    kb_seen = set()

    def add_keyboard(got, info, via_receiver):
        if got is None:
            return
        kb, level, charging = got
        if kb in kb_seen:
            return
        kb_seen.add(kb)
        _record(found, used, keychron_keyboard_name(kb), level, charging,
                "Keychron teclado (A4/A7)", kb, info, "keychron", kind="keyboard",
                slot="recv" if via_receiver else "cabo",
                via="receptor 2.4 GHz" if via_receiver else "cabo")

    # Link 4K (D038) em FF0A:0001
    for info in infos:
        if (info.get("product_id") == KEYCHRON_FOUR_K
                and info.get("usage_page") == 0xFF0A
                and info.get("usage") == 0x0001):
            got = _kc_read_4k(info)
            if got is not None:
                _record(found, used, got[2], got[0], got[1],
                        "Keychron 4K (41 00 81 01)", KEYCHRON_FOUR_K, info,
                        "keychron", slot="recv", via="receptor 2.4 GHz")
            break

    # Familia Nordic 8K (receptores D05B/D078 e G3 Air/LM7 Air no cabo)
    for info in infos:
        pid = info.get("product_id")
        if pid in KEYCHRON_NORDIC_RECEIVERS or pid in KEYCHRON_NORDIC_MICE:
            if (info.get("usage_page") != 0xFF0A
                    or info.get("usage") != 0x0001):
                continue
            receiver = pid in KEYCHRON_NORDIC_RECEIVERS
            got = _kc_read_nordic(info, receiver)
            if got is not None:
                _record(found, used, got[2], got[0], got[1],
                        "Keychron 8K Nordic", pid, info, "keychron",
                        slot="recv" if receiver else "cabo",
                        via="receptor 2.4 GHz" if receiver else "cabo")

    # Legado 1K (D030/D031): mouse via 51 06 (pagina 008C) e K5 Max via A4
    for pid in KEYCHRON_LEGACY_PIDS:
        mine = [i for i in infos if i.get("product_id") == pid]
        if not mine:
            continue
        legacy = [i for i in mine if i.get("usage_page") == 0x008C]
        if legacy:
            got = _kc_read_legacy(legacy[0])
            if got is not None:
                mouse_pid, level, charging = got
                _record(found, used, keychron_legacy_name(mouse_pid), level,
                        charging, "Keychron legado (51 06)", mouse_pid,
                        legacy[0], "keychron", slot="recv",
                        via="receptor 2.4 GHz")
            else:
                _note(f"Keychron 1K {pid:04x}: sem resposta 51 06")
        raw = [i for i in mine if i.get("usage_page") == KEYCHRON_RAW_PAGE
               and i.get("usage") == KEYCHRON_RAW_USAGE]
        if raw:
            add_keyboard(_kc_read_keyboard(raw[0], None, True), raw[0], True)

    # Q6 Ultra 8K atras do receptor Ultra-Link 8K (D028) e teclados no cabo
    for info in infos:
        pid = info.get("product_id")
        raw = (info.get("usage_page") == KEYCHRON_RAW_PAGE
               and info.get("usage") == KEYCHRON_RAW_USAGE)
        if not raw:
            continue
        if (pid == 0xD028
                and "keychron" in (info.get("product_string") or "").lower()):
            add_keyboard(_kc_read_keyboard(info, None, True), info, True)
    for pid in KEYCHRON_KEYBOARD_PIDS:
        for info in infos:
            if (info.get("product_id") == pid
                    and info.get("usage_page") == KEYCHRON_RAW_PAGE
                    and info.get("usage") == KEYCHRON_RAW_USAGE):
                add_keyboard(_kc_read_keyboard(info, pid, False), info, False)
                break

    # Familia principal B3 06 (Pids e receptores Bridge so em FFC1:0001)
    todos = list(KEYCHRON_PIDS.items()) + list(KEYCHRON_BRIDGE_RECEIVERS.items())
    for pid, name in todos:
        mine = [i for i in infos if i.get("product_id") == pid]
        if not mine:
            continue
        bridge = pid in KEYCHRON_BRIDGE_RECEIVERS
        cands = _kc_picks(mine, bridge)
        if not cands:
            _note(f"Keychron pid {pid:04x} '{name}': nenhuma colecao de bateria")
            continue
        for info in cands:
            _note(f"Keychron pid {pid:04x} '{name}' iface={info.get('interface_number')} "
                  f"{info.get('usage_page', 0):04x}:{info.get('usage', 0):04x}")
            dev = None
            got = None
            try:
                dev = _Dev(info["path"])
                output_ok = (info.get("usage_page") == 0xFFC1
                             and info.get("usage") == 1)
                got = _kc_query_b3(dev, output_ok)
            except Exception as e:
                _note(f"Keychron {pid:04x}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is None:
                continue
            level, charging = got
            _record(found, used, name, level, charging, "Keychron B3 06",
                    pid, info, "keychron", slot="recv",
                    via="receptor 2.4 GHz")
            break
    return found


# --------------------------------------------------------------------------
# ASUS ROG/TUF (VID 0B05) - mouses, teclados, receptores e headsets
# --------------------------------------------------------------------------
ASUS_VID = 0x0B05

ASUS_MOUSE_MODELS = {
    0x1A72: ("ROG Gladius III Aimpoint", 1),
    0x1A70: ("ROG Gladius III Aimpoint", 1),
    0x1B0C: ("ROG Gladius III Eva 2", 1),
    0x1B0A: ("ROG Gladius III Eva 2", 1),
    0x197F: ("ROG Gladius III Wireless", 1),
    0x197D: ("ROG Gladius III Wireless", 1),
    0x1A1A: ("ROG Chakram X", 1),
    0x1A18: ("ROG Chakram X", 1),
    0x1A94: ("ROG Harpe Ace Aim Lab Edition", 1),
    0x1A92: ("ROG Harpe Ace Aim Lab Edition", 1),
    0x1A68: ("ROG Keris Wireless Aimpoint", 1),
    0x1A66: ("ROG Keris Wireless Aimpoint", 1),
    0x1979: ("ROG Spatha X", 1),
    0x1977: ("ROG Spatha X", 1),
    0x19F4: ("TUF Gaming M4 Wireless", 1),
    0x1A8D: ("TX Gaming Mouse", 1),
    0x1AF5: ("TX Gaming Mouse Mini", 1),
    0x1AF3: ("TX Gaming Mouse Mini", 1),
    0x1C5A: ("TX Gaming Mouse Mini Miku", 1),
    0x1C57: ("TUF Gaming Mini Miku Edition", 1),
    0x1C56: ("TUF Gaming Mini Miku Edition", 1),
    0x18E5: ("ROG Chakram", 25),
    0x18E3: ("ROG Chakram", 25),
    0x1960: ("ROG Keris Wireless", 25),
    0x195E: ("ROG Keris Wireless", 25),
    0x1A59: ("ROG Keris EVA Edition", 25),
    0x1A57: ("ROG Keris EVA Edition", 25),
    0x1908: ("ROG Pugio II", 25),
    0x1906: ("ROG Pugio II", 25),
    0x1949: ("ROG Strix Impact II Wireless", 25),
    0x1947: ("ROG Strix Impact II Wireless", 25),
    0x1B16: ("ROG Keris II Ace", 1),
    0x1B63: ("ROG Harpe Ace Mini", 1),
    0x1B67: ("ROG Harpe Ace Extreme", 1),
    0x1C0C: ("ROG Keris II Origin", 1),
    0x1D4C: ("ROG Keris II Origin KJP", 1),
    0x1A24: ("ASUS MD200", 1),
    0x1CD3: ("ASUS ProArt Mouse MD301", 1),
    0x1CD5: ("ASUS ProArt Mouse MD301", 1),
    0x18A0: ("ROG Gladius II Wireless", 25),
    0x18B4: ("ROG Strix Carry", 25),
}

ASUS_MOUSE_INTERFACES = {0x1A24: 2, 0x1CD3: 3, 0x1CD5: 3, 0x18A0: 2, 0x18B4: 1}
ASUS_STRIX_CARRY_PID = 0x18B4
ASUS_STRIX_CARRY_LEVEL_AT = 6

ASUS_OMNI_MICE = {
    0x1B65: "ROG Harpe Ace Mini",
    0x1C0E: "ROG Keris II Origin",
    0x1D4E: "ROG Keris II Origin KJP",
    0x1A94: "ROG Harpe Ace Aim Lab Edition",
    0x1AD7: "ROG Strix Impact III Wireless",
    0x1A72: "ROG Gladius III Aimpoint",
    0x1A68: "ROG Keris Wireless Aimpoint",
    0x1A6A: "ROG Keris Wireless Aimpoint",
    0x1B1A: "ROG Keris II Ace",
    0x1B18: "ROG Keris II Ace",
    0x1B68: "ROG Harpe Ace Extreme",
    0x1B69: "ROG Harpe Ace Extreme",
}

ASUS_OMNI_KEYBOARDS = {
    0x1A85: ("ROG Azoth", 6),
    0x1B42: ("ROG Azoth Extreme", 6),
    0x1CF1: ("ROG Azoth Extreme SE", 6),
    0x1C25: ("ROG Azoth X", 6),
    0x1AB0: ("ROG Strix Scope II 96 Wireless", 6),
    0x1B7A: ("ROG Strix Scope II 96 RX Wireless", 6),
    0x1B06: ("ROG Falchion RX Low Profile", 11),
    0x1CEA: ("ROG Strix Morph 96 Wireless", 6),
}

ASUS_DIRECT_KEYBOARDS = {
    0x1A07: "ROG Strix Scope RX TKL Wireless",
    0x1A83: "ROG Azoth",
    0x1B3F: "ROG Azoth Extreme",
    0x1CEF: "ROG Azoth Extreme SE",
    0x1C24: "ROG Azoth X",
    0x193E: "ROG Falchion",
    0x193C: "ROG Falchion",
    0x1B04: "ROG Falchion RX Low Profile",
    0x1AAE: "ROG Strix Scope II 96 Wireless",
    0x1B78: "ROG Strix Scope II 96 RX Wireless",
}

ASUS_FALCHION_PIDS = {0x193E, 0x193C, 0x1B04}

ASUS_PELTA_HEADSETS = {
    0x1B84: ("ROG Pelta", "asus:rog-pelta", False),
    0x1AFA: ("ROG Delta II", "asus:rog-delta-ii", True),
    0x1E6B: ("ROG Delta II Phantom Blade Zero", "asus:rog-delta-ii-1e6b", True),
}

ASUS_PELTA_CMD_BATTERY = 0x07
ASUS_PELTA_CMD_CHARGING = 0x08
ASUS_DELTA_CMD_LEVEL = 0x09
ASUS_PELTA_PACKET_LENGTH = 64

ASUS_LOGITECH_VOLTAGE_CURVE = (
    (4186, 100), (4067, 90), (3989, 80), (3922, 70), (3859, 60),
    (3811, 50), (3778, 40), (3751, 30), (3717, 20), (3671, 10),
    (3646, 5), (3579, 2), (3500, 0))


def _asus_pad(source, length):
    src = bytes(source)
    result = bytearray(max(int(length), len(src)))
    result[:len(src)] = src
    return bytes(result)


def asus_mouse_request():
    return _asus_pad([0, 0x12, 7], 65)


def asus_omni_pairs_request():
    return _asus_pad([1, 0xA0, 0, 0], 64)


def asus_omni_mouse_request():
    return _asus_pad([3, 0x12, 7], 64)


def asus_omni_keyboard_request():
    return _asus_pad([2, 0x12, 1], 64)


def asus_direct_keyboard_request():
    return _asus_pad([0, 0x12, 1], 65)


def asus_pelta_request(command):
    return _asus_pad([0xCC, 0x12, int(command) & 0xFF],
                     ASUS_PELTA_PACKET_LENGTH)


def asus_headset_request(tuf_h3=False):
    if tuf_h3:
        return _asus_pad([0xFF, 7, 0, 0xFD, 4, 0x0C, 0xF1, 2, 1], 64)
    return _asus_pad([0xFF, 8, 0, 0xFD, 4, 0x12, 0xF1, 3, 0x52, 1], 64)


def asus_offset(reply, first, second):
    r = bytes(reply or b"")
    if len(r) > 1 and r[0] == first and r[1] == second:
        return 0
    if len(r) > 2 and r[0] == 0 and r[1] == first and r[2] == second:
        return 1
    return None


def asus_has_echo(reply):
    return asus_offset(reply, 0x12, 7) is not None


def asus_is_error(reply):
    return asus_offset(reply, 0xFF, 0xAA) is not None


def asus_request_body(reply, rid):
    r = bytes(reply or b"")
    if rid != 0 and r and r[0] == rid:
        return r[1:]
    return r


def asus_mouse_interface(pid):
    return ASUS_MOUSE_INTERFACES.get(pid, 0)


def asus_direct_keyboard_level_at(pid):
    return 10 if pid in ASUS_FALCHION_PIDS else 5


def asus_logitech_voltage_to_percent(mv):
    """Curva Li-ion do Logitech usada no TUF H3 (arredondamento bancario)."""
    curve = ASUS_LOGITECH_VOLTAGE_CURVE
    if mv >= curve[0][0]:
        return 100
    for i in range(1, len(curve)):
        hi_mv, hi_pct = curve[i - 1]
        lo_mv, lo_pct = curve[i]
        if mv >= lo_mv:
            value = lo_pct + (mv - lo_mv) * (hi_pct - lo_pct) / (hi_mv - lo_mv)
            return int(round(value))
    return 0


def asus_headset_byte(reply, n):
    r = bytes(reply or b"")
    skip = 0 if (r and r[0] == 0xFF) else 1
    index = n - skip
    if 0 <= index < len(r):
        return r[index]
    return None


def asus_headset_frame(reply, header):
    r = bytes(reply or b"")
    if len(r) < 4:
        return None
    if asus_headset_byte(r, 1) == 0xFF and asus_headset_byte(r, 2) == 0xAA:
        return None
    if (asus_headset_byte(r, 1) == 0 and asus_headset_byte(r, 2) == 0
            and asus_headset_byte(r, 3) == 0):
        return None
    if asus_headset_byte(r, 1) != header:
        return None
    lsb = asus_headset_byte(r, 11)
    msb = asus_headset_byte(r, 12)
    if lsb is None or msb is None:
        return None
    return (msb << 8) | lsb, asus_headset_byte(r, 9)


def parse_asus_tuf_h3_reply(reply):
    """(nivel, carregando|None) do TUF Gaming H3 Wireless, ou None."""
    frame = asus_headset_frame(reply, 0x12)
    if frame is None:
        return None
    voltage, state = frame
    if voltage < 3000 or voltage > 4500:
        return None
    percent = asus_logitech_voltage_to_percent(voltage)
    level = ((percent + 24) // 25) * 25
    charging = True if state == 5 else (False if state == 3 else None)
    return level, charging


def parse_asus_headset_reply(reply):
    """(nivel, carregando) do ROG Strix Go 2.4, ou None."""
    frame = asus_headset_frame(reply, 0x1B)
    if frame is None:
        return None
    mv, state = frame
    charging = state == 0x0A
    if charging and mv < 4100:
        mv = max(0, mv - 160)
    msb = mv >> 8
    for nibble, voltage, level in ((0x10, 4100, 100), (0x0F, 3800, 75),
                                   (None, 3700, 50), (0x0E, 3500, 25)):
        if (nibble is not None and msb >= nibble) or mv >= voltage:
            return level, charging
    return 10, charging


def parse_asus_reply(reply, scale, level_at=4, cells=False):
    """(nivel, carregando, aproximado) do mouse ASUS, ou None."""
    r = bytes(reply or b"")
    offset = asus_offset(r, 0x12, 7)
    if offset is None or len(r) < offset + 10:
        return None
    raw = r[offset + level_at]
    charging = (not cells) and r[offset + 9] != 0
    if raw == 0 and not charging:
        return None
    if scale == 25:
        if raw > 4:
            return None
        level = raw * 25
        approx = f"about {level}%" + (", charging" if charging else "")
        return level, charging, approx
    if raw > 100:
        return None
    return raw, charging, ""


def parse_asus_pairs(reply):
    r = bytes(reply or b"")
    if len(r) < 2 or r[0] != 1 or r[1] != 0xA0:
        return []
    pids = []
    i = 5
    while i < len(r) - 1:
        pid = r[i] | (r[i + 1] << 8)
        if pid == 0:
            break
        pids.append(pid)
        i += 4
    return pids


def is_asus_omni_mouse_reply(reply):
    r = bytes(reply or b"")
    return len(r) > 2 and r[0] == 3 and r[1] == 0x12 and r[2] == 7


def is_asus_omni_keyboard_reply(reply):
    r = bytes(reply or b"")
    return len(r) > 2 and r[0] == 2 and r[1] == 0x12 and r[2] == 1


def parse_asus_omni_mouse(reply):
    r = bytes(reply or b"")
    if not is_asus_omni_mouse_reply(r):
        return None
    return parse_asus_reply(r[1:], 1)


def parse_asus_omni_keyboard(reply, battery_byte):
    r = bytes(reply or b"")
    if not is_asus_omni_keyboard_reply(r) or len(r) <= max(battery_byte, 9):
        return None
    index = len(r) + battery_byte if battery_byte < 0 else battery_byte
    level = r[index]
    charging = r[9] != 0
    if level > 100 or (level == 0 and not charging):
        return None
    return level, charging, ""


def is_asus_direct_keyboard_reply(reply):
    r = bytes(reply or b"")
    m = asus_offset(r, 0x12, 1)
    return m is not None and len(r) > m + 8


def parse_asus_direct_keyboard(reply, level_at=5):
    r = bytes(reply or b"")
    if not is_asus_direct_keyboard_reply(r):
        return None
    m = asus_offset(r, 0x12, 1)
    if len(r) <= m + level_at:
        return None
    level = r[m + level_at]
    charging = r[m + 8] == 1
    if level > 100:
        return None
    return level, charging, ""


def parse_asus_pelta_reply(reply, command):
    """Nivel (07/09) ou estado 1/0 (08) dos headsets Pelta/Delta II, ou None."""
    r = bytes(reply or b"")
    if not r:
        return None
    if len(r) >= 3 and r[1] == 0x12 and r[2] == command:
        skip = 0
    elif len(r) >= 2 and r[0] == 0x12 and r[1] == command:
        skip = 1
    else:
        return None

    def at(n):
        i = n - skip
        return r[i] if 0 <= i < len(r) else None

    b1, b2 = at(1), at(2)
    if b1 == 0xFF and b2 == 0xAA:
        return None
    b5, b6 = at(5), at(6)
    if b5 == 0xFF and b6 == 0xAA:
        return None
    if command == ASUS_PELTA_CMD_BATTERY:
        level = at(6)
        if level is None or level < 0 or level > 100:
            return None
        return level
    if command == ASUS_DELTA_CMD_LEVEL:
        level = at(5)
        if level is None or level < 0 or level > 100:
            return None
        return level
    state = at(5)
    if state is None:
        return None
    return 1 if state == 1 else 0


def _asus_ask(info, request, accept, length=65, wake_retry=False):
    """Envia um pedido ASUS e espera a resposta aceita (ate 3 tentativas)."""
    try:
        dev = _Dev(info["path"])
    except Exception as e:
        _note(f"ASUS: open falhou: {e}")
        return None
    rid = request[0]
    try:
        for _ in range(16):
            if not dev.read(length, 0):
                break
        padded = _asus_pad(request, length)
        attempt = 0
        wake = wake_retry
        while attempt < 3:
            attempt += 1
            try:
                dev.dev.write(padded)
            except Exception as e:
                _note(f"ASUS: write falhou: {e}")
                return None
            again = False
            reads = 0
            end = time.time() + 0.5
            while reads < 8 and time.time() < end:
                r = dev.read(length, 0)
                if not r:
                    time.sleep(0.005)
                    continue
                reads += 1
                body = asus_request_body(r, rid)
                if asus_is_error(body):
                    if wake:
                        wake = False
                        again = True
                        _note("ASUS: resposta FF AA (acordando?); reenviando uma vez")
                        break
                    _note("ASUS: resposta FF AA (desconhecido ou dormindo)")
                    return None
                if not any(body):
                    _note("ASUS: resposta toda zerada (desligado ou dormindo)")
                    return None
                if accept(r):
                    return r
            if again:
                time.sleep(0.04)
                attempt -= 1
        _note(f"ASUS: sem resposta com eco {request[1]:02x} {request[2]:02x}")
        return None
    except Exception as e:
        _note(f"ASUS: {e}")
        return None
    finally:
        dev.close()


def _asus_read_mouse(info, scale, level_at=4, cells=False, length=65):
    r = _asus_ask(info, [0, 0x12, 7], asus_has_echo, length=length,
                  wake_retry=True)
    if not r:
        return None
    return parse_asus_reply(r, scale, level_at, cells)


def _asus_read_headset(info, tuf_h3):
    try:
        dev = _Dev(info["path"])
    except Exception as e:
        _note(f"ASUS headset: open falhou: {e}")
        return None
    try:
        request = asus_headset_request(tuf_h3)
        for attempt in range(3):
            try:
                dev.dev.send_feature_report(request)
            except Exception as e:
                _note(f"ASUS headset: envio falhou: {e}")
                return None
            time.sleep(0.035)
            try:
                response = bytes(dev.dev.get_feature_report(0xFF, 64) or b"")
            except Exception as e:
                _note(f"ASUS headset: leitura falhou ({attempt + 1}): {e}")
                continue
            if not response:
                continue
            if tuf_h3:
                return parse_asus_tuf_h3_reply(response)
            parsed = parse_asus_headset_reply(response)
            return (parsed[0], parsed[1]) if parsed is not None else None
        _note("ASUS headset: feature report sem resposta")
        return None
    except Exception as e:
        _note(f"ASUS headset: {e}")
        return None
    finally:
        dev.close()


def _asus_pelta_exchange(dev, command):
    packet = asus_pelta_request(command)
    try:
        sent = dev.dev.write(packet)
    except Exception as e:
        _note(f"ASUS Pelta: write {command:02x}: {e}")
        return None
    if sent != len(packet):
        _note(f"ASUS Pelta: write {command:02x} retornou {sent} de {len(packet)} bytes")
        return None
    end = time.time() + 1.2
    while time.time() < end:
        r = dev.read(ASUS_PELTA_PACKET_LENGTH, 0)
        if not r:
            time.sleep(0.005)
            continue
        if ((len(r) >= 3 and r[1] == 0x12 and r[2] == command)
                or (len(r) >= 2 and r[0] == 0x12 and r[1] == command)
                or (len(r) >= 3 and r[1] == 0xFF and r[2] == 0xAA)):
            return r
        _note("ASUS Pelta: quadro de evento ignorado")
    _note(f"ASUS Pelta: sem resposta ao comando {command:02x}")
    return None


def _asus_read_pelta(info, fallback):
    try:
        dev = _Dev(info["path"])
    except Exception as e:
        _note(f"ASUS Pelta: open falhou: {e}")
        return None
    try:
        for _ in range(ASUS_PELTA_PACKET_LENGTH):
            if not dev.read(ASUS_PELTA_PACKET_LENGTH, 1):
                break
        level = None
        charging = None
        r = _asus_pelta_exchange(dev, ASUS_PELTA_CMD_BATTERY)
        if r is not None:
            level = parse_asus_pelta_reply(r, ASUS_PELTA_CMD_BATTERY)
        if level is None and fallback:
            r = _asus_pelta_exchange(dev, ASUS_DELTA_CMD_LEVEL)
            if r is not None:
                level = parse_asus_pelta_reply(r, ASUS_DELTA_CMD_LEVEL)
        if level is not None:
            c = _asus_pelta_exchange(dev, ASUS_PELTA_CMD_CHARGING)
            if c is not None:
                state = parse_asus_pelta_reply(c, ASUS_PELTA_CMD_CHARGING)
                charging = None if state is None else state == 1
        return level, charging
    except Exception as e:
        _note(f"ASUS Pelta: {e}")
        return None
    finally:
        dev.close()


def _asus_keep(kept, name, kind, level, charging, approx, info):
    old = kept.get(name)
    if old is None or (charging and not old[2]):
        kept[name] = (kind, level, bool(charging), bool(approx), info)


def scan_asus(clear=True):
    """ASUS ROG/TUF: mouses, teclados, receptores OMNI/SpeedNova e headsets."""
    if not IS_WIN:
        return {}
    if clear:
        del BRANDS_DIAG[:]
    found, used = {}, set()
    infos = [i for i in _find_infos(ASUS_VID, "ASUS")
             if i.get("vendor_id", ASUS_VID) == ASUS_VID]
    if not infos:
        return found
    kept = {}

    # Mouses conhecidos (interface e colecao vendor por modelo)
    for info in infos:
        pid = info.get("product_id")
        if pid not in ASUS_MOUSE_MODELS:
            continue
        if info.get("interface_number") != asus_mouse_interface(pid):
            continue
        if (info.get("usage_page") or 0) < 0xFF00:
            continue
        model_name, scale = ASUS_MOUSE_MODELS[pid]
        _note(f"ASUS: {model_name} pid={pid:04x} "
              f"usage={info.get('usage_page', 0):04x}:{info.get('usage', 0):04x}")
        cells = pid == ASUS_STRIX_CARRY_PID
        got = _asus_read_mouse(
            info, scale, ASUS_STRIX_CARRY_LEVEL_AT if cells else 4, cells)
        if got is not None:
            _asus_keep(kept, model_name, "mouse", got[0], got[1], bool(got[2]), info)
        else:
            _note(f"ASUS {model_name}: sem leitura (standby, dormindo ou resposta invalida)")

    # Teclados com dongle proprio (FF00:0001)
    for info in infos:
        pid = info.get("product_id")
        if pid not in ASUS_DIRECT_KEYBOARDS:
            continue
        if info.get("usage_page") != 0xFF00 or info.get("usage") != 1:
            continue
        name = ASUS_DIRECT_KEYBOARDS[pid]
        _note(f"ASUS: {name} pid={pid:04x}")
        r = _asus_ask(info, [0, 0x12, 1], is_asus_direct_keyboard_reply,
                      length=65)
        got = parse_asus_direct_keyboard(r, asus_direct_keyboard_level_at(pid)) if r else None
        if got is not None:
            _asus_keep(kept, name, "keyboard", got[0], got[1], bool(got[2]), info)

    # Receptor SpeedNova (1AD0) para teclados: pares + Azoth 96 HE
    instances = {}
    for info in infos:
        if info.get("product_id") != 0x1AD0:
            continue
        if info.get("interface_number") != 2 or info.get("usage") != 1:
            continue
        if info.get("usage_page") not in (0xFF02, 0xFF00):
            continue
        inst = _instance(_path_text(info)) or _path_text(info)
        instances.setdefault(inst, {})[info.get("usage_page")] = info
    keyboard_receivers = set()
    for inst, cols in instances.items():
        ctrl = cols.get(0xFF02)
        if ctrl is None:
            continue
        _note("ASUS: receptor ROG SpeedNova pid=1ad0")
        r = _asus_ask(ctrl, [1, 0xA0, 0, 0],
                      lambda x: bool(parse_asus_pairs(x)), length=64)
        pids = parse_asus_pairs(r) if (r and len(r) == 64) else []
        if pids:
            _note("  pareados: " + " ".join(f"{p:04x}" for p in pids))
        if 0x1C12 not in pids:
            continue
        keyboard_receivers.add(inst)
        kb_info = cols.get(0xFF00)
        if kb_info is None:
            continue
        _note("  teclado ROG Azoth 96 HE pid=1c12")
        r2 = _asus_ask(kb_info, [2, 0x12, 1],
                       is_asus_omni_keyboard_reply, length=64)
        got = parse_asus_omni_keyboard(r2, 6) if r2 else None
        if got is not None:
            _asus_keep(kept, "ROG Azoth 96 HE", "keyboard", got[0], got[1],
                       bool(got[2]), kb_info)

    # ROG Harpe II Ace/Extreme (receptor 1AD0 e cabo 1C69)
    for info in infos:
        pid = info.get("product_id")
        if pid == 0x1AD0:
            inst = _instance(_path_text(info)) or _path_text(info)
            if (inst in keyboard_receivers
                    or info.get("interface_number") != 2
                    or info.get("usage_page") != 0xFF01
                    or info.get("usage") != 1
                    or "mi_02&col03" not in _path_text(info).lower()):
                continue
            name = ("ROG Harpe II Extreme"
                    if "extreme" in (info.get("product_string") or "").lower()
                    else "ROG Harpe II Ace")
            _note(f"ASUS: {name} pid={pid:04x}")
            r = _asus_ask(info, [3, 0x12, 7], is_asus_omni_mouse_reply,
                          length=64, wake_retry=True)
            got = parse_asus_omni_mouse(r) if r else None
            if got is not None:
                _asus_keep(kept, name, "mouse", got[0], got[1],
                           bool(got[2]), info)
        elif pid == 0x1C69:
            if (info.get("interface_number") != 0
                    or (info.get("usage_page") or 0) < 0xFF00):
                continue
            name = ("ROG Harpe II Extreme"
                    if "extreme" in (info.get("product_string") or "").lower()
                    else "ROG Harpe II Ace")
            _note(f"ASUS: {name} pid={pid:04x}")
            r = _asus_ask(info, [0, 0x12, 7], asus_has_echo, length=64,
                          wake_retry=True)
            got = parse_asus_reply(r, 1) if r else None
            if got is not None:
                _asus_keep(kept, name, "mouse", got[0], got[1],
                           bool(got[2]), info)

    # Receptor OMNI (1ACE): FF02 controle, FF01 mouse e FF00 teclado
    omni = {}
    for info in infos:
        if info.get("product_id") != 0x1ACE or info.get("interface_number") != 2:
            continue
        inst = _instance(_path_text(info)) or _path_text(info)
        omni.setdefault(inst, {})[info.get("usage_page")] = info
    for cols in omni.values():
        ctrl = cols.get(0xFF02)
        if ctrl is None:
            continue
        _note("ASUS: receptor ROG OMNI pid=1ace")
        r = _asus_ask(ctrl, [1, 0xA0, 0, 0],
                      lambda x: bool(parse_asus_pairs(x)), length=64)
        pids = parse_asus_pairs(r) if r else []
        if pids:
            _note("  pareados: " + " ".join(f"{p:04x}" for p in pids))
        mouse_pid = next((p for p in pids if p in ASUS_OMNI_MICE), 0)
        if mouse_pid and 0xFF01 in cols:
            _note(f"  mouse {ASUS_OMNI_MICE[mouse_pid]} pid={mouse_pid:04x}")
            r = _asus_ask(cols[0xFF01], [3, 0x12, 7],
                          is_asus_omni_mouse_reply, length=64, wake_retry=True)
            got = parse_asus_omni_mouse(r) if r else None
            if got is not None:
                _asus_keep(kept, ASUS_OMNI_MICE[mouse_pid], "mouse", got[0],
                           got[1], bool(got[2]), cols[0xFF01])
        kb_pid = next((p for p in pids if p in ASUS_OMNI_KEYBOARDS), 0)
        if kb_pid and 0xFF00 in cols:
            name, battery_byte = ASUS_OMNI_KEYBOARDS[kb_pid]
            _note(f"  teclado {name} pid={kb_pid:04x}")
            r = _asus_ask(cols[0xFF00], [2, 0x12, 1],
                          is_asus_omni_keyboard_reply, length=64)
            got = (parse_asus_omni_keyboard(r, battery_byte) if r else None)
            if got is not None:
                _asus_keep(kept, name, "keyboard", got[0], got[1],
                           bool(got[2]), cols[0xFF00])

    # Headsets TUF Gaming H3 Wireless e ROG Strix Go 2.4
    for tuf in (False, True):
        name = "TUF Gaming H3 Wireless" if tuf else "ROG Strix Go 2.4"
        hinfos = [i for i in infos
                  if (i.get("product_id") == 0x1963 if tuf
                      else i.get("product_id") in (0x18D6, 0x18D7))]
        if not hinfos:
            continue
        got, chosen = None, None
        for info in hinfos:
            got = _asus_read_headset(info, tuf)
            if got is not None:
                chosen = info
                break
        if got is None or chosen is None:
            _note(f"ASUS {name}: sem resposta ao feature report")
            continue
        level, charging = got
        if chosen.get("product_id") == 0x18D7:
            charging = True
        _note(f"ASUS {name}: {level}% charging={charging}")
        _asus_keep(kept, name, "headset", level, charging is True, False, chosen)

    # Headsets ROG Pelta e ROG Delta II (colecao FF00)
    for pid, (name, _key, fallback) in ASUS_PELTA_HEADSETS.items():
        mine = [i for i in infos if i.get("product_id") == pid]
        if not mine:
            continue
        cands = [i for i in mine if i.get("usage_page") == 0xFF00]
        if fallback:
            cands.sort(key=lambda i: 0 if i.get("usage") == 1 else 1)
        if not cands:
            _note(f"ASUS {name}: sem colecao FF00")
            continue
        level, charging, chosen = None, None, None
        for info in cands:
            _note(f"ASUS: {name} pid={pid:04x} "
                  f"usage={info.get('usage_page', 0):04x}:{info.get('usage', 0):04x}")
            res = _asus_read_pelta(info, fallback)
            if res is None:
                continue
            lv, ch = res
            if lv is not None:
                level, charging, chosen = lv, ch, info
                break
        if level is None or chosen is None:
            _note(f"ASUS {name}: sem nivel de bateria")
            continue
        _note(f"ASUS {name}: {level}% charging={charging}")
        _asus_keep(kept, name, "headset", level, charging is True, False, chosen)

    for name, (kind, level, charging, approx, info) in kept.items():
        pid = info.get("product_id") or 0
        proto = (f"ASUS {info.get('usage_page', 0):04x}:"
                 f"{info.get('usage', 0):04x}")
        _record(found, used, name, level, charging, proto, pid, info, "asus",
                kind=kind, approx=approx)
    return found


# --------------------------------------------------------------------------
# Orquestracao, diagnostico, cache e integracao
# --------------------------------------------------------------------------
BRAND_LIST = (
    ("Glorious", scan_glorious),
    ("ASUS", scan_asus),
    ("MSI", scan_msi),
    ("ZOWIE", scan_zowie),
    ("Keychron", scan_keychron),
    ("Finalmouse", scan_finalmouse),
    ("Scyrox", scan_scyrox),
)

BRAND_SCANNERS = {
    "glorious": scan_glorious,
    "asus": scan_asus,
    "msi": scan_msi,
    "zowie": scan_zowie,
    "keychron": scan_keychron,
    "finalmouse": scan_finalmouse,
    "scyrox": scan_scyrox,
}


def scan_brands():
    """Le as marcas adicionais (Glorious, ASUS, MSI, ZOWIE, Keychron, Finalmouse, Scyrox)."""
    if not IS_WIN:
        return {}
    del BRANDS_DIAG[:]
    found = {}
    for _title, fn in BRAND_LIST:
        try:
            found.update(fn(clear=False) or {})
        except Exception as e:
            _note(f"{getattr(fn, '__name__', fn)}: falhou: {e}")
    return found


def brands_diagnose():
    """Linhas para o relatorio de compatibilidade (secao de marcas adicionais)."""
    if not IS_WIN:
        return ["  (somente Windows)"]
    res = safe(scan_brands) or {}
    lines = list(BRANDS_DIAG)
    for n, (pct, ch) in res.items():
        if not any(f"[OK] {n}:" in line for line in lines):
            level = "--" if pct is None else f"{pct}%"
            lines.append(f"  [OK] {n}: {level}" + (" (carregando)" if ch else ""))
    if not lines:
        lines.append("  nenhum aparelho Glorious/ASUS/MSI/ZOWIE/Keychron/Finalmouse/Scyrox reconhecido presente")
    return lines


def invalidate_brands_cache():
    """Esquece caches e tendencias das marcas adicionais (hotplug/retomada)."""
    with _GLORIOUS_LOCK:
        _GLORIOUS_LAST.clear()
    with _MSI_PRO_LOCK:
        _MSI_PRO_CACHE.clear()
    with _FINALMOUSE_LOCK:
        _FINALMOUSE_LAST.clear()
    with _SCYROX_LOCK:
        _SCYROX_LAST.clear()
    with _ZOWIE_LOCK:
        _ZOWIE_TREND.clear()


BRANDS_OWNED = {
    GLORIOUS_VID: frozenset(GLORIOUS_MODELS),
    ASUS_VID: (frozenset(ASUS_MOUSE_MODELS) | frozenset(ASUS_DIRECT_KEYBOARDS)
               | frozenset((0x1AD0, 0x1C69, 0x1ACE)) | frozenset(ASUS_PELTA_HEADSETS)
               | frozenset((0x18D6, 0x18D7, 0x1963))),
    MSI_VID: frozenset(MSI_MODELS) | frozenset(MSI_PRO_MODELS),
    ZOWIE_VID: frozenset((ZOWIE_CW_CABLE, ZOWIE_CW_RECEIVER,
                          ZOWIE_DW_RECEIVER, ZOWIE_U2_RECEIVER)),
    KEYCHRON_VID: (frozenset(KEYCHRON_PIDS) | frozenset(KEYCHRON_BRIDGE_RECEIVERS)
                   | frozenset((KEYCHRON_FOUR_K, 0xD05B, 0xD078, 0xD077, 0x2801,
                                0xD030, 0xD031, 0x0A50, 0x1260))),
    FINALMOUSE_VID: frozenset((0x0100, 0x0300, 0x0301)),
    SCYROX_VID: frozenset((SCYROX_PID,)),
}


def owns_hid(vid, pid):
    """PIDs cujo protocolo proprietario ja e lido por este modulo."""
    return pid in BRANDS_OWNED.get(vid, ())

