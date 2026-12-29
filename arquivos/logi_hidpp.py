"""Logi Bateria: Logitech (HID++ 2.0 e 1.0, headset G325 e headsets Centurion)."""
import collections
import ctypes
import threading
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_core import _as_int, _coerce_pct, _coerce_charge, _is_duplicate, _norm


# --------------------------------------------------------------------------
# HID++ 2.0 (mouses, teclados Logitech)
# --------------------------------------------------------------------------

def _request(dev, idx, feature_index, function, params=b"", timeout=0.6):
    pkt = bytearray(20)
    pkt[0] = 0x11
    pkt[1] = idx
    pkt[2] = feature_index
    pkt[3] = (function << 4) | SW_ID
    pkt[4:4 + len(params)] = params

    try:
        if dev.write(bytes(pkt)) < 0:
            log("falha ao escrever (idx", hex(idx), "):", dev.error())
            return None
    except OSError as e:
        log("erro de escrita (idx", hex(idx), "):", e)
        return None
    if TRACE:
        trace_hex(f"HID++ envio idx={idx:#x}", pkt, 20)

    expected = (function << 4) | SW_ID
    end = time.time() + timeout
    while time.time() < end:
        try:
            wait_ms = min(100, max(20, int((end - time.time()) * 1000)))
            r = dev.read(64, wait_ms)
        except OSError:
            return None
        if not r or len(r) < 5 or r[1] != idx:
            continue
        if r[2] in (0xFF, 0x8F):
            return None
        if r[2] == feature_index and r[3] == expected:
            if TRACE:
                trace_hex(f"HID++ resposta idx={idx:#x}", r, 20)
            return bytes(r[4:])
    return None


def feature_index(dev, idx, feature_id):
    r = _request(dev, idx, 0x00, 0, bytes([feature_id >> 8, feature_id & 0xFF]))
    return r[0] if r and r[0] else 0


def device_name(dev, idx):
    f = feature_index(dev, idx, 0x0005)
    if not f:
        return None
    r = _request(dev, idx, f, 0)
    if not r:
        return None
    total, name = r[0], b""
    while len(name) < total:
        r = _request(dev, idx, f, 1, bytes([len(name)]))
        if not r:
            break
        name += r[:total - len(name)]
    return name.split(b"\x00")[0].decode("utf-8", "ignore").strip() or None


# Tipo do aparelho informado pelo próprio dispositivo (HID++ 0x0005, getDeviceType)
HIDPP_KINDS = {0: "keyboard", 2: "keyboard", 3: "mouse", 4: "mouse", 5: "mouse",
               8: "headset", 10: "gamepad", 11: "gamepad", 12: "gamepad"}


def hidpp_kind(dev, idx):
    f = feature_index(dev, idx, 0x0005)
    if not f:
        return None
    r = _request(dev, idx, f, 2)
    return HIDPP_KINDS.get(r[0]) if r else None


LAST_BATTERY_SOURCE = None       # "1004", "1000", "1001" ou "1f20" (a última leitura de read_battery)
LAST_BATTERY_APPROX = False      # True quando o % veio de níveis aproximados ou da tensão
_LAST_KNOWN_PCT = {}             # nome -> (pct, aproximado?); segura o último % durante a carga

# HID++ 2.0, recursos 0x1004 (unified battery) e 0x1000 (battery level status):
#   0 descarregando, 1 carregando, 2 carregando (quase cheio), 3 carga completa,
#   4 recarregando devagar, 5 bateria inválida, 6 erro térmico, 7 outro erro de carga.
# Só 1, 2 e 4 são "carregando"; 3 é carga completa (100%, sem animação); 5-7 são erro.
HIDPP_CHARGING = (1, 2, 4)
HIDPP_FULL = 3
HIDPP_LEVEL_PCT = ((8, 90), (4, 50), (2, 20), (1, 5))   # bits de nível do 0x1004 -> % aproximada


def _level_pct(level):
    """% aproximada pelos bits de nível do 0x1004 (full/good/low/critical), ou None."""
    for bit, pct in HIDPP_LEVEL_PCT:
        if level & bit:
            return pct
    return None


def _unified_has_percentage(dev, idx, f, cache):
    """O 0x1004 tem medidor de percentual? (capabilities, função 0: byte 1, bit 1).

    Sem o medidor, o byte 0 do getStatus não é percentual e valem só os 4 níveis.
    """
    key = (idx, f)
    if cache is not None and key in cache:
        return cache[key]
    cap = _request(dev, idx, f, 0)
    has = True if not cap or len(cap) < 2 else bool(cap[1] & 0x02)
    if cache is not None:
        cache[key] = has
    return has


HOLD_SECONDS = 24 * 3600         # validade do último % guardado (evita valor de dias atrás)


def _hold_reading(name, pct, charging, approx):
    """(pct, aproximado?) a mostrar, segurando o último % real quando preciso.

    Durante a carga muitos aparelhos respondem sem percentual (None) ou só com os
    4 níveis aproximados. Nesses casos usa-se o último % real conhecido do aparelho.
    Devolve None se não há percentual nem leitura anterior para mostrar.
    """
    now = time.time()
    prev = _LAST_KNOWN_PCT.get(name)
    if prev is not None and now - prev[2] > HOLD_SECONDS:
        prev = None
    if pct is None:
        if prev is None:
            return None
        pct, approx = prev[0], prev[1]
    elif charging and approx and prev is not None and not prev[1]:
        pct, approx = prev[0], False       # o % real anterior vale mais que um nível aproximado
    if approx:
        if prev is None or prev[1]:         # não deixa um valor aproximado sobrescrever o real
            _LAST_KNOWN_PCT[name] = (pct, True, now)
    else:
        _LAST_KNOWN_PCT[name] = (pct, False, now)
    return pct, approx


