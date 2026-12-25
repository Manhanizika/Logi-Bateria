"""Logi Bateria: controles 8BitDo (D-input passivo e receptores Ultimate 2 / 3C+)."""
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403


# --------------------------------------------------------------------------
# 8BitDo (controles): D-input passivo (byte 14: bits 0-6 nível, bit 7 carga)
# e consulta somente-leitura nos receptores em modo XInput (Ultimate 2 em
# 0x310b e Ultimate 3C+ em 0x2069). A coleção XInput 0001:0005 nunca é aberta.
# Fatos de protocolo: HaloBattery (MIT; 8bitdo-ultimate2-linux, SDL) e
# BatteryHub (referência de protocolo). Nada é escrito nos controles D-input.
# --------------------------------------------------------------------------

# IDs com nome fixo e relatório próprio (SDL/Halo): 01 em Bluetooth, 04 em USB.
EIGHTBITDO_SDL_DINPUT = {
    0x6000: "8BitDo SF30 Pro", 0x6100: "8BitDo SF30 Pro",
    0x6001: "8BitDo SN30 Pro", 0x6101: "8BitDo SN30 Pro",
    0x6003: "8BitDo Pro 2", 0x6006: "8BitDo Pro 2",
    0x6009: "8BitDo Pro 3", 0x6012: "8BitDo Ultimate 2",
}
# IDs D-input da BatteryHub: aceitam relatório 01 ou 04; nome None = product string.
EIGHTBITDO_BATTERYHUB_DINPUT = {
    0x202F: "8BitDo Ultimate 3-mode", 0x202E: "8BitDo Ultimate 3-mode",
    0x301B: "8BitDo Ultimate 2C Wireless", 0x301A: "8BitDo Ultimate 2C Wireless",
    0x310A: "8BitDo Ultimate 2C Wireless",
    0x3012: "8BitDo Ultimate 2.4G", 0x3013: "8BitDo Ultimate 2.4G",
    0x6007: "8BitDo Ultimate Bluetooth", 0x3106: None,
}
EIGHTBITDO_DINPUT_PIDS = set(EIGHTBITDO_SDL_DINPUT) | set(EIGHTBITDO_BATTERYHUB_DINPUT)
EIGHTBITDO_XINPUT_DONGLES = {0x310B}            # Ultimate 2 (ff7a:0001)
EIGHTBITDO_3C_DONGLE = 0x2069                   # Ultimate 3C+ (ffa0:0001); ocioso vira 0x207d
EIGHTBITDO_DONGLE_NAMES = {0x310B: "8BitDo Ultimate 2", 0x2069: "8BitDo Ultimate 3C+"}
_8BITDO_TRACE = []
_8BITDO_DONGLE_READ = False     # último scan_8bitdo leu um receptor em XInput (nível exato)


def parse_8bitdo_dinput(r, report_id=None, either=True):
    """Relatório D-input: report 01 (BT) ou 04 (USB), byte 14 = nível/carga."""
    b = bytes(r)
    if len(b) < 15 or b[0] not in (0x01, 0x04):
        return None
    if not either and report_id is not None and b[0] != report_id:
        return None
    v = b[14]
    pct, charging = v & 0x7F, bool(v & 0x80)
    if not 1 <= pct <= 100:                 # 0 = sem leitura; >100 inválido
        return None
    return pct, charging


def parse_8bitdo_dongle_answer(r):
    """Resposta do Ultimate 2 (XInput): 02 04 04 00 21 01 ... byte 18 = %."""
    b = bytes(r)
    if len(b) <= 23 or b[:6] != b"\x02\x04\x04\x00\x21\x01":
        return None
    pct = b[18]
    return pct if 1 <= pct <= 100 else None


def crc16_modbus(data):
    """CRC-16/MODBUS (0xA001), como o software da 8BitDo calcula no Ultimate 3C+."""
    crc = 0xFFFF
    for value in bytes(data):
        crc ^= value
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) if (crc & 1) else (crc >> 1)
    return crc


