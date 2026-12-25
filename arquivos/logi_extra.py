"""Logi Bateria: aparelhos adicionais (JBL, Sony, Nintendo, Razer, Corsair, SteelSeries).

Somente leitura: apenas consultas GET (feature/input reports), sem parear, sem
trocar modo de relatório e sem comandos de configuração. Cada protocolo foi
escrito a partir de fatos de protocolo documentados publicamente (HaloBattery,
HeadsetControl, OpenRazer, rivalcfg, SDL, hid-playstation e capturas citadas
no catálogo de protocolos) e implementado sem hardware de teste: se algum
modelo não responder como esperado, o ajuste fica isolado no parser/frame
correspondente. Endereços e seriais nunca são gravados completos.
"""
import hashlib
import re
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_core import APPROX_NAMES, PROTOCOL_NOTES, register_identity

JBL_VID = 0x0ECB
SONY_VID = 0x054C
NINTENDO_VID = 0x057E
RAZER_VID = 0x1532
CORSAIR_VID = 0x1B1C
STEELSERIES_VID = 0x1038

_EXTRA_DIAG = []


def _note(line):
    _EXTRA_DIAG.append("  " + str(line))


def _is_bluetooth(path):
    text = path.decode("utf-8", "ignore") if isinstance(path, bytes) else str(path or "")
    low = text.lower()
    return any(k in low for k in ("bthenum", "bthle", "vid&", "{00001124", "{00001812",
                                  "bluetooth"))


def _instance(path):
    """Instância do dispositivo no path (sem número de coleção nem MAC)."""
    text = path.decode("utf-8", "ignore") if isinstance(path, bytes) else str(path or "")
    parts = text.split("#")
    if len(parts) <= 2:
        return ""
    inst = parts[2].lower()
    end = inst.rfind("&")
    return inst if end < 0 else inst[:end]


def _anchor(info, prefix):
    """Âncora mascarada para register_identity (serial mascarado ou hash curto)."""
    serial = mask_serial(info.get("serial_number"))
    if serial:
        return prefix + "-" + serial
    inst = _instance(info.get("path"))
    digest = hashlib.sha1(inst.encode("utf-8", "ignore")).hexdigest()[:8] if inst else "?"
    return f"{prefix}-{digest}"


class _Dev:
    """Envelope simples em volta de hid.device (abre, lê/escreve, fecha)."""

    def __init__(self, path):
        self.dev = hid.device()
        self.dev.open_path(path)
        try:
            self.dev.set_nonblocking(1)
        except Exception:
            pass

    def close(self):
        try:
            self.dev.close()
        except Exception:
            pass

    def write(self, data, pad=()):
        """Tenta gravar `data` (e versões com zeros até os tamanhos em `pad`)."""
        forms = [bytes(data)]
        for size in pad:
            if size > len(data):
                forms.append(bytes(data) + bytes(size - len(data)))
        for form in forms:
            try:
                n = self.dev.write(form)
                if n and n > 0:
                    return n
            except Exception:
                continue
        return -1

    def read(self, size=65, timeout_ms=0):
        try:
            return bytes(self.dev.read(size, timeout_ms) or b"")
        except Exception:
            return b""

    def drain(self, limit=32, size=65):
        for _ in range(limit):
            if not self.read(size, 0):
                break


def _await(dev, accept, timeout, size=65, drain=True):
    """Lê até `accept(bytes)` devolver algo ou estourar `timeout` (segundos)."""
    if drain:
        dev.drain(size=size)
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = dev.read(size, 0)
        if data:
            got = accept(data)
            if got is not None:
                return got
        else:
            time.sleep(0.005)
    return None


# --------------------------------------------------------------------------
# JBL Quantum (0ECB)
#   HIDV1: feature GET 0x68 (link) e 0x49 (%, 0-100), um byte de payload.
#   HIDV3: feature 0x88 pede a feature 0x000D; input 0x86 responde.
#   910 (2088): escuta passiva no FF13:0001, report 0x08 com o nível no byte 1.
# --------------------------------------------------------------------------

JBL_HIDV1 = {
    0x206B: ("JBL Quantum 350 Wireless", 3, 0x0001),
    0x205C: ("JBL Quantum 610 Wireless", 5, 0),
    0x2115: ("JBL Quantum 360 Wireless", 5, 0x0001),
    0x2069: ("JBL Quantum 810 Wireless", 5, 0),
    0x203E: ("JBL Quantum 800", 5, 0),
    0x203C: ("JBL Quantum 600 Wireless", 5, 0),
}
JBL_HIDV3 = {
    0x2125: ("JBL Quantum 650 Wireless", True), 0x2126: ("JBL Quantum 650 Wireless", False),
    0x213B: ("JBL Quantum 650X Wireless", True), 0x213D: ("JBL Quantum 650X Wireless", False),
    0x2127: ("JBL Quantum 950 Wireless", True), 0x2128: ("JBL Quantum 950 Wireless", False),
    0x213E: ("JBL Quantum 950X Wireless", True), 0x2140: ("JBL Quantum 950X Wireless", False),
    0x218D: ("JBL Quantum 520 Wireless", True), 0x218E: ("JBL Quantum 520 Wireless", False),
    0x21A7: ("JBL Quantum 520X Wireless", True), 0x21A9: ("JBL Quantum 520X Wireless", False),
    0x219A: ("JBL Quantum 850 Wireless", True), 0x219B: ("JBL Quantum 850 Wireless", False),
}
JBL_910_PID = 0x2088
JBL_810_CABLE_PID = 0x206A
JBL_HIDV3_FEATURE = 0x000D
JBL_HIDV3_REQUEST = bytes([0x88, 0x00, 0xDD, 0x01, 0x00, 0x01, 0x00, 0x02, 0x00, 0x0D, 0x00])


def jbl_v3_request(feature=JBL_HIDV3_FEATURE):
    return bytes([0x88, 0x00, 0xDD, 0x01, 0x00, 0x01, 0x00, 0x02, 0x00,
                  feature & 0xFF, (feature >> 8) & 0xFF])


def jbl_v3_parse(data, feature=JBL_HIDV3_FEATURE):
    """Resposta 0x86 do HIDV3 -> (pct, carregando) ou None."""
    r = bytes(data or b"")
    if len(r) < 16 or r[:6] != bytes([0x86, 0x00, 0xDD, 0x01, 0x00, 0x01]):
        return None
    if r[10] & 0x80:                                   # status bit 15 = erro
        return None
    if r[11] != (feature & 0xFF) or r[12] != ((feature >> 8) & 0xFF):
        return None
    if r[13] == 0 and r[14] == 0:                      # feature vazia
        return None
    value = r[15]
    pct = value & 0x7F
    if pct > 100:
        return None
    return pct, bool(value & 0x80)


def jbl_910_parse(data):
    """Report passivo 0x08 do Quantum 910 -> (pct, False) ou None."""
    r = bytes(data or b"")
    if len(r) >= 2 and r[0] == 0x08 and r[1] <= 100:
        return r[1], False
    return None