def _ping(dev, idx, timeout=HIDPP_PING_TIMEOUT):
    """O slot responde a HID++ 2.0? (recurso raiz, função 1 = protocolo/ping).

    Slots vazios do receptor não respondem; o timeout curto (0,25 s) evita
    perder vários segundos por ciclo (antes eram 0,8 s por slot vazio).
    """
    return _request(dev, idx, 0x00, 1, b"\x00\x00\x00", timeout=timeout) is not None


def read_battery(dev, idx, caps_cache=None, ping_timeout=HIDPP_PING_TIMEOUT):
    """Devolve (percentual ou None, carregando) ou None se o dispositivo não responde.

    `percentual` None significa que o aparelho respondeu (ex.: está carregando),
    mas não informou o percentual; scan() então usa o último % conhecido.
    """
    global LAST_BATTERY_SOURCE, LAST_BATTERY_APPROX
    LAST_BATTERY_SOURCE = None
    LAST_BATTERY_APPROX = False
    if not _ping(dev, idx, timeout=ping_timeout):
        return None
    pending = None                                      # (fonte, carregando) sem percentual

    f = feature_index(dev, idx, 0x1004)                 # Unified Battery
    if f:
        r = _request(dev, idx, f, 1)
        if r and len(r) >= 3:
            soc, level, status = r[0], r[1], r[2]
            charging = status in HIDPP_CHARGING
            has_pct = _unified_has_percentage(dev, idx, f, caps_cache)
            pct = None
            if status == HIDPP_FULL:
                pct = 100                               # carga completa: 100%, sem animação
            elif has_pct and 0 < soc <= 100:            # percentual real (inclusive carregando)
                pct = soc
            elif has_pct and not charging and soc == 0 and not level:
                pct = 0                                 # descarregando com bateria vazia
            if pct is not None:
                LAST_BATTERY_SOURCE = "1004"
                return pct, charging
            # sem percentual confiável (ou sem medidor): usa os 4 níveis, aproximados
            lpct = _level_pct(level) if level else None
            if lpct is not None:
                LAST_BATTERY_SOURCE = "1004"
                LAST_BATTERY_APPROX = True
                return lpct, charging
            if charging:
                pending = ("1004", True)

    f = feature_index(dev, idx, 0x1000)                 # Battery Level Status
    if f:
        r = _request(dev, idx, f, 0)
        if r and len(r) >= 3:
            level, status = r[0], r[2]
            if status == HIDPP_FULL:
                LAST_BATTERY_SOURCE = "1000"
                return 100, False                       # carga completa
            charging = status in HIDPP_CHARGING
            if 0 < level <= 100:                        # percentual válido (inclusive carregando)
                LAST_BATTERY_SOURCE = "1000"
                return level, charging
            if status == 0 and level == 0:              # descarregando com bateria vazia
                LAST_BATTERY_SOURCE = "1000"
                return 0, False
            # status 1, 2 ou 4 com nível 0: o firmware não informa o % durante a carga
            if charging and pending is None:
                pending = ("1000", True)

    f = feature_index(dev, idx, 0x1001)                 # Battery Voltage
    if f:
        r = _request(dev, idx, f, 0)
        if r and len(r) >= 3:
            mv = (r[0] << 8) | r[1]
            flags = r[2]
            if 2500 <= mv < 5000:                       # tensão plausível de uma Li-ion
                pct = voltage_to_percent(mv)
                if pct is None:
                    pct = 0                             # entre 2500 e 3400 mV: praticamente vazia
                # flags (driver Linux hid-logitech-hidpp): bit 7 = energia externa;
                # bits 0-2: 0 carregando, 1 carga completa, 2 ligado mas sem carregar,
                # 3-7 desconhecido/erro. Bit 3 = carga rápida, 4 = lenta, 5 = crítica.
                ext = bool(flags & 0x80)
                st = flags & 0x07
                if ext and st == 1:                     # carga completa
                    pct, charging = 100, False
                elif ext and st == 0:                   # energia externa + carregando
                    charging = True
                else:                                   # descarregando, sem carregar ou desconhecido
                    charging = False
                LAST_BATTERY_SOURCE = "1001"
                LAST_BATTERY_APPROX = True
                return pct, charging

    f = feature_index(dev, idx, 0x1F20)                 # ADC Measurement (G733, G935, G533...)
    if f:
        r = _request(dev, idx, f, 0)                    # getADCmeasurement: mV (2 bytes) + flags
        if r and len(r) >= 3:
            mv, flags = (r[0] << 8) | r[1], r[2]
            # flags (driver Linux): 0x01 descarregando, 0x03 carregando,
            # 0x07 carga completa, 0x0F/outro desconhecido (headset desconectado/inativo).
            if flags in (0x01, 0x03, 0x07) and 2500 <= mv < 5000:
                pct = adc_to_percent(mv)                # curva própria do 0x1F20 (driver Linux)
                charging = flags == 0x03
                LAST_BATTERY_SOURCE = "1f20"
                LAST_BATTERY_APPROX = True
                return pct, charging

    if pending:
        LAST_BATTERY_SOURCE, charging = pending
        LAST_BATTERY_APPROX = True
        return None, charging
    return None


# --------------------------------------------------------------------------
# HID++ 1.0 (Logitech antigos, atrás de receptores Unifying/Nano): a bateria fica em
# dois registros fixos, lidos com relatórios CURTOS (0x10):
#   0x0D = bateria em % (byte 0) e estado de carga (bits altos do byte 2)
#   0x07 = só 4 níveis (byte 0: 1-2 crítico, 3-4 baixo, 5-6 bom, 7 cheio) e carga (byte 1)
# Nome e tipo do aparelho vêm do registro de pareamento 0xB5 do receptor.
# Documentado pelo driver Linux hid-logitech-hidpp e pelo Solaar; só leitura.
# --------------------------------------------------------------------------

HIDPP10_LEVEL_PCT = {1: 5, 2: 5, 3: 20, 4: 20, 5: 50, 6: 50, 7: 90}   # aproximações do Solaar
HIDPP10_KINDS = {1: "keyboard", 2: "mouse", 3: "keyboard", 8: "mouse", 9: "mouse",
                 11: "gamepad", 12: "gamepad"}


