"""Logi Bateria: Attack Shark, receptores Compx e mouses Darmoshark."""
import threading
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403


# --------------------------------------------------------------------------
# Mouses Attack Shark (X3, X11, R1, X6...) e receptores Compx (ATK, VXE, Lamzu...)
#
# Protocolos documentados pela comunidade; implementação independente, só leitura.
# Fontes: TuralAri/attack-shark-x11-battery e johnlrt/mouse-client-x11 (MIT),
# OpenMouse-Project/mouse-protocol (PR 312, X3) e HeyOkay/HaloBattery (família Compx).
#
# 1) Receptores Beken (USB 1d57, X11/X3/R1/X6): o receptor ENVIA sozinho, na página
#    HID 0x000A, relatórios de 5 bytes:  03 <modelo> <40|41> <estado> <%>
#    estado: 0 dormindo/descarregando, 1 descarregando, 2 carga completa, 3 carregando.
#    Só escutamos (nada é enviado). O X3 se identifica com o modelo 0x4D.
# 2) Receptores Compx (USB 3554/248A/25A7/373B/3710..., interface ff02:0002): consulta
#    de 17 bytes, report 0x08, comando 0x04:  08 04 00.. 49  ->  resposta com % no
#    byte 6, no cabo/carregando no byte 7, mV nos bytes 8-9 e soma de verificação
#    0x55 - soma(bytes 0..15). Alguns dongles só aceitam o quadro como feature report
#    0x08; layouts antigos (resposta começando em 0x04) também são aceitos.
# --------------------------------------------------------------------------

ATTACKSHARK_VID, ATTACKSHARK_PAGE = 0x1D57, 0x000A
ATTACKSHARK_MODELS = {0x4D: "Attack Shark X3", 0x55: "Attack Shark X11",
                      0x10: "Attack Shark X6"}
# O X6 manda o percentual em décimos (0x0A = 100%); X3/X11/X1 mandam 0..100 direto.
ATTACKSHARK_TENTHS = {0x10}
# VIDs usados pela família Compx (documentados pelo HaloBattery/BatteryTray):
# 3554 (Compx/VXE/Pulsar), 248A (Darmoshark/Compx), 25A7 (Fantech/Redragon),
# 373B e 3710 (ATK/VXE), 1B1C (Corsair), 046A (CHERRY XTRFY), 1115/11E4/128E (ATK).
# A leitura só acontece na coleção ff02:0002 e com resposta validada (soma 0x55).
COMPX_VIDS = (0x3554, 0x248A, 0x25A7, 0x373B, 0x3710, 0x1B1C, 0x046A, 0x1115, 0x11E4, 0x128E)
COMPX_NAMES = {(0x3554, 0xFB44): "Attack Shark R11 Ultra"}


def parse_attackshark_report(r):
    """03 <modelo> <40|41> <estado> <%>  ->  (modelo, estado, %) ou None.

    Layout documentado (TuralAri/attack-shark-x11-battery e johnlrt/mouse-client-x11):
    estado 0x00 dormindo, 0x01 descarregando, 0x02 carga completa, 0x03 carregando;
    percentual 0x00..0x64. O X6 manda o mesmo relatório com o percentual em décimos
    (0x0A = 100%; krisgfx9, documento do X6) e por isso é convertido aqui.
    """
    r = bytes(r)
    if len(r) < 5 or r[0] != 0x03 or r[2] not in (0x40, 0x41):
        return None                                      # 0x40/0x41 = evento de bateria
    model, state, pct = r[1], r[3], r[4]
    if state not in (0x00, 0x01, 0x02, 0x03):            # estado desconhecido: ignora
        return None
    if pct > 100:
        return None
    if model in ATTACKSHARK_TENTHS:
        if pct > 10:
            return None
        pct *= 10
    return model, state, pct


def attackshark_reading(state, pct, last):
    """(pct, carregando) a mostrar, ou None se este evento não traz leitura nova.

    `last` é o último % conhecido do modelo (usado quando carrega sem informar o %).
    Estado 2 = carga completa (100%, sem animação); 3 = carregando; 0/1 = em uso.
    """
    if state == 0x02:                                    # carga completa
        return 100, False
    if state == 0x03:                                    # carregando
        if pct is not None and 1 <= pct <= 100:
            return pct, True                             # leitura nova vale mais que a anterior
        if last is not None:
            return last, True
        return None
    if state == 0x01 and pct is not None and 0 <= pct <= 100:       # descarregando
        return pct, False
    if state == 0x00 and pct is not None and 1 <= pct <= 100:       # dormindo com % retido
        return pct, False
    return None