def parse_8bitdo_3c_answer(r):
    """Resposta do Ultimate 3C+ (0x2069): 02 04|05 ... [4]=C0, [6]=tamanho do
    payload em [18:18+tamanho], [8..9]=CRC-16/MODBUS, [21]=% (sem carga)."""
    b = bytes(r)
    if len(b) < 24 or b[0] != 0x02 or b[1] not in (0x04, 0x05) or b[4] != 0xC0:
        return None
    length = b[6]
    if length < 6 or length > 64 - 18:       # precisa cobrir PID, nível e firmware (18..23)
        return None
    if len(b) < 18 + length:
        return None
    if (b[8] | (b[9] << 8)) != crc16_modbus(b[18:18 + length]):
        return None
    pct = b[21]
    return pct if 1 <= pct <= 100 else None


def _8bitdo_name(info):
    pid = info["product_id"]
    if pid in EIGHTBITDO_DONGLE_NAMES:
        return EIGHTBITDO_DONGLE_NAMES[pid]
    if pid in EIGHTBITDO_SDL_DINPUT:
        return EIGHTBITDO_SDL_DINPUT[pid]
    if pid in EIGHTBITDO_BATTERYHUB_DINPUT:
        name = EIGHTBITDO_BATTERYHUB_DINPUT[pid]
        if name:
            return name
        text = (info.get("product_string") or "").strip()
        if not text:
            return "8BitDo controller"
        return text if text.lower().startswith("8bitdo") else "8BitDo " + text
    return (info.get("product_string") or "").strip() or f"8BitDo {pid:04x}"


def _8bitdo_path_text(info):
    path = info.get("path") or b""
    return path.decode("ascii", "ignore") if isinstance(path, (bytes, bytearray)) else str(path)


def _8bitdo_is_bluetooth(info):
    text = _8bitdo_path_text(info).lower()
    return "vid&" in text or "{00001124-0000-1000-8000-00805f9b34fb}" in text


def _8bitdo_xinput_facing(info):
    """Coleção de gamepad do próprio Windows (&IG_ / fabricante Microsoft): nunca abrir.
    Lê-la faz o XInput derrubar o controle (HaloBattery #461)."""
    return ("&ig_" in _8bitdo_path_text(info).lower()
            or (info.get("manufacturer_string") or "").strip().lower() == "microsoft")


def _8bitdo_expected_report(pid, bluetooth):
    if pid == 0x6009:
        return 0x04
    if pid == 0x6012:
        return 0x01
    return 0x01 if bluetooth else 0x04


def _8bitdo_try_read(dev, report_id=None, either=True, window=0.4):
    """Escuta passiva (nada é enviado): lê até achar um relatório com bateria.
    Devolve (resultado, {report_id: bytes vistos}, erro)."""
    seen, end, count = {}, time.time() + window, 0
    while time.time() < end and count < 16:
        try:
            data = dev.read(64, 0)                   # sem espera: o laço controla o tempo
        except OSError as e:
            return None, seen, str(e)
        if not data:
            time.sleep(0.005)
            continue
        data = bytes(data)
        count += 1
        seen.setdefault(data[0], data)
        res = parse_8bitdo_dinput(data, report_id, either)
        if res is not None:
            return res, seen, None
    return None, seen, None


def _8bitdo_fmt_seen(seen, limit=4):
    return " | ".join(f"0x{rid:02x}/{len(d)}B:{d[:20].hex(' ')}" for rid, d in list(seen.items())[:limit])


def _8bitdo_dinput(info, either, window=0.4):
    pid = info["product_id"]
    name = _8bitdo_name(info)
    expected = None if either else _8bitdo_expected_report(pid, _8bitdo_is_bluetooth(info))
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError as e:
        _8BITDO_TRACE.append(f"    D-input {name} ({pid:04x}): não abriu ({e})")
        return None
    t0 = time.perf_counter()
    try:
        res, seen, err = _8bitdo_try_read(dev, expected, either, window)
    except Exception as e:                           # nunca deixa um controle derrubar a varredura
        res, seen, err = None, {}, str(e)
    finally:
        dev.close()
    trace("8BitDo D-input", f"{name} ({pid:04x}): {time.perf_counter() - t0:.2f}s, "
                             f"{len(seen)} relatório(s)")
    if res is not None:
        _8BITDO_TRACE.append(f"    -> {res[0]}%{' (carregando)' if res[1] else ''} "
                             f"(relatórios: {_8bitdo_fmt_seen(seen, 2)})")
        return res
    if err:
        _8BITDO_TRACE.append(f"    D-input {name}: erro de leitura ({err})")
    elif seen:
        _8BITDO_TRACE.append(f"    sem relatório com bateria (vistos: {_8bitdo_fmt_seen(seen)})")
    else:
        _8BITDO_TRACE.append("    nada recebido (modo comum: o controle só manda o nível com jogo/Steam ativo; "
                             "nada é enviado ao controle)")
    return None