def _request10(short_dev, long_dev, idx, sub, register, params=(0, 0, 0), timeout=0.5):
    """Pedido HID++ 1.0 (relatório curto). Devolve os bytes após o registro, ou None."""
    pkt = bytes([0x10, idx, sub, register]) + bytes(params)
    try:
        if short_dev.write(pkt) < 0:
            return None
    except OSError:
        return None
    end = time.time() + timeout
    while time.time() < end:
        for dev in (short_dev, long_dev):               # curto: 0x81; longo: 0x83
            try:
                r = dev.read(64, 40)
            except OSError:
                return None
            if not r or len(r) < 7 or r[1] != idx:
                continue
            r = bytes(r)
            if r[2] == 0x8F and r[3] == sub and r[4] == register:
                return None                             # erro: registro inexistente, aparelho dormindo...
            if r[2] == sub and r[3] == register:
                return r[4:]
    return None


def hidpp10_battery(short_dev, long_dev, idx):
    """Bateria de um aparelho HID++ 1.0: (pct, carregando, aproximado, registro) ou None."""
    r = _request10(short_dev, long_dev, idx, 0x81, 0x0D)             # percentual
    if r:
        pct, state = r[0], r[2] & 0xF0
        # nibble alto do byte 2 (Solaar e driver Linux): 0x30 descarregando,
        # 0x50 recarregando, 0x90 carga completa, 0xC0 erro de carga.
        if state == 0x90:
            return 100, False, False, 0x0D
        if 0 < pct <= 100 and state in (0x30, 0x50):
            return pct, state == 0x50, False, 0x0D
    r = _request10(short_dev, long_dev, idx, 0x81, 0x07)             # 4 níveis
    if r:
        level, st = r[0], r[1]
        if st in (0x22, 0x26):                                       # carga completa
            return 100, False, False, 0x07
        pct = HIDPP10_LEVEL_PCT.get(level)
        if pct is not None:
            return pct, st in (0x21, 0x24, 0x25), True, 0x07
    return None


def hidpp10_name(short_dev, long_dev, idx):
    """Nome do aparelho no slot idx, pelo registro de pareamento 0xB5 (sub 0x40+idx-1)."""
    sub = 0x40 + idx - 1
    r = _request10(short_dev, long_dev, 0xFF, 0x83, 0xB5, (sub, 0, 0))
    if not r or len(r) < 2 or r[0] != sub:
        return None
    return bytes(r[2:2 + r[1]]).decode("utf-8", "ignore").strip("\x00 ").strip() or None


def hidpp10_kind(short_dev, long_dev, idx):
    """Tipo do aparelho (keyboard/mouse/gamepad) pelo registro de pareamento 0xB5 (sub 0x20+idx-1)."""
    sub = 0x20 + idx - 1
    r = _request10(short_dev, long_dev, 0xFF, 0x83, 0xB5, (sub, 0, 0))
    if not r or len(r) < 8 or r[0] != sub:
        return None
    return HIDPP10_KINDS.get(r[7] & 0x0F)


def _short_companion(infos, info):
    """Interface de relatórios curtos (uso 0x0001) do mesmo receptor."""
    same = (info["vendor_id"], info["product_id"], info["usage_page"], info.get("interface_number"))
    for i in infos:
        if i["usage"] == 0x0001 and (i["vendor_id"], i["product_id"], i["usage_page"],
                                      i.get("interface_number")) == same:
            return i
    return None


def _open_hid(info):
    dev = hid.device()
    try:
        dev.open_path(info["path"])
        return dev
    except OSError as e:
        log("não abriu", info.get("product_string"), e)
        return None


_SLOT_CACHE = {}          # âncora do receptor -> (instante da varredura completa, slots ocupados)
_NAME_CACHE = {}          # (âncora, slot) -> (nome, tipo) já descobertos
SCAN_CACHE_SECONDS = 120  # validade da lista de slots; hotplug/suspensão limpa o cache


def invalidate_hidpp_cache():
    """Esquece slots/nomes descobertos (chamado em hotplug USB e ao retomar da suspensão)."""
    _SLOT_CACHE.clear()
    _NAME_CACHE.clear()
    _centurion_cache.clear()