def attackshark_name(model):
    return ATTACKSHARK_MODELS.get(model, f"Attack Shark (modelo {model:#04x})")


def _attackshark_open_all():
    devs = []
    for info in hid.enumerate(ATTACKSHARK_VID, 0):
        if info["usage_page"] != ATTACKSHARK_PAGE:
            continue
        dev = hid.device()
        try:
            dev.open_path(info["path"])
            dev.set_nonblocking(1)
        except OSError:
            continue
        devs.append((info, dev))
    return devs


def attackshark_events(seconds):
    """Escuta os receptores por alguns segundos. Devolve [(modelo, estado, %, bytes brutos)]."""
    events = []
    devs = _attackshark_open_all()
    try:
        end = time.time() + seconds
        while time.time() < end:
            for _, dev in devs:
                while True:
                    r = dev.read(64)
                    if not r:
                        break
                    r = bytes(r)
                    parsed = parse_attackshark_report(r)
                    events.append((*parsed, r[:8]) if parsed else (None, None, None, r[:8]))
            time.sleep(0.05)
    finally:
        for _, dev in devs:
            dev.close()
    return events


class AttackSharkListener(threading.Thread):
    """Escuta os receptores Attack Shark (Beken) e guarda a última bateria de cada modelo."""

    REOPEN_SECONDS = 60          # reabre de vez em quando (plugar/desplugar, erros)

    def __init__(self, on_value):
        super().__init__(daemon=True)
        self.on_value = on_value
        self.readings = {}       # nome -> (pct, carregando, instante)
        self.last_pct = {}       # modelo -> último % conhecido

    def handle(self, r):
        parsed = parse_attackshark_report(r)
        if not parsed:
            return
        model, state, pct = parsed
        res = attackshark_reading(state, pct, self.last_pct.get(model))
        if res is None:
            return
        value, charging = res
        self.last_pct[model] = value
        name = attackshark_name(model)
        old = self.readings.get(name)
        self.readings[name] = (value, charging, time.time())
        log("Attack Shark", name, value, "%", "carregando" if charging else "")
        if old is None or old[0] != value or old[1] != charging:
            self.on_value()

    def run(self):
        while True:
            devs = _attackshark_open_all()
            if not devs:
                time.sleep(15)
                continue
            try:
                end = time.time() + self.REOPEN_SECONDS
                while time.time() < end:
                    for _, dev in devs:
                        while True:
                            r = dev.read(64)
                            if not r:
                                break
                            self.handle(bytes(r))
                    time.sleep(0.05)
            except OSError as e:
                log("receptor Attack Shark caiu:", e)
            finally:
                for _, dev in devs:
                    dev.close()
            time.sleep(2)


def compx_query_frame():
    """Consulta de bateria da família Compx: 08 04 00.. 49 (soma total = 0x55)."""
    frame = bytearray(17)
    frame[0], frame[1] = 0x08, 0x04
    frame[16] = (0x55 - sum(frame[:16])) & 0xFF
    return bytes(frame)


def parse_compx_response(r, tenths=False):
    """None = resposta inválida; "asleep" = mouse dormindo; senão (%, no cabo, mV).

    Layout padrão Compx: [0x08, 0x04, ..., nível no byte 6, carga no byte 7 (1 = no
    cabo), mV nos bytes 8-9 (big-endian), soma 0x55 nos 16 primeiros bytes].
    Layouts antigos sem o report ID (byte 0 = 0x04) aceitos pela mesma regra do
    HaloBattery: nível/carga em 5/6 ou 4/5. Em `tenths` (Redragon Invader Pro no
    receptor 25a7:fa7e e no cabo fab0) o nível vem em décimos (10 = 100%).
    """
    r = bytes(r)
    if len(r) >= 7 and r[0] == 0x04:                      # sem report ID (layouts antigos)
        for lp, cp in ((5, 6), (4, 5)):
            if len(r) > cp and 1 <= r[lp] <= 100 and r[cp] <= 1:
                pct = r[lp] * 10 if tenths else r[lp]
                if pct <= 100:
                    return pct, r[cp] == 1, None
        return None
    if len(r) < 17 or r[0] != 0x08 or r[1] != 0x04:
        return None
    if (sum(r[:16]) + r[16]) & 0xFF != 0x55:
        return None
    if r[5] == 0 and r[6] == 0 and r[7] == 0:
        return "asleep"
    if not 0 <= r[6] <= 100:
        return None
    pct = r[6] * 10 if tenths else r[6]
    if pct > 100:
        return None
    return pct, r[7] != 0, (r[8] << 8) | r[9]


