"""Logi Bateria: relatório de compatibilidade (texto e JSON)."""
import json
import os
import platform
import time

import logi_hid as hid

from logi_core import *  # noqa: F401,F403
from logi_hidpp import *
from logi_ble import *
from logi_hyperx import *
from logi_8bitdo import *
from logi_mice import *
from logi_hidstd import *
from logi_extra import *
from logi_gamesir import *
from logi_brands import *


# --------------------------------------------------------------------------
# Relatório de compatibilidade
# --------------------------------------------------------------------------

BRANDS = {0x046D: "Logitech", 0x2DC8: "8BitDo", 0x1532: "Razer", 0x1B1C: "Corsair", 0x1038: "SteelSeries",
          0x0ECB: "JBL",
          0x0951: "HyperX/Kingston", 0x03F0: "HP/HyperX", 0x0B05: "ASUS/ROG",
          0x045E: "Microsoft", 0x054C: "Sony", 0x057E: "Nintendo", 0x258A: "Glorious",
          0x1D57: "Attack Shark", 0x3554: "Compx (ATK/VXE/Lamzu...)", 0x248A: "Compx",
          0x25A7: "Compx (Fantech/Redragon...)", 0x3710: "VXE", 0x046A: "CHERRY",
          0x1115: "ATK", 0x11E4: "ATK", 0x128E: "ATK",
          0x040B: "Weltrend (Havit Fuxi-H3, Redragon, Rexus...)",
          0x3206: "Havit", 0x373B: "Havit/ATK", 0x3537: "GameSir",
          0x0DB0: "MSI", 0x04A5: "ZOWIE", 0x3434: "Keychron",
          0x361D: "Finalmouse", 0x395A: "Scyrox"}