def scan():
    """Receptores e dispositivos Logitech diretos. Retorna {nome: (pct, carregando)}."""
    found = {}
    infos = hid.enumerate(LOGITECH_VID, 0)
    for info in infos:
        if info["usage_page"] not in (0xFF00, 0xFF43):
            continue
        if info["usage"] not in (0x0002, 0x0202):
            continue

        dev = _open_hid(info)
        if dev is None:
            continue
        short_dev = None
        if info["usage_page"] == 0xFF00:                  # receptor: tenta também o HID++ 1.0
            comp = _short_companion(infos, info)
            short_dev = _open_hid(comp) if comp else None
        anchor = (mask_serial(info.get("serial_number"))
                  or f"{info['vendor_id']:04x}:{info['product_id']:04x}")

        def try_idx(idx, ping_timeout):
            """Tenta ler um slot; devolve True se achou bateria."""
            global LAST_BATTERY_SOURCE, LAST_BATTERY_APPROX
            approx, kind = False, None
            LAST_BATTERY_SOURCE, LAST_BATTERY_APPROX = None, False
            bat = read_battery(dev, idx, caps_cache, ping_timeout)             # HID++ 2.0
            cache_key = (anchor, idx)
            if bat:
                nk = _NAME_CACHE.get(cache_key)
                if nk is not None:
                    name, kind = nk
                else:
                    name = device_name(dev, idx) or info["product_string"] or f"Logitech {idx}"
                    kind = hidpp_kind(dev, idx)
                    _NAME_CACHE[cache_key] = (name, kind)
                source = LAST_BATTERY_SOURCE
                kept = _hold_reading(name, bat[0], bat[1], LAST_BATTERY_APPROX)
                if kept is None:
                    # respondeu sem percentual (ex.: carregando) e não há leitura anterior
                    log("sem percentual (nem anterior) para", name, "fonte", source)
                    return False
                pct, approx = kept
                charging = bat[1]
                bat = (pct, charging)
                if source in ("1f20", "1001"):                              # % estimada pela tensão
                    PROTOCOL_NOTES[name] = "HID++ 2.0, tensão da bateria (porcentagem estimada)"
                elif source == "1004":
                    PROTOCOL_NOTES[name] = ("HID++ 2.0, 0x1004 (percentual aproximado por 4 níveis)"
                                            if approx else "HID++ 2.0, 0x1004 (unified battery)")
                elif source == "1000":
                    PROTOCOL_NOTES[name] = "HID++ 2.0, 0x1000 (battery level status)"
            elif short_dev is not None and idx != 0xFF:                     # HID++ 1.0
                old = hidpp10_battery(short_dev, dev, idx)
                if not old:
                    return False
                pct, charging, approx, register = old
                bat = (pct, charging)
                nk = _NAME_CACHE.get(cache_key)
                if nk is not None:
                    name, kind = nk
                else:
                    name = (hidpp10_name(short_dev, dev, idx)
                            or f"{info['product_string'] or 'Logitech'} (posição {idx})")
                    kind = hidpp10_kind(short_dev, dev, idx)
                    _NAME_CACHE[cache_key] = (name, kind)
                PROTOCOL_NOTES[name] = (f"HID++ 1.0, registro {register:#04x}"
                                        + (", 4 níveis aproximados" if approx else ""))
            else:
                return False
            if kind:
                KNOWN_KINDS[name] = kind
            if approx:
                APPROX_NAMES.add(name)
            else:
                APPROX_NAMES.discard(name)
            register_identity(name, "logitech", anchor,
                              "direto" if idx == 0xFF else f"slot{idx}")
            log("achou", name, bat, kind)
            found.setdefault(name, bat)
            return True

        try:
            caps_cache = {}                                   # (slot, recurso) -> tem percentual?
            cached = _SLOT_CACHE.get(anchor)
            fresh = cached is not None and time.time() - cached[0] < SCAN_CACHE_SECONDS
            hits = set()
            if fresh:
                # Só os slots que já responderam há pouco: leitura rápida (1 a 2 pedidos).
                for idx in cached[1]:
                    if try_idx(idx, HIDPP_PING_TIMEOUT):
                        hits.add(idx)
                if hits != set(cached[1]):                    # aparelho saiu/entrou
                    _SLOT_CACHE[anchor] = (time.time(), tuple(sorted(hits)))
            else:
                # 0xFF = dispositivo direto (Bluetooth/cabo); 1..6 = slots do receptor.
                # Passada rápida; se nada responder, uma segunda tentativa mais longa
                # por slot acorda aparelhos que dormiram (máximo 2 tentativas lentas).
                slow_left = 2
                direct = try_idx(0xFF, HIDPP_PING_TIMEOUT)
                if direct:
                    hits.add(0xFF)
                elif short_dev is None:                       # dispositivo direto dormindo
                    direct = try_idx(0xFF, 0.8)
                    if direct:
                        hits.add(0xFF)
                any_found = direct
                if not direct:
                    for idx in range(1, 7):
                        if try_idx(idx, HIDPP_PING_TIMEOUT):
                            hits.add(idx)
                            any_found = True
                            continue
                        if not any_found and slow_left > 0:
                            slow_left -= 1
                            if try_idx(idx, 0.8):
                                hits.add(idx)
                                any_found = True
                _SLOT_CACHE[anchor] = (time.time(), tuple(sorted(hits)))
        finally:
            dev.close()
            if short_dev is not None:
                short_dev.close()
    try:
        found.update(scan_g435(infos))
    except Exception as e:
        log("G435 falhou:", e)
    return found


def hidpp10_diagnose():
    """Linhas para o relatório: o que cada slot dos receptores responde por HID++ 1.0."""
    infos = hid.enumerate(LOGITECH_VID, 0)
    lines = []
    for info in infos:
        if info["usage_page"] != 0xFF00 or info["usage"] != 0x0002:
            continue
        label = f"{info.get('product_string') or 'receptor'} (PID {info['product_id']:04x})"
        comp = _short_companion(infos, info)
        if comp is None:
            lines.append(f"  {label}: sem interface de relatório curto (HID++ 1.0 indisponível)")
            continue
        dev, short_dev = _open_hid(info), _open_hid(comp)
        try:
            if dev is None or short_dev is None:
                lines.append(f"  {label}: não consegui abrir as interfaces")
                continue
            for idx in range(1, 7):
                name = hidpp10_name(short_dev, dev, idx)
                kind = hidpp10_kind(short_dev, dev, idx)
                r0d = _request10(short_dev, dev, idx, 0x81, 0x0D)
                r07 = _request10(short_dev, dev, idx, 0x81, 0x07)
                if not (name or r0d or r07):
                    continue
                lines.append(f"  {label} posição {idx}: nome={name!r} tipo={kind} "
                             f"reg 0x0D={r0d[:3].hex(' ') if r0d else 'erro'} "
                             f"reg 0x07={r07[:3].hex(' ') if r07 else 'erro'}")
        finally:
            for d in (dev, short_dev):
                if d is not None:
                    d.close()
    return lines or ["  nenhum receptor com interface curta encontrado"]