def _jbl_get(dev, report_id, fallback_len=64):
    """GET_FEATURE de um byte; o 1º byte da resposta precisa ser o ID pedido."""
    for size in (2, fallback_len):
        try:
            r = bytes(dev.dev.get_feature_report(report_id, size) or b"")
        except Exception:
            r = b""
        if len(r) >= 2 and r[0] == report_id:
            return r[1]
    return None


def _jbl_count_receivers(infos, pid):
    """Receptores físicos distintos (instâncias HID, não coleções)."""
    seen = set()
    for info in infos:
        if info.get("product_id") == pid:
            seen.add(_instance(info.get("path")))
    return len(seen)


def _scan_jbl():
    out = {}
    infos = []
    try:
        infos = [i for i in hid.enumerate(JBL_VID) if isinstance(i, dict)]
    except Exception as e:
        _note(f"JBL: enumeração falhou: {e}")
        return out
    if not infos:
        return out
    pids_present = {i.get("product_id") for i in infos}

    # HIDV1 (350/360/600/610/800/810)
    for pid, (name, iface, page) in JBL_HIDV1.items():
        cands = [i for i in infos if i.get("product_id") == pid
                 and i.get("usage_page", 0) >= 0xFF00]
        cands.sort(key=lambda i: (0 if i.get("interface_number") == iface else 1,
                                  0 if (page == 0 or (i.get("usage_page") == page
                                                      and i.get("usage") == page)) else 1))
        for info in cands[:2]:
            dev = None
            try:
                dev = _Dev(info["path"])
                linked = _jbl_get(dev, 0x68)
                if linked != 1:
                    _note(f"JBL: {name}: headset desligado/sem link (GET 68 = {linked})")
                    continue
                pct = _jbl_get(dev, 0x49)
                if pct is None or pct > 100:
                    _note(f"JBL: {name}: GET 49 sem nível válido")
                    continue
                charging = False
                if pid == 0x2069 and JBL_810_CABLE_PID in pids_present \
                        and _jbl_count_receivers(infos, 0x2069) == 1:
                    charging = True                 # cabo 206A visto: carregando
                out[name] = (pct, charging)
                PROTOCOL_NOTES[name] = "JBL HIDV1 (GET 68/49)" + (
                    "" if pid != 0x2069 else (" · carga pelo 206A" if charging else " · carga desconhecida"))
                register_identity(name, "jbl", f"jbl-{pid:04x}", f"if{iface}")
                _note(f"JBL: [OK] {name}: {pct}%" + (" (carregando)" if charging else ""))
                break
            except Exception as e:
                _note(f"JBL: {name}: {e}")
            finally:
                if dev:
                    dev.close()

    # HIDV3 (520/650/850/950 e X)
    for pid, (name, dongle) in JBL_HIDV3.items():
        cands = [i for i in infos if i.get("product_id") == pid
                 and i.get("usage_page") == 0xFF12]
        for info in cands[:1]:
            dev = None
            try:
                dev = _Dev(info["path"])
                if dev.write(jbl_v3_request(), pad=(64,)) < 0:
                    _note(f"JBL: {name}: escrita da feature 0x88 recusada")
                    continue
                got = _await(dev, jbl_v3_parse, 0.8, size=64)
                if got is None:
                    _note(f"JBL: {name}: sem resposta 0x86 válida")
                    continue
                pct, charging = got
                out[name] = (pct, charging)
                PROTOCOL_NOTES[name] = "JBL HIDV3 (feature 000D)"
                register_identity(name, "jbl", f"jbl-{pid:04x}", "v3")
                _note(f"JBL: [OK] {name}: {pct}%" + (" (carregando)" if charging else ""))
                break
            except Exception as e:
                _note(f"JBL: {name}: {e}")
            finally:
                if dev:
                    dev.close()

    # Quantum 910 (escuta passiva; o fone só fala de vez em quando)
    cands910 = [i for i in infos if i.get("product_id") == JBL_910_PID]
    cands910.sort(key=lambda i: 0 if (i.get("usage_page"), i.get("usage")) == (0xFF13, 1) else 1)
    for info in cands910[:1]:
        dev = None
        try:
            dev = _Dev(info["path"])
            got = _await(dev, jbl_910_parse, 1.0, size=64, drain=False)
            if got is not None:
                name = "JBL Quantum 910 Wireless"
                out[name] = got
                PROTOCOL_NOTES[name] = "JBL 910 (escuta passiva, report 08)"
                register_identity(name, "jbl", "jbl-2088", "ff13")
                _note(f"JBL: [OK] {name}: {got[0]}%")
            break                                   # uma coleção basta
        except Exception as e:
            _note(f"JBL 910: {e}")
        finally:
            if dev:
                dev.close()
    return out


# --------------------------------------------------------------------------
# Sony (054C): DualSense/DualSense Edge e DualShock 4, USB e Bluetooth.
#   USB: report 0x01 (64 bytes); DualSense byte 53, DS4 byte 30.
#   BT:  DualSense report 0x31 (78 bytes, byte 54), DS4 0x11 (byte 32).
#   No Bluetooth só escuta (nunca ativa o modo full); no USB envia o
#   GET_FEATURE de ativação que o driver do Linux usa (0x05 / 0x02).
# --------------------------------------------------------------------------

SONY_MODELS = {
    0x0CE6: ("DualSense Wireless Controller", True),
    0x0DF2: ("DualSense Edge Wireless Controller", True),
    0x05C4: ("Wireless Controller", False),
    0x09CC: ("Wireless Controller", False),
}


def sony_parse_dualsense(value):
    raw, charge = value & 0x0F, value >> 4
    if charge == 2:
        return 100, True
    if charge in (0, 1) and raw <= 10:
        return raw * 10, charge == 1
    return None


def sony_parse_ds4(value):
    raw, charging = value & 0x0F, bool(value & 0x10)
    if raw <= 10:
        return raw * 10, charging
    if charging and raw == 11:
        return 100, True
    return None


def sony_report_info(dualsense, bluetooth):
    """(report id esperado, offset do byte de bateria, tamanho mínimo do quadro)."""
    if dualsense:
        return (0x31, 54, 78) if bluetooth else (0x01, 53, 64)
    return (0x11, 32, 78) if bluetooth else (0x01, 30, 64)


def sony_parse_report(data, dualsense, bluetooth):
    rid, offset, size = sony_report_info(dualsense, bluetooth)
    r = bytes(data or b"")
    if len(r) < size or r[0] != rid:
        return None
    return sony_parse_dualsense(r[offset]) if dualsense else sony_parse_ds4(r[offset])


def _sony_read(info, dualsense, bluetooth, window=1.2):
    dev = None
    try:
        dev = _Dev(info["path"])
        if not bluetooth:                              # USB: ativa relatório completo (GET_FEATURE)
            try:
                dev.dev.get_feature_report(0x05 if dualsense else 0x02, 64)
            except Exception:
                pass
        dev.drain(size=78)
        deadline = time.time() + window
        rid, _, size = sony_report_info(dualsense, bluetooth)
        invalid = 0
        while time.time() < deadline:
            data = dev.read(78, 0)
            if not data:
                time.sleep(0.005)
                continue
            if len(data) < size or data[0] != rid:
                continue
            got = sony_parse_report(data, dualsense, bluetooth)
            if got is not None:
                return got
            invalid += 1
            if invalid >= 8:
                break
        return None
    finally:
        if dev:
            dev.close()


