"""Logi Bateria: leitura de bateria dos aparelhos HyperX (somente leitura)."""
import collections
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_core import _as_int


# --------------------------------------------------------------------------
# HyperX Cloud Alpha 2 Wireless (base USB 03f0:08be): leitura nativa da bateria
#
# O protocolo foi documentado e verificado no Windows 11 por Dasio no projeto
# HeadsetControl (https://github.com/Sapd/HeadsetControl, PR #590). Aqui está uma
# implementação independente, só de leitura. A base USB tem uma interface vendor
# (página 0xFF13) que troca relatórios de 64 bytes: [comando][subcomando][dados...]
#   52 01 -> 53 01 <conectado>             (o headset está ligado?)
#   50 02 -> 51 02 <nível %> <carga> <temp i16> <mV u16> ...
# O NGENUITY consulta a mesma interface; por isso só aceitamos o prefixo esperado.
# --------------------------------------------------------------------------

HYPERX_VID, HYPERX_ALPHA2_PID, HYPERX_PAGE = 0x03F0, 0x08BE, 0xFF13
HYPERX_ALPHA2_NAME = "HyperX Cloud Alpha 2 Wireless"
_hyperx_mode = None          # forma de envio que já funcionou (ver _hyperx_frames)


def _hyperx_frames(sizes, payload):
    """Formas possíveis de enviar o comando (com ou sem report ID), da mais provável."""
    out = sizes["out"]

    def pad(n):
        return payload.ljust(n, b"\x00")[:n]

    frames = []
    if 0 in out:                                         # relatório sem ID: 0x00 + dados
        frames.append(("sem-id", b"\x00" + pad(out[0])))
    for rid, n in sorted(out.items()):
        if rid:
            if rid == payload[0]:                        # o comando é o próprio report ID
                frames.append(("comando=id", payload.ljust(n + 1, b"\x00")[:n + 1]))
            frames.append((f"id={rid:#04x}", bytes([rid]) + pad(n)))
    frames.append(("sem-id-64", b"\x00" + pad(64)))      # reservas
    frames.append(("direto-64", pad(64)))

    seen, unique = set(), []
    for label, frame in frames:
        if frame not in seen:
            seen.add(frame)
            unique.append((label, frame))
    if _hyperx_mode:                                     # o que já funcionou vai primeiro
        unique.sort(key=lambda f: f[0] != _hyperx_mode)
    return unique


def _hyperx_ask(dev, sizes, request, reply_prefix, timeout=0.8, trace=None):
    """Envia um pedido e devolve a resposta que começa com reply_prefix (ou None)."""
    global _hyperx_mode
    for label, frame in _hyperx_frames(sizes, request):
        try:
            n = dev.write(frame)
        except OSError as e:
            if trace is not None:
                trace.append(f"    {label}: erro ao enviar ({e})")
            continue
        if n is not None and n < 0:
            if trace is not None:
                trace.append(f"    {label}: o envio foi recusado")
            continue
        got, end = None, time.time() + timeout
        while time.time() < end:
            r = dev.read(65, 100)
            if not r:
                continue
            r = bytes(r)
            if r.startswith(reply_prefix):
                got = r
                break
            if r[1:].startswith(reply_prefix):           # leitura com o report ID na frente
                got = r[1:]
                break
        if trace is not None:
            trace.append(f"    {label}: " + (f"resposta {got[:12].hex(' ')}" if got
                                            else "sem resposta"))
        if got:
            _hyperx_mode = label
            return got
    return None


def _hyperx_candidates():
    """Interfaces vendor (página 0xFF13) da base. A de controle (uso 0xFF00, nº 2) vem primeiro."""
    infos = [i for i in hid.enumerate(HYPERX_VID, HYPERX_ALPHA2_PID)
             if i["usage_page"] == HYPERX_PAGE and i["product_id"] == HYPERX_ALPHA2_PID]
    infos.sort(key=lambda i: (i["usage"] != 0xFF00, i.get("interface_number") != 2))
    return infos


def _hyperx_open(info):
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError:
        return None
    try:
        sizes = parse_report_descriptor(bytes(dev.get_report_descriptor()))
    except Exception:
        sizes = {"in": {}, "out": {}}
    return dev, sizes