# --------------------------------------------------------------------------
# Headsets Logitech G com protocolo "Centurion" (PRO X 2 LIGHTSPEED 0AF7, PRO X 3 0B45,
# G522 0B18): leitura da bateria pelo receptor USB, só de leitura.
#
# Protocolo documentado e verificado em aparelho real por outros projetos (HeadsetControl,
# Solaar, HaloBattery, OpenLogi, Device-Battery-Info). Implementação independente.
#   - coleção HID FFA0:0001 (interface 3), relatórios de 64 bytes; o report ID é 0x51 no
#     PRO X 2 e 0x50 no G522 (lemos do descritor);
#   - quadro: [report ID][len][flags][payload...], com len = tamanho do payload + 1;
#   - o receptor responde direto aos seus recursos; o headset é alcançado pela "ponte"
#     (recurso 0x0003 do receptor), que confirma (ACK) cada envio antes de o headset responder;
#   - recurso de bateria do headset: 0x0104; função 0 devolve [%, %, estado], estado:
#     0 descarregando, 1/2 carregando, 3 carga completa.
# --------------------------------------------------------------------------

CENTURION_PAGE = 0xFFA0
CENTURION_DEVICES = {0x0AF7: ("Logitech G PRO X 2 LIGHTSPEED", 0x51),
                     0x0B45: ("Logitech G PRO X 3 LIGHTSPEED", 0x51),
                     0x0B18: ("Logitech G522 LIGHTSPEED", 0x50)}
CENT_FEATURE_BRIDGE, CENT_FEATURE_BATTERY = 0x0003, 0x0104
CENT_FN_DIRECT, CENT_FN_BRIDGE_SEND, CENT_FN_HEADSET = 0x01, 0x1A, 0x0A
_centurion_cache = {}          # pid -> (índice da ponte, índice da bateria)


def centurion_frame(rid, payload, size=63):
    """[report ID][len][flags=0][payload], completado com zeros até `size` bytes de dados."""
    body = bytes([len(payload) + 1, 0x00]) + bytes(payload)
    return bytes([rid]) + body.ljust(size, b"\x00")[:size]


def centurion_bridge_frame(rid, bridge_idx, inner_payload, size=63):
    """Mensagem para o headset pela ponte: o quadro interno vai dentro do payload."""
    inner = bytes([len(inner_payload) + 1, 0x00]) + bytes(inner_payload)
    return centurion_frame(rid, bytes([bridge_idx, CENT_FN_BRIDGE_SEND, 0x00]) + inner, size)


def centurion_parse(r, rid):
    """(flags, payload) de um quadro recebido, ou None."""
    r = bytes(r)
    if len(r) < 4 or r[0] != rid:
        return None
    length = r[1]
    if length < 1 or 2 + length > len(r):
        return None
    return r[2], r[3:2 + length]


def _centurion_ask(dev, rid, frame, want_idx, want_fn, timeout=0.7, trace=None, label=""):
    """Envia um quadro e devolve os parâmetros da resposta com [want_idx, want_fn] (ou None)."""
    t0 = time.time()
    try:
        if dev.write(frame) < 0:
            if trace is not None:
                trace.append(f"    {label}: envio recusado")
            return None
    except OSError as e:
        if trace is not None:
            trace.append(f"    {label}: erro ao enviar ({e})")
        return None
    if trace is not None:
        trace.append(f"    {label}: enviado {frame[:12].hex(' ')}")
    answer, end = None, time.time() + timeout
    while time.time() < end and answer is None:
        try:
            r = dev.read(65, 100)
        except OSError:
            break
        if not r:
            continue
        parsed = centurion_parse(r, rid)
        if parsed is None:
            continue
        flags, payload = parsed
        if flags == 0x00 and len(payload) >= 2 and payload[0] == want_idx and payload[1] == want_fn:
            answer = payload[2:]
        elif trace is not None:
            trace.append(f"      ignorado: flags {flags:02x} payload {payload[:8].hex(' ')}")
    if trace is not None:
        trace.append(f"      {'resposta ' + answer[:6].hex(' ') if answer is not None else 'sem resposta'}"
                     f" (+{time.time() - t0:.2f}s)")
    return answer


def centurion_find_feature(dev, rid, feature_id, bridge_idx=None, trace=None):
    """Índice de um recurso: no receptor (bridge_idx=None) ou no headset (pela ponte)."""
    hi, lo = feature_id >> 8, feature_id & 0xFF
    if bridge_idx is None:
        frame = centurion_frame(rid, bytes([0x00, CENT_FN_DIRECT, hi, lo]))
        want = (0x00, CENT_FN_DIRECT)
    else:
        frame = centurion_bridge_frame(rid, bridge_idx, bytes([0x00, CENT_FN_HEADSET, hi, lo]))
        want = (0x00, CENT_FN_HEADSET)
    params = _centurion_ask(dev, rid, frame, *want, trace=trace,
                            label=f"recurso {feature_id:#06x}" + (" (headset)" if bridge_idx else " (receptor)"))
    return params[0] if params and params[0] else None


def centurion_battery(dev, rid, bridge_idx, battery_idx, trace=None):
    """(%, estado) do headset, ou None (desligado, sem resposta ou valor inválido)."""
    frame = centurion_bridge_frame(rid, bridge_idx, bytes([battery_idx, CENT_FN_HEADSET]))
    params = _centurion_ask(dev, rid, frame, battery_idx, CENT_FN_HEADSET, trace=trace, label="bateria")
    if params is None or len(params) < 3 or not 0 <= params[0] <= 100:
        return None
    return params[0], params[2]


def _centurion_read(dev, rid, pid, trace=None):
    cached = _centurion_cache.get(pid)
    if cached:
        return centurion_battery(dev, rid, *cached, trace=trace)
    bridge = centurion_find_feature(dev, rid, CENT_FEATURE_BRIDGE, trace=trace) or 3
    battery = centurion_find_feature(dev, rid, CENT_FEATURE_BATTERY, bridge_idx=bridge, trace=trace)
    if battery is None:
        return None                                       # headset desligado ou sem o recurso
    res = centurion_battery(dev, rid, bridge, battery, trace=trace)
    if res:
        _centurion_cache[pid] = (bridge, battery)
    return res


def _centurion_interfaces():
    return [i for i in hid.enumerate(LOGITECH_VID, 0)
            if i["product_id"] in CENTURION_DEVICES and i["usage_page"] == CENTURION_PAGE
            and i["usage"] == 0x0001]