def compat_report():
    lines = []
    add = lines.append
    add(f"Logi Bateria v{APP_VERSION} - relatório de compatibilidade")
    add(time.strftime("Gerado em %d/%m/%Y %H:%M"))
    add(f"Sistema: {platform.platform()} | Python {platform.python_version()}"
        + (" | executável" if FROZEN else ""))

    add("\n== 1) Logitech: mouses e teclados (dongle Unifying/Bolt/Lightspeed ou Bluetooth)")
    found = safe(scan)
    for n, (pct, ch) in found.items():
        pct_txt = "--" if pct is None else f"{pct}%"
        add(f"  [OK] {n}: {pct_txt}" + (" (carregando)" if ch else "")
            + f"  [ícone: {KIND_LABELS[device_kind(n)]}]"
            + (f"  [{PROTOCOL_NOTES[n]}]" if n in PROTOCOL_NOTES else ""))
    if not found:
        add("  nenhum dispositivo Logitech com bateria lida")
    seen = {}
    try:
        for i in hid.enumerate(LOGITECH_VID, 0):
            seen[(i["product_id"], i.get("product_string") or "?")] = True
    except Exception:
        pass
    for (pid, name) in sorted(seen):
        add(f"  visto: {name} (PID {pid:04x})")
    add("  Aparelhos antigos atrás de receptores (HID++ 1.0), posição por posição:")
    for line in safe(hidpp10_diagnose) or []:
        add(line)
    add("  Headsets Logitech G de protocolo Centurion (PRO X 2, PRO X 3, G522):")
    centurion_lines = safe(centurion_diagnose) or []
    for line in centurion_lines or ["  nenhum receptor desses modelos encontrado"]:
        add(line)
    add("  Obs.: dispositivo 'visto' mas sem [OK] está dormindo/desligado, ou usa um")
    add("  protocolo sem suporte (ex.: aparelhos muito antigos, de 27 MHz).")

    add(f"\n== 2) Headset {HEADSET_NAME} (dongle USB)")
    if headset_dongle_present():
        res = safe(headset_once) or None
        add(f"  [OK] {res[0]}%" + (" (carregando)" if res[1] else "") if res
            else "  [--] dongle encontrado, mas o fone não respondeu (ligado?)")
    else:
        add("  dongle não encontrado")

    add("\n== 3) HyperX (família sem fio; protocolos próprios por dongle USB)")
    for line in safe(hyperx_diagnose) or []:
        add(line)

    add("\n== 4) 8BitDo (D-input passivo; Ultimate 2 e Ultimate 3C+ pelos receptores em XInput)")
    for line in safe(bitdo_diagnose) or []:
        add(line)

    add("\n== 5) Mouses de receptor 2.4 GHz (Attack Shark, Compx, Darmoshark)")
    for line in safe(attackshark_diagnose) or []:
        add(line)
    for line in safe(darmoshark_diagnose) or []:
        add(line)

    add("\n== 6) Bluetooth clássico/BLE e QCY (PnP do Windows + GATT somente leitura)")
    for line in safe(bluetooth_diagnose) or []:
        add(line)
    bt = list(dict.fromkeys(safe(bluetooth_all) or []))
    for name, pct in bt:
        add(f"  [OK] {name}: {pct}%" if pct is not None
            else f"  [--] {name}: o Windows não informa a bateria")
    if not bt:
        add("  nenhum dispositivo Bluetooth/BLE presente")

    add("\n== 7) Aparelhos adicionais: JBL, Sony, Nintendo, Razer, Corsair e SteelSeries")
    add("  (implementados sem hardware de teste; somente leitura; podem precisar de ajuste)")
    for line in safe(extra_diagnose) or []:
        add(line)

    add("\n== 8) Controles (Windows.Gaming.Input + XInput)")
    for line in safe(wgi_diagnose) or []:
        add(line)
    xi = safe(scan_xinput)
    for n, (pct, ch) in xi.items():
        approx = " (XInput, 4 níveis aproximados)" if n in APPROX_NAMES and n.startswith("Controle ") else " (WGI, % informado)"
        pct_txt = "--" if pct is None else f"{pct}%"
        add(f"  [OK] {n}: {pct_txt}" + (" (carregando)" if ch else "") + approx)
    if not xi:
        add("  nenhum controle com bateria (com fio não tem bateria)")

    add("\n== 9) Controles GameSir (USB, receptor 2.4 GHz e Bluetooth LE; somente leitura)")
    for line in safe(gamesir_diagnose) or []:
        add(line)
    add("  Obs.: o G8+ sem pareamento BLE (Bluetooth clássico em modo Switch/DS4/Android)")
    add("  não é consultado; pareie por Bluetooth LE ou use o receptor USB/cabo.")
    add("  Nenhum perfil, luz, firmware ou pareamento é alterado.")

    add("\n== 10) Marcas adicionais: Glorious, ASUS/ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox")
    add("  (implementados sem hardware de teste; somente leitura; podem precisar de ajuste)")
    for line in safe(brands_diagnose) or []:
        add(line)

    add("\n== 11) Bateria por campo HID padrão (qualquer marca; somente leitura)")
    for line in safe(hid_battery_diagnose) or []:
        add(line)

    add("\n== 12) Outros dispositivos USB conectados, de marcas conhecidas")
    others = {}
    try:
        for i in hid.enumerate():
            vid = i["vendor_id"]
            if vid in BRANDS and vid != LOGITECH_VID and i.get("product_string"):
                others[(BRANDS[vid], i["product_string"], vid, i["product_id"])] = True
    except Exception:
        pass
    for brand, name, vid, pid in sorted(others):
        if vid == ATTACKSHARK_VID or vid in COMPX_VIDS:
            add(f"  {brand}: {name} (VID {vid:04x} PID {pid:04x}) - mouse; veja a seção 5")
        elif vid in HYPERX_VIDS and pid in HYPERX_KNOWN_PIDS:
            add(f"  {brand}: {name} (VID {vid:04x} PID {pid:04x}) - família HyperX; veja a seção 3")
        elif vid == EIGHTBITDO_VID:
            add(f"  {brand}: {name} (VID {vid:04x} PID {pid:04x}) - controle 8BitDo; veja a seção 4")
        elif vid in EXTRA_PIDS:
            add(f"  {brand}: {name} (VID {vid:04x} PID {pid:04x}) - protocolo próprio; veja a seção 7")
        elif vid == GAMESIR_VID:
            add(f"  {brand}: {name} (VID {vid:04x} PID {pid:04x}) - controle GameSir; veja a seção 9")
        elif vid in BRANDS_OWNED:
            add(f"  {brand}: {name} (VID {vid:04x} PID {pid:04x}) - protocolo próprio; veja a seção 10")
        else:
            add(f"  [--] {brand}: {name} (VID {vid:04x} PID {pid:04x}) - protocolo próprio, sem leitura")
    if not others:
        add("  nenhum")

    add("\n== 13) Receptores de outras marcas (para pedir suporte a um modelo novo)")
    for line in safe(unknown_receivers_diagnose) or []:
        add(line)

    add("\nLegenda: [OK] a bateria é lida e aparece no widget; [--] o dispositivo foi visto,")
    add("mas o app não consegue ler a bateria. Endereços Bluetooth aparecem mascarados.")
    add("Envie este arquivo para pedir suporte. Itens marcados como implementados sem")
    add("hardware de teste podem precisar de ajuste no protocolo.")
    return "\n".join(lines)