def _scan_sony():
    out = {}
    try:
        infos = [i for i in hid.enumerate(SONY_VID)
                 if isinstance(i, dict) and i.get("product_id") in SONY_MODELS]
    except Exception as e:
        _note(f"Sony: enumeração falhou: {e}")
        return out
    groups = {}
    for info in infos:
        bt = _is_bluetooth(info.get("path"))
        key = (info["product_id"], bt, _instance(info.get("path")))
        groups.setdefault(key, []).append(info)
    counts = {}
    for (pid, bt, _inst), members in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
        name, dualsense = SONY_MODELS[pid]
        # prefere a coleção de gamepad (0001:0005), que recebe os relatórios de entrada
        members = sorted(members, key=lambda i: 0 if (i.get("usage_page"), i.get("usage")) == (1, 5) else 1)
        end = time.time() + 1.6
        got = None
        for info in members:
            left = end - time.time()
            if left <= 0:
                break
            try:
                got = _sony_read(info, dualsense, bt, min(1.2, left))
            except Exception as e:
                _note(f"Sony: {name}: {e}")
                got = None
            if got is not None:
                break
        if got is None:
            _note(f"Sony: {name} ({'Bluetooth' if bt else 'USB'}): sem leitura"
                  + (" (modo full não ativo; nada foi escrito)" if bt else ""))
            continue
        counts[name] = counts.get(name, 0) + 1
        final = name if counts[name] == 1 else f"{name} #{counts[name]}"
        out[final] = got
        APPROX_NAMES.add(final)                        # níveis de 10 em 10%
        PROTOCOL_NOTES[final] = f"Sony {'Bluetooth' if bt else 'USB'} (HID input report)"
        register_identity(final, "sony-bt" if bt else "sony-usb",
                           _anchor(members[0], f"ps-{pid:04x}"), f"#{counts[name]}")
        _note(f"Sony: [OK] {final}: {got[0]}%" + (" (carregando)" if got[1] else ""))
    return out


# --------------------------------------------------------------------------
# Nintendo Switch (057E): Pro Controller e Joy-Con por Bluetooth.
#   Byte 2 dos reports 0x30/0x21/0x31: nível 0-8 (passos de 2) + bit de carga.
#   Se não houver 0x30, envia só o subcomando 0x02 (request device info).
# --------------------------------------------------------------------------

NINTENDO_MODELS = {
    0x2009: "Pro Controller",
    0x2006: "Joy-Con (L)",
    0x2007: "Joy-Con (R)",
}


def nintendo_parse_battery(value):
    raw = (value & 0xE0) >> 4
    if raw > 8:
        return None
    return raw * 100 // 8, bool(value & 0x10)


def nintendo_parse_report(data):
    r = bytes(data or b"")
    if len(r) < 3 or r[0] not in (0x30, 0x21, 0x31):
        return None
    return nintendo_parse_battery(r[2])


def nintendo_subcommand_packet(counter=0, subcommand=0x02):
    packet = bytearray(49)
    packet[:11] = bytes([0x01, counter & 0x0F, 0x00, 0x01, 0x40, 0x40,
                         0x00, 0x01, 0x40, 0x40, subcommand & 0xFF])
    return bytes(packet)


def _nintendo_read(info, window=0.7):
    dev = None
    try:
        dev = _Dev(info["path"])
        dev.drain(size=65)
        start = time.time()
        sent = None
        counter = 0
        while time.time() - start < window:
            data = dev.read(65, 0)
            if data:
                if len(data) >= 3 and data[0] in (0x30, 0x21, 0x31):
                    got = nintendo_parse_battery(data[2])
                    if got is not None:
                        return got
                continue
            elapsed = time.time() - start
            if sent is None and elapsed >= 0.1:
                packet = nintendo_subcommand_packet(counter)
                if dev.write(packet) < 0:
                    return None
                sent = time.time()
                counter = (counter + 1) & 0x0F
            elif sent is not None and time.time() - sent >= 0.3 and counter == 1:
                dev.write(nintendo_subcommand_packet(counter))
                counter = 2
            time.sleep(0.005)
        return None
    finally:
        if dev:
            dev.close()


def _scan_nintendo():
    out = {}
    try:
        infos = [i for i in hid.enumerate(NINTENDO_VID)
                 if isinstance(i, dict) and i.get("product_id") in NINTENDO_MODELS]
    except Exception as e:
        _note(f"Nintendo: enumeração falhou: {e}")
        return out
    groups = {}
    for info in infos:
        if not _is_bluetooth(info.get("path")):
            _note(f"Nintendo: {NINTENDO_MODELS[info['product_id']]} por USB ignorado (carrega no cabo)")
            continue
        key = (info["product_id"], _instance(info.get("path")))
        groups.setdefault(key, []).append(info)
    counts = {}
    for (pid, _inst), members in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        name = NINTENDO_MODELS[pid]
        members = sorted(members, key=lambda i: 0 if (i.get("usage_page"), i.get("usage")) == (1, 5) else 1)
        got = None
        for info in members[:1]:
            try:
                got = _nintendo_read(info)
            except Exception as e:
                _note(f"Nintendo: {name}: {e}")
        if got is None:
            _note(f"Nintendo: {name}: sem report de bateria (0x30/0x21)")
            continue
        counts[name] = counts.get(name, 0) + 1
        final = name if counts[name] == 1 else f"{name} #{counts[name]}"
        out[final] = got
        APPROX_NAMES.add(final)                        # 5 níveis (100/75/50/25/0)
        PROTOCOL_NOTES[final] = "Nintendo Bluetooth (nível aproximado)"
        register_identity(final, "nintendo-bt", _anchor(members[0], f"switch-{pid:04x}"),
                           f"#{counts[name]}")
        _note(f"Nintendo: [OK] {final}: {got[0]}%" + (" (carregando)" if got[1] else ""))
    return out


# --------------------------------------------------------------------------
# Razer (1532)
#   MediaTek (FF14, report 2, 64 bytes): 0x21 nível, 0x2A carga (GETs).
#   PA (BlackShark V2 Pro 2023 / Barracuda Pro): frames de 64 bytes, cmd 0x21/0x2A.
#   BlackShark V2 Pro 2020 (0528): feature 0xFF, pedido FF 0A 00 FD 04 12 F1 02 05.
# --------------------------------------------------------------------------

RAZER_MEDIATEK = {
    0x0565: ("Razer BlackShark V2 HyperSpeed", False, (0xFF14, 0xFF00)),
    0x056E: ("Razer BlackShark V2 HyperSpeed", True, (0xFF14, 0xFF00)),
    0x056C: ("Razer Kraken V4", False, (0xFF14, 0xFF00)),
    0x056B: ("Razer Kraken V4", True, (0xFF14, 0xFF00)),
    0x0568: ("Razer Kraken V4 Pro", False, (0xFF00, 0xFF14)),
    0x0588: ("Razer Kraken Kitty V3 Pro", False, (0xFF14, 0xFF00)),
    0x0574: ("Razer Barracuda X Chroma", False, (0xFF14,)),
}
RAZER_PA = {
    0x0555: "Razer BlackShark V2 Pro (2023)",
    0x0556: "Razer BlackShark V2 Pro (2023)",
    0x0583: "Razer BlackShark V2 Pro (2023)",
    0x0A49: "Razer BlackShark V2 Pro (Xbox)",
}
RAZER_BARRACUDA_PID = 0x053A
RAZER_2020_PID = 0x0528