def _centurion_open(info):
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError:
        return None
    default_rid = CENTURION_DEVICES[info["product_id"]][1]
    try:
        out = parse_report_descriptor(bytes(dev.get_report_descriptor()))["out"]
        rid = default_rid if default_rid in out or not out else sorted(out)[0]
    except Exception:
        rid = default_rid
    return dev, rid


def scan_centurion():
    """Headsets Logitech G de protocolo Centurion pelo receptor. {nome: (pct, carregando)}."""
    found = {}
    for info in _centurion_interfaces():
        opened = _centurion_open(info)
        if not opened:
            continue
        dev, rid = opened
        try:
            res = _centurion_read(dev, rid, info["product_id"])
            if res:
                name = CENTURION_DEVICES[info["product_id"]][0]
                found.setdefault(name, (res[0], res[1] in (1, 2)))
                register_identity(name, "logitech-centurion", f"{info['product_id']:04x}",
                                  mask_serial(info.get("serial_number")) or "usb")
        finally:
            dev.close()
    return found


def centurion_diagnose():
    """Linhas para o relatório: cada quadro enviado/recebido na leitura da bateria."""
    lines = []
    for info in _centurion_interfaces():
        name = CENTURION_DEVICES[info["product_id"]][0]
        lines.append(f"  {name} (PID {info['product_id']:04x}, interface nº {info.get('interface_number')}):")
        opened = _centurion_open(info)
        if not opened:
            lines.append("    [--] não consegui abrir a interface FFA0:0001")
            continue
        dev, rid = opened
        try:
            _centurion_cache.pop(info["product_id"], None)
            trace = []
            res = _centurion_read(dev, rid, info["product_id"], trace=trace)
            lines.append(f"    report ID usado: {rid:#04x}")
            lines += trace
            lines.append(f"    [OK] bateria {res[0]}%, estado {res[1]}" if res
                         else "    [--] sem leitura (headset desligado ou protocolo diferente)")
        finally:
            dev.close()
    return lines


# --------------------------------------------------------------------------
# Logitech G435 LIGHTSPEED (046d:0acb, receptor Realtek; pagina 0xFFC0)
#
# NAO e o receptor Holtek 046d:0adf (que fica de fora). O G435 nao fala HID++
# nem tem canal passivo: a bateria so responde pela ponte PA do receptor em
# modo bootloader, na feature report 6 (64 bytes). Fatos de protocolo de
# HaloBattery / fr0styJS g435-lightspeed-battery; implementacao independente.
# O modo bootloader silencia o audio USB por cerca de 0,8 s, por isso lemos no
# maximo uma vez a cada 900 s (piso entre sessoes concluidas) e sempre saimos
# do modo remoto e do bootloader, mesmo se a leitura falhar.
# --------------------------------------------------------------------------

G435_VID, G435_PID, G435_PAGE = 0x046D, 0x0ACB, 0xFFC0
G435_NAME = "Logitech G435 LIGHTSPEED"
G435_REPORT_ID = 0x06
G435_FRAME_SIZE = 64
G435_POLL_FLOOR = 900          # segundos entre sessoes completas (audio USB)
G435_VOLTAGE_CURVE = ((4200, 100), (4100, 90), (4000, 80), (3900, 65),
                      (3800, 50), (3750, 40), (3700, 30), (3650, 20),
                      (3600, 10), (3500, 5), (3300, 0))
_G435_LOCK = threading.RLock()
_G435_STATE = {"path": None, "when": None, "level": None, "online": False}


def g435_frame(body):
    """Relatorio de feature de 64 bytes: conjunto de bytes + zeros ate 64."""
    frame = bytearray(G435_FRAME_SIZE)
    body = bytes(body)
    frame[:len(body)] = body[:G435_FRAME_SIZE]
    return bytes(frame)


G435_ENTER = g435_frame([0x06, 0x01, 0x03])
G435_EXIT = g435_frame([0x06, 0x08, 0x03])
G435_REMOTE_ON = g435_frame([0x06, 0x04, 0x03, 0x00, 0x07, 0x50, 0x41,
                             0x0E, 0x00, 0x02, 0xE1, 0x01])
G435_REMOTE_OFF = g435_frame([0x06, 0x04, 0x03, 0x00, 0x07, 0x50, 0x41,
                              0x0E, 0x00, 0x02, 0xE1, 0x00])
G435_BATTERY = g435_frame([0x06, 0x04, 0x03, 0x00, 0x07, 0x50, 0x41,
                           0x06, 0x00, 0x01, 0x00, 0x31])


def g435_parse_millivolts(frame):
    """Tensao (mV) do primeiro marcador 06 80 00, ou None.

    O primeiro marcador vale mesmo se invalido: um marcador posterior nao
    resgata uma resposta ruim. Faixa aceita: 3000..4300 mV (u16 little-endian).
    """
    r = bytes(frame or b"")
    idx = r.find(b"\x06\x80\x00")
    if idx < 0 or len(r) < idx + 5:
        return None
    mv = r[idx + 3] | (r[idx + 4] << 8)
    return mv if 3000 <= mv <= 4300 else None


def g435_volts_to_percent(mv):
    """Curva generica de Li-ion 3,7 V do G435 (interpolacao, round bancario)."""
    mv = int(mv)
    if mv >= G435_VOLTAGE_CURVE[0][0]:
        return 100
    for index in range(1, len(G435_VOLTAGE_CURVE)):
        low, low_pct = G435_VOLTAGE_CURVE[index]
        high, high_pct = G435_VOLTAGE_CURVE[index - 1]
        if mv >= low:
            return int(round(low_pct + (high_pct - low_pct) * (mv - low)
                             / float(high - low)))
    return 0


def _g435_now():
    return time.monotonic()


def _g435_delay(seconds):
    time.sleep(seconds)


def _g435_forget():
    _G435_STATE.update(path=None, when=None, level=None, online=False)