def _compx_interfaces():
    return [i for i in hid.enumerate(0, 0)
            if i["vendor_id"] in COMPX_VIDS and i["usage_page"] == 0xFF02 and i["usage"] == 0x0002]


def _compx_answer(r, tenths):
    """Interpreta um relatório lido e devolve o resultado só se ele traz uma resposta de verdade."""
    if not r or len(r) < 4:
        return None
    b = bytes(r)
    if not ((b[0] == 0x08 and b[1] == 0x04) or b[0] == 0x04):
        return None
    res = parse_compx_response(b, tenths)
    return res if res is not None else None


def _compx_ask(info, tenths=False):
    """Faz a consulta numa interface Compx. Devolve o resultado de parse_compx_response.

    Caminho normal: relatório de saída de 17 bytes (interrupt-OUT) e resposta na
    entrada. Se o dongle recusar esse envio ou não responder, tenta o mesmo quadro
    como SET_REPORT de feature report 0x08 (dongles que só aceitam feature report,
    como alguns 25A7/Fantech) e lê a resposta de volta.
    """
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError:
        return None
    try:
        try:
            sizes = parse_report_descriptor(bytes(dev.get_report_descriptor()))
            if sizes["out"] and sizes["out"].get(0x08) not in (None, 16):  # não é o canal de 17 bytes
                return None
        except Exception:
            pass
        frame = compx_query_frame()
        trace_hex(f"Compx envio {info['vendor_id']:04x}:{info['product_id']:04x}", frame)
        written = False
        try:
            written = dev.write(frame) >= 0
        except OSError:
            written = False
        if written:
            end = time.time() + 1.0
            while time.time() < end:
                res = _compx_answer(dev.read(17, 100), tenths)
                if res is not None:
                    return res
        # alternativa: SET_REPORT de feature report 0x08 + leitura da resposta
        try:
            dev.send_feature_report(frame)
        except (OSError, ValueError):
            if not written:
                return None
        end = time.time() + 0.7
        while time.time() < end:
            try:
                res = _compx_answer(dev.get_feature_report(0x08, 17), tenths)
                if res is not None:
                    return res
            except (OSError, ValueError):
                pass
            res = _compx_answer(dev.read(17, 100), tenths)
            if res is not None:
                return res
            time.sleep(0.03)
        return None
    finally:
        dev.close()


def scan_compx():
    """Mouses em receptores Compx (ATK, VXE, Lamzu, Attack Shark R11...). {nome: (pct, carregando)}."""
    found = {}
    for info in _compx_interfaces():
        key = (info["vendor_id"], info["product_id"])
        res = _compx_ask(info, tenths=info["product_id"] in (0xFA7E, 0xFAB0))
        if isinstance(res, tuple):
            name = (COMPX_NAMES.get(key) or info.get("product_string")
                    or f"Mouse {key[0]:04x}:{key[1]:04x}")
            found.setdefault(name, (res[0], res[1]))
            register_identity(name, "compx", f"{key[0]:04x}:{key[1]:04x}",
                              mask_serial(info.get("serial_number")) or "0")
    return found