def razer_mtk_frame(command, seq, wired=False):
    f = bytearray(64)
    f[0] = 0x02
    f[2] = 0x60 | (seq & 0x1F)
    f[6] = 0x04
    f[9] = 0x00 if wired else 0x80
    f[10] = command & 0xFF
    x = 0
    for b in f[:62]:
        x ^= b
    f[62] = x
    return bytes(f)


def razer_mtk_parse(reply, command, seq, domain=None):
    """Confere cabeçalho, domínio e checksum do reply MediaTek (GET 21/2A)."""
    r = bytes(reply or b"")
    if len(r) < 64 or r[0] != 0x02 or (r[2] & 0x1F) != (seq & 0x1F):
        return None
    if r[8] != 0x80 or r[10] != command or r[11] != 0x01 or not (1 <= r[12] <= 48):
        return None
    if domain is None:
        if r[9] not in (0x00, 0x80):
            return None
    elif r[9] not in (domain, 0x80):
        return None
    checksum = 0
    for b in r[1:62]:
        checksum ^= b
    if r[62] not in (checksum, checksum ^ 0x02):
        return None
    return r[13]


def razer_pa_frame(command, type_=3):
    f = bytearray(64)
    f[0] = 2
    f[1] = 0x80
    f[2] = 8
    f[5] = 0x50                                        # 'P'
    f[6] = 0x41                                        # 'A'
    f[7] = 8
    f[9] = type_
    f[10] = command & 0xFF
    return bytes(f)


def razer_pa_remote(on=True):
    """Liga/desliga o modo remoto (frame 0xE1) que o fone PA espera antes das consultas."""
    f = bytearray(64)
    f[0] = 2
    f[1] = 0x80
    f[2] = 7
    f[5] = 0x50
    f[6] = 0x41
    f[7] = 0x0E
    f[9] = 2
    f[10] = 0xE1
    f[11] = 1 if on else 0
    return bytes(f)


def razer_pa_parse(reply, command):
    data = bytes(reply or b"")
    for offset in (0, -1):
        idx = 12 + offset
        if len(data) > idx + 3 and (offset == -1 or data[0] == 2) \
                and data[idx] == command and data[idx + 1] == 1:
            size = max(data[idx + 2], 1)
            return data[idx + 3: idx + 3 + size]
    return None


def razer_barracuda_frame(command, type_=3):
    """Barracuda Pro (053A): envelope PA começa no byte 3 (sem o report id 2)."""
    f = bytearray(64)
    f[0] = 0x01
    f[1] = 0x80
    f[2] = 8
    f[3] = 0x50                                        # 'P'
    f[4] = 0x41                                        # 'A'
    f[5] = 8
    f[6] = 8
    f[7] = type_
    f[8] = command & 0xFF
    return bytes(f)


def razer_barracuda_remote(on=True):
    f = bytearray(64)
    f[0] = 0x01
    f[1] = 0x80
    f[2] = 7
    f[3] = 0x50
    f[4] = 0x41
    f[5] = 0x0E
    f[6] = 8
    f[7] = 2
    f[8] = 0xE1
    f[9] = 1 if on else 0
    return bytes(f)


def razer_barracuda_parse(reply, command):
    """Resposta PA do Barracuda Pro ('P','I') -> payload (bytes) ou None."""
    data = bytes(reply or b"")
    for offset in (0, -1):
        if offset == -1 and data and data[0] == 1:
            continue
        marker = 3 + offset
        if len(data) <= marker + 1 or data[marker] != 0x50 or data[marker + 1] != 0x49:
            continue
        index = 13 + offset
        if len(data) > index + 3 and data[index] == command and data[index + 1] in (1, 2):
            length = data[index + 2]
            if 1 <= length <= 32:
                return data[index + 3: index + 3 + min(length, len(data) - index - 3)]
    return None


def razer2020_request():
    f = bytearray(64)
    f[:9] = bytes([0xFF, 0x0A, 0x00, 0xFD, 0x04, 0x12, 0xF1, 0x02, 0x05])
    return bytes(f)


RAZER2020_PREFIX = bytes([0xFF, 0x0F, 0x05, 0xFE, 0x12, 0x04, 0x1F, 0x08, 0x05])


def razer2020_parse(reply):
    """(estado, mV, nível bruto) ou None."""
    r = bytes(reply or b"")
    if len(r) == 64 and r[:9] == RAZER2020_PREFIX:
        return r[11], (r[12] << 8) | r[13], r[14]
    return None


def _razer_mtk_query(dev, command, seq, wired, window=0.6):
    domain = 0x00 if wired else 0x80
    dev.drain()
    if dev.write(razer_mtk_frame(command, seq, wired)) < 0:
        return None
    return _await(dev, lambda r: razer_mtk_parse(r, command, seq, domain), window,
                  size=64, drain=False)


def _razer_read_mtk(info, wired, seq=1):
    dev = None
    try:
        dev = _Dev(info["path"])
        pct = _razer_mtk_query(dev, 0x21, seq, wired)
        if pct is None or pct > 100:
            return None
        if seq == 0x60:                                # Barracuda X Chroma: transação fixa
            seq2 = 0x60
        else:
            seq2 = ((seq + 1) & 0x1F) or 1
        ch = _razer_mtk_query(dev, 0x2A, seq2, wired)
        charging = ch == 1 if ch in (0, 1) else False
        return pct, charging
    finally:
        if dev:
            dev.close()


def _razer_read_pa(info):
    dev = None
    remote = False
    try:
        dev = _Dev(info["path"])
        woken = False
        for attempt in range(4):
            if dev.write(razer_pa_remote(True)) > 0:
                woken = True
                break
            time.sleep(0.15 * (attempt + 1))
        if not woken:
            return None
        remote = True
        time.sleep(0.035)
        dev.drain()
        if dev.write(razer_pa_frame(0x21, 3)) < 0:
            return None
        data = _await(dev, lambda r: razer_pa_parse(r, 0x21), 0.45, size=64, drain=False)
        if not data or data[0] > 100:
            return None
        pct = data[0]
        charging = False
        if dev.write(razer_pa_frame(0x2A, 3)) > 0:
            ch = _await(dev, lambda r: razer_pa_parse(r, 0x2A), 0.4, size=64, drain=False)
            if ch:
                charging = ch[0] != 0
        return pct, charging
    finally:
        if dev:
            if remote:
                try:
                    dev.write(razer_pa_remote(False))
                except Exception:
                    pass
            dev.close()