# ---- família HyperX: perfis por VID/PID + coleção HID ---------------------
# Fontes (fatos de protocolo, sem copiar código GPL/AGPL): HaloBattery (MIT),
# HeadsetControl/HyperHeadset (documentação pública), BatteryHub/open-pulsefire-haste.
# Todos os leitores só perguntam a bateria/estado; nenhuma configuração é alterada.

HYPERX_VIDS = (0x03F0, 0x0951)
HYPERX_KNOWN_PIDS = {0x08BE, 0x0D97, 0x0F98, 0x0BB8, 0x0AB8, 0x05B7, 0x0C9D}
HYPERX_KNOWN_PIDS |= {0x0FCC, 0x0995, 0x0795, 0x0696, 0x018B, 0x1718, 0x02CC, 0x06BE}
HYPERX_KNOWN_PIDS |= {0x173F, 0x1740, 0x028E, 0x048E}
HYPERX_KNOWN_PIDS |= {0x0AB5, 0x0DA0, 0x06BF}      # NGENUITY: Haste 2 Core, Haste 2 Mini, Saga Pro
HYPERX_KNOWN_PIDS |= {0x069F, 0x03C6}              # Cloud II Core (outro ID) e Cloud Stinger 3 Wireless
HYPERX_CORE_THRESHOLDS = (3328, 3584, 3674, 3704, 3732, 3744, 3754, 3764, 3774, 3784,
                          3794, 3804, 3824, 3840, 3860, 3890, 3910, 3940, 3960, 3970)
HYPERX_CORE_PERCENTAGES = tuple(range(5, 101, 5))
_HYPERX_CORE_HISTORY = collections.deque(maxlen=20)
_HYPERX_CORE_CACHE = (0.0, None)
HX_TRACE = []


def _hx_note(text):
    HX_TRACE.append("  " + text)


def _hx_put(found, name, res):
    if res is not None and (name not in found or (res[1] and not found[name][1])):
        found[name] = res


def _hx_match(infos, vid, pids, page=None, usage=None):
    rows = []
    for i in infos:
        if i["vendor_id"] != vid or i["product_id"] not in pids:
            continue
        if page is not None and i["usage_page"] != page:
            continue
        if usage is not None and i["usage"] != usage:
            continue
        rows.append(i)
    return rows


def _hx_drain(dev):
    for _ in range(4):
        try:
            r = dev.read(65, 5)
        except OSError:
            break
        if not r:
            break


def _hx_ngenuity(infos, vid, pid, name, page, usage=None, prefer_usage=None, charge="status"):
    """NGENUITY universal: 50 02 -> 51 02 <pct> <estado>; 52 01 -> 53 01 <conectado>.
    Em charge="status": estado 1 (carregando) ou 2 (cheio no carregador) = carregando;
    em charge="bit6": bit 7 do byte 6 (estação do Cloud Alpha 2)."""
    rows = _hx_match(infos, vid, (pid,), page, usage)
    rows.sort(key=lambda i: (prefer_usage is not None and i["usage"] != prefer_usage,
                             i.get("interface_number") != 2))
    for info in rows:
        opened = _hyperx_open(info)
        if not opened:
            continue
        dev, sizes = opened
        trace = []
        try:
            _hyperx_ask(dev, sizes, b"\x52\x01", b"\x53\x01", trace=trace)
            time.sleep(0.012)
            r = _hyperx_ask(dev, sizes, b"\x50\x02", b"\x51\x02", trace=trace)
            if r is not None and len(r) >= 4 and 0 <= r[2] <= 100:
                if charge == "bit6":
                    res = (r[2], len(r) >= 7 and bool(r[6] & 0x80))
                else:
                    res = (r[2], r[3] in (1, 2))
                _hx_note(f"{name}: NGENUITY nível {res[0]}% carga {res[1]} "
                         f"(bytes {r[:8].hex(' ')})")
                return res
            _hx_note(f"{name}: NGENUITY sem resposta válida na interface {info.get('interface_number')}"
                     + (f" ({trace[-1].strip()})" if trace else ""))
        finally:
            dev.close()
    return None