def _8bitdo_drain(dev, limit=0.1):
    """Descarta relatórios antigos antes de uma consulta (só leitura)."""
    end = time.time() + limit
    for _ in range(16):
        try:
            if not dev.read(64, 0):
                break
        except OSError:
            break
        if time.time() > end:
            break


def _8bitdo_write_frame(dev, raw, name, label):
    frame = bytearray(64)
    frame[:len(raw)] = raw
    trace_hex(f"8BitDo envio {name} {label}", frame[:16])
    try:
        n = dev.write(bytes(frame))
    except OSError as e:
        _8BITDO_TRACE.append(f"  {name}: {label}: envio recusado ({e})")
        return False
    if n is not None and n < 0:
        _8BITDO_TRACE.append(f"  {name}: {label}: envio recusado ({n})")
        return False
    return True


def _8bitdo_dongle(info):
    """Ultimate 2 (0x310b, ff7a:0001): 81 04 00 01 (só diagnóstico) e 81 04 21 01 00 00 06 ->
    02 04 04 00 21 01 ... byte 18 = % (sem estado de carga documentado)."""
    name = _8bitdo_name(info)
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError as e:
        _8BITDO_TRACE.append(f"  receptor {name}: não abriu ({e})")
        return None
    try:
        # Informação do dispositivo (PID em [22..23]); não é obrigatória para a leitura.
        _8bitdo_drain(dev)
        if _8bitdo_write_frame(dev, b"\x81\x04\x00\x01", name, "info"):
            end = time.time() + 0.25
            frames = 0
            while frames < 8:
                left = end - time.time()
                if left <= 0:
                    break
                try:
                    r = dev.read(64, max(1, min(int(left * 1000), 25)))
                except OSError:
                    break
                if not r:
                    continue
                frames += 1
                r = bytes(r)
                if len(r) > 23 and r[:6] == b"\x02\x04\x04\x00\x00\x01":
                    pid = r[22] | (r[23] << 8)
                    _8BITDO_TRACE.append(f"  receptor {name}: info respondeu pelo PID {pid:04x} "
                                         f"({r[:24].hex(' ')})")
                    break
        # Consulta do controle (somente leitura).
        _8bitdo_drain(dev)
        if not _8bitdo_write_frame(dev, b"\x81\x04\x21\x01\x00\x00\x06", name, "consulta"):
            return None
        end = time.time() + 0.25
        frames = 0
        while frames < 8:
            left = end - time.time()
            if left <= 0:
                break
            try:
                r = dev.read(64, max(1, min(int(left * 1000), 25)))
            except OSError as e:
                _8BITDO_TRACE.append(f"  receptor {name}: erro de leitura ({e})")
                break
            if not r:
                continue
            frames += 1
            r = bytes(r)
            if r[:6] == b"\x02\x04\x04\x00\x21\x01":
                if len(r) <= 23:
                    _8BITDO_TRACE.append(f"  receptor {name}: resposta curta ({len(r)} bytes): {r.hex(' ')}")
                    continue
                pct = parse_8bitdo_dongle_answer(r)
                if pct is not None:
                    _8BITDO_TRACE.append(f"  receptor {name}: {pct}% (resposta {r[:24].hex(' ')})")
                    return pct
                _8BITDO_TRACE.append(f"  receptor {name}: nível fora de 1..100 ({r[18]:#04x})")
            else:
                _8BITDO_TRACE.append(f"  receptor {name}: quadro ignorado ({len(r)} bytes): {r[:16].hex(' ')}")
        _8BITDO_TRACE.append(f"  receptor {name}: controle não respondeu (no cabo, desligado ou "
                             "receptor que não repassa a consulta)")
    except Exception as e:
        _8BITDO_TRACE.append(f"  receptor {name}: erro ({e})")
    finally:
        dev.close()
    return None