def _razer_read_barracuda(info):
    dev = None
    remote = False
    try:
        dev = _Dev(info["path"])
        woken = False
        for attempt in range(3):
            dev.drain()
            if dev.write(razer_barracuda_remote(True)) > 0:
                woken = True
                break
            time.sleep(0.15 * (attempt + 1))
        if not woken:
            return None
        remote = True
        time.sleep(0.05)
        dev.drain()
        if dev.write(razer_barracuda_frame(0x21)) < 0:
            return None
        payload = _await(dev, lambda r: razer_barracuda_parse(r, 0x21), 0.5, size=64,
                         drain=False)
        if not payload or payload[0] > 100:
            return None
        pct = payload[0]
        charging = False
        if dev.write(razer_barracuda_frame(0x2A)) > 0:
            ch = _await(dev, lambda r: razer_barracuda_parse(r, 0x2A), 0.5, size=64,
                        drain=False)
            if ch:
                charging = ch[0] != 0
        return pct, charging
    finally:
        if dev:
            if remote:
                try:
                    dev.drain()
                    dev.write(razer_barracuda_remote(False))
                except Exception:
                    pass
            dev.close()


def _razer_read_2020(info):
    dev = None
    try:
        dev = _Dev(info["path"])
        try:
            n = dev.dev.send_feature_report(razer2020_request())
        except Exception:
            n = -1
        if n is None or n < 0:
            return None
        deadline = time.time() + 0.5
        while time.time() < deadline:
            time.sleep(0.1)
            try:
                reply = bytes(dev.dev.get_feature_report(0xFF, 64) or b"")
            except Exception:
                reply = b""
            parsed = razer2020_parse(reply)
            if parsed is None:
                continue
            state, millivolts, raw = parsed
            if millivolts == 0:
                return None                            # fone desligado
            if state == 0x09:
                return None                            # carregando: nível não é confiável
            if raw > 100:
                return None
            return raw, False
        return None
    finally:
        if dev:
            dev.close()


def _scan_razer():
    out = {}
    try:
        infos = [i for i in hid.enumerate(RAZER_VID) if isinstance(i, dict)]
    except Exception as e:
        _note(f"Razer: enumeração falhou: {e}")
        return out
    if not infos:
        return out
    names_seen = set()
    found_names = set()

    def pick(pid, pages, usage=1):
        cands = [i for i in infos if i.get("product_id") == pid
                 and i.get("usage_page") in pages
                 and (usage is None or i.get("usage") == usage)]
        cands.sort(key=lambda i: pages.index(i.get("usage_page")))
        return cands

    # MediaTek (HyperSpeed / Kraken): cabo tem prioridade sobre o receptor
    mtk_order = sorted(RAZER_MEDIATEK.items(), key=lambda kv: (0 if kv[1][1] else 1, kv[1][0]))
    for pid, (name, wired, pages) in mtk_order:
        if name in found_names and wired is False:
            continue                                   # já lido pelo cabo
        for info in pick(pid, pages, 1)[:2]:
            got = None
            try:
                got = _razer_read_mtk(info, wired, seq=0x60 if pid == 0x0574 else 1)
            except Exception as e:
                _note(f"Razer: {name}: {e}")
            if got is not None:
                key = name
                if key in names_seen:
                    key = f"{name} ({'cabo' if wired else 'receptor'})"
                names_seen.add(key)
                found_names.add(name)
                out[key] = got
                PROTOCOL_NOTES[key] = "Razer MediaTek (GET 21/2A)"
                register_identity(key, "razer", f"razer-{pid:04x}", "ff14")
                _note(f"Razer: [OK] {key}: {got[0]}%" + (" (carregando)" if got[1] else ""))
                break
            _note(f"Razer: {name}: sem resposta MediaTek ({'cabo' if wired else 'receptor'})")

    for pid, name in RAZER_PA.items():
        for info in pick(pid, (0xFF00, 0xFF14, 0xFF40), None)[:3]:
            got = None
            try:
                got = _razer_read_pa(info)
            except Exception as e:
                _note(f"Razer: {name}: {e}")
            if got is not None:
                key = name if name not in names_seen else f"{name} #{len(names_seen) + 1}"
                names_seen.add(key)
                out[key] = got
                PROTOCOL_NOTES[key] = "Razer PA (remoto 0xE1, GET 21/2A)"
                register_identity(key, "razer", f"razer-{pid:04x}", "pa")
                _note(f"Razer: [OK] {key}: {got[0]}%" + (" (carregando)" if got[1] else ""))
                break
            _note(f"Razer: {name}: sem resposta PA")

    barracuda = [i for i in infos if i.get("product_id") == RAZER_BARRACUDA_PID
                 and i.get("usage_page") == 0xFF00]
    for info in barracuda[:1]:
        got = None
        try:
            got = _razer_read_barracuda(info)
        except Exception as e:
            _note(f"Razer Barracuda Pro: {e}")
        if got is not None:
            name = "Razer Barracuda Pro"
            out[name] = got
            PROTOCOL_NOTES[name] = "Razer Barracuda Pro PA (P/I, GET 21/2A)"
            register_identity(name, "razer", "razer-053a", "pa")
            _note(f"Razer: [OK] {name}: {got[0]}%" + (" (carregando)" if got[1] else ""))
        else:
            _note("Razer: Barracuda Pro: sem resposta PA")

    for info in [i for i in infos if i.get("product_id") == RAZER_2020_PID
                 and i.get("usage_page") == 0xFF00 and i.get("usage") == 1][:1]:
        got = None
        try:
            got = _razer_read_2020(info)
        except Exception as e:
            _note(f"Razer 2020: {e}")
        if got is not None:
            name = "Razer BlackShark V2 Pro (2020)"
            out[name] = got
            APPROX_NAMES.add(name)
            PROTOCOL_NOTES[name] = "Razer 2020 (feature FF)"
            register_identity(name, "razer", "razer-0528", "ff00")
            _note(f"Razer: [OK] {name}: {got[0]}%")
        else:
            _note("Razer: BlackShark V2 Pro (2020): sem resposta válida")
    return out


# --------------------------------------------------------------------------
# Corsair (1B1C): Slipstream/Bragi em FF42, pedido 00 TT 02 PP sem report ID.
#   PP=0F nível em décimos de %; PP=10 carga (1 carregando, 2 bateria, 3 cheio).
#   TT=09 slot 1 atrás do receptor; TT=08 o próprio receptor ou cabo (1BB5).
# --------------------------------------------------------------------------

CORSAIR_BRAGI = {
    0x1B7F: ("Corsair Dark Core RGB Pro SE", 0x09, False),
    0x1BDC: ("Corsair M75 Wireless", 0x09, False),
    0x2B00: ("Corsair Scimitar Elite Wireless SE", 0x09, True),
    0x1BA6: ("Corsair M65 RGB Ultra Wireless", 0x09, True),
    0x1BB5: ("Corsair M65 RGB Ultra Wireless", 0x08, True),
    0x1B81: ("Corsair Dark Core RGB Pro", 0x09, False),
    0x1B65: ("Corsair Harpoon RGB Wireless", 0x09, False),
    0x1B66: ("Corsair Ironclaw RGB Wireless", 0x09, False),
    0x1B62: ("Corsair K57 RGB Wireless", 0x09, False),
    0x1B94: ("Corsair Katar Pro Wireless", 0x09, False),
}