def _hx66_exchange(dev, sizes, cmd, reply_id, feature, timeout=0.8):
    total = sizes.get("out", {}).get(0x66)
    total = max(62, total + 1) if total is not None else 62
    frame = bytearray(total)
    frame[0], frame[1] = 0x66, cmd
    try:
        if feature:
            dev.send_feature_report(bytes(frame))
        else:
            if dev.write(bytes(frame)) < 0:
                return None
    except (OSError, ValueError):
        return None
    end = time.time() + timeout
    while time.time() < end:
        try:
            r = bytes(dev.read(65, 100))
        except OSError:
            r = b""
        if r and len(r) >= 5 and r[0] == 0x66 and r[1] in (cmd, reply_id):
            return r
        if feature:
            try:
                r = bytes(dev.get_feature_report(0x66, total))
            except (OSError, ValueError):
                r = b""
            if r and len(r) >= 5 and r[0] == 0x66 and r[1] in (cmd, reply_id):
                return r
    return None


def _hx_family66(infos, vid, pid, name):
    """Cloud III Wireless / Cloud II Core: 66 89 nível; 66 8a carga (1/2 = carregando)."""
    rows = _hx_match(infos, vid, (pid,), 0xFF13, 0x0001)
    rows.sort(key=lambda i: i.get("interface_number") != 3)
    for info in rows:
        opened = _hyperx_open(info)
        if not opened:
            continue
        dev, sizes = opened
        try:
            _hx_drain(dev)
            r = _hx66_exchange(dev, sizes, 0x89, 0x0D, False)
            if r is None:
                r = _hx66_exchange(dev, sizes, 0x89, 0x0D, True)
            if r is None or not (r[2] or r[3]) or not 0 <= r[4] <= 100:
                _hx_note(f"{name}: protocolo 0x66 sem nível válido (interface {info.get('interface_number')})")
                continue
            pct = r[4]
            time.sleep(0.012)
            c = _hx66_exchange(dev, sizes, 0x8A, 0x0C, False)
            if c is None:
                c = _hx66_exchange(dev, sizes, 0x8A, 0x0C, True)
            charging = bool(c is not None and len(c) > 2 and c[2] in (1, 2))
            _hx_note(f"{name}: protocolo 0x66 nível {pct}% carga {charging}")
            return pct, charging
        finally:
            dev.close()
    return None


def _hx_cloud2(infos, vid, pid, name):
    """Cloud II Wireless: 06 ff bb 02/03 (nível byte 7, carga byte 4)."""
    for info in _hx_match(infos, vid, (pid,), 0xFF90, 0x0303):
        opened = _hyperx_open(info)
        if not opened:
            continue
        dev, sizes = opened
        try:
            def ask(cmd):
                n = sizes.get("out", {}).get(0x06)
                total = max(20, n + 1) if n is not None else 52
                frame = bytearray(total)
                frame[:5] = bytes([0x06, 0xFF, 0xBB, cmd, 0x00])
                _hx_drain(dev)
                try:
                    if dev.write(bytes(frame)) < 0:
                        return None
                except OSError:
                    return None
                end = time.time() + 0.8
                while time.time() < end:
                    r = bytes(dev.read(64, 100))
                    if len(r) >= 8 and r[0] == 0x06 and r[1:4] == bytes([0xFF, 0xBB, cmd]):
                        return r
                    if len(r) >= 8 and r[0:3] == bytes([0xFF, 0xBB, cmd]):
                        return b"\x00" + r           # resposta sem o report ID
                return None
            r = ask(0x02)
            if r is None or not 0 <= r[7] <= 100:
                _hx_note(f"{name}: Cloud II Wireless sem resposta válida")
                continue
            pct = r[7]
            time.sleep(0.012)
            c = ask(0x03)
            charging = bool(c is not None and c[4] in (1, 2))
            _hx_note(f"{name}: Cloud II Wireless nível {pct}% carga {charging}")
            return pct, charging
        finally:
            dev.close()
    return None