def diagnostic_report():
    """Diagnóstico estruturado (JSON): aparelhos, fontes, tempos, protocolo e identidade mascarada."""
    sources = (("Logitech", scan), ("HyperX", scan_hyperx), ("8BitDo", scan_8bitdo),
               ("Extras", scan_extra), ("GameSir", scan_gamesir),
               ("Outras marcas", scan_brands),
               ("Compx", scan_compx), ("Darmoshark", scan_darmoshark),
               ("Centurion", scan_centurion), ("Bluetooth", scan_bluetooth),
               ("Controles", scan_xinput), ("HID padrão", scan_hid_battery))
    results, timings = run_parallel_sources(sources, SOURCE_BUDGET)
    devices, seen = [], set()
    for title, res in results.items():
        for name, (pct, charging) in res.items():
            if name in seen:
                continue
            seen.add(name)
            ident = device_identity(name) or ("", "", "")
            devices.append({
                "name": redact_text(name),
                "percent": pct,
                "charging": bool(charging),
                "approximate": name in APPROX_NAMES,
                "source": title,
                "transport": ident[0],
                "anchor": ident[1],
                "slot": ident[2],
                "kind": device_kind(name),
                "protocol": redact_text(PROTOCOL_NOTES.get(name, "")),
            })
    devices.sort(key=lambda d: d["name"])
    return {
        "app": "Logi Bateria",
        "version": APP_VERSION,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "system": platform.platform(),
        "python": platform.python_version(),
        "executable": bool(FROZEN),
        "devices": devices,
        "sources": [{"name": title, "seconds": round(timings.get(title, 0.0), 2),
                     "devices": len(results.get(title, {}))} for title, _ in sources],
        "notes": "Somente leitura; MACs/seriais mascarados. Itens sem hardware de teste podem precisar de ajuste.",
    }


def compat_report_json(path=None):
    """Grava o diagnóstico em JSON (texto todo passado por redact_text)."""
    data = redact_text(json.dumps(diagnostic_report(), ensure_ascii=False, indent=2))
    path = path or COMPAT_JSON_PATH
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(data + "\n")
    except OSError as e:
        log_error("relatório JSON falhou:", e)
    return data


def open_compat_report():
    text = compat_report()
    try:
        with open(COMPAT_PATH, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        compat_report_json()
        if IS_WIN:
            os.startfile(COMPAT_PATH)
    except OSError as e:
        log_error("relatório de compatibilidade falhou:", e)
    return text

