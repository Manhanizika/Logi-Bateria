"""
Logi Bateria - mostra a bateria dos seus periféricos na barra de tarefas.

Fontes de bateria:
- Mouses/teclados Logitech (dongle ou Bluetooth): HID++ 2.0.
- Headset G325 (dongle 0x0B21): mesmo pedido de bateria que o G HUB envia.
- Qualquer dispositivo Bluetooth cuja bateria o Windows conheça (outras marcas).
- Controles sem fio com XInput (Xbox e compatíveis).
- HyperX Cloud Alpha 2 Wireless e outros headsets/mouses HyperX (leitura nativa).
- 8BitDo (D-input passivo e receptores Ultimate 2 / 3C+).
- Mouses Attack Shark (X3, X11, R1, X6...) pelo receptor 2.4 GHz, e mouses de receptores
  Compx (ATK, VXE, Lamzu...).
- Mouses Darmoshark M3, M3S e N3 (receptor 2.4 GHz ou cabo).
- Qualquer aparelho com campo de bateria HID padrão.
- JBL Quantum, Sony DualSense/DualShock 4, Nintendo Switch, Razer, Corsair e SteelSeries
  (implementado sem hardware de teste; somente leitura).
- Controles GameSir (VID 3537): SAPJoy, FF7A (Nova, Nova Vision, T3XS, Cyclone 3, N3S),
  FFF0 (Cyclone 2, G7 Pro/8K) e Bluetooth LE (Cyclone Pro e G8+ pareado).
- Marcas adicionais (somente leitura): Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron,
  Finalmouse (UltralightX/Starlight X) e Scyrox V12M.

Exibição: widget ao lado da área de notificação (ícone + %), ou um ícone na
bandeja (--tray, ou automático se a barra não for encontrada).
Clique no widget para abrir o menu (dispositivos, avisos, aparência...).

Instalação:  pip install -r requirements.txt

Uso:
    pythonw logi_bateria.py           # widget na barra, sem janela
    pythonw logi_bateria.py --tray    # força o modo bandeja (um ícone)
    python  logi_bateria.py --once    # testa as fontes no terminal
    python  logi_bateria.py --compat  # gera o relatório de compatibilidade (texto + JSON)
    python  logi_bateria.py --json    # imprime o diagnóstico JSON (MACs/seriais mascarados)
    python  logi_bateria.py --trace   # leitura com tempos e bytes crus (como --once)
    python  logi_bateria.py --version # mostra a versão
    python  logi_bateria.py --preview # gera widget_preview.png

Arquivos (em %APPDATA%\\LogiBateria): configuração, erros e relatório.

Código dividido em módulos (v2.7):
    logi_core.py    constantes, estado compartilhado e utilidades
    logi_hid.py     acesso serializado ao hidapi (evita corrida no estado global)
    logi_hidpp.py   Logitech (HID++ 2.0/1.0), G325 e headsets Centurion
    logi_ble.py     Bluetooth/BLE, QCY e controles WGI/XInput
    logi_hyperx.py  aparelhos HyperX
    logi_8bitdo.py  controles 8BitDo
    logi_mice.py    Attack Shark, Compx e Darmoshark
    logi_hidstd.py  campo de bateria HID padrão
    logi_extra.py   JBL, Sony, Nintendo, Razer, Corsair e SteelSeries
    logi_gamesir.py controles GameSir (USB, 2.4 GHz e Bluetooth LE)
    logi_brands.py  Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox
    logi_compat.py  relatório de compatibilidade
    logi_ui.py      configuração, monitor, widget, bandeja e menus
"""

import ctypes
import sys
import time

import logi_core
from logi_core import *  # noqa: F401,F403
from logi_core import (_as_int, _coerce_charge, _coerce_pct, _is_duplicate, _norm,
                       _powershell, _powershell_json)
import logi_hidpp
from logi_hidpp import *  # noqa: F401,F403
from logi_hidpp import _hold_reading
import logi_ble
from logi_ble import *  # noqa: F401,F403
from logi_ble import _parse_ble_payload, _parse_qcy, _bt_groups, _wgi_raw, _wgi_readings, _xinput_slots
import logi_hyperx
from logi_hyperx import *  # noqa: F401,F403
import logi_8bitdo
from logi_8bitdo import *  # noqa: F401,F403
from logi_8bitdo import (_8bitdo_expected_report, _8bitdo_is_bluetooth,
                         _8bitdo_name, _8bitdo_xinput_facing)