def _hx_kingston(infos, vid, pid, name):
    """Cloud II Wireless Kingston 0951:1718: quadro de 62 bytes, resposta 0B 00 BB cmd."""
    header = bytes.fromhex("06 00 02 00 9A 00 00 68 4A 8E 0A 00 00 00 BB")
    for info in _hx_match(infos, vid, (pid,), 0xFF13, 0x0001):
        opened = _hyperx_open(info)
        if not opened:
            continue
        dev, sizes = opened
        try:
            def ask(cmd):
                total = sizes.get("out", {}).get(0x06)
                total = max(62, total + 1) if total is not None else 62
                frame = bytearray(total)
                frame[:16] = header + bytes([cmd])
                _hx_drain(dev)
                try:
                    _ = dev.read(65, 20)             # preparação usada pelas referências
                except OSError:
                    pass
                try:
                    if dev.write(bytes(frame)) < 0:
                        return None
                except OSError:
                    try:
                        dev.send_feature_report(bytes(frame))
                    except (OSError, ValueError):
                        return None
                end = time.time() + 0.8
                while time.time() < end:
                    r = bytes(dev.read(65, 100))
                    if len(r) >= 8 and r[0] == 0x0B and r[1] == 0x00 and r[2] == 0xBB and r[3] == cmd:
                        return r
                return None
            r = ask(0x02)
            if r is None or not 0 <= r[7] <= 100:
                _hx_note(f"{name}: Kingston sem resposta válida")
                continue
            pct = r[7]
            time.sleep(0.012)
            c = ask(0x03)
            charging = bool(c is not None and c[4] in (1, 2))
            _hx_note(f"{name}: Kingston nível {pct}% carga {charging}")
            return pct, charging
        finally:
            dev.close()
    return None


def _hx_cloud3s(infos, vid, pid, name):
    """Cloud III S / Cloud Stinger 3: saída 0C 02 03 01 00 <cmd> (06 bateria, 48 carga);
    resposta 0C ... cmd no byte 5, valor no 6 — ou 0D ... 01/0A no byte 4, valor no 5."""
    rows = [i for i in _hx_match(infos, vid, (pid,)) if i["usage_page"] >= 0xF000]
    opened = []
    try:
        for info in rows[:8]:
            op = _hyperx_open(info)
            if op:
                opened.append(op)
        if not opened:
            return None
        sender = next((x for x in opened if 0x0C in x[1].get("out", {})), opened[0])
        dev, sizes = sender
        n = sizes.get("out", {}).get(0x0C)
        total = max(20, n + 1) if n is not None else 64
        def ask(cmd):
            frame = bytearray(total)
            frame[:6] = bytes([0x0C, 0x02, 0x03, 0x01, 0x00, cmd])
            _hx_drain(dev)
            try:
                if dev.write(bytes(frame)) < 0:
                    return None
            except OSError:
                return None
            end = time.time() + 0.8
            while time.time() < end:
                for d, _ in opened:
                    try:
                        r = bytes(d.read(65, 40))
                    except OSError:
                        continue
                    if len(r) > 6 and r[0] == 0x0C and r[5] == cmd and r[6] != 0xFF:
                        return r[6]
                    if len(r) > 5 and r[0] == 0x0D and r[4] == (0x01 if cmd == 0x06 else 0x0A):
                        return r[5]
            return None
        val = ask(0x06)
        if val is None or not 0 <= val <= 100:
            _hx_note(f"{name}: sem nível válido")
            return None
        time.sleep(0.012)
        c = ask(0x48)
        charging = c in (1, 2)                  # 0 = fora do carregador; outro valor = desconhecido
        _hx_note(f"{name}: nível {val}% carga {charging} (valor de carga {c})")
        return val, charging
    finally:
        for d, _ in opened:
            d.close()


def _hyperx_core_percent(mv):
    """Curva de 20 pontos do Cloud Flight usada no Cloud Core (5% a 100%)."""
    idx = 0
    for i in range(1, len(HYPERX_CORE_THRESHOLDS)):
        if HYPERX_CORE_THRESHOLDS[i] > mv:
            break
        idx = i
    return HYPERX_CORE_PERCENTAGES[idx]