def invalidate_g435_cache():
    """Esquece nivel/cache do G435 (o piso de 900 s e mantido no uso normal)."""
    with _G435_LOCK:
        _g435_forget()


def _g435_send(dev, frame):
    """send_feature_report: qualquer retorno >= 0 conta como enviado."""
    try:
        sent = dev.send_feature_report(frame)
    except Exception as e:
        log("G435: erro ao enviar feature report:", e)
        return False
    if sent is None or sent < 0:
        log("G435: feature report recusado:", sent)
        return False
    return True


def _g435_get(dev):
    try:
        return bytes(dev.get_feature_report(G435_REPORT_ID, G435_FRAME_SIZE) or b"")
    except Exception as e:
        log("G435: erro ao ler feature report:", e)
        return b""


def _g435_read(path):
    """Sessao completa: ENTER -> 0,25 s -> drain -> REMOTE_ON -> 0,12 s ->
    BATTERY -> le a cada 50 ms por ate 1 s -> REMOTE_OFF -> EXIT (1 retry)."""
    dev = hid.device()
    try:
        dev.open_path(path)
    except Exception as e:
        log("G435: nao abriu a interface:", e)
        return False, None
    started = False
    try:
        if not _g435_send(dev, G435_ENTER):
            return False, None
        started = True
        _g435_delay(0.25)
        _g435_get(dev)                      # confirma o ENTER; nunca e bateria
        try:
            _g435_send(dev, G435_REMOTE_ON)
            _g435_delay(0.12)
            _g435_send(dev, G435_BATTERY)
            deadline = _g435_now() + 1.0
            while _g435_now() < deadline:
                mv = g435_parse_millivolts(_g435_get(dev))
                if mv is not None:
                    return True, mv
                _g435_delay(0.05)
            log("G435: sem resposta de bateria")
            return True, None
        finally:
            _g435_send(dev, G435_REMOTE_OFF)
    finally:
        try:
            if started and not _g435_send(dev, G435_EXIT):
                _g435_send(dev, G435_EXIT)
        finally:
            try:
                dev.close()
            except Exception as e:
                log("G435: erro ao fechar:", e)


def _g435_found():
    if _G435_STATE["online"] and _G435_STATE["level"] is not None:
        return {G435_NAME: (_G435_STATE["level"], False)}
    return {}


def scan_g435(infos=None):
    """G435 LIGHTSPEED (046d:0acb): {nome: (pct, False)} ou {}.

    O piso de 900 s entre sessoes completas vale mesmo apos uma sessao sem
    tensao (ENTER aceito); trocar o path do receptor esquece o cache. So o
    PID 0x0ACB e a pagina 0xFFC0 sao abertos (o Holtek 0x0ADF nunca).
    """
    with _G435_LOCK:
        if infos is None:
            try:
                infos = hid.enumerate(G435_VID, G435_PID)
            except Exception as e:
                log("G435: enumeracao falhou:", e)
                return {}
        mine = [i for i in infos
                if i.get("product_id") == G435_PID
                and i.get("vendor_id", G435_VID) == G435_VID]
        if not mine:
            _g435_forget()
            return {}
        info = next((i for i in mine if i.get("usage_page") == G435_PAGE), None)
        if info is None:
            return {}
        path = info.get("path")
        if _G435_STATE["path"] is not None and _G435_STATE["path"] != path:
            _g435_forget()
        _G435_STATE["path"] = path
        now = _g435_now()
        when = _G435_STATE["when"]
        if when is not None and now - when < G435_POLL_FLOOR:
            log(f"G435: cache ({(now - when):.0f} s)")
            return _g435_remembered()
        started, mv = _g435_read(path)
        if not started:
            log("G435: sem sessao de bootloader; tenta no proximo ciclo")
            return _g435_remembered()
        _G435_STATE["online"] = mv is not None
        if mv is not None:
            _G435_STATE["level"] = g435_volts_to_percent(mv)
            log(f"G435: {mv} mV -> cerca de {_G435_STATE['level']}%")
        _G435_STATE["when"] = _g435_now()
        return _g435_remembered()


def _g435_remembered():
    result = _g435_found()
    if result:
        PROTOCOL_NOTES[G435_NAME] = (
            "Receptor Realtek 046d:0acb, pagina 0xFFC0 (modo bootloader); "
            "porcentagem aproximada pela tensao, sem leitura de carga")
        APPROX_NAMES.add(G435_NAME)
        KNOWN_KINDS[G435_NAME] = "headset"
        register_identity(G435_NAME, "logitech", f"{G435_PID:04x}", "usb")
    return result


# --------------------------------------------------------------------------
# Tensão da bateria -> %: tabela do driver Linux hid-logitech-hidpp (100 níveis, 100% a 1%)
# --------------------------------------------------------------------------

VOLTAGE_CURVE = (
    4186, 4156, 4143, 4133, 4122, 4113, 4103, 4094, 4086, 4075,
    4067, 4059, 4051, 4043, 4035, 4027, 4019, 4011, 4003, 3997,
    3989, 3983, 3976, 3969, 3961, 3955, 3949, 3942, 3935, 3929,
    3922, 3916, 3909, 3902, 3896, 3890, 3883, 3877, 3870, 3865,
    3859, 3853, 3848, 3842, 3837, 3833, 3828, 3824, 3819, 3815,
    3811, 3808, 3804, 3800, 3797, 3793, 3790, 3787, 3784, 3781,
    3778, 3775, 3772, 3770, 3767, 3764, 3762, 3759, 3757, 3754,
    3751, 3748, 3744, 3741, 3737, 3734, 3730, 3726, 3724, 3720,
    3717, 3714, 3710, 3706, 3702, 3697, 3693, 3688, 3683, 3677,
    3671, 3666, 3662, 3658, 3654, 3646, 3633, 3612, 3579, 3537)


def voltage_to_percent(mv):
    """Porcentagem estimada a partir da tensão (mV), ou None se fora da faixa de uma Li-ion."""
    if not 3400 <= mv < 5000:
        return None
    for i, v in enumerate(VOLTAGE_CURVE):
        if mv >= v:
            return 100 - i
    return 0