def _8bitdo_dongle_3c(info):
    """Ultimate 3C+ (0x2069, ffa0:0001): 81 85 c0 -> 02 04|05 ... CRC-16/MODBUS em [8..9] sobre
    [18:18+tamanho], % no byte 21 (sem flag de carga). Só abre a coleção 0xFFA0:0x0001."""
    name = _8bitdo_name(info)
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError as e:
        _8BITDO_TRACE.append(f"  receptor {name}: não abriu ({e})")
        return None
    try:
        _8bitdo_drain(dev)
        if not _8bitdo_write_frame(dev, b"\x81\x85\xC0", name, "consulta"):
            return None
        end = time.time() + 0.5
        frames = 0
        while frames < 8:
            left = end - time.time()
            if left <= 0:
                break
            try:
                r = dev.read(64, max(1, min(int(left * 1000), 50)))
            except OSError as e:
                _8BITDO_TRACE.append(f"  receptor {name}: erro de leitura ({e})")
                break
            if not r:
                continue
            frames += 1
            r = bytes(r)
            pct = parse_8bitdo_3c_answer(r)
            if pct is not None:
                pid = r[18] | (r[19] << 8)
                fw = r[22] | (r[23] << 8)
                _8BITDO_TRACE.append(f"  receptor {name}: {pct}% (controle {pid:04x}, firmware "
                                     f"{fw / 100:.2f}; resposta {r[:26].hex(' ')})")
                return pct
            if len(r) >= 10 and r[0] == 0x02 and r[1] in (0x04, 0x05) and r[4] == 0xC0:
                _8BITDO_TRACE.append(f"  receptor {name}: resposta recusada (tamanho/CRC/nível; "
                                     f"{r[:26].hex(' ')})")
            else:
                _8BITDO_TRACE.append(f"  receptor {name}: quadro ignorado ({len(r)} bytes): {r[:16].hex(' ')}")
        _8BITDO_TRACE.append(f"  receptor {name}: sem resposta (controle desligado ou em Bluetooth)")
    except Exception as e:
        _8BITDO_TRACE.append(f"  receptor {name}: erro ({e})")
    finally:
        dev.close()
    return None


def _8bitdo_gamepad(info):
    return info["usage_page"] == 0x01 and info["usage"] in (0x04, 0x05)