def attackshark_diagnose():
    """Linhas de texto para o relatório: receptores vistos, eventos ouvidos e consulta Compx."""
    vids = (ATTACKSHARK_VID,) + COMPX_VIDS
    infos = [i for i in hid.enumerate() if i["vendor_id"] in vids]
    if not infos:
        return ["  nenhum receptor Attack Shark/Compx encontrado (USB 1d57, 3554, 248a ou 25a7)"]
    lines = [f"  interface: VID {i['vendor_id']:04x} PID {i['product_id']:04x} "
             f"página {i['usage_page']:#06x} uso {i['usage']:#06x} "
             f"nº {i.get('interface_number')} \"{i.get('product_string') or ''}\"" for i in infos]

    if any(i["vendor_id"] == ATTACKSHARK_VID and i["usage_page"] == ATTACKSHARK_PAGE for i in infos):
        lines.append("  escutando o receptor por 4 s (mexa o mouse)...")
        events = attackshark_events(4)
        if not events:
            lines.append("  [--] nenhuma mensagem recebida (mouse dormindo ou desligado?)")
        for model, state, pct, raw in events[:8]:
            if model is None:
                lines.append(f"  mensagem não reconhecida: {raw.hex(' ')}")
            else:
                extra = {0x02: " (carga completa)", 0x03: " (carregando)"}.get(state, "")
                lines.append(f"  evento: modelo {model:#04x} ({attackshark_name(model)}) "
                             f"estado {state}{extra} nível {pct}%")

    for info in (i for i in infos if i in _compx_interfaces()):
        res = _compx_ask(info, tenths=info["product_id"] in (0xFA7E, 0xFAB0))
        if isinstance(res, tuple):
            lines.append(f"  [OK] consulta Compx: {res[0]}%" + (" (no cabo)" if res[1] else "")
                         + (f", {res[2]} mV" if res[2] is not None else ""))
        elif res == "asleep":
            lines.append("  consulta Compx: o mouse está dormindo (mexa-o e repita)")
        else:
            lines.append("  [--] consulta Compx: sem resposta válida")
    return lines


KNOWN_UNSUPPORTED = {
    (0x040B, 0x0897): ("dongle Weltrend/XiiSound (Havit Fuxi-H3, Redragon, Rexus...): nenhum software "
                       "conhecido lê a bateria por ele; o canal do dongle também serve para atualizar "
                       "o firmware, então o programa NÃO envia nada a ele. Pelo Bluetooth, se o "
                       "Windows mostrar a bateria, ela aparece na seção 5."),
}
KNOWN_UNSUPPORTED_VIDS = {
    0x3206: "aparelho Havit com porta serial USB: o app da Havit lê a bateria por uma troca de chaves "
            "criptografada que o programa ainda não suporta",
    0x373B: "aparelho Havit com porta serial USB: o app da Havit lê a bateria por uma troca de chaves "
            "criptografada que o programa ainda não suporta",
}

KNOWN_VIDS = ({0x046D, 0x03F0, 0x0951, 0x054C, 0x045E, 0x057E, 0x2DC8, ATTACKSHARK_VID,
               0x3537}
              | set(COMPX_VIDS))      # Logitech, HyperX, Sony, Microsoft, Nintendo, 8BitDo, Attack Shark, Compx, GameSir


def unknown_receivers_diagnose(listen_seconds=3):
    """Receptores/dispositivos de marcas sem suporte: mostra IDs e as mensagens que eles enviam.

    Só lê: abre as interfaces "vendor" (página 0xFF00 ou mais, ou 0x000A), que não são
    teclado nem mouse, e escuta por alguns segundos. Nada é enviado.
    """
    everything = hid.enumerate()
    compx_keys = {(i["vendor_id"], i["product_id"]) for i in everything
                  if i["vendor_id"] in COMPX_VIDS and i["usage_page"] == 0xFF02
                  and i["usage"] == 0x0002}
    note_lines = []
    for vid, pid in sorted({(i["vendor_id"], i["product_id"]) for i in everything}):
        if (vid, pid) in compx_keys:                     # já lido na seção 4 (Compx)
            continue
        note = KNOWN_UNSUPPORTED.get((vid, pid)) or KNOWN_UNSUPPORTED_VIDS.get(vid)
        if note:
            note_lines.append(f"  [--] {vid:04x}:{pid:04x}: {note}")
    infos = [i for i in everything
             if i["vendor_id"] not in KNOWN_VIDS
             and (i["usage_page"] >= 0xF000 or i["usage_page"] == ATTACKSHARK_PAGE)]
    if not infos:
        return note_lines + ["  nenhum receptor desconhecido com interface 'vendor' encontrado"]

    seen, lines = set(), []
    for i in infos:
        key = (i["vendor_id"], i["product_id"], i["usage_page"], i["usage"], i.get("interface_number"))
        if key in seen:
            continue
        seen.add(key)
        lines.append(f"  VID {key[0]:04x} PID {key[1]:04x} página {key[2]:#06x} uso {key[3]:#06x} "
                     f"nº {key[4]} \"{i.get('product_string') or ''}\" "
                     f"({i.get('manufacturer_string') or 'fabricante desconhecido'})")

    lines += note_lines
    lines.append(f"  escutando por {listen_seconds} s (mexa o mouse, ligue/desligue o aparelho)...")
    opened = []
    for i in infos[:12]:                                 # no máximo 12 interfaces
        dev = hid.device()
        try:
            dev.open_path(i["path"])
            dev.set_nonblocking(1)
        except OSError:
            continue
        opened.append((i, dev, []))
    try:
        end = time.time() + listen_seconds
        while time.time() < end:
            alive = []
            for i, dev, heard in opened:
                ok = True
                while len(heard) < 4:
                    try:
                        r = dev.read(64)
                    except OSError:                  # interface sem dados/desconectada
                        ok = False
                        break
                    if not r:
                        break
                    heard.append(bytes(r)[:16].hex(" "))
                if ok:
                    alive.append((i, dev, heard))
            opened = alive
            time.sleep(0.05)
    finally:
        for _, dev, _ in opened:
            dev.close()
    any_heard = False
    for i, _, heard in opened:
        if heard:
            any_heard = True
            lines.append(f"  mensagens de {i['vendor_id']:04x}:{i['product_id']:04x} "
                         f"(página {i['usage_page']:#06x}): " + " | ".join(heard))
    if not any_heard:
        lines.append("  nenhuma mensagem recebida (o aparelho não envia a bateria sozinho, ou estava parado)")
    return lines