import logi_mice
from logi_mice import *  # noqa: F401,F403
import logi_hidstd
from logi_hidstd import *  # noqa: F401,F403
from logi_hidstd import _hid_layout_ok, _hid_scale
import logi_extra
from logi_extra import *  # noqa: F401,F403
import logi_gamesir
from logi_gamesir import *  # noqa: F401,F403
import logi_brands
from logi_brands import *  # noqa: F401,F403
import logi_compat
from logi_compat import *  # noqa: F401,F403
import logi_ui
from logi_ui import *  # noqa: F401,F403


# --------------------------------------------------------------------------
# Início
# --------------------------------------------------------------------------

def _print_source(title, source):
    print(f"\n== {title}")
    t0 = time.perf_counter()
    res = safe(source)
    dt = time.perf_counter() - t0
    for n, (pct, ch) in res.items():
        pct_txt = "--" if pct is None else f"{pct}%"
        print(f"  {n}: {pct_txt}" + (" ⚡" if ch else ""))
    if not res:
        print("  (nenhum)")
    if TRACE:
        print(f"  [trace] {dt:.2f}s")


def main():
    if "--version" in sys.argv:
        print(f"Logi Bateria {APP_VERSION}")
        return

    if "--preview" in sys.argv:
        print("Gerado:", write_preview())
        return

    if "--compat" in sys.argv:
        print(open_compat_report())
        print("\nSalvo em:", COMPAT_PATH)
        print("Diagnóstico JSON em:", COMPAT_JSON_PATH)
        return

    if "--json" in sys.argv:
        print(compat_report_json())
        return

    if ("--once" in sys.argv or TRACE) and "--gui" not in sys.argv:
        for title, source in (("Logitech (HID++)", scan),
                              ("HyperX (todos os perfis conhecidos)", scan_hyperx),
                              ("8BitDo (D-input passivo e receptores Ultimate 2 / 3C+)", scan_8bitdo),
                              ("JBL, Sony, Nintendo, Razer, Corsair e SteelSeries", scan_extra),
                              ("Controles GameSir (SAPJoy, FF7A, FFF0 e Bluetooth LE)", scan_gamesir),
                              ("Outras marcas: Glorious, ASUS/ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox", scan_brands),
                              ("Mouses em receptor Compx (ATK, VXE, Lamzu...)", scan_compx),
                              ("Mouses Darmoshark (M3, M3S, N3)", scan_darmoshark),
                              ("Headsets Logitech G (Centurion)", scan_centurion),
                              ("Bluetooth/BLE e QCY (Windows + GATT)", scan_bluetooth),
                              ("Controles (WGI + XInput)", scan_xinput),
                              ("Campo de bateria HID padrão", scan_hid_battery)):
            _print_source(title, source)
        print("\n== Attack Shark (escuta de 4 s; mexa o mouse)")
        events = attackshark_events(4)
        for model, state, pct, raw in events[:5]:
            print(f"  {attackshark_name(model)}: estado {state}, {pct}%" if model is not None
                  else f"  mensagem não reconhecida: {raw.hex(' ')}")
        if not events:
            print("  (nenhuma mensagem)")
        print(f"\n== {HEADSET_NAME} (pergunta direta ao dongle)")
        res = headset_once()
        print(f"  {res[0]}%" + (" ⚡ (carregando)" if res[1] else "")
              + f"  (cliente {res[2]:#x})" if res else "  sem resposta")
        return

    if already_running():
        return

    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    monitor = Monitor()
    monitor.hotkeys = HotkeyManager({})
    restart_hotkeys(monitor)
    try:
        maybe_show_startup_notice(monitor.config)
    except Exception as e:
        log_error("boas-vindas/novidades falhou:", e)

    def alert_toast(title, message, pct):
        toast(title, message, pct, notify_mode_of(monitor.config))

    try:
        if IS_WIN and "--tray" not in sys.argv:
            try:
                widget = TaskbarWidget(monitor)
                if widget.create():
                    monitor.on_update = widget.notify
                    monitor.on_alert = alert_toast
                    monitor.start()
                    widget.run()
                    return
                log_error("Barra de tarefas/área de notificação não encontrada; usando a bandeja.")
            except Exception as e:
                log_error("Widget falhou; usando a bandeja:", e)

        TrayApp(monitor).run()
    finally:
        if getattr(monitor, "hotkeys", None):
            monitor.hotkeys.stop()
        close_powershell_host()


if __name__ == "__main__":
    main()