def scan_8bitdo():
    """Controles 8BitDo: escuta passiva D-input e consulta aos receptores Ultimate 2 / Ultimate 3C+."""
    if not IS_WIN:
        return {}
    global _8BITDO_DONGLE_READ
    _8BITDO_DONGLE_READ = False
    del _8BITDO_TRACE[:]
    found = {}
    try:
        infos = hid.enumerate(EIGHTBITDO_VID, 0)
    except Exception as e:
        _8BITDO_TRACE.append(f"  enumeração HID falhou: {e}")
        return {}
    groups = {}
    for info in infos:
        if info["product_id"] in EIGHTBITDO_DINPUT_PIDS:
            key = (info["product_id"], info.get("serial_number") or "", _8bitdo_is_bluetooth(info))
            groups.setdefault(key, []).append(info)
    for (pid, serial, bluetooth), items in groups.items():
        sdl = pid in EIGHTBITDO_SDL_DINPUT
        # Nunca a coleção XInput do Windows (&IG_ / fabricante Microsoft): lê-la derruba o XInput (#461).
        safe_items = [i for i in items if not _8bitdo_xinput_facing(i)]
        if sdl:
            # IDs conhecidos (SDL): a coleção de gamepad primeiro; outras do mesmo controle depois.
            cands = sorted(safe_items, key=lambda i: 0 if _8bitdo_gamepad(i) else 1)
        else:
            # IDs da BatteryHub: só com coleção de gamepad (o receptor do Retro 87 usa o mesmo PID 202E).
            cands = [i for i in safe_items if _8bitdo_gamepad(i)]
            if not cands:
                _8BITDO_TRACE.append(f"  PID {pid:04x}: sem coleção de gamepad própria (outro aparelho ou "
                                     "receptor em modo XInput); não escutado")
                continue
        if not cands:
            continue
        name = _8bitdo_name(cands[0])
        _8BITDO_TRACE.append(f"  [8BitDo] {name} PID {pid:04x} {'Bluetooth' if bluetooth else 'USB'} "
                             f"interfaces={len(items)} (só escuta, nunca envia)")
        reading, end = None, time.time() + 1.0
        for info in cands[:8]:
            left = end - time.time()
            if left <= 0:
                _8BITDO_TRACE.append("    tempo esgotado para este controle")
                break
            reading = _8bitdo_dinput(info, either=not sdl, window=min(0.4, left))
            if reading is not None:
                break
        if reading is not None:
            found[name] = reading
            register_identity(name, "8bitdo-bt" if bluetooth else "8bitdo-usb",
                              mask_serial(serial) or f"{pid:04x}", "dinput")
    # Receptores em modo XInput: só a coleção vendor; a do XInput (0001:0005) nunca é tocada.
    for pid, page, reader in ((0x310B, 0xFF7A, _8bitdo_dongle), (0x2069, 0xFFA0, _8bitdo_dongle_3c)):
        for info in infos:
            if info["product_id"] == pid and info["usage_page"] == page and info["usage"] == 0x0001:
                pct = reader(info)
                if pct is not None:
                    dname = EIGHTBITDO_DONGLE_NAMES[pid]
                    found[dname] = (pct, False)   # sem estado de carga documentado
                    register_identity(dname, "8bitdo-dongle",
                                      mask_serial(info.get("serial_number")) or f"{pid:04x}", "vendor")
                    _8BITDO_DONGLE_READ = True
                    break
    return found


def bitdo_diagnose():
    lines = []
    try:
        infos = hid.enumerate(EIGHTBITDO_VID, 0)
    except Exception as e:
        return [f"  enumeração 8BitDo falhou: {e}"]
    if not infos:
        return ["  nenhum aparelho 8BitDo (VID 2dc8) encontrado"]
    for i in infos:
        pid, page, usage = i["product_id"], i["usage_page"], i["usage"]
        tags = []
        if _8bitdo_xinput_facing(i):
            tags.append("voltada ao XInput: nunca aberta")
        if pid in EIGHTBITDO_SDL_DINPUT:
            tags.append(f"espera report 0x{_8bitdo_expected_report(pid, _8bitdo_is_bluetooth(i)):02x}")
        elif pid in EIGHTBITDO_BATTERYHUB_DINPUT:
            tags.append("aceita report 0x01 ou 0x04")
        elif pid == 0x310B and page == 0xFF7A and usage == 0x0001:
            tags.append("receptor do Ultimate 2: consulta 81 04 00 01 / 81 04 21 01 00 00 06")
        elif pid == 0x2069 and page == 0xFFA0 and usage == 0x0001:
            tags.append("receptor do Ultimate 3C+: consulta 81 85 c0")
        elif pid == 0x207D:
            tags.append("receptor do Ultimate 3C+ ocioso")
        lines.append(f"  interface: PID {pid:04x} página {page:#06x} uso {usage:#06x} "
                     f"nº {i.get('interface_number')} {'Bluetooth' if _8bitdo_is_bluetooth(i) else 'USB'} "
                     f"\"{i.get('product_string') or ''}\"" + (f" [{'; '.join(tags)}]" if tags else ""))
    res = safe(scan_8bitdo) or {}
    for n, (pct, ch) in res.items():
        lines.append(f"  [OK] {n}: {pct}%" + (" (carregando)" if ch else ""))
    lines += safe(lambda: list(_8BITDO_TRACE)) or []
    if not res:
        lines.append("  [--] nenhum controle 8BitDo respondeu com bateria (veja as tentativas acima)")
    return lines