# --------------------------------------------------------------------------
# Mouses Darmoshark (M3, M3S, N3) com chip Telink (USB 248a): leitura da bateria
#
# Protocolo documentado pela comunidade (Barba2k2/darmoshark-m3-configurator, MIT;
# swarlex/SwarlexBattery; ayasaki-exs/darmoshark-battery, PR 1; krisgfx9, PR 269).
# Implementação independente, só leitura:
#   - interface "vendor" na página 0x008C, uso 0x0001 (no Windows aparece como
#     "leitor de código de barras"; é o canal de configuração do mouse);
#   - feature report 0x51 de 21 bytes: [0x51, opcode, 0 ...];
#   - opcode 0x06 pede a bateria: envia (SetFeature) e lê (GetFeature); a resposta traz
#     [0]=0x51, [1]=0x06, [2]=0x01 (ok) e [11]=bateria em % (0 = mouse sem resposta);
#     o protocolo não tem byte de carga (não dá para saber se está carregando);
#   - no receptor 2.4 GHz (ff30/ff31) o buffer guarda a resposta anterior: se ele já
#     ecoa 0x06, manda-se antes o opcode 0x03 (o próprio receptor responde) para limpá-lo.
# M3, M3S e N3 compartilham os mesmos IDs, então o receptor não revela o modelo.
# --------------------------------------------------------------------------

DARMOSHARK_VID, DARMOSHARK_PAGE = 0x248A, 0x008C
DARMOSHARK_WIRELESS_PIDS = (0xFF30, 0xFF31)
DARMOSHARK_NAMES = {0xFF30: "Darmoshark M3/M3S/N3", 0xFF31: "Darmoshark M3/M3S/N3",
                    0xFF12: "Darmoshark M3 (cabo)", 0xFF18: "Darmoshark M3S (cabo)",
                    0xFF10: "Darmoshark N3 (cabo)"}
DARMOSHARK_TIMEOUT = 1.0


def darmoshark_frame(opcode):
    frame = bytearray(21)
    frame[0], frame[1] = 0x51, opcode
    return bytes(frame)


def parse_darmoshark_response(r):
    """Resposta do relatório 0x51 (opcode 0x06): % (1..100), "asleep" (0 = sem leitura) ou None.

    Layout "dms" (darmoshark-m3-configurator, PROTOCOL.md; SwarlexBattery): [0]=0x51,
    [1]=0x06 (eco), [2]=status (1 = ok), [11]=bateria em % (0 = mouse dormindo/sem
    resposta). O protocolo Telink não informa estado de carga: o mouse aparece sem
    animação mesmo carregando.
    """
    r = bytes(r)
    if len(r) < 12 or r[0] != 0x51 or r[1] != 0x06:
        return None
    if r[2] != 0x01:                                     # status diferente de "ok"
        return None
    if r[11] == 0:
        return "asleep"
    if 1 <= r[11] <= 100:
        return r[11]
    return None


def _dms_get(dev):
    try:
        r = dev.get_feature_report(0x51, 21)
    except (OSError, ValueError):
        return None
    return bytes(r) if r else None