def corsair_bragi_parse(reply, slot=None):
    """Resposta SS 02 ST <valor LE> -> (SS, valor) ou None; ST != 0 é recusa."""
    b = bytes(reply or b"")
    for off in (0, 1):
        if len(b) >= off + 7 and b[off + 1] == 0x02:
            if b[off + 2] != 0x00:
                return None
            sender = b[off]
            if slot is not None and sender not in (slot, 8 | slot):
                continue                               # resposta de outro slot
            return sender, int.from_bytes(b[off + 3:off + 7], "little")
    return None


def corsair_bragi_request(target, prop):
    """Pedido Bragi: report id 0 + [target, 02, prop, 0...] (64 bytes de payload)."""
    return bytes([0x00, target, 0x02, prop]) + bytes(61)


def corsair_level_pct(raw):
    if raw is None or raw <= 0 or raw > 1000:
        return None
    return raw // 10


def corsair_charging(value):
    if value == 1:
        return True
    if value in (2, 3):
        return False
    return None


def _corsair_ask(dev, target, prop, window=0.5):
    dev.drain()
    if dev.write(corsair_bragi_request(target, prop)) < 0:
        return None
    slot = target & 7
    return _await(dev, lambda r: corsair_bragi_parse(r, slot), window, size=65, drain=False)


def _corsair_read(info, target, ask_charge):
    dev = None
    try:
        dev = _Dev(info["path"])
        first = _corsair_ask(dev, target, 0x0F)
        if first is None or corsair_level_pct(first[1]) is None:
            return None
        second = _corsair_ask(dev, target, 0x0F)
        if second is not None and corsair_level_pct(second[1]) is not None \
                and abs(first[1] - second[1]) > 10:     # duas leituras precisam concordar
            return None
        v1 = first[1]
        v2 = second[1] if second is not None and corsair_level_pct(second[1]) is not None else None
        charging = False
        if ask_charge:
            ch = _corsair_ask(dev, target, 0x10)
            if ch is not None and ch[1] not in (v1, v2):    # mesma resposta de nível = ambíguo
                charging = bool(corsair_charging(ch[1]))
        return corsair_level_pct(v1), charging
    finally:
        if dev:
            dev.close()


def _scan_corsair():
    out = {}
    try:
        infos = [i for i in hid.enumerate(CORSAIR_VID)
                 if isinstance(i, dict) and i.get("product_id") in CORSAIR_BRAGI]
    except Exception as e:
        _note(f"Corsair: enumeração falhou: {e}")
        return out
    for pid, (name, target, ask_charge) in sorted(CORSAIR_BRAGI.items()):
        cands = [i for i in infos if i.get("product_id") == pid
                 and i.get("usage_page") == 0xFF42]
        cands.sort(key=lambda i: 0 if i.get("usage") == 1 else 1)
        for info in cands[:2]:
            got = None
            try:
                got = _corsair_read(info, target, ask_charge)
            except Exception as e:
                _note(f"Corsair: {name}: {e}")
            if got is not None:
                out[name] = got
                PROTOCOL_NOTES[name] = "Corsair Bragi (GET 0F/10)"
                register_identity(name, "corsair", f"corsair-{pid:04x}", f"t{target:02x}")
                _note(f"Corsair: [OK] {name}: {got[0]}%" + (" (carregando)" if got[1] else ""))
                break
        else:
            if cands:
                _note(f"Corsair: {name}: sem resposta válida")
    return out


# --------------------------------------------------------------------------
# SteelSeries (1038): headsets Nova (00 b0 / 06 b0), Arctis Pro (41/40 aa),
# mouses Aerox/Rival 3 (00 d2 / 00 92 / 00 aa 01) e Apex Pro TKL (escuta 0x12).
# --------------------------------------------------------------------------

SS_NOVA_MODELS = {
    0x22A1: ("Arctis Nova 7", "nova7"), 0x2202: ("Arctis Nova 7", "nova7d"),
    0x227E: ("Arctis Nova 7 Gen 2", "nova7"), 0x2206: ("Arctis Nova 7x", "nova7d"),
    0x2258: ("Arctis Nova 7x", "nova7"), 0x229E: ("Arctis Nova 7x", "nova7"),
    0x22AD: ("Arctis Nova 7x", "nova7"), 0x22A4: ("Arctis Nova 7X", "nova7d"),
    0x22A5: ("Arctis Nova 7X", "nova7"), 0x223A: ("Arctis Nova 7 Diablo IV", "nova7d"),
    0x22A9: ("Arctis Nova 7 Diablo IV", "nova7"), 0x227A: ("Arctis Nova 7 WoW Edition", "nova7d"),
    0x2232: ("Arctis Nova 5", "nova5"), 0x2253: ("Arctis Nova 5X", "nova5"),
    0x220A: ("Arctis Nova 7P", "nova7d"), 0x22A7: ("Arctis Nova 7P", "nova7"),
    0x2298: ("Arctis Nova 7P", "nova7"), 0x2269: ("Arctis Nova 3P Wireless", "nova5"),
    0x226D: ("Arctis Nova 3X Wireless", "nova5"), 0x220E: ("Arctis 7+", "a7plus"),
    0x2212: ("Arctis 7+ PS5", "a7plus"), 0x2216: ("Arctis 7+ Xbox", "a7plus"),
    0x2236: ("Arctis 7+ Destiny", "a7plus"), 0x230A: ("Arctis GameBuds", "gamebuds"),
    0x2317: ("Arctis GameBuds X", "gamebuds"),
}
SS_MOUSE_MODELS = {
    0x1830: ("SteelSeries Rival 3 Wireless", "rival3", "aa"),
    0x1872: ("SteelSeries Rival 3 Wireless Gen 2", "rival3g2", "aa"),
    0x1838: ("SteelSeries Aerox 3 Wireless", "aerox", "d2"),
    0x1878: ("SteelSeries Aerox 3 Wireless CS2 Dragon Lore", "aerox", "d2"),
    0x1852: ("SteelSeries Aerox 5 Wireless", "aerox", "d2"),
    0x185C: ("SteelSeries Aerox 5 Wireless Destiny 2 Edition", "aerox", "d2"),
    0x1860: ("SteelSeries Aerox 5 Wireless Diablo IV Edition", "aerox", "d2"),
    0x1858: ("SteelSeries Aerox 9 Wireless", "aerox", "d2"),
    0x1874: ("SteelSeries Aerox 9 Wireless WOW Edition", "aerox", "d2"),
    0x183A: ("SteelSeries Aerox 3 Wireless (cabo)", "aerox", "92"),
    0x187A: ("SteelSeries Aerox 3 Wireless (cabo)", "aerox", "92"),
    0x1854: ("SteelSeries Aerox 5 Wireless (cabo)", "aerox", "92"),
    0x185E: ("SteelSeries Aerox 5 Wireless (cabo)", "aerox", "92"),
    0x1862: ("SteelSeries Aerox 5 Wireless (cabo)", "aerox", "92"),
    0x185A: ("SteelSeries Aerox 9 Wireless (cabo)", "aerox", "92"),
    0x1876: ("SteelSeries Aerox 9 Wireless (cabo)", "aerox", "92"),
    0x1840: ("SteelSeries Prime Wireless", "aerox", "d2"),
    0x1842: ("SteelSeries Prime Wireless (cabo)", "aerox", "92"),
    0x1848: ("SteelSeries Prime Mini Wireless", "aerox", "d2"),
    0x184A: ("SteelSeries Prime Mini Wireless (cabo)", "aerox", "92"),
    0x1890: ("SteelSeries Aerox 3 Wireless Gen 2", "aerox2", "d2"),
    0x1892: ("SteelSeries Aerox 3 Wireless Gen 2 (cabo)", "aerox2", "92"),
    0x1726: ("SteelSeries Rival 650 Wireless", "rival3", "aa"),
    0x172B: ("SteelSeries Rival 650 Wireless (cabo)", "rival3", "aa"),
}
SS_FULL_MARKER = {0x1852, 0x185C, 0x1860, 0x1858, 0x1874}
SS_NO_CHARGE_FLAG = {0x1872}
SS_NOVA_PRO = {0x12E0: "Arctis Nova Pro Wireless", 0x12E5: "Arctis Nova Pro Wireless X",
               0x225D: "Arctis Nova Pro Wireless"}