def _hx_cloud_core(infos, vid, pid, name):
    """Cloud Core Wireless: feature FF 07...; tensão em 11..12, estado no byte 9 (3/5)."""
    global _HYPERX_CORE_CACHE
    rows = _hx_match(infos, vid, (pid,), 0xFF00, 0x0001)
    if not rows:
        return None
    now = time.time()
    ts, cached = _HYPERX_CORE_CACHE
    if ts and now - ts < (300 if cached else 60):
        return cached
    rows.sort(key=lambda i: i.get("interface_number") != 3)
    req = bytearray(64)
    req[:12] = bytes.fromhex("FF 07 00 FD 04 0C F1 02 01 04 F0 0C")
    for info in rows:
        opened = _hyperx_open(info)
        if not opened:
            continue
        dev, sizes = opened
        try:
            try:
                dev.send_feature_report(bytes(req))
            except (OSError, ValueError):
                continue
            r = None
            end = time.time() + 0.16
            while time.time() < end:
                try:
                    got = bytes(dev.get_feature_report(0xFF, 64))
                except (OSError, ValueError):
                    got = b""
                if len(got) >= 13 and got[0] == 0xFF and got[1] == 0x12:
                    r = got
                    break
                try:
                    got = bytes(dev.read(65, 15))
                except OSError:
                    got = b""
                if len(got) >= 13 and got[0] == 0xFF and got[1] == 0x12:
                    r = got
                    break
                time.sleep(0.01)
            if r is None:
                _hx_note(f"{name}: Cloud Core sem resposta FF 12")
                continue
            mv = r[11] | (r[12] << 8)
            state = r[9]
            if not 2500 <= mv <= 4500 or state not in (3, 5):
                _hx_note(f"{name}: Cloud Core resposta inválida (tensão {mv} mV, estado {state:#04x})")
                continue
            _HYPERX_CORE_HISTORY.append(mv)
            avg = sum(_HYPERX_CORE_HISTORY) / len(_HYPERX_CORE_HISTORY)
            pct = _hyperx_core_percent(avg)
            charging = state == 5
            _HYPERX_CORE_CACHE = (now, (pct, charging))
            APPROX_NAMES.add(name)
            _hx_note(f"{name}: Cloud Core {mv} mV (média {avg:.0f}) -> ~{pct}% estado {state}")
            return pct, charging
        finally:
            dev.close()
    _HYPERX_CORE_CACHE = (now, None)
    return None


def _hx_haste1(infos, name):
    """Pulsefire Haste original (receptor 03f0:028e / cabo 03f0:048e): saída de 65 bytes
    `00 51` -> resposta `51 00 00 03 <%> <estado>`; % em [4], estado em [5] (1/2 = carregando).
    O cabo é tentado primeiro: o receptor pode parar de responder com o mouse no cabo."""
    rows = [i for i in infos if i["vendor_id"] == 0x03F0 and i["product_id"] in (0x028E, 0x048E)
            and i["usage_page"] == 0xFF00 and i["usage"] == 0x0001]
    rows.sort(key=lambda i: (i["product_id"] != 0x048E, i.get("interface_number") != 2))
    frame = bytearray(65)
    frame[0], frame[1] = 0x00, 0x51
    for info in rows:
        opened = _hyperx_open(info)
        if not opened:
            continue
        dev, sizes = opened
        try:
            declared = sizes.get("out", {}).get(0)
            # 0 ou ausente = desconhecido (o descritor pode não informar); declarado = sem o byte do ID.
            if declared is not None and 0 < declared < 64:
                _hx_note(f"{name}: Haste original com relatório de saída curto ({declared}); ignorado")
                continue
            _hx_drain(dev)
            try:
                if dev.write(bytes(frame)) < 0:
                    continue
            except OSError:
                continue
            end = time.time() + 0.8
            while time.time() < end:
                r = bytes(dev.read(65, 100))
                idx = 0 if r[:1] == b"\x51" else (1 if r[1:2] == b"\x51" else -1)
                if idx < 0 or len(r) < idx + 6:
                    continue
                pct, state = r[idx + 4], r[idx + 5]
                if pct in (0, 0xFF) or not 1 <= pct <= 100:
                    _hx_note(f"{name}: Haste original sem nível (pct {pct:#04x}, estado {state})")
                    return None
                res = (pct, state in (1, 2))
                _hx_note(f"{name}: Haste original nível {pct}% estado {state} "
                         f"(VID {info['vendor_id']:04x} PID {info['product_id']:04x})")
                return res
        finally:
            dev.close()
    return None