# Recurso 0x1F20 (headsets G533, G633, G733, G933, G935...): o driver Linux usa uma
# curva própria, mais baixa (100% a 4030 mV, 1% a 3399 mV, adaptada do HeadsetControl).
ADC_VOLTAGE_CURVE = (
    4030, 4024, 4018, 4011, 4003, 3994, 3985, 3975, 3963, 3951,
    3937, 3922, 3907, 3893, 3880, 3868, 3857, 3846, 3837, 3828,
    3820, 3812, 3805, 3798, 3791, 3785, 3779, 3773, 3768, 3762,
    3757, 3752, 3747, 3742, 3738, 3733, 3729, 3724, 3720, 3716,
    3712, 3708, 3704, 3700, 3696, 3692, 3688, 3685, 3681, 3677,
    3674, 3670, 3667, 3663, 3660, 3657, 3653, 3650, 3646, 3643,
    3640, 3637, 3633, 3630, 3627, 3624, 3620, 3617, 3614, 3611,
    3608, 3604, 3601, 3598, 3595, 3592, 3589, 3585, 3582, 3579,
    3576, 3573, 3569, 3566, 3563, 3560, 3556, 3553, 3550, 3546,
    3543, 3539, 3536, 3532, 3529, 3525, 3499, 3466, 3433, 3399)


def adc_to_percent(mv):
    """Porcentagem do recurso 0x1F20 pela tensão (mV), como no driver Linux."""
    if mv <= 0:
        return 0
    for i, v in enumerate(ADC_VOLTAGE_CURVE):
        if mv >= v:
            return 100 - i
    return 0




# --------------------------------------------------------------------------
# Headset G325
# --------------------------------------------------------------------------

def headset_request(client):
    """Pedido de bateria igual ao do G HUB (visto em captura USB), só leitura.

    SET_REPORT no report 0x50, 64 bytes:  50 23 08 00 03 1C 00 03 00 07 0C 00 ...
    C = identificador de cliente (o G HUB usou 0xE, 0xC e 0xA em sessões diferentes).
    """
    pkt = bytearray(64)
    pkt[:11] = bytes([0x50, 0x23, 0x08, 0x00, 0x03, 0x10 | client,
                      0x00, 0x03, 0x00, 0x07, client])
    return bytes(pkt)


def parse_headset_battery(r):
    """Resposta: 50 23 LL 00 03 10 00 NN 00 07 TT <b0> <b1> <b2> <estado>.

    b1 = percentual (igual ao G HUB); byte 13 = estado de carga: 0x00 em bateria,
    0x02 carregando (Sapd/HeadsetControl #581 e HeyOkay/HaloBattery, confirmados
    em aparelho real). Devolve (pct, carregando) ou None.
    """
    r = bytes(r)
    if len(r) < 14 or r[0] != 0x50 or r[1] != 0x23:
        return None
    if list(r[3:7]) != [0x00, 0x03, 0x10, 0x00] or r[8] != 0x00 or r[9] != 0x07:
        return None
    pct = r[12]
    if not 0 <= pct <= 100:
        return None
    return pct, r[13] == 0x02


def headset_dongle_present():
    try:
        return any(i["usage_page"] == HEADSET_PAGE
                   for i in hid.enumerate(LOGITECH_VID, HEADSET_PID))
    except Exception:
        return False


def open_headset():
    for info in hid.enumerate(LOGITECH_VID, HEADSET_PID):
        if info["usage_page"] == HEADSET_PAGE:
            dev = hid.device()
            try:
                dev.open_path(info["path"])
                return dev
            except OSError:
                return None
    return None


CLIENT_IDS = (0x0E, 0x0C, 0x0A)


def headset_once():
    """Pergunta a bateria uma vez. Devolve (pct, carregando, client) ou None."""
    dev = open_headset()
    if dev is None:
        return None
    try:
        for client in CLIENT_IDS:
            try:
                dev.write(headset_request(client))
            except OSError as e:
                log("erro de escrita no canal do G325:", e)
                continue
            end = time.time() + 1.5
            while time.time() < end:
                r = dev.read(64, 100)
                if r:
                    res = parse_headset_battery(r)
                    if res is not None:
                        return res[0], res[1], client
    finally:
        dev.close()
    return None


class HeadsetListener(threading.Thread):
    """Pergunta a bateria do G325 a cada minuto e escuta as respostas."""

    def __init__(self, on_value):
        super().__init__(daemon=True)
        self.on_value = on_value
        self.value = None            # (percentual, carregando, instante da leitura)
        self.client_idx = 0
        self.asked = False
        self.answered = False

    def _ask(self, dev):
        if self.asked and not self.answered:
            self.client_idx = (self.client_idx + 1) % len(CLIENT_IDS)
        self.asked = True
        client = CLIENT_IDS[self.client_idx]
        try:
            dev.write(headset_request(client))
            log("pergunta de bateria enviada ao G325 (cliente", hex(client), ")")
        except OSError as e:
            log("erro ao pedir a bateria do G325:", e)

    def run(self):
        while True:
            dev = open_headset()
            if dev is None:
                time.sleep(15)
                continue
            next_ask = 0.0
            try:
                while True:
                    if time.time() >= next_ask:
                        self._ask(dev)
                        next_ask = time.time() + HEADSET_POLL_SECONDS
                    r = dev.read(64, 1000)
                    if not r:
                        continue
                    res = parse_headset_battery(r)
                    if res is None:
                        continue
                    pct, charging = res
                    if r[10] == CLIENT_IDS[self.client_idx]:
                        self.answered = True
                    changed = (self.value is None or self.value[0] != pct
                               or self.value[1] != charging)
                    self.value = (pct, charging, time.time())
                    if changed:
                        self.on_value()
            except OSError as e:
                log("canal do G325 caiu:", e)
            finally:
                dev.close()
            time.sleep(5)