SS_PRO_WIRELESS_PID = 0x1290
SS_APEX_PIDS = (0x1630, 0x1632)


def _ss_norm(r):
    """Descarta um report ID 0x00 à esquerda (presente em alguns caminhos do hidapi)."""
    b = bytes(r or b"")
    if len(b) > 1 and b[0] == 0x00 and b[1] in (0xB0, 0xAA, 0xD2, 0x92, 0x12, 0x02, 0x04):
        return b[1:]
    return b


def ss_parse_nova7(r):
    r = _ss_norm(r)
    if len(r) < 4 or r[0] != 0xB0 or r[1] != 3 or r[3] == 0 or r[2] > 100:
        return None
    return r[2], r[3] in (1, 2)


def ss_parse_nova7_discrete(r):
    got = ss_parse_nova7(r)
    if got is None or got[0] > 4:
        return None
    return got[0] * 25, got[1]


def ss_parse_nova5(r):
    r = _ss_norm(r)
    if len(r) < 5 or r[0] != 0xB0 or r[1] == 2 or r[3] > 100:
        return None
    return r[3], r[4] == 1


def ss_parse_arctis7plus(r):
    r = _ss_norm(r)
    if len(r) < 4 or r[0] != 0xB0 or r[1] == 1 or r[2] > 4:
        return None
    return r[2] * 25, r[3] == 1


def ss_parse_gamebuds(r):
    r = _ss_norm(r)
    if len(r) < 7 or r[0] != 0xB0:
        return None
    levels = []
    for i in range(2):
        if r[3 + i] != 3:
            continue
        if r[5 + i] > 100:
            return None
        levels.append(r[5 + i])
    if not levels:
        return None
    return min(levels), False


def ss_parse_rival3(r, no_charge_flag=False):
    b = bytes(r or b"")
    m = 1 if len(b) > 1 and b[0] == 0 else 0
    if len(b) >= m + 4 and b[m] == 0xAA:
        if b[m + 1] > 100:
            return None
        return b[m + 1], (False if no_charge_flag else b[m + 3] != 0)
    if len(b) >= m + 3 and b[m] <= 100 and b[m + 2] in (0, 1):
        return b[m], (False if no_charge_flag else b[m + 2] == 1)
    return None


def ss_parse_aerox(r, echo, full_marker=False):
    b = bytes(r or b"")
    m = 1 if len(b) > 1 and b[0] == 0 else 0
    if len(b) < m + 2 or b[m] != echo:
        return None
    raw = b[m + 1]
    if full_marker and (raw & 0x7F) == 0x7F:
        return 100, bool(raw & 0x80)
    v = raw & 0x7F
    if v == 0 or v > 100:
        return None
    return (v if v > 21 else (v - 1) * 5), bool(raw & 0x80)


def ss_parse_aerox_gen2(r, echo):
    b = bytes(r or b"")
    m = 1 if len(b) > 1 and b[0] == 0 else 0
    if len(b) < m + 3 or b[m] != echo or b[m + 1] not in (0, 1, 2) or b[m + 2] > 100:
        return None
    return b[m + 2], b[m + 1] in (1, 2)


def ss_parse_nova_pro(r):
    b = bytes(r or b"")
    if len(b) < 16 or b[15] not in (1, 2, 8) or b[15] == 1 or b[6] > 8:
        return None
    return b[6] * 100 // 8, b[15] == 2


def ss_parse_apex(r):
    b = bytes(r or b"")
    if len(b) >= 3 and b[0] == 0x00 and b[1] == 0x12:
        raw = b[2]
    elif len(b) >= 2 and b[0] == 0x12:
        raw = b[1]
    else:
        return None
    v = raw & 0x7F
    if v < 1 or v > 21:
        return None
    return (v - 1) * 5, bool(raw & 0x80)


_SS_PARSERS = {"nova7": ss_parse_nova7, "nova7d": ss_parse_nova7_discrete,
               "nova5": ss_parse_nova5, "a7plus": ss_parse_arctis7plus,
               "gamebuds": ss_parse_gamebuds}


def _ss_exchange(dev, request, accept, window=0.45, pad=(64,)):
    dev.drain()
    if dev.write(request, pad=pad) < 0:
        return None
    return _await(dev, accept, window, size=65, drain=False)


def _ss_read_headset(dev, pid):
    name, kind = SS_NOVA_MODELS[pid]
    frame = bytes([0x00, 0xB0])
    return _ss_exchange(dev, frame, _SS_PARSERS[kind], 0.5)


def _ss_read_mouse(dev, pid):
    name, kind, echo_hex = SS_MOUSE_MODELS[pid]
    echo = int(echo_hex, 16)
    if kind == "rival3":
        req = bytes([0x00, 0xAA, 0x01])
        return _ss_exchange(dev, req, lambda r: ss_parse_rival3(r, pid in SS_NO_CHARGE_FLAG), 0.5)
    if kind == "rival3g2":
        req = bytes([0x00, 0xAA, 0x01])
        return _ss_exchange(dev, req, lambda r: ss_parse_rival3(r, True), 0.5)
    if kind == "aerox2":
        req = bytes([0x00, echo])
        return _ss_exchange(dev, req, lambda r: ss_parse_aerox_gen2(r, echo), 0.5)
    req = bytes([0x00, echo])
    return _ss_exchange(dev, req, lambda r: ss_parse_aerox(r, echo, pid in SS_FULL_MARKER), 0.5)


def _ss_read_nova_pro(dev, pid):
    req = bytes([0x06, 0xB0])
    got = _ss_exchange(dev, req, ss_parse_nova_pro, 0.5, pad=())
    return got


def _ss_pro_wireless_once(dev, zero):
    def ask(code, accept, window=0.4):
        req = bytes([code, 0xAA]) + bytes(29)
        if zero:
            req = b"\x00" + req
        return _ss_exchange(dev, req, accept, window, pad=())

    status = ask(0x41, lambda r: r[0] if len(r) >= 1 and r[0] in (2, 4) else None)
    if status == 2:                                    # desligado
        return None, True
    if status != 4:
        return None, status is not None                # resposta parcial: não tenta o fallback
    got = ask(0x40, lambda r: r[0] if len(r) >= 1 and r[0] <= 4 else None)
    if got is None:
        return None, True
    return (got * 25, False), True