def scan_hyperx():
    """Todos os perfis HyperX conhecidos. {nome: (pct, carregando)} ou {}."""
    if not IS_WIN:
        return {}
    del HX_TRACE[:]
    try:
        infos = hid.enumerate()
    except Exception as e:
        _hx_note(f"enumeração HID falhou: {e}")
        return {}
    found = {}

    # NGENUITY universal (Alpha 2, Pulsefire Haste 2 Wireless e Haste 2 S)
    _hx_put(found, HYPERX_ALPHA2_NAME,
            _hx_ngenuity(infos, 0x03F0, 0x08BE, HYPERX_ALPHA2_NAME, 0xFF13, 0xFF00, 0xFF00,
                         charge="bit6"))
    for pid in (0x0D97, 0x0F98):
        name = "HyperX Pulsefire Haste 2 Wireless"
        _hx_put(found, name, _hx_ngenuity(infos, 0x03F0, pid, name, 0xFF00))
    for pid in (0x0BB8, 0x0AB8):
        name = "HyperX Pulsefire Haste 2 S Wireless"
        _hx_put(found, name, _hx_ngenuity(infos, 0x03F0, pid, name, 0xFF90, 0xFF00, 0xFF00))
    for pid, name in ((0x0AB5, "HyperX Pulsefire Haste 2 Core Wireless"),
                      (0x0DA0, "HyperX Pulsefire Haste 2 Mini"),
                      (0x06BF, "HyperX Pulsefire Saga Pro")):
        _hx_put(found, name, _hx_ngenuity(infos, 0x03F0, pid, name, 0xFF00))

    # 66 <cmd> (Cloud III Wireless, Cloud II Core Wireless)
    for pid, name in ((0x05B7, "HyperX Cloud III Wireless"), (0x0C9D, "HyperX Cloud III Wireless"),
                      (0x0FCC, "HyperX Cloud III Wireless"),
                      (0x0995, "HyperX Cloud II Core Wireless"), (0x0795, "HyperX Cloud II Core Wireless"),
                      (0x069F, "HyperX Cloud II Core Wireless")):
        _hx_put(found, name, _hx_family66(infos, 0x03F0, pid, name))

    # Cloud II Wireless (protocolo próprio)
    for pid in (0x0696, 0x018B):
        name = "HyperX Cloud II Wireless"
        _hx_put(found, name, _hx_cloud2(infos, 0x03F0, pid, name))

    # Cloud II Wireless revisão Kingston
    name = "HyperX Cloud II Wireless"
    _hx_put(found, name, _hx_kingston(infos, 0x0951, 0x1718, name))

    # Cloud III S Wireless (e Cloud Stinger 3 Wireless, mesma troca 0C/0D)
    for pid, name in ((0x02CC, "HyperX Cloud III S Wireless"), (0x06BE, "HyperX Cloud III S Wireless"),
                      (0x03C6, "HyperX Cloud Stinger 3 Wireless")):
        _hx_put(found, name, _hx_cloud3s(infos, 0x03F0, pid, name))

    # Cloud Core Wireless (HP/Kingston)
    for vid in HYPERX_VIDS:
        for pid in (0x173F, 0x1740):
            name = "HyperX Cloud Core Wireless"
            _hx_put(found, name, _hx_cloud_core(infos, vid, pid, name))

    # Pulsefire Haste Wireless original (receptor 03f0:028e / cabo 03f0:048e)
    name = "HyperX Pulsefire Haste Wireless"
    _hx_put(found, name, _hx_haste1(infos, name))

    for name in found:
        register_identity(name, "hyperx", f"hyperx:{_norm(name)}", "usb")
    return found


def hyperx_diagnose():
    """Linhas do relatório: interfaces HyperX reconhecidas, tentativas e leituras."""
    try:
        infos = hid.enumerate()
    except Exception as e:
        return [f"  enumeração HID falhou: {e}"]
    hx = [i for i in infos if i["vendor_id"] in HYPERX_VIDS and i["product_id"] in HYPERX_KNOWN_PIDS]
    if not hx:
        return ["  nenhum aparelho HyperX reconhecido encontrado (família sem fio com protocolo conhecido)"]
    lines = [f"  interface: VID {i['vendor_id']:04x} PID {i['product_id']:04x} "
             f"página {i['usage_page']:#06x} uso {i['usage']:#06x} nº {i.get('interface_number')} "
             f"\"{i.get('product_string') or ''}\"" for i in hx]
    res = safe(scan_hyperx) or {}
    for n, (pct, ch) in res.items():
        lines.append(f"  [OK] {n}: {pct}%" + (" (carregando)" if ch else "")
                     + f"  [ícone: {KIND_LABELS[device_kind(n)]}]")
    if not res:
        lines.append("  [--] nenhum perfil HyperX respondeu com bateria")
    lines += list(HX_TRACE)
    return lines