def _dms_set(dev, opcode):
    try:
        n = dev.send_feature_report(darmoshark_frame(opcode))
    except (OSError, ValueError):
        return False
    return n is None or n >= 0


def darmoshark_query(dev, wireless, timeout=None, trace=None):
    """Pede a bateria. Devolve % (int), "asleep" ou None (sem resposta válida)."""
    timeout = DARMOSHARK_TIMEOUT if timeout is None else timeout
    t0 = time.time()

    def note(text):
        if trace is not None:
            trace.append(f"    +{time.time() - t0:4.2f}s {text}")

    # Always try to clear the wireless receiver buffer before querying.
    # The receptor 2.4 GHz (ff30/ff31) guarda a resposta anterior;
    # enviar opcode 0x03 limpa esse buffer. Fazer isso mesmo que o buffer
    # tenha formato diferente, para evitar ler um número stale antigo.
    if wireless:
        cur = _dms_get(dev)
        note(f"buffer inicial: {cur[:14].hex(' ') if cur else 'ilegível'}")
        # Tenta limpar o buffer enviando opcode 0x03 (reset do receptor)
        # Ser tolerante: se cur existir e tiver pelo menos 2 bytes, tenta limpar
        if cur and len(cur) >= 2:
            note("enviando opcode 0x03 para limpar buffer do receptor")
            _dms_set(dev, 0x03)
            time.sleep(0.05)  # Pequena pausa para o receptor processar o reset
            # Limpa o buffer lendo o resultado do reset
            _ = _dms_get(dev)
        else:
            note("nenhum buffer preliminar para limpar")
    if not _dms_set(dev, 0x06):
        note("envio do opcode 0x06 falhou")
        return None
    last = None
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.05)
        r = _dms_get(dev)
        if r is None:
            continue
        if r[:14] != last:
            last = r[:14]
            note(f"leitura: {r[:14].hex(' ')}")
        res = parse_darmoshark_response(r)
        if res is not None:
            return res
    return None


def _darmoshark_interfaces():
    return [i for i in hid.enumerate(DARMOSHARK_VID, 0)
            if i["usage_page"] == DARMOSHARK_PAGE and i["usage"] == 0x0001
            and i["product_id"] in DARMOSHARK_NAMES]


def scan_darmoshark():
    """Mouses Darmoshark (Telink 248a), pelo receptor 2.4 GHz ou pelo cabo. {nome: (pct, False)}."""
    found = {}
    for info in _darmoshark_interfaces():
        dev = hid.device()
        try:
            dev.open_path(info["path"])
        except OSError as e:
            log("Darmoshark: não abriu", e)
            continue
        try:
            wireless = info["product_id"] in DARMOSHARK_WIRELESS_PIDS
            for _ in range(2):                              # tentativa inicial + uma repetição
                res = darmoshark_query(dev, wireless)
                if isinstance(res, int):
                    found.setdefault(DARMOSHARK_NAMES[info["product_id"]], (res, False))
                    break
                if res == "asleep":
                    break                                    # mouse dormindo: sem leitura agora
        finally:
            dev.close()
    return found


def darmoshark_diagnose():
    """Linhas para o relatório: o que a interface 0x008C responde ao pedido de bateria."""
    infos = _darmoshark_interfaces()
    if not infos:
        return []
    lines = ["  Darmoshark (Telink 248a): interface de configuração encontrada"]
    for info in infos:
        label = f"PID {info['product_id']:04x} nº {info.get('interface_number')}"
        dev = hid.device()
        try:
            dev.open_path(info["path"])
        except OSError as e:
            lines.append(f"  [--] {label}: não consegui abrir a interface ({e})")
            continue
        try:
            try:
                desc = bytes(dev.get_report_descriptor())
                lines.append(f"  descritor ({len(desc)} bytes): {desc.hex(' ')}")
            except Exception as e:
                lines.append(f"  descritor indisponível: {e}")
            wireless = info["product_id"] in DARMOSHARK_WIRELESS_PIDS
            trace = []
            res = darmoshark_query(dev, wireless, trace=trace)
            lines += trace
            if isinstance(res, int):
                lines.append(f"  [OK] {label}: bateria {res}%")
            elif res == "asleep":
                lines.append(f"  {label}: o receptor respondeu, mas o mouse está dormindo (mexa-o e repita)")
            else:
                lines.append(f"  [--] {label}: sem resposta válida do receptor")
        finally:
            dev.close()
    return lines