def _ss_read_pro_wireless(dev):
    for zero in (False, True):
        got, answered = _ss_pro_wireless_once(dev, zero)
        if got is not None:
            return got
        if answered:
            return None
    return None


def _scan_steelseries():
    out = {}
    try:
        infos = [i for i in hid.enumerate(STEELSERIES_VID) if isinstance(i, dict)]
    except Exception as e:
        _note(f"SteelSeries: enumeração falhou: {e}")
        return out
    if not infos:
        return out
    pids = {i.get("product_id") for i in infos}
    names_seen = set()

    def pick(pid):
        cands = [i for i in infos if i.get("product_id") == pid]
        cands.sort(key=lambda i: 0 if i.get("usage_page") == 0xFFC0 else
                   (1 if (i.get("usage_page") or 0) >= 0xFF00 else 2))
        return [i for i in cands if (i.get("usage_page") or 0) >= 0xFF00][:2]

    def store(name, got, proto, pid, slot=""):
        key = name if name not in names_seen else f"{name} #{len(names_seen) + 1}"
        names_seen.add(key)
        out[key] = got
        PROTOCOL_NOTES[key] = proto
        register_identity(key, "steelseries", f"ss-{pid:04x}", slot)
        _note(f"SteelSeries: [OK] {key}: {got[0]}%" + (" (carregando)" if got[1] else ""))

    for pid in sorted(pids & set(SS_NOVA_MODELS)):
        name = SS_NOVA_MODELS[pid][0]
        got = None
        for info in pick(pid)[:1]:
            dev = None
            try:
                dev = _Dev(info["path"])
                got = _ss_read_headset(dev, pid)
            except Exception as e:
                _note(f"SteelSeries: {name}: {e}")
            finally:
                if dev:
                    dev.close()
        if got is not None:
            store(name, got, "SteelSeries b0 (Nova/Arctis)", pid)
        else:
            _note(f"SteelSeries: {name}: sem resposta b0")

    for pid in sorted(pids & set(SS_NOVA_PRO)):
        name = SS_NOVA_PRO[pid]
        got = None
        for info in pick(pid)[:2]:
            dev = None
            try:
                dev = _Dev(info["path"])
                got = _ss_read_nova_pro(dev, pid)
            except Exception as e:
                _note(f"SteelSeries: {name}: {e}")
            finally:
                if dev:
                    dev.close()
            if got is not None:
                break
        if got is not None:
            APPROX_NAMES.add(name)
            store(name, got, "SteelSeries b0 (Nova Pro, 9 níveis)", pid)
        else:
            _note(f"SteelSeries: {name}: sem resposta 06 b0")

    if SS_PRO_WIRELESS_PID in pids:
        name = "Arctis Pro Wireless"
        got = None
        for info in pick(SS_PRO_WIRELESS_PID)[:1]:
            dev = None
            try:
                dev = _Dev(info["path"])
                got = _ss_read_pro_wireless(dev)
            except Exception as e:
                _note(f"SteelSeries: {name}: {e}")
            finally:
                if dev:
                    dev.close()
        if got is not None:
            APPROX_NAMES.add(name)
            store(name, got, "SteelSeries 41/40 aa (5 níveis)", SS_PRO_WIRELESS_PID)

    for pid in sorted(pids & set(SS_MOUSE_MODELS)):
        name = SS_MOUSE_MODELS[pid][0]
        got = None
        for info in pick(pid)[:1]:
            dev = None
            try:
                dev = _Dev(info["path"])
                got = _ss_read_mouse(dev, pid)
            except Exception as e:
                _note(f"SteelSeries: {name}: {e}")
            finally:
                if dev:
                    dev.close()
        if got is not None:
            store(name, got, "SteelSeries mouse (aa/d2/92)", pid)
        else:
            _note(f"SteelSeries: {name}: sem resposta")

    for pid in SS_APEX_PIDS:
        if pid not in pids:
            continue
        cands = [i for i in infos if i.get("product_id") == pid
                 and i.get("usage_page") == 0xFFC1]
        for info in cands[:1]:
            dev = None
            got = None
            try:
                dev = _Dev(info["path"])
                try:
                    got = ss_parse_apex(dev.dev.get_input_report(0, 65) or b"")
                except Exception:
                    got = None
                if got is None:
                    got = _await(dev, ss_parse_apex, 0.25, size=65, drain=False)
            except Exception as e:
                _note(f"SteelSeries Apex: {e}")
            finally:
                if dev:
                    dev.close()
            if got is not None:
                name = "SteelSeries Apex Pro TKL Wireless"
                got = (got[0], bool(got[1]) or (0x1632 in pids))
                store(name, got, "SteelSeries Apex (escuta 0x12)", pid)
    return out


# --------------------------------------------------------------------------
# Entrada única
# --------------------------------------------------------------------------

_VENDOR_SCANS = (("JBL", _scan_jbl), ("Sony", _scan_sony), ("Nintendo", _scan_nintendo),
                 ("Razer", _scan_razer), ("Corsair", _scan_corsair),
                 ("SteelSeries", _scan_steelseries))

# VID/PID atendidos por este módulo (o fallback HID padrão não os consulta).
EXTRA_PIDS = {JBL_VID: set(JBL_HIDV1) | set(JBL_HIDV3) | {JBL_910_PID},
              SONY_VID: set(SONY_MODELS),
              NINTENDO_VID: set(NINTENDO_MODELS),
              RAZER_VID: set(RAZER_MEDIATEK) | set(RAZER_PA) | {RAZER_2020_PID, RAZER_BARRACUDA_PID},
              CORSAIR_VID: set(CORSAIR_BRAGI),
              STEELSERIES_VID: set(SS_NOVA_MODELS) | set(SS_MOUSE_MODELS) | set(SS_NOVA_PRO)
              | {SS_PRO_WIRELESS_PID} | set(SS_APEX_PIDS)}


def owns_hid(vid, pid):
    return pid in EXTRA_PIDS.get(vid, ())


def scan_extra():
    """Lê JBL, Sony, Nintendo, Razer, Corsair e SteelSeries (somente leitura)."""
    if not IS_WIN:
        return {}
    del _EXTRA_DIAG[:]
    found = {}
    for vendor, fn in _VENDOR_SCANS:
        try:
            found.update(fn() or {})
        except Exception as e:
            _note(f"{vendor}: falhou: {e}")
    return found


def extra_diagnose():
    """Linhas para o relatório de compatibilidade (sem MACs/seriais completos)."""
    if not IS_WIN:
        return ["  (somente Windows)"]
    res = safe(scan_extra) or {}
    lines = list(_EXTRA_DIAG)
    for n, (pct, ch) in res.items():
        if not any("[OK] " + n + ":" in line for line in lines):
            lines.append(f"  [OK] {n}: {pct}%" + (" (carregando)" if ch else ""))
    if not lines:
        lines.append("  nenhum aparelho JBL/Sony/Nintendo/Razer/Corsair/SteelSeries reconhecido presente")
    return lines
