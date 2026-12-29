"""Logi Bateria: configuração, monitor, widget na barra, bandeja e menus."""
import base64
import copy
import ctypes
import gc
import io
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

import logi_hid as hid
import pystray
from PIL import Image, ImageChops, ImageDraw, ImageFont

from logi_core import *  # noqa: F401,F403
from logi_core import _is_duplicate, _norm, _powershell
from logi_hidpp import *
from logi_ble import *
from logi_hyperx import *
from logi_8bitdo import *
from logi_mice import *
from logi_hidstd import *
from logi_extra import *
from logi_gamesir import *
from logi_brands import *
from logi_compat import *


# --------------------------------------------------------------------------
# Configuração (salva em %APPDATA%\LogiBateria)
# --------------------------------------------------------------------------

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
HOTKEY_DEFAULTS = {"refresh": "Ctrl+Alt+B", "compact": "Ctrl+Alt+C"}
HOTKEY_LABELS = {"refresh": "Atualizar agora", "compact": "Modo compacto"}
TOAST_VISIBLE = {"normal": 8, "discreto": 3}     # segundos que o ícone do aviso fica na bandeja
THRESHOLD_PRESETS = (5, 10, 15, 20, 25, 30, 40, 50)
SCALES = (80, 100, 120, 140)
PRESET_COLORS = (("Branco", "#FFFFFF"), ("Preto", "#202020"), ("Cinza", "#9AA0A6"),
                 ("Verde", "#3DDC84"), ("Azul", "#4DA3FF"), ("Laranja", "#FFA040"),
                 ("Roxo", "#B388FF"), ("Vermelho", "#FF5C5C"))
QUIET_DEFAULT_START = 22 * 60       # 22:00
QUIET_DEFAULT_END = 7 * 60          # 07:00
SNOOZE_PRESETS = ((60, "Silenciar por 1 hora"), (8 * 60, "Silenciar por 8 horas"),
                  (None, "Silenciar até amanhã (08:00)"))
SHORT_KIND_LABELS = {"headset": "Fone", "mouse": "Mouse", "keyboard": "Teclado",
                     "gamepad": "Controle", "other": "Outro"}
GITHUB_REPO = "Manhanizika/Logi-Bateria"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
ISSUES_URL = f"https://github.com/{GITHUB_REPO}/issues"
NEW_ISSUE_URL = f"{ISSUES_URL}/new"
MANUAL_URL = f"https://github.com/{GITHUB_REPO}/blob/main/arquivos/LEIA-ME.md"
CHANGELOG_URL = f"https://github.com/{GITHUB_REPO}/blob/main/arquivos/CHANGELOG.md"
UPDATE_TIMEOUT = 8
APPROX_MARK = "≈"
APPROX_HINT = "≈ = percentual aproximado (4 níveis do XInput)."
STALE_HINT = ("Sem resposta recente = o aparelho não respondeu nos últimos 5 min; "
              "não significa desconectado.")
HIDDEN_HINT = ("Oculto ≠ desconectado: o aparelho continua sendo lido e só não aparece no "
               "widget.")


def hex_to_rgb(h):
    if isinstance(h, str) and HEX_RE.match(h):
        return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    return None


def format_hhmm(minutes):
    """Minutos desde 00:00 -> 'HH:MM'."""
    try:
        m = max(0, min(24 * 60 - 1, int(minutes)))
    except (TypeError, ValueError):
        m = 0
    return f"{m // 60:02d}:{m % 60:02d}"


def parse_hhmm(text):
    """'HH:MM' (ou minutos inteiros 0..1439) -> minutos, ou None se inválido."""
    if isinstance(text, bool):
        return None
    if isinstance(text, int):
        return text if 0 <= text <= 24 * 60 - 1 else None
    if not isinstance(text, str):
        return None
    text = text.strip()
    if not re.fullmatch(r"\d{1,2}:\d{2}", text):
        return None
    hh, mm = (int(p) for p in text.split(":"))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return hh * 60 + mm


def tomorrow_morning_ts(now=None, hour=8):
    """Instante de amanhã (data local) na hora informada; usado em 'até amanhã'."""
    now = time.time() if now is None else float(now)
    try:
        import datetime as _dt
        day = _dt.datetime.fromtimestamp(now) + _dt.timedelta(days=1)
        return day.replace(hour=int(hour), minute=0, second=0, microsecond=0).timestamp()
    except (OverflowError, ValueError, OSError):
        return now + 24 * 3600


class Config:
    """Preferências do usuário. Tudo vem no padrão até ser mudado pelo menu."""

    DEFAULTS = {"mute_all": False, "devices": {}, "hidden": [], "names": {},
                "compact": False, "scale": 100, "color_normal": None,
                "color_low": None, "monitor": 0, "icons": {},
                "low_threshold": LOW_BATTERY, "thresholds": {},
                "poll_seconds": POLL_SECONDS, "sort": "icon",
                "device_order": [], "show_eta_widget": True, "animate_charge": True,
                "notify_mode": "normal", "hotkeys": dict(HOTKEY_DEFAULTS),
                "snooze_until": 0, "quiet_enabled": False,
                "quiet_start": QUIET_DEFAULT_START, "quiet_end": QUIET_DEFAULT_END,
                "quiet_keep_low": True, "welcome_seen": False, "seen_version": ""}

    def __init__(self):
        self.data = copy.deepcopy(self.DEFAULTS)
        self.first_run = True
        for path in (CONFIG_PATH, LEGACY_CONFIG_PATH):
            try:
                with open(path, encoding="utf-8") as f:
                    loaded = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(loaded, dict):
                self.first_run = False
                self._merge(loaded)
                break

    def _merge(self, loaded):
        if not isinstance(loaded, dict):
            return
        d = self.data
        d["mute_all"] = bool(loaded.get("mute_all", False))
        if isinstance(loaded.get("devices"), dict):
            d["devices"] = loaded["devices"]
        if isinstance(loaded.get("hidden"), list):
            d["hidden"] = [str(x) for x in loaded["hidden"]]
        if isinstance(loaded.get("names"), dict):
            d["names"] = {str(k): str(v) for k, v in loaded["names"].items()}
        d["compact"] = bool(loaded.get("compact", False))
        d["scale"] = loaded.get("scale") if loaded.get("scale") in SCALES else 100
        for key in ("color_normal", "color_low"):
            v = loaded.get(key)
            d[key] = v if isinstance(v, str) and HEX_RE.match(v) else None
        def valid(v):
            return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 99

        d["low_threshold"] = loaded.get("low_threshold") if valid(loaded.get("low_threshold")) \
            else LOW_BATTERY
        if isinstance(loaded.get("thresholds"), dict):
            d["thresholds"] = {str(k): v for k, v in loaded["thresholds"].items() if valid(v)}
        if isinstance(loaded.get("icons"), dict):
            d["icons"] = {str(k): v for k, v in loaded["icons"].items() if v in KIND_ORDER}
        m = loaded.get("monitor")
        d["monitor"] = m if isinstance(m, int) and not isinstance(m, bool) and m >= 0 else 0
        p = loaded.get("poll_seconds")
        d["poll_seconds"] = p if (isinstance(p, int) and not isinstance(p, bool)
                                  and POLL_MIN <= p <= POLL_MAX) else POLL_SECONDS
        s = loaded.get("sort")
        d["sort"] = s if s in [k for k, _ in SORT_MODES] else "icon"
        mode = loaded.get("notify_mode")
        d["notify_mode"] = mode if mode in [k for k, _ in NOTIFY_MODES] else "normal"
        hot = dict(HOTKEY_DEFAULTS)
        loaded_hot = loaded.get("hotkeys")
        if isinstance(loaded_hot, dict):
            for action in HOTKEY_DEFAULTS:
                if action in loaded_hot:
                    text = loaded_hot[action]
                    hot[action] = text if (isinstance(text, str) and parse_hotkey(text)) else None
        d["hotkeys"] = hot
        order = loaded.get("device_order")
        if isinstance(order, list):
            clean, seen = [], set()
            for item in order:
                if isinstance(item, str) and item not in seen:
                    seen.add(item)
                    clean.append(item)
            d["device_order"] = clean
        d["show_eta_widget"] = bool(loaded.get("show_eta_widget", True))
        d["animate_charge"] = bool(loaded.get("animate_charge", True))
        su = loaded.get("snooze_until")
        if isinstance(su, (int, float)) and not isinstance(su, bool) and su >= 0:
            d["snooze_until"] = su
        for key, default in (("quiet_start", QUIET_DEFAULT_START),
                             ("quiet_end", QUIET_DEFAULT_END)):
            parsed = parse_hhmm(loaded.get(key, default))
            d[key] = parsed if parsed is not None else default
        d["quiet_enabled"] = bool(loaded.get("quiet_enabled", False))
        d["quiet_keep_low"] = bool(loaded.get("quiet_keep_low", True))
        # Preferências antigas (sem a chave) já passaram pelas boas-vindas.
        d["welcome_seen"] = bool(loaded.get("welcome_seen", True))
        seen = loaded.get("seen_version")
        d["seen_version"] = seen.strip() if isinstance(seen, str) and parse_version(seen) else ""

    def save(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except OSError as e:
            log_error("não consegui gravar a configuração:", e)

    def mark_welcome_shown(self, dont_show_again=True, version=APP_VERSION):
        """Fecha as boas-vindas: guarda a escolha e marca a versão atual como vista."""
        if dont_show_again:
            self.data["welcome_seen"] = True
        seen = self.data.get("seen_version") or ""
        if not parse_version(seen) or is_newer_version(version, seen):
            self.data["seen_version"] = version
        self.save()

    def mark_version_seen(self, version=APP_VERSION):
        """Marca a versão cujas novidades já foram mostradas."""
        self.data["seen_version"] = str(version)
        self.save()

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def reset_look(self):
        for key in ("compact", "scale", "color_normal", "color_low", "monitor",
                    "show_eta_widget", "animate_charge", "device_order", "sort"):
            self.data[key] = copy.deepcopy(self.DEFAULTS[key])
        self.save()

    # avisos por dispositivo ("baixa" e "carregada"; ligados por padrão)
    def enabled_raw(self, name, kind):
        entry = self.data["devices"].get(name)
        return bool(entry.get(kind, True)) if isinstance(entry, dict) else True

    def enabled(self, name, kind):
        return not self.data["mute_all"] and self.enabled_raw(name, kind)

    def toggle(self, name, kind):
        entry = self.data["devices"].get(name)
        if not isinstance(entry, dict):
            entry = self.data["devices"][name] = {}
        entry[kind] = not self.enabled_raw(name, kind)
        self.save()

    # ocultar / renomear
    def is_hidden(self, name):
        return name in self.data["hidden"]

    def toggle_hidden(self, name):
        if self.is_hidden(name):
            self.data["hidden"].remove(name)
        else:
            self.data["hidden"].append(name)
        self.save()

    def display_name(self, name):
        return self.data["names"].get(name) or name

    def set_icon(self, name, kind):
        """kind: um tipo de KIND_ORDER, ou None para voltar ao automático."""
        if kind in KIND_ORDER:
            self.data["icons"][name] = kind
        else:
            self.data["icons"].pop(name, None)
        self.save()

    # limite de aviso "carregar o aparelho" (geral e por aparelho)
    def threshold(self, name):
        return self.data["thresholds"].get(name, self.data["low_threshold"])

    def set_threshold(self, name, value):
        """value: 1..99, ou None para voltar ao limite geral. name=None muda o limite geral."""
        ok = value is not None and 1 <= value <= 99
        if name is None:
            if ok:
                self.data["low_threshold"] = value
        elif value is None:
            self.data["thresholds"].pop(name, None)
        elif ok:
            self.data["thresholds"][name] = value
        self.save()

    def set_name(self, name, text):
        text = (text or "").strip()
        if text:
            self.data["names"][name] = text
        else:
            self.data["names"].pop(name, None)
        self.save()

    # silêncio temporário / horário silencioso
    def is_snoozed(self, now=None):
        now = time.time() if now is None else now
        try:
            until = float(self.data.get("snooze_until", 0) or 0)
        except (TypeError, ValueError):
            until = 0.0
        return until > now

    def snooze_until(self, until):
        self.data["snooze_until"] = float(until)
        self.save()

    def snooze(self, minutes=60, now=None):
        now = time.time() if now is None else float(now)
        self.snooze_until(now + float(minutes) * 60.0)

    def clear_snooze(self):
        self.data["snooze_until"] = 0
        self.save()

    def snooze_until_tomorrow(self, now=None):
        self.snooze_until(tomorrow_morning_ts(now))

    # ordem manual
    def move_device(self, name, names, delta):
        """Move o aparelho na ordem manual, ativando o modo manual."""
        names = [str(n) for n in names]
        if name not in names:
            return False
        order = [n for n in self.data.get("device_order", [])
                 if isinstance(n, str) and n in names]
        order += [n for n in names if n not in order]
        i = order.index(name)
        j = i + int(delta)
        if not (0 <= j < len(order)) or i == j:
            return False
        order[i], order[j] = order[j], order[i]
        self.data["device_order"] = order
        self.data["sort"] = "manual"
        self.save()
        return True


def apply_device_rename(cfg, name, text):
    """Aplica o nome exibido; vazio ou igual ao original volta ao nome original."""
    clean = (text or "").strip()
    if not clean or clean == str(name):
        cfg.set_name(name, "")
    else:
        cfg.set_name(name, clean)
    return cfg.display_name(name)


def device_settings_info(name, r, now=None, hidden=False, approx=None, original=False):
    """Linhas de informação de um aparelho na página Dispositivos."""
    now = time.time() if now is None else float(now)
    approx = (name in APPROX_NAMES) if approx is None else bool(approx)
    info = []
    if approx:
        info.append(f"Percentual aproximado ({APPROX_MARK})")
    if original:
        info.append(f"Nome original: {name}")
    if hidden:
        info.append("Oculto do widget ≠ desconectado")
    if r is not None:
        try:
            when = time.strftime("%H:%M", time.localtime(r.seen))
        except Exception:
            when = "?"
        mark = APPROX_MARK if approx else ""
        pct_txt = "--" if r.pct is None else f"{mark}{r.pct}%"
        if getattr(r, "charging", False):
            pct_txt += " ⚡"
        info.append(f"Última leitura: {pct_txt} às {when}")
        try:
            stale = (now - r.seen) > STALE_AFTER
        except Exception:
            stale = False
        if stale:
            info.append("Sem resposta recente (não significa desconectado)")
    else:
        info.append("Sem leitura recente")
    return info


def notify_monitor_update(m):
    """Chama m.on_update (se existir) para redesenhar o widget após uma ação."""
    cb = getattr(m, "on_update", None)
    if cb:
        try:
            cb()
        except Exception as e:
            log_error("atualizar após ação falhou:", e)


# --------------------------------------------------------------------------
# Verificação de atualizações (somente sob demanda, sem checagem em segundo plano)
# --------------------------------------------------------------------------

SHA256_RE = re.compile(r"(?i)sha-?256[^0-9a-f]{0,40}([0-9a-f]{64})")


def parse_version(text):
    """'v2.16' / '2.16.0.0' -> tupla de inteiros (vazia se inválido)."""
    if not isinstance(text, str):
        return ()
    nums = re.findall(r"\d+", text.strip())
    if not nums:
        return ()
    return tuple(int(x) for x in nums[:4])


def is_newer_version(candidate, current=APP_VERSION):
    """True se `candidate` for uma versão mais nova que `current`."""
    a, b = parse_version(candidate), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    a += (0,) * (n - len(a))
    b += (0,) * (n - len(b))
    return a > b


def extract_release_info(payload, current=APP_VERSION):
    """Extrai versão, link, notas e SHA-256 de uma resposta da API do GitHub."""
    if not isinstance(payload, dict):
        payload = {}
    tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
    version = tag[1:] if tag[:1] in ("v", "V") else tag
    url = str(payload.get("html_url") or "").strip()
    if not url and tag:
        url = f"https://github.com/{GITHUB_REPO}/releases/tag/{tag}"
    url = url or RELEASES_URL
    notes = str(payload.get("body") or "")
    exe_sha = rar_sha = None
    names = []
    assets = payload.get("assets")
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name") or "")
            names.append(name)
            digest = str(asset.get("digest") or asset.get("sha256") or "").strip()
            sha = None
            if digest.lower().startswith("sha256:"):
                sha = digest.split(":", 1)[1].strip().lower()
            elif re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                sha = digest.lower()
            if not sha:
                continue
            low = name.lower()
            if low.endswith(".exe") and exe_sha is None:
                exe_sha = sha
            elif low.endswith(".rar") and rar_sha is None:
                rar_sha = sha
    if not exe_sha or not rar_sha:
        found = [m.group(1).lower() for m in SHA256_RE.finditer(notes)]
        if not found:
            found = [m.group(1).lower() for m in SHA256_RE.finditer(
                str(payload.get("body") or ""))]
        if not exe_sha and found:
            exe_sha = found[0]
        if not rar_sha and len(found) > 1:
            rar_sha = found[1]
    return {
        "tag": tag,
        "version": version or tag,
        "url": url,
        "notes": notes,
        "assets": names,
        "exe_sha256": exe_sha,
        "rar_sha256": rar_sha,
        "sha256": exe_sha or rar_sha,
        "current": current,
        "newer": is_newer_version(tag or version, current),
    }


def update_sha256_text(info):
    """Linhas de SHA-256 para exibir/copiar (vazio se a release não informou)."""
    info = info if isinstance(info, dict) else {}
    exe_sha = info.get("exe_sha256") or info.get("sha256")
    rar_sha = info.get("rar_sha256")
    lines = []
    if exe_sha:
        lines.append(f"LogiBateria.exe SHA-256: {exe_sha}")
    if rar_sha:
        lines.append(f"LogiBateria.rar SHA-256: {rar_sha}")
    return "\n".join(lines)


def format_update_message(info, now=None):
    """Texto exibido ao usuário após 'Verificar atualizações...'."""
    info = info if isinstance(info, dict) else {}
    when = time.strftime("%H:%M", time.localtime(time.time() if now is None else float(now)))
    if not info.get("ok", False):
        detail = info.get("error") or "falha desconhecida"
        return (f"Não foi possível verificar atualizações agora (tentativa manual às {when}).\n"
                f"Detalhe: {detail}\n"
                f"Página de versões: {info.get('url') or RELEASES_URL}\n\n"
                "A consulta é feita somente quando você clica; nada é verificado em "
                "segundo plano nem enviado pelo Logi Bateria.")
    current = info.get("current") or APP_VERSION
    latest = info.get("version") or info.get("tag") or "?"
    if info.get("newer"):
        head = (f"Atualização disponível: versão {latest} (você tem {current}) — "
                f"verificado manualmente agora às {when}.")
    else:
        head = (f"Você está na versão mais recente ({current}) — "
                f"verificado manualmente agora às {when}.")
    lines = [head, f"Página da versão: {info.get('url') or RELEASES_URL}"]
    shas = update_sha256_text(info)
    if shas:
        lines.append(shas)
    else:
        lines.append("SHA-256: a release não informou o hash dos arquivos.")
    notes = (info.get("notes") or "").strip()
    if notes:
        if len(notes) > 700:
            notes = notes[:697].rstrip() + "..."
        lines.extend(["", "Novidades:", notes])
    lines.extend(["", "A consulta é feita somente agora, ao clicar; nada é verificado em "
                      "segundo plano nem enviado pelo Logi Bateria."])
    return "\n".join(lines)


def fetch_latest_release(current=APP_VERSION, opener=None, timeout=UPDATE_TIMEOUT):
    """Consulta a última release no GitHub (uso manual). Nunca levanta exceção."""
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(
        LATEST_RELEASE_API,
        headers={"User-Agent": f"LogiBateria/{current}",
                 "Accept": "application/vnd.github+json"})
    try:
        with opener(req, timeout=timeout) as resp:
            raw = resp.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        payload = json.loads(raw)
        info = extract_release_info(payload, current)
        info["ok"] = True
        return info
    except Exception as e:
        log_error("verificar atualizações falhou:", e)
        return {"ok": False, "error": str(e), "current": current, "url": RELEASES_URL}


_UPDATE_LOCK = threading.Lock()
_UPDATE_RUNNING = False


def check_updates_async(on_done=None):
    """Verifica atualizações em segundo plano só depois de um clique manual."""
    global _UPDATE_RUNNING
    with _UPDATE_LOCK:
        if _UPDATE_RUNNING:
            return False
        _UPDATE_RUNNING = True

    def run():
        global _UPDATE_RUNNING
        info = None
        try:
            info = fetch_latest_release()
            if on_done:
                on_done(info)
            else:
                show_message(format_update_message(info), "Verificar atualizações")
        except Exception as e:
            log_error("verificar atualizações (aviso) falhou:", e)
            if on_done:
                try:
                    on_done({"ok": False, "error": str(e), "current": APP_VERSION,
                             "url": RELEASES_URL})
                except Exception:
                    pass
        finally:
            with _UPDATE_LOCK:
                _UPDATE_RUNNING = False

    threading.Thread(target=run, daemon=True, name="verificar-atualizacoes").start()
    return True


# --------------------------------------------------------------------------
# Links, documentos, notas da versão, boas-vindas e ajuda
# --------------------------------------------------------------------------

def open_url(url):
    """Abre uma URL no navegador padrão (somente por ação manual)."""
    if not isinstance(url, str) or not url.strip():
        return False
    url = url.strip()
    try:
        if webbrowser.open(url, new=2):
            return True
    except Exception as e:
        log_error("abrir URL no navegador falhou:", e)
    try:
        if IS_WIN:
            os.startfile(url)
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", url])
            return True
    except Exception as e:
        log_error("abrir URL falhou:", e)
    return False


def _doc_candidates(name):
    dirs = []
    if FROZEN:
        try:
            exe_dir = os.path.dirname(os.path.abspath(sys.executable))
            dirs.extend([exe_dir, os.path.dirname(exe_dir)])
        except Exception:
            pass
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(meipass)
    dirs.extend([SCRIPT_DIR, os.path.dirname(SCRIPT_DIR), APP_DIR])
    out = []
    base_name = os.path.basename(str(name))
    for d in dirs:
        if not d:
            continue
        p = os.path.join(d, base_name)
        if p not in out:
            out.append(p)
    return out


def doc_path(name):
    """Caminho de um documento (LEIA-ME.md, CHANGELOG.md) ao lado do app, ou None."""
    for p in _doc_candidates(name):
        try:
            if os.path.isfile(p):
                return p
        except OSError:
            continue
    return None


def open_local_document(name, fallback_url=None):
    """Abre um documento local; se não existir, abre o link de fallback no navegador."""
    path = doc_path(name)
    if path:
        try:
            if IS_WIN:
                os.startfile(path)
                return path
            if open_url("file://" + path.replace("\\", "/")):
                return path
        except Exception as e:
            log_error("abrir documento falhou:", e)
    if fallback_url:
        open_url(fallback_url)
    return None


def open_manual():
    """Abre o LEIA-ME.md local (ou o manual no GitHub se o arquivo não existir)."""
    return open_local_document("LEIA-ME.md", MANUAL_URL)


def open_changelog():
    """Abre o CHANGELOG.md local (ou o changelog no GitHub se o arquivo não existir)."""
    return open_local_document("CHANGELOG.md", CHANGELOG_URL)


RELEASE_NOTES = {
    "2.20": (
        "Novos leitores somente leitura: HyperX Cloud Alpha Wireless, HyperX Cloud "
        "Flight Wireless, HyperX Pulsefire Dart (0951:16e1) e Logitech G435 "
        "LIGHTSPEED (receptor Realtek 046d:0acb).\n\n"
        "O G435 usa o modo bootloader do receptor no máximo uma vez a cada 15 "
        "minutos, sai do modo remoto e do bootloader mesmo em falha e mostra a "
        "porcentagem aproximada pela tensão. O Pulsefire Dart mantém o último "
        "nível por até 5 minutos quando o dongle não responde. O Cloud Flight "
        "calcula a porcentagem pela tensão e o Cloud Alpha Wireless só aceita "
        "nível entre 0 e 100%.\n\n"
        "Também ficam registradas as confirmações em aparelho real do Logitech "
        "G533 e do Warvank X8 via Bluetooth. O relatório de compatibilidade "
        "continua com 13 seções e aceita leituras sem percentual (--).\n\n"
        "Implementado a partir de protocolos públicos e validado com simulações; "
        "os novos aparelhos ainda não foram testados em hardware real. Nenhum "
        "perfil, firmware ou pareamento é alterado."
    ),
    "2.19": (
        "Novas marcas com leitura própria, somente leitura: Glorious, ASUS ROG/TUF, "
        "MSI, ZOWIE, Keychron, Finalmouse (UltralightX e Starlight X) e Scyrox V12M.\n\n"
        "A nova fonte “Outras marcas” aparece no Monitor e no --once. O relatório de "
        "compatibilidade ganhou a seção 10 (Marcas adicionais); HID padrão foi para a "
        "seção 11, outros dispositivos USB para a 12 e receptores de outras marcas "
        "para a 13 (agora 13 seções).\n\n"
        "Implementado a partir de protocolos públicos e validado com simulações, sem "
        "hardware real de teste. Nenhum perfil, firmware ou pareamento é alterado."
    ),
    "2.18": (
        "Controles GameSir (VID 3537): nova leitura própria, somente leitura, por USB, "
        "receptor 2.4 GHz e Bluetooth LE pareado.\n\n"
        "Modelos atendidos: SAPJoy (Tarantula Pro, NovaPro/Super Nova, T4NPro), família "
        "FF7A (Nova, Nova Vision, T3XS, Cyclone 3 e N3S), FFF0 (Cyclone 2, G7 Pro e G7 Pro "
        "8K) e BLE (Cyclone Pro e G8+ pareado). O G8+ sem pareamento BLE não é lido; use "
        "o cabo ou o receptor USB.\n\n"
        "Enquanto o controle só informa “carregando” sem percentual, o programa mantém o "
        "último valor conhecido; se nunca houve leitura, aparece “--”. O relatório de "
        "compatibilidade ganhou a seção 9 (Controles GameSir) e agora tem 12 seções.\n\n"
        "Implementado a partir de protocolos públicos e testado com simulações, sem "
        "alterar perfis, luzes, firmware ou pareamento."
    ),
    "2.17": (
        "Boas-vindas na primeira execução, com os três pontos principais (clique esquerdo "
        "abre o painel de status, clique direito abre o menu completo e nada é enviado pela "
        "internet) e a opção “Não mostrar novamente”.\n\n"
        "Novidades desta versão: ao abrir depois de atualizar, uma janela mostra o que mudou "
        "e guarda a última versão vista; o botão “Abrir changelog” mostra o histórico completo.\n\n"
        "Ajuda em todo lugar: item “Ajuda / Manual...” no menu e nas Configurações, atalho F1 "
        "nas janelas do programa e uma janela de ajuda com botão para abrir o LEIA-ME.md.\n\n"
        "Sobre: link da release clicável, botão “Copiar SHA-256” e feedback com o horário da "
        "verificação manual (“Você está na versão mais recente — verificado manualmente agora "
        "às HH:MM”).\n\n"
        "Assistente de compatibilidade: botões “Copiar relatório” e “Abrir issue no GitHub” "
        "(a issue abre com a versão e o sistema preenchidos; nada é enviado automaticamente).\n\n"
        "Linguagem visual: o indicador ≈ de percentual aproximado aparece no painel, nas "
        "Configurações e no tooltip; “Sem resposta recente” e “Oculto ≠ desconectado” "
        "ganharam explicações claras."
    ),
}


def _extract_changelog_section(text, version):
    parsed = parse_version(version)
    want = f"{parsed[0]}.{parsed[1]}" if len(parsed) >= 2 else str(version or "").strip()
    if not want:
        return ""
    pattern = re.compile(r"^##\s+v?" + re.escape(want) + r"(?![\d.])", re.IGNORECASE)
    out, inside = [], False
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            if inside:
                break
            if pattern.match(stripped):
                inside = True
            continue
        if inside:
            out.append(line.rstrip())
    return "\n".join(out).strip()


def version_notes(version=APP_VERSION):
    """Notas da versão no CHANGELOG.md local (ou resumo embutido, se faltar)."""
    path = doc_path("CHANGELOG.md")
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                section = _extract_changelog_section(f.read(), version)
            if section:
                return section
        except OSError as e:
            log_error("ler changelog falhou:", e)
    parsed = parse_version(version)
    key = f"{parsed[0]}.{parsed[1]}" if len(parsed) >= 2 else str(version)
    text = (RELEASE_NOTES.get(key) or RELEASE_NOTES.get(str(version)) or "").strip()
    return text or f"Consulte o changelog para ver o que mudou na versão {version}."


def markdown_to_text(text):
    """Converte o Markdown simples do changelog em texto legível para a janela Tk."""
    out = []
    for raw in str(text or "").splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            out.append("")
            continue
        if stripped.startswith("### "):
            out.append("▸ " + stripped[4:].strip())
        elif stripped.startswith("## "):
            out.append(stripped[3:].strip())
        else:
            out.append(re.sub(r"^(\s*)[-*]\s+", r"\1• ", line))
    return "\n".join(out).replace("**", "").replace("`", "").strip()


WELCOME_POINTS = (
    ("Clique esquerdo no widget",
     "Abre o painel de status com cada aparelho: ícone, porcentagem, tempo estimado, "
     "última leitura e ações rápidas (Testar leitura, Ocultar e Renomear...)."),
    ("Clique direito no widget",
     "Abre o menu completo: Configurações..., Dispositivos, Avisos, Aparência, "
     "Preferências, Ajuda / Manual... e mais."),
    ("Nada é enviado pela internet",
     "O Logi Bateria só lê a bateria dos aparelhos. Não há conta, telemetria nem "
     "checagem automática; consultas externas (atualizações e issues) só acontecem "
     "quando você clica."),
)

HELP_SECTIONS = (
    ("Como usar",
     "Clique esquerdo no widget abre o painel de status; clique direito abre o menu "
     "completo. As Configurações... ficam no topo do menu."),
    ("Tempos estimados e ≈",
     "Quando um aparelho carrega ou usa bateria, o menu e o tooltip mostram uma estimativa "
     "(ex.: ≈35 min restantes). O sinal ≈ também aparece quando o percentual é aproximado "
     "(controles XInput têm 4 níveis: 25, 50, 75 e 100%)."),
    ("Sem resposta recente",
     "Quando o aparelho não responde há mais de 5 minutos, o painel, o tooltip e as "
     "Configurações avisam “Sem resposta recente” e mantêm a última leitura conhecida. "
     "Isso não significa que ele desconectou: o aparelho pode estar dormindo."),
    ("Controles GameSir",
     "Controles GameSir (VID 3537) são lidos por USB, receptor 2.4 GHz e Bluetooth LE "
     "pareado, só para a bateria. O G8+ sem pareamento BLE não é consultado (use cabo ou "
     "receptor). O relatório de compatibilidade mostra as tentativas na seção 9."),
    ("Outras marcas",
     "Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox têm leitura "
     "própria, somente leitura, na fonte “Outras marcas”. O relatório de "
     "compatibilidade mostra as tentativas na seção 10."),
    ("Oculto ≠ desconectado",
     "Ocultar do widget (no painel, no menu ou em Configurações → Dispositivos) só esconde "
     "o cartão do widget; o aparelho continua sendo lido e pode voltar a aparecer a "
     "qualquer momento."),
    ("Privacidade",
     "O Logi Bateria só lê a bateria dos aparelhos: não pareia, não muda configurações e "
     "não envia telemetria. Consultas externas (Verificar atualizações... e Abrir issue no "
     "GitHub) só acontecem por clique manual; nada do usuário é enviado automaticamente."),
    ("Atalhos",
     "F1 abre esta ajuda nas janelas do programa; Esc fecha. Atalhos globais opcionais "
     "(Ctrl+Alt+B e Ctrl+Alt+C) podem ser trocados em Configurações → Atalhos."),
)


def help_sections():
    """Seções da janela de ajuda (lista de (título, texto))."""
    return list(HELP_SECTIONS)


def welcome_pending(cfg):
    data = cfg.data if hasattr(cfg, "data") else (cfg or {})
    return not bool(data.get("welcome_seen", False))


def version_news_pending(cfg, current=APP_VERSION):
    data = cfg.data if hasattr(cfg, "data") else (cfg or {})
    seen = data.get("seen_version") or ""
    if not parse_version(seen):
        return True
    return is_newer_version(current, seen)


def startup_notice(cfg, current=APP_VERSION):
    """'welcome' na primeira execução, 'news' após atualizar, ou None."""
    if welcome_pending(cfg):
        return "welcome"
    if version_news_pending(cfg, current):
        return "news"
    return None


def build_issue_url(version=APP_VERSION, system=None):
    """URL de nova issue com versão e sistema preenchidos (nada é enviado sozinho)."""
    system = system or platform.platform()
    title = f"Aparelho não aparece no Logi Bateria (v{version})"
    body = (
        "### Aparelho\n"
        "- Modelo:\n"
        "- Como está conectado (receptor, cabo ou Bluetooth):\n\n"
        "### O que acontece\n"
        "\n\n"
        "### Relatório\n"
        "Anexe o arquivo `compatibilidade.txt` ou cole o conteúdo do botão "
        "**Copiar relatório** do assistente (MACs e seriais já vão mascarados).\n\n"
        "---\n"
        f"Logi Bateria {version}\n"
        f"Sistema: {system}\n"
    )
    return NEW_ISSUE_URL + "?" + urllib.parse.urlencode({"title": title, "body": body})


ASSISTANT_BUTTONS = ("Copiar relatório", "Abrir issue no GitHub")


def assistant_report_text(path=None):
    """Texto do relatório de compatibilidade para copiar (arquivo salvo ou gera agora)."""
    p = path or COMPAT_PATH
    try:
        with open(p, encoding="utf-8") as f:
            text = f.read()
        if text.strip():
            return text
    except OSError:
        pass
    try:
        return compat_report()
    except Exception as e:
        log_error("gerar relatório para copiar falhou:", e)
        return ""


def release_page_url(info=None):
    """URL da página da release (a última verificada ou a página 'latest')."""
    info = info if isinstance(info, dict) else {}
    return str(info.get("url") or RELEASES_URL)


def copy_to_clipboard(widget, text):
    """Copia texto para a área de transferência do Windows/Tk; True se copiou."""
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    try:
        widget.clipboard_clear()
        widget.clipboard_append(text)
        widget.update_idletasks()
        return True
    except Exception as e:
        log_error("copiar para a área de transferência falhou:", e)
        return False


_WINDOW_LOCKS = {}
_WINDOWS_OPEN = set()


def _open_tk_window(name, builder):
    """Abre uma janela Tk em thread própria, no máximo uma por nome."""
    lock = _WINDOW_LOCKS.setdefault(name, threading.Lock())
    with lock:
        if name in _WINDOWS_OPEN:
            return False
        _WINDOWS_OPEN.add(name)

    def run():
        root = None
        try:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            root = tk.Tk()
            pal = settings_palette(apps_are_dark())
            try:
                dpi = root.winfo_fpixels("1i")
                scale = max(1.0, dpi / 96.0)
                root.tk.call("tk", "scaling", dpi / 72.0)
            except Exception:
                scale = 1.0
            families = set(tkfont.families(root))
            family = "Segoe UI" if "Segoe UI" in families else "TkDefaultFont"

            def px(n):
                return max(1, int(round(n * scale)))

            def font(size, weight="normal"):
                return (family, size, weight) if weight != "normal" else (family, size)

            builder(root, pal, px, font)
            root.mainloop()
            root = None
            gc.collect()
        except Exception as e:
            log_error(f"janela {name} falhou:", e)
        finally:
            with lock:
                _WINDOWS_OPEN.discard(name)

    threading.Thread(target=run, daemon=True, name=f"janela-{name}").start()
    return True


def _dialog_button(parent, pal, px, font, text, command, primary=False):
    return tk.Button(
        parent, text=text, command=command,
        font=font(9, "bold" if primary else "normal"),
        bg=pal["accent"] if primary else pal["btn"],
        fg=pal["accent_text"] if primary else pal["text"],
        activebackground=pal["accent_hover"] if primary else pal["hover"],
        activeforeground=pal["accent_text"] if primary else pal["text"],
        disabledforeground=pal["muted"], relief="flat", bd=0,
        highlightthickness=1, highlightbackground=pal["border"],
        highlightcolor=pal["accent"], padx=px(14), pady=px(6), cursor="hand2")


def _readonly_text(parent, pal, px, font, text, height=12):
    box = tk.Frame(parent, bg=pal["card"], highlightbackground=pal["border"],
                   highlightthickness=1)
    txt = tk.Text(box, height=height, wrap="word", bg=pal["card"], fg=pal["text"],
                  font=font(9), relief="flat", bd=0, padx=px(10), pady=px(8),
                  insertwidth=0, highlightthickness=0, cursor="arrow")
    bar = tk.Scrollbar(box, command=txt.yview)
    txt.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    txt.pack(side="left", fill="both", expand=True)
    txt.insert("1.0", text)
    txt.configure(state="disabled")
    return box, txt


def welcome_message():
    """Texto resumido dos três pontos mostrados nas boas-vindas."""
    return "\n\n".join(f"{title}: {body}" for title, body in WELCOME_POINTS)


def help_window_text():
    """Texto da janela de ajuda (seções em português)."""
    return "\n\n".join(f"■ {title}\n{body}" for title, body in HELP_SECTIONS)


def open_welcome_window(cfg):
    """Tela de boas-vindas da primeira execução (Tk em thread própria)."""
    def build(root, pal, px, font):
        root.title("Bem-vindo ao Logi Bateria")
        root.configure(bg=pal["bg"])
        w, h = px(520), px(470)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        root.minsize(px(420), px(380))
        card = tk.Frame(root, bg=pal["card"], highlightbackground=pal["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True, padx=px(18), pady=(px(18), px(10)))
        tk.Label(card, text="Bem-vindo ao Logi Bateria", bg=pal["card"], fg=pal["text"],
                 font=font(15, "bold"), anchor="w").pack(fill="x", padx=px(18),
                                                         pady=(px(16), 0))
        tk.Label(card, text="Três pontos para começar:", bg=pal["card"], fg=pal["muted"],
                 font=font(9), anchor="w").pack(fill="x", padx=px(18), pady=(px(2), px(10)))
        for i, (title, body) in enumerate(WELCOME_POINTS, 1):
            row = tk.Frame(card, bg=pal["card"])
            row.pack(fill="x", padx=px(18), pady=(0, px(10)))
            tk.Label(row, text=str(i), bg=pal["accent"], fg=pal["accent_text"],
                     font=font(9, "bold"), width=2).pack(side="left", anchor="n")
            col = tk.Frame(row, bg=pal["card"])
            col.pack(side="left", fill="x", expand=True, padx=(px(10), 0))
            tk.Label(col, text=title, bg=pal["card"], fg=pal["text"],
                     font=font(9, "bold"), anchor="w").pack(fill="x")
            lbl = tk.Label(col, text=body, bg=pal["card"], fg=pal["muted"], font=font(8),
                           anchor="w", justify="left", wraplength=px(400))
            lbl.pack(fill="x")

            def _wrap(e, l=lbl):
                try:
                    l.configure(wraplength=max(px(160), e.width - px(2)))
                except Exception:
                    pass

            col.bind("<Configure>", _wrap)
        dont = tk.BooleanVar(value=True)
        tk.Checkbutton(card, text="Não mostrar novamente", variable=dont, bg=pal["card"],
                       fg=pal["text"], activebackground=pal["card"],
                       activeforeground=pal["text"], selectcolor=pal["input_bg"],
                       font=font(9), anchor="w", highlightthickness=0, bd=0).pack(
            fill="x", padx=px(18))
        bar = tk.Frame(root, bg=pal["bg"])
        bar.pack(fill="x", padx=px(18), pady=(0, px(14)))

        def close():
            try:
                cfg.mark_welcome_shown(bool(dont.get()), APP_VERSION)
            except Exception as e:
                log_error("salvar boas-vindas falhou:", e)
            try:
                root.destroy()
            except Exception:
                pass

        _dialog_button(bar, pal, px, font, "Fechar", close, primary=True).pack(side="right")
        _dialog_button(bar, pal, px, font, "Abrir manual", open_manual).pack(
            side="right", padx=(0, px(8)))
        _dialog_button(bar, pal, px, font, "Ajuda (F1)", open_help).pack(side="left")
        root.protocol("WM_DELETE_WINDOW", close)
        root.bind("<Escape>", lambda e: close())
        root.bind("<F1>", lambda e: open_help())

    return _open_tk_window("boas-vindas", build)


def open_news_window(cfg, version=APP_VERSION):
    """Janela 'Novidades desta versão' exibida uma vez após atualizar."""
    def build(root, pal, px, font):
        root.title(f"Novidades do Logi Bateria {version}")
        root.configure(bg=pal["bg"])
        w, h = px(600), px(500)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        root.minsize(px(440), px(380))
        card = tk.Frame(root, bg=pal["card"], highlightbackground=pal["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True, padx=px(18), pady=(px(18), px(10)))
        tk.Label(card, text="Novidades desta versão", bg=pal["card"], fg=pal["text"],
                 font=font(14, "bold"), anchor="w").pack(fill="x", padx=px(18),
                                                         pady=(px(14), 0))
        tk.Label(card, text=f"Logi Bateria {version} — o que mudou desde a última versão vista:",
                 bg=pal["card"], fg=pal["muted"], font=font(9), anchor="w",
                 justify="left", wraplength=px(480)).pack(fill="x", padx=px(18),
                                                           pady=(px(2), px(10)))
        box, _txt = _readonly_text(card, pal, px, font,
                                   markdown_to_text(version_notes(version)), height=14)
        box.pack(fill="both", expand=True, padx=px(18), pady=(0, px(10)))
        bar = tk.Frame(root, bg=pal["bg"])
        bar.pack(fill="x", padx=px(18), pady=(0, px(14)))

        def close():
            try:
                cfg.mark_version_seen(version)
            except Exception as e:
                log_error("salvar versão vista falhou:", e)
            try:
                root.destroy()
            except Exception:
                pass

        _dialog_button(bar, pal, px, font, "Fechar", close, primary=True).pack(side="right")
        _dialog_button(bar, pal, px, font, "Abrir changelog", open_changelog).pack(
            side="right", padx=(0, px(8)))
        _dialog_button(bar, pal, px, font, "Abrir manual", open_manual).pack(
            side="right", padx=(0, px(8)))
        _dialog_button(bar, pal, px, font, "Ajuda (F1)", open_help).pack(side="left")
        root.protocol("WM_DELETE_WINDOW", close)
        root.bind("<Escape>", lambda e: close())
        root.bind("<F1>", lambda e: open_help())

    return _open_tk_window("novidades", build)


def open_help_window():
    """Janela de ajuda com seções, manual, changelog e atalho F1."""
    def build(root, pal, px, font):
        root.title("Ajuda — Logi Bateria")
        root.configure(bg=pal["bg"])
        w, h = px(600), px(520)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        root.minsize(px(440), px(380))
        card = tk.Frame(root, bg=pal["card"], highlightbackground=pal["border"],
                        highlightthickness=1)
        card.pack(fill="both", expand=True, padx=px(18), pady=(px(18), px(10)))
        tk.Label(card, text="Ajuda do Logi Bateria", bg=pal["card"], fg=pal["text"],
                 font=font(14, "bold"), anchor="w").pack(fill="x", padx=px(18),
                                                         pady=(px(14), 0))
        tk.Label(card, text=f"Versão {APP_VERSION} — funciona offline; nada é enviado pela internet.",
                 bg=pal["card"], fg=pal["muted"], font=font(9), anchor="w").pack(
            fill="x", padx=px(18), pady=(px(2), px(10)))
        box, _txt = _readonly_text(card, pal, px, font, help_window_text(), height=14)
        box.pack(fill="both", expand=True, padx=px(18), pady=(0, px(10)))
        bar = tk.Frame(root, bg=pal["bg"])
        bar.pack(fill="x", padx=px(18), pady=(0, px(14)))

        def close():
            try:
                root.destroy()
            except Exception:
                pass

        _dialog_button(bar, pal, px, font, "Fechar", close, primary=True).pack(side="right")
        _dialog_button(bar, pal, px, font, "Abrir LEIA-ME.md", open_manual).pack(
            side="right", padx=(0, px(8)))
        _dialog_button(bar, pal, px, font, "Abrir changelog", open_changelog).pack(
            side="right", padx=(0, px(8)))
        root.protocol("WM_DELETE_WINDOW", close)
        root.bind("<Escape>", lambda e: close())

    return _open_tk_window("ajuda", build)


def open_help():
    """Item 'Ajuda / Manual...' e atalho F1: abre a janela de ajuda (com LEIA-ME.md)."""
    return open_help_window()


def maybe_show_startup_notice(cfg):
    """Decide o que mostrar ao abrir: boas-vindas ou novidades desta versão."""
    try:
        kind = startup_notice(cfg)
    except Exception as e:
        log_error("decidir boas-vindas/novidades falhou:", e)
        return None
    if kind == "welcome":
        open_welcome_window(cfg)
    elif kind == "news":
        open_news_window(cfg)
    return kind


# --------------------------------------------------------------------------
# Painel de status ao clicar no widget
# --------------------------------------------------------------------------

def device_status_entries(m, now=None):
    """Cartões do painel de status: um por aparelho visível no widget."""
    now = time.time() if now is None else float(now)
    entries = []
    for name, r in m.ordered_devices():
        stale = (now - r.seen) > STALE_AFTER
        charging = bool(r.charging) and not stale
        eta = None
        if stale:
            eta_text = "Sem resposta recente"
        elif r.charging:
            try:
                eta = m.charge_eta(name, r, now)
            except Exception:
                eta = None
            if eta is not None:
                eta_text = f"Carregando · {format_eta_text(eta)}"
            elif r.pct is not None and r.pct < 100:
                eta_text = "Carregando · calculando..."
            else:
                eta_text = "Carregando"
        else:
            fn = getattr(m, "discharge_eta", None)
            try:
                eta = fn(name, r, now) if fn else None
            except Exception:
                eta = None
            eta_text = (f"Autonomia estimada · {format_eta_text(eta)}"
                        if eta is not None else "Sem estimativa de tempo")
        try:
            when = time.strftime("%H:%M", time.localtime(r.seen))
        except Exception:
            when = "?"
        source = getattr(r, "source", "") or ""
        last_read = f"Última leitura: {when}"
        if source:
            last_read += f" · {source}"
        if stale:
            last_read += " (desatualizada)"
        try:
            threshold = m.threshold(name)
        except Exception:
            threshold = LOW_BATTERY
        low = (r.pct is not None and not charging and r.pct <= threshold)
        entries.append({
            "name": name, "display": m.display(name), "kind": m.kind_of(name),
            "pct": r.pct, "charging": charging, "stale": stale, "low": low,
            "approx": name in APPROX_NAMES,
            "eta": eta, "eta_text": eta_text, "seen": r.seen, "when": when,
            "source": source, "last_read": last_read,
        })
    return entries


def status_panel_key(entries):
    """Chave para saber se o painel precisa ser redesenhado."""
    return tuple((e.get("name"), e.get("display"), e.get("kind"), e.get("pct"),
                  e.get("charging"), e.get("stale"), e.get("low"), e.get("approx"),
                  e.get("eta"), e.get("eta_text"), e.get("last_read")) for e in entries)


def status_panel_notes(entries):
    """Legenda do painel: ≈, sem resposta recente, oculto ≠ desconectado e atalhos."""
    entries = list(entries or [])
    notes = []
    if any(e.get("approx") for e in entries):
        notes.append(APPROX_HINT)
    if any(e.get("stale") for e in entries):
        notes.append(STALE_HINT)
    notes.append(HIDDEN_HINT)
    notes.append("Botão direito no widget: menu completo. F1 abre a ajuda.")
    return "\n".join(notes)


_STATUS_LOCK = threading.Lock()
_STATUS_OPEN = False


def open_status_panel(m, n_monitors=0):
    """Abre o painel de status (Tk em thread própria). True se abriu."""
    global _STATUS_OPEN
    with _STATUS_LOCK:
        if _STATUS_OPEN:
            return False
        _STATUS_OPEN = True

    def run():
        global _STATUS_OPEN
        root = None
        try:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            root = tk.Tk()
            pal = settings_palette(apps_are_dark())
            try:
                dpi = root.winfo_fpixels("1i")
                scale = max(1.0, dpi / 96.0)
                root.tk.call("tk", "scaling", dpi / 72.0)
            except Exception:
                scale = 1.0

            def px(n):
                return max(1, int(round(n * scale)))

            families = set(tkfont.families(root))
            family = "Segoe UI" if "Segoe UI" in families else "TkDefaultFont"

            def font(size, weight="normal"):
                return (family, size, weight) if weight != "normal" else (family, size)

            def to_photo(img):
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                return tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode("ascii"))

            def mkbtn(parent, text, command, primary=False):
                b = tk.Button(
                    parent, text=text, command=command,
                    font=font(9, "bold" if primary else "normal"),
                    bg=pal["accent"] if primary else pal["btn"],
                    fg=pal["accent_text"] if primary else pal["text"],
                    activebackground=pal["accent_hover"] if primary else pal["hover"],
                    activeforeground=pal["accent_text"] if primary else pal["text"],
                    disabledforeground=pal["muted"], relief="flat", bd=0,
                    highlightthickness=1,
                    highlightbackground=pal["accent"] if primary else pal["border"],
                    highlightcolor=pal["accent"], padx=px(10), pady=px(5), cursor="hand2")
                return b

            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            try:
                ptr_x, ptr_y = root.winfo_pointerxy()
            except Exception:
                ptr_x, ptr_y = sw - px(120), sh - px(80)
            state = {"closed": False, "key": None}

            root.title("Logi Bateria — Status")
            root.configure(bg=pal["bg"])
            root.resizable(False, False)
            try:
                root.attributes("-topmost", True)
                root.after(900, lambda: _safe_topmost(root))
            except Exception:
                pass

            header = tk.Frame(root, bg=pal["bg"])
            header.pack(fill="x", padx=px(16), pady=(px(14), px(6)))
            tk.Label(header, text="Logi Bateria", bg=pal["bg"], fg=pal["text"],
                     font=font(13, "bold"), anchor="w").pack(fill="x")
            tk.Label(header, text="Status dos aparelhos", bg=pal["bg"], fg=pal["muted"],
                     font=font(9), anchor="w").pack(fill="x", pady=(px(2), 0))

            content = tk.Frame(root, bg=pal["bg"])
            content.pack(fill="both", expand=True, padx=px(14))

            footer = tk.Frame(root, bg=pal["bg"])
            footer.pack(fill="x", padx=px(14), pady=(px(6), px(12)))
            notes_lbl = tk.Label(footer, text=status_panel_notes([]), bg=pal["bg"],
                                 fg=pal["muted"], font=font(8), anchor="w", justify="left",
                                 wraplength=px(412))
            notes_lbl.pack(fill="x", pady=(0, px(6)))

            def close():
                state["closed"] = True
                try:
                    root.destroy()
                except Exception:
                    pass

            def open_settings():
                close()
                open_settings_window(m, n_monitors)

            def resize():
                try:
                    root.update_idletasks()
                    w = px(440)
                    h = min(max(root.winfo_reqheight(), px(170)), max(px(240), sh - px(70)))
                    x = int(max(px(8), min(sw - w - px(8), ptr_x - w + px(40))))
                    y = int(max(px(8), min(sh - h - px(8), ptr_y - h - px(12))))
                    root.geometry(f"{w}x{h}+{x}+{y}")
                except Exception:
                    pass

            def render_cards(entries=None):
                for child in content.winfo_children():
                    child.destroy()
                if entries is None:
                    entries = device_status_entries(m)
                notes_lbl.configure(text=status_panel_notes(entries))
                if not entries:
                    card = tk.Frame(content, bg=pal["card"], highlightbackground=pal["border"],
                                    highlightthickness=1)
                    card.pack(fill="x", pady=(px(4), px(8)))
                    tk.Label(card, text="Nenhum aparelho visível agora.", bg=pal["card"],
                             fg=pal["text"], font=font(10, "bold"), anchor="w").pack(
                        fill="x", padx=px(14), pady=(px(12), px(2)))
                    tk.Label(card, text="Use o botão direito no widget (menu completo) ou abra "
                                        "as Configurações para mostrar aparelhos ocultos. "
                                        "Oculto ≠ desconectado: aparelhos ocultos continuam "
                                        "sendo lidos.",
                             bg=pal["card"], fg=pal["muted"], font=font(8), anchor="w",
                             justify="left", wraplength=px(390)).pack(
                        fill="x", padx=px(14), pady=(0, px(12)))
                    return
                for e in entries:
                    card = tk.Frame(content, bg=pal["card"], highlightbackground=pal["border"],
                                    highlightthickness=1)
                    card.pack(fill="x", pady=(0, px(9)))
                    inner = tk.Frame(card, bg=pal["card"])
                    inner.pack(fill="x", padx=px(13), pady=px(11))

                    top = tk.Frame(inner, bg=pal["card"])
                    top.pack(fill="x")
                    if e["stale"]:
                        color = (150, 150, 150)
                    elif e["charging"]:
                        color = (70, 150, 255)
                    elif e["low"]:
                        color = (225, 85, 85)
                    else:
                        color = (0x4C, 0xC2, 0xFF) if apps_are_dark() else (0x0F, 0x6C, 0xBD)
                    try:
                        icon_ph = to_photo(draw_icon(e["kind"], px(24), color))
                        il = tk.Label(top, image=icon_ph, bg=pal["card"])
                        il.image = icon_ph
                        il.pack(side="left", padx=(0, px(10)))
                    except Exception:
                        pass
                    left = tk.Frame(top, bg=pal["card"])
                    left.pack(side="left", fill="x", expand=True)
                    tk.Label(left, text=e["display"], bg=pal["card"], fg=pal["text"],
                             font=font(10, "bold"), anchor="w").pack(anchor="w")
                    tk.Label(left, text=e["eta_text"], bg=pal["card"],
                             fg=pal["muted"] if not e["charging"] else pal["accent"],
                             font=font(8), anchor="w").pack(anchor="w", pady=(px(2), 0))
                    pct_text = ("--" if e["pct"] is None
                                else f"{APPROX_MARK if e.get('approx') else ''}{e['pct']}%")
                    if e["charging"]:
                        pct_text += " ⚡"
                    tk.Label(top, text=pct_text, bg=pal["card"],
                             fg=("#B4B4B4" if e["stale"] else
                                 ("#FF8080" if e["low"] else pal["text"])),
                             font=font(15, "bold")).pack(side="right", anchor="n")

                    tk.Label(inner, text=e["last_read"], bg=pal["card"], fg=pal["muted"],
                             font=font(8), anchor="w").pack(fill="x", pady=(px(7), px(7)))

                    row = tk.Frame(inner, bg=pal["card"])
                    row.pack(fill="x")
                    name = e["name"]

                    def test_reading(n=name):
                        test_device_async(m, n)

                    def hide(n=name):
                        if not m.config.is_hidden(n):
                            m.config.toggle_hidden(n)
                        notify_monitor_update(m)
                        refresh_now()

                    def rename(n=name, current=e["display"]):
                        from tkinter import simpledialog
                        try:
                            text = simpledialog.askstring(
                                "Renomear dispositivo",
                                f"Nome a exibir no lugar de:\n{n}", initialvalue=current,
                                parent=root)
                        except Exception as ex:
                            log_error("renomear pelo painel falhou:", ex)
                            return
                        if text is None:
                            return
                        apply_device_rename(m.config, n, text)
                        notify_monitor_update(m)
                        refresh_now()

                    mkbtn(row, "Testar leitura", test_reading).pack(side="left")
                    mkbtn(row, "Ocultar", hide).pack(side="left", padx=(px(6), 0))
                    mkbtn(row, "Renomear...", rename).pack(side="left", padx=(px(6), 0))

            def refresh_now():
                entries = device_status_entries(m)
                state["key"] = status_panel_key(entries)
                render_cards(entries)
                resize()

            def poll():
                if state["closed"]:
                    return
                try:
                    entries = device_status_entries(m)
                    key = status_panel_key(entries)
                    if key != state["key"]:
                        state["key"] = key
                        render_cards(entries)
                        resize()
                    root.after(1000, poll)
                except Exception:
                    pass

            bar = tk.Frame(footer, bg=pal["bg"])
            bar.pack(fill="x")
            mkbtn(bar, "Configurações...", open_settings, primary=True).pack(side="left")
            mkbtn(bar, "Fechar", close).pack(side="right")

            root.protocol("WM_DELETE_WINDOW", close)
            root.bind("<Escape>", lambda e: close())
            root.bind("<F5>", lambda e: m.refresh.set())
            root.bind("<F1>", lambda e: open_help(m))
            refresh_now()
            root.after(1000, poll)
            root.mainloop()
            root = None
            gc.collect()
        except Exception as e:
            log_error("painel de status falhou:", e)
        finally:
            with _STATUS_LOCK:
                _STATUS_OPEN = False

    threading.Thread(target=run, daemon=True, name="painel-status").start()
    return True


def _safe_topmost(root):
    try:
        root.attributes("-topmost", False)
        root.lift()
    except Exception:
        pass


# --------------------------------------------------------------------------
# Avisos: silêncio temporário e horário silencioso
# --------------------------------------------------------------------------

def is_snoozed(cfg, now=None):
    """True quando os avisos estão silenciados temporariamente (aceita Config ou dict)."""
    now = time.time() if now is None else now
    fn = getattr(cfg, "is_snoozed", None)
    if callable(fn):
        try:
            return bool(fn(now))
        except Exception:
            pass
    data = getattr(cfg, "data", cfg if isinstance(cfg, dict) else {}) or {}
    try:
        until = float(data.get("snooze_until", 0) or 0)
    except (TypeError, ValueError, AttributeError):
        until = 0.0
    return until > now


def quiet_hours_active(cfg, now=None):
    """True quando o horário atual está dentro do horário silencioso configurado."""
    now = time.time() if now is None else now
    data = getattr(cfg, "data", cfg if isinstance(cfg, dict) else {}) or {}
    if not data.get("quiet_enabled"):
        return False
    try:
        start = int(data.get("quiet_start", QUIET_DEFAULT_START))
        end = int(data.get("quiet_end", QUIET_DEFAULT_END))
    except (TypeError, ValueError):
        return False
    if not (0 <= start < 24 * 60 and 0 <= end < 24 * 60) or start == end:
        return False
    cur = time.localtime(now)
    minute = cur.tm_hour * 60 + cur.tm_min
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def alert_blocked(cfg, kind, now=None):
    """True se o aviso `kind` ('baixa'/'carregada') deve ser suprimido agora.

    O silêncio temporário bloqueia todos os avisos. O horário silencioso bloqueia
    todos, exceto o de bateria baixa quando `quiet_keep_low` está ligado.
    """
    now = time.time() if now is None else now
    if is_snoozed(cfg, now):
        return True
    if quiet_hours_active(cfg, now):
        data = getattr(cfg, "data", cfg if isinstance(cfg, dict) else {}) or {}
        if not (kind == "baixa" and data.get("quiet_keep_low", True)):
            return True
    return False


# --------------------------------------------------------------------------
# Monitor: junta as fontes, controla "esmaecido" e avisos
# --------------------------------------------------------------------------

SOURCES = (("Logitech", scan), ("HyperX", scan_hyperx), ("8BitDo", scan_8bitdo),
           ("Extras", scan_extra), ("GameSir", scan_gamesir),
           ("Outras marcas", scan_brands),
           ("Compx", scan_compx), ("Darmoshark", scan_darmoshark),
           ("Centurion", scan_centurion), ("Bluetooth", scan_bluetooth),
           ("Controles", scan_xinput), ("HID padrão", scan_hid_battery))


def sort_devices(devices, mode, display=lambda n: n, kind_of=device_kind, order=None):
    """Ordena [(nome, Reading)] conforme o modo escolhido (icon, pct, name ou manual)."""
    items = list(devices)
    if mode == "pct":
        items.sort(key=lambda t: (t[1].pct is None,
                                  t[1].pct if t[1].pct is not None else 0,
                                  _norm(display(t[0]))))
    elif mode == "name":
        items.sort(key=lambda t: _norm(display(t[0])))
    elif mode == "manual":
        rank = {}
        for i, n in enumerate(order or []):
            if isinstance(n, str) and n not in rank:
                rank[n] = i

        def manual_key(t):
            name = t[0]
            if name in rank:
                return (0, rank[name], 0, "")
            return (1, KIND_ORDER.get(kind_of(name), 9), _norm(display(name)), _norm(name))

        items.sort(key=manual_key)
    else:
        items.sort(key=lambda t: (KIND_ORDER.get(kind_of(t[0]), 9), _norm(t[0])))
    return items


def _hotplug_signature():
    """Assinatura dos HID presentes (sem guardar paths/MACs; só um resumo)."""
    try:
        infos = hid.enumerate()
    except Exception:
        return None
    sig = []
    for i in infos:
        path = i.get("path") or b""
        if isinstance(path, str):
            path = path.encode("utf-8", "ignore")
        sig.append((i.get("vendor_id"), i.get("product_id"), i.get("usage_page"),
                    i.get("usage"), hashlib.sha1(path).hexdigest()[:8]))
    return tuple(sorted(sig))


def invalidate_all_caches():
    """Esquece caches de slots/nomes e das fontes Windows (hotplug ou retomada)."""
    try:
        invalidate_hidpp_cache()
    except Exception as e:
        log_error("cache HID++:", e)
    try:
        invalidate_caches()
    except Exception as e:
        log_error("cache Bluetooth/controles:", e)
    try:
        invalidate_gamesir_cache()
    except Exception as e:
        log_error("cache GameSir:", e)
    try:
        invalidate_brands_cache()
    except Exception as e:
        log_error("cache marcas adicionais:", e)
    try:
        invalidate_hyperx_cache()
    except Exception as e:
        log_error("cache HyperX:", e)


class Monitor:
    def __init__(self):
        self.devices = {}            # nome -> Reading
        self.alerted = set()
        self.prev_pct = {}
        self.stop = threading.Event()
        self.refresh = threading.Event()
        self.headset = HeadsetListener(self.refresh.set)
        self.attackshark = AttackSharkListener(self.refresh.set)
        self.config = Config()
        self.on_update = None        # chamado após cada atualização / mudança de config
        self.on_alert = None         # chamado com (título, mensagem, pct)
        self.last_timings = {}       # {fonte: segundos} da última atualização
        self.last_update = 0.0
        self.charger = ChargeEstimator()

    def notify_hotplug(self, resumed=False):
        """Chamado quando um USB/BLE entra ou sai, ou ao voltar da suspensão."""
        invalidate_all_caches()
        trace("evento", "retomada da suspensão" if resumed else "hotplug USB/BLE")
        self.refresh.set()

    def poll_interval(self, now=None):
        """Intervalo até a próxima leitura: menor enquanto algo está carregando."""
        now = time.time() if now is None else now
        base = self.config.data.get("poll_seconds", POLL_SECONDS)
        if not isinstance(base, int) or isinstance(base, bool):
            base = POLL_SECONDS
        base = max(POLL_MIN, min(POLL_MAX, base))
        if any(r.charging and now - r.seen <= STALE_AFTER for r in self.devices.values()):
            return min(base, CHARGING_POLL_SECONDS)
        return base

    def display(self, name):
        return self.config.display_name(name)

    def threshold(self, name):
        return self.config.threshold(name)

    def kind_of(self, name):
        """Tipo para o ícone: a escolha do usuário ou o detectado."""
        kind = self.config.data["icons"].get(name)
        return kind if kind in KIND_ORDER else device_kind(name)

    def config_device_names(self):
        """Dispositivos dos menus: os vistos agora + os já configurados."""
        names = list(self.devices)
        for key in ("devices", "names"):
            names += [n for n in self.config.data[key] if n not in names]
        names += [n for n in self.config.data["hidden"] if n not in names]
        return names

    def visible_devices(self):
        return [(n, r) for n, r in list(self.devices.items()) if not self.config.is_hidden(n)]

    def charge_eta(self, name, r, now=None):
        """Minutos estimados até 100% (só enquanto carrega e a leitura está fresca)."""
        if not r.charging or r.pct is None or r.pct >= 100:
            return None
        now = time.time() if now is None else now
        if now - r.seen > STALE_AFTER:
            return None
        return self.charger.eta(name)

    def discharge_eta(self, name, r, now=None):
        """Minutos estimados de autonomia (só usando bateria e leitura fresca)."""
        if r.charging or r.pct is None or not 0 < r.pct <= 100:
            return None
        now = time.time() if now is None else now
        if now - r.seen > STALE_AFTER:
            return None
        return self.charger.discharge_eta(name)

    def label(self, name, r, now=None):
        now = time.time() if now is None else now
        approx = "≈" if name in APPROX_NAMES else ""
        status = ""
        if r.charging:
            eta = self.charge_eta(name, r, now)
            if eta is not None:
                status = f" ⚡ (carregando, {format_eta_text(eta)})"
            elif r.pct is not None and r.pct < 100 and now - r.seen <= STALE_AFTER:
                status = " ⚡ (carregando, calculando...)"
            else:
                status = " ⚡ (carregando)"
        else:
            eta = self.discharge_eta(name, r, now)
            if eta is not None:
                status = f" 🔋 ({format_eta_text(eta)})"
        pct_txt = "--" if r.pct is None else f"{approx}{r.pct}%"
        text = f"{self.display(name)}: {pct_txt}" + status
        if now - r.seen > STALE_AFTER:
            text += f" (última leitura às {time.strftime('%H:%M', time.localtime(r.seen))})"
        return text

    def update(self):
        now = time.time()
        results, timings = run_parallel_sources(SOURCES, SOURCE_BUDGET)
        self.last_timings = timings
        titles = [title for title, _ in SOURCES]
        first = results.get(titles[0], {})
        found = dict(first)
        found.pop(HEADSET_NAME, None)

        known = set(found) | set(self.devices) | {HEADSET_NAME}
        for title in titles[1:]:
            for name, bat in results.get(title, {}).items():
                if name in found:                        # outra fonte já leu este aparelho
                    continue
                if not _is_duplicate(name, known) or name in self.devices:
                    found[name] = bat
                    known.add(name)

        for name, (pct, charging) in found.items():
            source = PROTOCOL_NOTES.get(name, "")
            ident = device_identity(name)
            if ident:
                source = (source + f" · {ident[0]}" if source else ident[0])
            self.devices[name] = Reading(pct, charging, now, source)

        v = self.headset.value
        if v:
            self.devices[HEADSET_NAME] = Reading(v[0], v[1], v[2], "G325 (dongle)")

        for name, (pct, charging, seen) in list(self.attackshark.readings.items()):
            self.devices[name] = Reading(pct, charging, seen, "Attack Shark (receptor)")

        for name in [n for n, r in self.devices.items() if now - r.seen > FORGET_AFTER]:
            del self.devices[name]
            self.charger.reset(name)

        for name, r in list(self.devices.items()):
            self.charger.observe(name, r.pct, r.charging, r.seen)
            self.charger.observe_discharge(name, r.pct, r.charging, r.seen)

        self.last_update = time.time()
        if self.on_update:
            self.on_update()
        self.check_alerts(now)

    def ordered_devices(self):
        return sort_devices(self.visible_devices(), self.config.data.get("sort", "icon"),
                            self.display, self.kind_of,
                            self.config.data.get("device_order", []))

    def check_alerts(self, now):
        for name, r in list(self.devices.items()):
            if now - r.seen > STALE_AFTER:
                continue
            nice = self.display(name)
            low = r.pct is not None and r.pct <= self.threshold(name) and not r.charging
            if low:
                if name not in self.alerted:
                    self.alerted.add(name)
                    if self.config.enabled(name, "baixa") \
                            and not alert_blocked(self.config, "baixa", now):
                        self._alert("Bateria baixa", f"{nice} está com {r.pct}%.", r.pct)
            else:
                self.alerted.discard(name)

            prev = self.prev_pct.get(name)
            if r.pct is not None and r.pct >= 100 and prev is not None and prev < 100:
                if self.config.enabled(name, "carregada") \
                        and not alert_blocked(self.config, "carregada", now):
                    self._alert("Bateria carregada",
                                f"{nice} chegou a 100%. Pode tirar do carregador.", r.pct)
            self.prev_pct[name] = r.pct

    def _alert(self, title, message, pct):
        if notify_mode_of(self.config) == "visual":
            trace("aviso", f"{title}: {message}")
            return
        if self.on_alert:
            try:
                self.on_alert(title, message, pct)
            except Exception as e:
                log_error("aviso falhou:", e)

    def worker(self):
        while not self.stop.is_set():
            try:
                self.update()
            except Exception as e:
                log_error("erro na atualização:", e)
            self.refresh.wait(self.poll_interval())
            self.refresh.clear()

    def _watch_hotplug(self):
        """Vigia USB/BLE e a volta da suspensão sem gastar quase nada.

        A cada 3 s compara só a lista de HID presentes (VID/PID/uso + resumo do
        path). Se mudar, ou se o relógio pular (máquina dormiu), limpa os caches
        e força uma atualização imediata.
        """
        last_sig = _hotplug_signature()
        last_wall = time.time()
        while not self.stop.wait(3.0):
            now = time.time()
            sig = _hotplug_signature()
            if now - last_wall > 12.0:                 # voltou de suspensão/hibernação
                last_sig = sig
                self.notify_hotplug(resumed=True)
            elif sig is not None and last_sig is not None and sig != last_sig:
                last_sig = sig
                self.notify_hotplug()
            else:
                last_sig = sig if sig is not None else last_sig
            last_wall = now

    def start(self):
        self.headset.start()
        self.attackshark.start()
        threading.Thread(target=self.worker, daemon=True, name="monitor").start()
        if IS_WIN:
            threading.Thread(target=self._watch_hotplug, daemon=True,
                             name="hotplug").start()


# --------------------------------------------------------------------------
# Iniciar com o Windows / instância única
# --------------------------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "LogiBateria"


def _autostart_command():
    exe = sys.executable
    if FROZEN:                                       # .exe: basta o próprio executável
        return f'"{exe}"'
    if exe.lower().endswith("python.exe"):
        pyw = exe[:-len("python.exe")] + "pythonw.exe"
        if os.path.exists(pyw):
            exe = pyw
    # Ponto de entrada principal, não o módulo atual (__file__ é logi_ui.py):
    # o Windows precisa iniciar logi_bateria.py para o app abrir de fato.
    main_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logi_bateria.py")
    return f'"{exe}" "{main_script}"'


def _autostart_tokens(text):
    """Separa o comando do registro em caminhos normalizados para comparação."""
    text = str(text or "")
    parts = re.findall(r'"([^"]+)"', text)
    if not parts and text.strip():
        parts = [text.strip()]
    return [os.path.normcase(os.path.normpath(p.strip().replace("\\", "/"))).lower()
            for p in parts if p.strip()]


def autostart_enabled():
    if not IS_WIN:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            value = winreg.QueryValueEx(k, RUN_NAME)[0]
            return _autostart_tokens(value) == _autostart_tokens(_autostart_command())
    except OSError:
        return False


def set_autostart(enable):
    if not IS_WIN:
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, _autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
    except OSError as e:
        log_error("autostart falhou:", e)


_mutex = None   # mantém o mutex vivo enquanto o app roda


def already_running():
    """True se já existe outra cópia do app rodando (mutex nomeado)."""
    global _mutex
    if not IS_WIN:
        return False
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    _mutex = k.CreateMutexW(None, False, "Local\\LogiBateriaWidget")
    return ctypes.get_last_error() == 183          # ERROR_ALREADY_EXISTS


# --------------------------------------------------------------------------
# Desenho do widget (só Pillow)
# --------------------------------------------------------------------------

FONT_CANDIDATES = ("segoeuisb.ttf", "segoeui.ttf", "arialbd.ttf", "arial.ttf",
                   "DejaVuSans-Bold.ttf")
DEFAULT_STYLE = {"compact": False, "hover": False, "scale": 100,
                 "color_normal": None, "color_low": None, "frame": None,
                 "show_eta": True, "animate_charge": True}



def load_font(px):
    for name in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_icon(kind, s, color):
    k = 4
    S = s * k
    im = Image.new("RGBA", (S, S), color + (0,))
    d = ImageDraw.Draw(im)
    c = color + (255,)
    lw = max(2, round(S * 0.09))

    if kind == "headset":
        d.arc((0.16 * S, 0.06 * S, 0.84 * S, 0.80 * S), 180, 360, fill=c, width=lw)
        d.rounded_rectangle((0.08 * S, 0.46 * S, 0.30 * S, 0.88 * S), radius=0.08 * S, fill=c)
        d.rounded_rectangle((0.70 * S, 0.46 * S, 0.92 * S, 0.88 * S), radius=0.08 * S, fill=c)
    elif kind == "mouse":
        d.rounded_rectangle((0.26 * S, 0.04 * S, 0.74 * S, 0.96 * S), radius=0.24 * S,
                            outline=c, width=lw)
        d.line((0.5 * S, 0.06 * S, 0.5 * S, 0.40 * S), fill=c, width=lw)
        d.line((0.27 * S, 0.40 * S, 0.73 * S, 0.40 * S), fill=c, width=lw)
    elif kind == "keyboard":
        d.rounded_rectangle((0.04 * S, 0.22 * S, 0.96 * S, 0.78 * S), radius=0.1 * S,
                            outline=c, width=lw)
        for i in range(4):
            x = 0.17 * S + i * 0.2 * S
            d.rectangle((x, 0.36 * S, x + 0.09 * S, 0.45 * S), fill=c)
        d.rectangle((0.25 * S, 0.58 * S, 0.75 * S, 0.66 * S), fill=c)
    elif kind == "gamepad":
        d.rounded_rectangle((0.04 * S, 0.26 * S, 0.96 * S, 0.78 * S), radius=0.24 * S,
                            outline=c, width=lw)
        d.line((0.26 * S, 0.40 * S, 0.26 * S, 0.64 * S), fill=c, width=lw)
        d.line((0.14 * S, 0.52 * S, 0.38 * S, 0.52 * S), fill=c, width=lw)
        d.ellipse((0.60 * S, 0.38 * S, 0.70 * S, 0.48 * S), fill=c)
        d.ellipse((0.74 * S, 0.52 * S, 0.84 * S, 0.62 * S), fill=c)
    else:
        d.rounded_rectangle((0.06 * S, 0.28 * S, 0.84 * S, 0.72 * S), radius=0.07 * S,
                            outline=c, width=lw)
        d.rectangle((0.88 * S, 0.40 * S, 0.96 * S, 0.60 * S), fill=c)
        d.rectangle((0.16 * S, 0.38 * S, 0.55 * S, 0.62 * S), fill=c)

    return im.resize((s, s), Image.LANCZOS)


def draw_bolt(w, h, color):
    k = 4
    im = Image.new("RGBA", (w * k, h * k), color + (0,))
    pts = [(0.60, 0.00), (0.15, 0.58), (0.46, 0.58), (0.36, 1.00), (0.85, 0.38), (0.54, 0.38)]
    ImageDraw.Draw(im).polygon([(x * w * k, y * h * k) for x, y in pts], fill=color + (255,))
    return im.resize((w, h), Image.LANCZOS)


def fade(im, factor):
    out = im.copy()
    out.putalpha(im.getchannel("A").point(lambda v: int(v * factor)))
    return out


CHARGE_FRAMES = 4            # quadros da animação de carga
CHARGE_ANIM_MS = 600         # intervalo entre os quadros (só roda enquanto algo carrega)


def charge_level(pct, frame):
    """% desenhado na animação de carga: sobe do nível atual até 100% e recomeça."""
    if pct is None:
        return 0
    if frame is None:
        return pct
    return min(100, pct + (100 - pct) * (frame % CHARGE_FRAMES) / (CHARGE_FRAMES - 1))


def draw_charging_glyph(w, h, color, level):
    """Bateria pequena com o enchimento em `level` (%), para a animação de carga."""
    k = 4
    W, Hh = w * k, h * k
    im = Image.new("RGBA", (W, Hh), color + (0,))
    d = ImageDraw.Draw(im)
    c = color + (255,)
    lw = max(2, round(Hh * 0.12))
    body_w = int(W * 0.88)
    d.rounded_rectangle((0, 0, body_w - 1, Hh - 1), radius=Hh * 0.22, outline=c, width=lw)
    d.rectangle((body_w + W * 0.02, Hh * 0.32, W - 1, Hh * 0.68), fill=c)          # polo
    pad = lw + max(1, round(Hh * 0.06))
    fill_w = (body_w - 2 * pad) * max(0, min(100, level)) / 100
    if fill_w >= 1:
        d.rounded_rectangle((pad, pad, pad + fill_w, Hh - 1 - pad), radius=Hh * 0.08, fill=c)
    return im.resize((w, h), Image.LANCZOS)


def render_widget(items, height, dark, style=None):
    """items: lista de (tipo, pct, carregando, esmaecido[, baixo]). Devolve imagem RGBA.

    `baixo` (opcional) marca o aparelho em vermelho; sem ele vale o limite padrão.
    style: compact (só ícone + barra; com hover mostra tudo), scale (%),
    color_normal / color_low (RGB ou None = automático), frame (quadro da animação de
    carga; None = imagem parada), show_eta (mostrar tempo estimado no widget) e
    animate_charge (False ignora o frame e deixa a bateria parada).
    """
    st = dict(DEFAULT_STYLE)
    st.update(style or {})
    H = height
    text_rgb = st["color_normal"] or ((255, 255, 255) if dark else (32, 32, 32))
    low_rgb = st["color_low"] or ((240, 90, 90) if dark else (200, 40, 40))
    charge_rgb = (70, 150, 255)
    compact = bool(st["compact"]) and not st["hover"]
    show_eta = bool(st.get("show_eta", True))
    frame = st["frame"] if st.get("animate_charge", True) else None
    k = st["scale"] / 100

    font = load_font(max(10, round(min(H * 0.33 * k, H * 0.62))))
    icon = max(12, round(min(H * 0.40 * k, H * 0.80)))
    pad, gap = round(H * 0.12), round(H * 0.10)
    sep = round(H * (0.22 if compact else 0.32))
    glyph_w, glyph_h = max(14, icon), max(8, round(icon * 0.55))
    bar_h, bar_gap = max(3, round(H * 0.07)), max(2, round(H * 0.05))

    if not items:
        items = [("other", None, False, True)]

    measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    cells, total = [], pad
    for kind, pct, charging, stale, *rest in items:
        charging = charging and not stale
        low_flag = rest[0] if rest else None
        eta_min = rest[1] if len(rest) > 1 else None
        text = "--" if pct is None else f"{pct}%"
        tw = round(measure.textlength(text, font=font))
        eta_text, ew = "", 0
        if not stale and not compact and show_eta and eta_min:
            eta_text = format_eta_short(eta_min)
            ew = round(measure.textlength(eta_text, font=font))
        width = icon if compact else (icon + gap + tw
                                      + (gap + glyph_w if charging else 0)
                                      + (gap + ew if eta_text else 0))
        cells.append((kind, pct, charging, stale, low_flag, text, tw,
                      eta_text, ew, total))
        total += width + sep
    total = total - sep + pad

    base = Image.new("RGBA", (total, H), (0, 0, 0, 1))      # alfa 1: capta o mouse
    for kind, pct, charging, stale, low_flag, text, tw, eta_text, ew, x in cells:
        if low_flag is None:
            low_flag = pct is not None and pct <= LOW_BATTERY
        color = low_rgb if (low_flag and not charging) else text_rgb
        factor = 0.45 if stale else 1.0

        if compact:                                  # ícone + barra de nível
            y0 = (H - (icon + bar_gap + bar_h)) // 2
            layer = Image.new("RGBA", (total, H), (0, 0, 0, 0))
            layer.alpha_composite(draw_icon(kind, icon, color), (x, y0))
            bar = Image.new("RGBA", (icon, bar_h), color + (0,))
            bd = ImageDraw.Draw(bar)
            radius = bar_h // 2 if bar_h >= 6 else 0      # barras finas ficam retas (nítidas)
            bd.rounded_rectangle((0, 0, icon - 1, bar_h - 1), radius=radius,
                                 fill=color + (70,))
            level = charge_level(pct, frame) if charging else pct
            fill_w = 0 if level is None else round(icon * level / 100)
            if fill_w >= 1:
                bd.rounded_rectangle((0, 0, max(fill_w - 1, 1), bar_h - 1), radius=radius,
                                     fill=(charge_rgb if charging else color) + (255,))
            layer.alpha_composite(bar, (x, y0 + icon + bar_gap))
            base.alpha_composite(fade(layer, factor) if stale else layer)
            continue

        ic = draw_icon(kind, icon, color)
        base.alpha_composite(fade(ic, factor) if stale else ic, (x, (H - icon) // 2))

        layer = Image.new("RGBA", (total, H), color + (0,))
        d = ImageDraw.Draw(layer)
        tx = x + icon + gap
        try:
            d.text((tx, H / 2), text, font=font, fill=color + (255,), anchor="lm")
        except ValueError:
            d.text((tx, H / 2 - H * 0.16), text, font=font, fill=color + (255,))
        base.alpha_composite(fade(layer, factor) if stale else layer)

        if charging:                                 # bateria que enche enquanto carrega
            glyph = draw_charging_glyph(glyph_w, glyph_h, charge_rgb, charge_level(pct, frame))
            base.alpha_composite(glyph, (tx + tw + gap, (H - glyph_h) // 2))
        if eta_text:                                 # tempo restante (carga ou autonomia)
            layer = Image.new("RGBA", (total, H), color + (0,))
            ed = ImageDraw.Draw(layer)
            ex = tx + tw + gap + (glyph_w + gap if charging else 0)
            try:
                ed.text((ex, H / 2), eta_text, font=font, fill=color + (255,), anchor="lm")
            except ValueError:
                ed.text((ex, H / 2 - H * 0.16), eta_text, font=font, fill=color + (255,))
            base.alpha_composite(layer)
    return base


def write_preview():
    base = [("headset", 30, False, False), ("mouse", 93, False, False)]
    many = [("headset", 12, False, False), ("mouse", 85, True, False, False, 35),
            ("keyboard", 60, True, False, False, 70), ("gamepad", 60, False, False)]
    full = [("headset", 100, False, False), ("mouse", 100, False, False)]
    samples = [
        (base, {}),
        (many, {}),
        (many, {"frame": 2}),                    # outro quadro da animação
        (full, {}),                              # carga completa não anima
        ([("headset", 80, False, True), ("mouse", 85, True, True)], {}),   # sem resposta: sem animação
        (base, {"compact": True}),
        (many, {"compact": True, "frame": 2}),
        (base, {"scale": 140}),
        (base, {"color_normal": hex_to_rgb("#3DDC84"), "color_low": hex_to_rgb("#FFA040")}),
    ]
    H, rows = 48, []
    for dark, bg in ((True, (32, 32, 32, 255)), (False, (243, 243, 243, 255))):
        for items, style in samples:
            w = render_widget(items, H, dark, style)
            row = Image.new("RGBA", (w.width + 60, H), bg)
            row.alpha_composite(w, (30, 0))
            rows.append(row)
    width = max(r.width for r in rows)
    sheet = Image.new("RGBA", (width, H * len(rows)), (0, 0, 0, 255))
    for i, r in enumerate(rows):
        sheet.paste(r, (0, i * H))
    path = os.path.join(APP_DIR, "widget_preview.png")
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(path)
    return path


def taskbar_is_dark():
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        with key:
            return winreg.QueryValueEx(key, "SystemUsesLightTheme")[0] == 0
    except Exception:
        return True


def apps_are_dark():
    """True se o Windows está no tema escuro para aplicativos."""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        with key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except Exception:
        return True


# --------------------------------------------------------------------------
# Janelas de diálogo (Tk, em thread própria) e avisos do Windows
# --------------------------------------------------------------------------

def ask_text(title, prompt, initial, on_done):
    """Pergunta um texto; chama on_done(texto) se o usuário confirmar."""
    def run():
        try:
            import tkinter as tk
            root = tk.Tk()
            root.title(title)
            root.attributes("-topmost", True)
            root.resizable(False, False)
            result = []
            var = tk.StringVar(value=initial or "")

            def ok(*_):
                result.append(var.get())
                root.destroy()

            tk.Label(root, text=prompt, justify="left").grid(
                row=0, column=0, columnspan=2, padx=14, pady=(14, 4), sticky="w")
            entry = tk.Entry(root, textvariable=var, width=36)
            entry.grid(row=1, column=0, columnspan=2, padx=14, pady=4)
            tk.Button(root, text="OK", width=10, command=ok).grid(
                row=2, column=0, padx=(14, 4), pady=14, sticky="e")
            tk.Button(root, text="Cancelar", width=10, command=root.destroy).grid(
                row=2, column=1, padx=(4, 14), pady=14, sticky="w")
            root.bind("<Return>", ok)
            root.bind("<Escape>", lambda e: root.destroy())
            root.update_idletasks()
            x = (root.winfo_screenwidth() - root.winfo_width()) // 2
            y = (root.winfo_screenheight() - root.winfo_height()) // 3
            root.geometry(f"+{x}+{y}")
            root.lift()
            root.focus_force()
            entry.focus_set()
            entry.select_range(0, "end")
            root.mainloop()
            if result:
                on_done(result[0])
        except Exception as e:
            log_error("diálogo de texto falhou:", e)

    threading.Thread(target=run, daemon=True).start()


def ask_color(initial, title, on_done):
    """Abre o seletor de cores do Windows; chama on_done('#RRGGBB')."""
    def run():
        try:
            import tkinter as tk
            from tkinter import colorchooser
            root = tk.Tk()
            root.geometry("1x1+300+300")
            root.attributes("-alpha", 0.0)
            root.attributes("-topmost", True)
            root.update()
            _, hexcolor = colorchooser.askcolor(color=initial or "#FFFFFF", title=title,
                                                parent=root)
            root.destroy()
            if hexcolor:
                on_done(hexcolor.upper())
        except Exception as e:
            log_error("seletor de cor falhou:", e)

    threading.Thread(target=run, daemon=True).start()




# --------------------------------------------------------------------------
# Preferências: exportar / importar (JSON sanitizado e validado)
# --------------------------------------------------------------------------

def _redact_obj(value):
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [_redact_obj(v) for v in value]
    if isinstance(value, dict):
        return {redact_text(str(k)): _redact_obj(v) for k, v in value.items()}
    return value


def export_config(cfg, path):
    """Exporta as preferências em JSON (sem MACs/seriais completos). Devolve o caminho."""
    payload = {"format": "logi-bateria-preferencias", "version": APP_VERSION,
               "config": _redact_obj(copy.deepcopy(cfg.data))}
    text = redact_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    return path


def load_config_file(path):
    """Lê preferências exportadas e devolve os dados validados (sem gravar)."""
    with open(path, encoding="utf-8") as f:
        loaded = json.load(f)
    if isinstance(loaded, dict) and isinstance(loaded.get("config"), dict):
        loaded = loaded["config"]
    if not isinstance(loaded, dict) or not loaded:
        raise ValueError("arquivo de preferências inválido")
    trial = Config.__new__(Config)
    trial.data = copy.deepcopy(Config.DEFAULTS)
    trial._merge(loaded)
    for key, value in list(trial.data["hotkeys"].items()):
        if isinstance(value, str):
            trial.data["hotkeys"][key] = format_hotkey(value)
    return trial.data


def import_config(cfg, path):
    """Importa preferências de um arquivo exportado e salva. Devolve os dados aplicados."""
    data = load_config_file(path)
    cfg.data = data
    cfg.save()
    return data


def open_data_folder():
    r"""Abre a pasta de dados (%APPDATA%\LogiBateria) no Explorer."""
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        if IS_WIN:
            os.startfile(APP_DIR)
        else:
            show_message(APP_DIR)
    except Exception as e:
        log_error("abrir pasta de dados falhou:", e)


def export_config_async(m):
    """'Exportar preferências...' do menu: escolhe o arquivo e grava."""
    def run():
        try:
            import tkinter as tk
            from tkinter import filedialog, messagebox
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.asksaveasfilename(
                parent=root, title="Exportar preferências", defaultextension=".json",
                initialfile="logi_bateria_preferencias.json", initialdir=APP_DIR,
                filetypes=[("Preferências (JSON)", "*.json"), ("Todos os arquivos", "*.*")])
            root.destroy()
            if not path:
                return
            export_config(m.config, path)
            show_message(f"Preferências exportadas para:\n{path}", "Exportar preferências")
        except Exception as e:
            log_error("exportar preferências falhou:", e)
            show_message(f"Não consegui exportar as preferências:\n{e}", "Exportar preferências")

    threading.Thread(target=run, daemon=True, name="exportar-preferencias").start()


def import_config_async(m):
    """'Importar preferências...' do menu: escolhe o arquivo, aplica e avisa."""
    def run():
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askopenfilename(
                parent=root, title="Importar preferências", initialdir=APP_DIR,
                filetypes=[("Preferências (JSON)", "*.json"), ("Todos os arquivos", "*.*")])
            root.destroy()
            if not path:
                return
            import_config(m.config, path)
            restart_hotkeys(m)
            if m.on_update:
                m.on_update()
            m.refresh.set()
            show_message("Preferências importadas e aplicadas.", "Importar preferências")
        except Exception as e:
            log_error("importar preferências falhou:", e)
            show_message(f"Não consegui importar as preferências:\n{e}", "Importar preferências")

    threading.Thread(target=run, daemon=True, name="importar-preferencias").start()


# --------------------------------------------------------------------------
# Atalhos globais de teclado (Win32 RegisterHotKey, opcionais)
# --------------------------------------------------------------------------

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
_HOTKEY_KEYS = {}
for _c in range(ord("A"), ord("Z") + 1):
    _HOTKEY_KEYS[chr(_c)] = _c
for _c in range(ord("0"), ord("9") + 1):
    _HOTKEY_KEYS[chr(_c)] = _c
for _n in range(1, 13):
    _HOTKEY_KEYS[f"F{_n}"] = 0x70 + _n - 1
_HOTKEY_MODS = {"CTRL": MOD_CONTROL, "CONTROL": MOD_CONTROL, "ALT": MOD_ALT,
                "SHIFT": MOD_SHIFT, "WIN": MOD_WIN, "WINDOWS": MOD_WIN}
_HOTKEY_MOD_ORDER = (("CTRL", "Ctrl"), ("CONTROL", "Ctrl"), ("ALT", "Alt"),
                     ("SHIFT", "Shift"), ("WIN", "Win"), ("WINDOWS", "Win"))


def parse_hotkey(text):
    """'Ctrl+Alt+B' -> (modificadores, virtual-key) ou None se inválido."""
    if not isinstance(text, str):
        return None
    parts = [p.strip().upper() for p in text.split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods, key = 0, None
    for part in parts:
        if part in _HOTKEY_MODS:
            mods |= _HOTKEY_MODS[part]
        elif part in _HOTKEY_KEYS and key is None:
            key = _HOTKEY_KEYS[part]
        else:
            return None
    if not mods or key is None:
        return None
    return mods, key


def format_hotkey(text):
    """Forma canônica ('Ctrl+Alt+B') ou None se inválido."""
    if parse_hotkey(text) is None:
        return None
    parts = [p.strip().upper() for p in text.split("+") if p.strip()]
    names = []
    for token, nice in _HOTKEY_MOD_ORDER:
        if token in parts and nice not in names:
            names.append(nice)
    key = [p for p in parts if p not in _HOTKEY_MODS]
    return "+".join(names + key)


class HotkeyManager:
    """Atalhos globais opcionais; cada um chama um callback em thread própria."""

    def __init__(self, callbacks=None):
        self.callbacks = dict(callbacks or {})
        self.active = {}                 # ação -> combinação registrada
        self._thread = None
        self._tid = None

    def start(self, hotkeys):
        self.stop()
        self.active = {}
        if not IS_WIN:
            return self.active
        specs = {}
        for action in self.callbacks:
            text = (hotkeys or {}).get(action)
            spec = parse_hotkey(text) if text else None
            if spec is not None:
                specs[action] = (spec, format_hotkey(text) or text)
        if not specs:
            return self.active
        ready = threading.Event()

        def run():
            try:
                from ctypes import wintypes
                u = ctypes.WinDLL("user32", use_last_error=True)
                k = ctypes.WinDLL("kernel32", use_last_error=True)
                k.GetCurrentThreadId.restype = wintypes.DWORD
                u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT,
                                             wintypes.UINT]
                u.RegisterHotKey.restype = wintypes.BOOL
                u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
                u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                          wintypes.UINT, wintypes.UINT]
                u.GetMessageW.restype = ctypes.c_int
                self._tid = k.GetCurrentThreadId()
                ids = {}
                for i, (action, ((mods, vk), text)) in enumerate(specs.items(), 1):
                    if u.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk):
                        ids[i] = action
                        self.active[action] = text
                    else:
                        trace("atalhos", f"{action} ({text}) já está em uso por outro programa")
                ready.set()
                msg = wintypes.MSG()
                while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == WM_HOTKEY:
                        action = ids.get(int(msg.wParam))
                        cb = self.callbacks.get(action)
                        if cb is not None:
                            try:
                                cb()
                            except Exception as e:
                                log_error("atalho", action, "falhou:", e)
                for hk in ids:
                    try:
                        u.UnregisterHotKey(None, hk)
                    except Exception:
                        pass
            except Exception as e:
                log_error("atalhos de teclado falharam:", e)
                ready.set()

        self._thread = threading.Thread(target=run, daemon=True, name="atalhos")
        self._thread.start()
        ready.wait(1.5)
        return dict(self.active)

    def stop(self):
        tid, th = self._tid, self._thread
        self._tid, self._thread = None, None
        if IS_WIN and tid:
            try:
                u = ctypes.WinDLL("user32", use_last_error=True)
                u.PostThreadMessageW.argtypes = [ctypes.c_ulong, ctypes.c_uint,
                                                 ctypes.c_size_t, ctypes.c_ssize_t]
                u.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
        if th is not None and th.is_alive() and th is not threading.current_thread():
            th.join(1.0)


def restart_hotkeys(m):
    """(Re)registra os atalhos globais conforme a configuração atual do monitor."""
    mgr = getattr(m, "hotkeys", None)
    if mgr is None:
        return None

    def toggle_compact():
        m.config.set("compact", not m.config.data.get("compact", False))
        if m.on_update:
            m.on_update()

    mgr.callbacks = {"refresh": m.refresh.set, "compact": toggle_compact}
    mgr.start(m.config.data.get("hotkeys", {}))
    return mgr


# --------------------------------------------------------------------------
# Janela de configurações: navegação lateral, tema do Windows, controles
# próprios e pré-visualização ao vivo do widget
# --------------------------------------------------------------------------

_SETTINGS_LOCK = threading.Lock()
_SETTINGS_OPEN = False

SETTINGS_SECTIONS = (
    ("aparencia", "Aparência", "\uE790"),
    ("dispositivos", "Dispositivos", "\uE772"),
    ("avisos", "Avisos", "\uEA8F"),
    ("atalhos", "Atalhos", "\uE765"),
    ("preferencias", "Preferências", "\uE713"),
    ("sobre", "Sobre", "\uE946"),
)
SETTINGS_PAGE_INFO = {
    "aparencia": ("Aparência", "Como o widget aparece na barra de tarefas"),
    "dispositivos": ("Dispositivos", "Ações por aparelho, ordem manual e assistente"),
    "avisos": ("Avisos", "Escolha quando e como o Logi Bateria avisa você"),
    "atalhos": ("Atalhos", "Combinações globais para controlar o app pelo teclado"),
    "preferencias": ("Preferências", "Exporte, importe ou acesse seus dados"),
    "sobre": ("Sobre", "Informações, privacidade e compatibilidade"),
}
NOTIFY_MODE_SHORT = {"normal": "Normal", "discreto": "Discreta", "visual": "Só visual"}
NOTIFY_MODE_HINTS = {
    "normal": "Notificação do Windows que fica na tela por cerca de 8 segundos.",
    "discreto": "Notificação rápida, que some em cerca de 3 segundos.",
    "visual": "Sem notificação: só o widget e o ícone da bandeja mudam.",
}
SORT_LABELS_SHORT = {"icon": "Ícone", "pct": "Menor bateria", "name": "Nome",
                     "manual": "Manual"}
POLL_LABELS_SHORT = {15: "15 s", 30: "30 s", 60: "1 min", 120: "2 min", 300: "5 min"}


def settings_palette(dark):
    """Cores da janela de configurações (tema escuro ou claro)."""
    if dark:
        return {"bg": "#202020", "sidebar": "#1A1A1A", "card": "#2B2B2B", "border": "#3D3D3D",
                "text": "#F3F3F3", "muted": "#B4B4B4", "accent": "#4CC2FF",
                "accent_hover": "#70D0FF", "accent_text": "#00263A", "accent_soft": "#1F3D50",
                "hover": "#383838", "track": "#333333", "track_off": "#5C5C5C",
                "input_bg": "#1F1F1F", "danger": "#FF99A4", "ok": "#6CCB5F", "warn": "#F2C15A",
                "btn": "#3A3A3A", "scroll": "#5A5A5A"}
    return {"bg": "#F3F3F3", "sidebar": "#F7F7F7", "card": "#FFFFFF", "border": "#E0E0E0",
            "text": "#1B1B1B", "muted": "#5F5F5F", "accent": "#0F6CBD",
            "accent_hover": "#0C5FA6", "accent_text": "#FFFFFF", "accent_soft": "#E5F0FA",
            "hover": "#EDEDED", "track": "#E6E6E6", "track_off": "#8C8C8C",
            "input_bg": "#FFFFFF", "danger": "#C42B1C", "ok": "#0F7B0F", "warn": "#9D5D00",
            "btn": "#FFFFFF", "scroll": "#C6C6C6"}


def settings_preview_items():
    """Exemplos usados na pré-visualização (formato de render_widget)."""
    return [("headset", 32, False, False, False), ("mouse", 84, True, False, False, 35),
            ("keyboard", 12, False, False, True)]


def settings_preview_style(cfg):
    d = cfg.data
    return {"compact": bool(d.get("compact")), "hover": False, "scale": d.get("scale", 100),
            "color_normal": hex_to_rgb(d.get("color_normal")),
            "color_low": hex_to_rgb(d.get("color_low")), "frame": None,
            "show_eta": bool(d.get("show_eta_widget", True)),
            "animate_charge": bool(d.get("animate_charge", True))}


def settings_preview_image(cfg, dark=None, height=40):
    """Imagem do widget com as preferências atuais (para a janela de configurações)."""
    if dark is None:
        dark = taskbar_is_dark()
    return render_widget(settings_preview_items(), height, dark, settings_preview_style(cfg))


class _SettingsScrollbar(tk.Canvas):
    """Barra de rolagem fina, desenhada à mão (some quando não há o que rolar)."""

    def __init__(self, master, win, command):
        self.win = win
        self.command = command
        self.first = 0.0
        self.last = 1.0
        self._drag = None
        super().__init__(master, width=win.px(8), bg=win.pal["bg"], highlightthickness=0, bd=0)
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.bind("<Configure>", lambda e: self._paint())

    def set(self, first, last):
        self.first = float(first)
        self.last = float(last)
        self._paint()

    def _paint(self):
        self.delete("all")
        h = self.winfo_height()
        w = self.winfo_width()
        if h <= 1 or w <= 1 or (self.last - self.first) >= 0.999:
            return
        y0 = round(self.first * h)
        y1 = max(y0 + self.win.px(28), round(self.last * h))
        y1 = min(y1, h)
        if y1 - y0 < 2:
            return
        col = self.win.pal["scroll"]
        r = max(1, min(w // 2, (y1 - y0) // 2))
        x0 = max(0, (w - 2 * r) // 2)
        x1 = min(w, x0 + 2 * r)
        self.create_oval(x0, y0, x1, y0 + 2 * r, fill=col, outline=col)
        self.create_oval(x0, y1 - 2 * r, x1, y1, fill=col, outline=col)
        if y1 - y0 > 2 * r:
            self.create_rectangle(x0, y0 + r, x1, y1 - r, fill=col, outline=col)

    def _press(self, event):
        h = self.winfo_height() or 1
        y0, y1 = self.first * h, self.last * h
        if y0 <= event.y <= y1:
            self._drag = (event.y, self.first)
        else:
            span = self.last - self.first
            self.command("moveto", max(0.0, min(1.0 - span, event.y / h - span / 2)))

    def _move(self, event):
        if self._drag is None:
            return
        h = self.winfo_height() or 1
        span = self.last - self.first
        target = self._drag[1] + (event.y - self._drag[0]) / h
        self.command("moveto", max(0.0, min(1.0 - span, target)))


class _SettingsToggle(tk.Canvas):
    """Interruptor liga/desliga desenhado com PIL (borda arredondada e nítida)."""

    def __init__(self, master, win, value, command):
        self.win = win
        self.value = bool(value)
        self.command = command
        self._w, self._h = win.px(44), win.px(24)
        super().__init__(master, width=self._w, height=self._h, bg=win.pal["card"],
                         highlightthickness=2, highlightbackground=win.pal["card"],
                         highlightcolor=win.pal["accent"], bd=0, takefocus=1, cursor="hand2")
        self.bind("<Button-1>", self._click)
        self.bind("<space>", self._click)
        self.bind("<Return>", self._click)
        self._paint()

    def _paint(self):
        self.delete("all")
        self._img = self.win.toggle_image(self.value)
        self.create_image(0, 0, anchor="nw", image=self._img)

    def set_value(self, value, notify=False):
        value = bool(value)
        changed = value != self.value
        self.value = value
        self._paint()
        if notify and changed and self.command:
            self.command(value)

    def _click(self, event=None):
        self.focus_set()
        self.set_value(not self.value, notify=True)
        return "break"


class _SettingsSegmented(tk.Frame):
    """Escolha exclusiva em botões lado a lado (estilo segmentado moderno)."""

    def __init__(self, master, win, options, value, command, disabled=False, compact=False):
        self.win = win
        self.value = value
        self.command = command
        self.disabled = disabled
        p = win.pal
        super().__init__(master, bg=p["track"], highlightthickness=1,
                         highlightbackground=p["border"], bd=0)
        self.buttons = {}
        for val, label in options:
            b = tk.Button(self, text=label, bd=0, relief="flat", highlightthickness=1,
                          highlightbackground=p["track"], highlightcolor=p["accent"],
                          padx=win.px(6 if compact else 12), pady=win.px(3 if compact else 5),
                          cursor="hand2", command=lambda v=val: self.select(v))
            b.pack(side="left", padx=win.px(2), pady=win.px(2))
            b.bind("<Enter>", lambda e, v=val: self._hover(v, True))
            b.bind("<Leave>", lambda e, v=val: self._hover(v, False))
            self.buttons[val] = b
        self._paint()

    def _hover(self, val, on):
        if self.disabled or val == self.value:
            return
        p = self.win.pal
        bg = p["hover"] if on else p["track"]
        self.buttons[val].configure(bg=bg, activebackground=bg)

    def _paint(self):
        p = self.win.pal
        for val, b in self.buttons.items():
            if self.disabled:
                b.configure(state="disabled", bg=p["track"], fg=p["muted"],
                            disabledforeground=p["muted"], font=self.win.font(9),
                            activebackground=p["track"], activeforeground=p["muted"], cursor="arrow")
            elif val == self.value:
                b.configure(state="normal", bg=p["accent"], fg=p["accent_text"],
                            font=self.win.font(9, "bold"), activebackground=p["accent"],
                            activeforeground=p["accent_text"], cursor="hand2")
            else:
                b.configure(state="normal", bg=p["track"], fg=p["muted"], font=self.win.font(9),
                            activebackground=p["hover"], activeforeground=p["text"], cursor="hand2")

    def select(self, val):
        if self.disabled or val == self.value:
            return
        self.value = val
        self._paint()
        if self.command:
            self.command(val)

    def set_value(self, val):
        self.value = val
        self._paint()


class _SettingsStepper(tk.Frame):
    """Campo numérico com botões − e + (limite de bateria em %)."""

    def __init__(self, master, win, value, command, lo=1, hi=99):
        self.win = win
        self.command = command
        self.lo, self.hi = lo, hi
        self.value = max(lo, min(hi, int(value)))
        p = win.pal
        super().__init__(master, bg=p["card"])
        self.var = tk.StringVar(value=str(self.value))

        def step_btn(text, delta):
            b = tk.Button(self, text=text, font=win.font(10, "bold"), width=2, bd=0, relief="flat",
                          bg=p["btn"], fg=p["text"], activebackground=p["hover"],
                          activeforeground=p["text"], highlightthickness=1,
                          highlightbackground=p["border"], highlightcolor=p["accent"],
                          cursor="hand2", takefocus=1, command=lambda: self._step(delta))
            b.bind("<Enter>", lambda e, w=b: w.configure(bg=p["hover"]))
            b.bind("<Leave>", lambda e, w=b: w.configure(bg=p["btn"]))
            return b

        step_btn("\u2212", -1).pack(side="left")
        self.entry = tk.Entry(self, textvariable=self.var, width=3, justify="center",
                              font=win.font(10), bg=p["input_bg"], fg=p["text"],
                              insertbackground=p["text"], relief="flat", highlightthickness=1,
                              highlightbackground=p["border"], highlightcolor=p["accent"], bd=0)
        self.entry.pack(side="left", padx=win.px(6), ipady=win.px(3))
        tk.Label(self, text="%", bg=p["card"], fg=p["muted"], font=win.font(9)) \
            .pack(side="left", padx=(0, win.px(8)))
        step_btn("+", 1).pack(side="left")
        vcmd = (self.register(self._validate), "%P")
        self.entry.configure(validate="key", validatecommand=vcmd)
        self.entry.bind("<Return>", lambda e: self.commit())
        self.entry.bind("<FocusOut>", lambda e: self.commit())

    def _validate(self, text):
        return text == "" or (text.isdigit() and len(text) <= 3)

    def commit(self):
        text = self.var.get().strip()
        v = max(self.lo, min(self.hi, int(text))) if text.isdigit() else self.value
        self.var.set(str(v))
        if v != self.value:
            self.value = v
            if self.command:
                self.command(v)

    def _step(self, delta):
        self.commit()
        v = max(self.lo, min(self.hi, self.value + delta))
        if v != self.value:
            self.value = v
            self.var.set(str(v))
            if self.command:
                self.command(v)


class _SettingsColorPicker(tk.Frame):
    """Amostra de cor + nome; clicar abre o menu com as cores prontas."""

    def __init__(self, master, win, value, command, auto_label="Automática"):
        self.win = win
        self.value = value
        self.command = command
        self.auto_label = auto_label
        self._menu = None
        p = win.pal
        super().__init__(master, bg=p["card"], cursor="hand2", takefocus=1,
                         highlightthickness=1, highlightbackground=p["border"],
                         highlightcolor=p["accent"])
        self.swatch = tk.Canvas(self, width=win.px(18), height=win.px(18), bg=p["card"],
                                highlightthickness=0, bd=0)
        self.swatch.pack(side="left", padx=(win.px(8), win.px(6)), pady=win.px(5))
        self.label = tk.Label(self, bg=p["card"], fg=p["text"], font=win.font(9))
        self.label.pack(side="left")
        self.arrow = tk.Label(self, text="\uE70D", bg=p["card"], fg=p["muted"],
                              font=(win.glyph_family, 8))
        self.arrow.pack(side="left", padx=(win.px(8), win.px(8)))
        for w in (self, self.swatch, self.label, self.arrow):
            w.bind("<Button-1>", lambda e: self._open())
            w.bind("<space>", lambda e: self._open())
            w.bind("<Return>", lambda e: self._open())
        self.bind("<Enter>", lambda e: self.configure(highlightbackground=p["accent"]))
        self.bind("<Leave>", lambda e: self.configure(highlightbackground=p["border"]))
        self._refresh()

    def _refresh(self):
        self.swatch.delete("all")
        self._img = self.win.swatch_image(self.value)
        self.swatch.create_image(0, 0, anchor="nw", image=self._img)
        self.label.configure(text=self.win.color_text(self.value, self.auto_label))

    def _open(self):
        if self.focus_get() is not self:
            self.focus_set()
        p = self.win.pal
        px = self.win.px
        menu = tk.Menu(self, tearoff=0, bg=p["card"], fg=p["text"], bd=0, relief="flat",
                       activebackground=p["accent"], activeforeground=p["accent_text"],
                       activeborderwidth=0, font=self.win.font(9))
        imgs = []
        img_auto = self.win.swatch_image(None, size=px(14), radius=3)
        imgs.append(img_auto)
        menu.add_command(label=self.auto_label, image=img_auto, compound="left",
                         command=lambda: self._choose(None))
        menu.add_separator()
        for label, hx in PRESET_COLORS:
            img = self.win.swatch_image(hx, size=px(14), radius=3)
            imgs.append(img)
            menu.add_command(label=label, image=img, compound="left",
                             command=lambda h=hx: self._choose(h))
        menu.add_separator()
        menu.add_command(label="Outra cor...", command=self._custom)
        self._menu = (menu, imgs)
        try:
            menu.tk_popup(self.winfo_rootx(),
                          self.winfo_rooty() + self.winfo_height() + px(2))
        finally:
            menu.grab_release()

    def _choose(self, hx):
        if hx == self.value:
            return
        self.value = hx
        self._refresh()
        if self.command:
            self.command(hx)

    def _custom(self):
        from tkinter import colorchooser
        _, hx = colorchooser.askcolor(color=self.value or "#FFFFFF", title="Escolher cor",
                                      parent=self.win.root)
        if hx:
            self._choose(hx.upper())


class SettingsWindow:
    """Janela de configurações: constrói a interface Tk sobre um root já criado."""

    def __init__(self, root, m, n_monitors=0):
        self.root = root
        self.m = m
        self.cfg = m.config
        self.n_monitors = n_monitors
        self.pal = settings_palette(apps_are_dark())
        self.taskbar_dark = taskbar_is_dark()
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self._imgs = {}
        families = set(tkfont.families(root))
        self.family = "Segoe UI" if "Segoe UI" in families else "TkDefaultFont"
        self.glyph_family = "Segoe MDL2 Assets" if "Segoe MDL2 Assets" in families else self.family
        self.mono = next((f for f in ("Cascadia Mono", "Consolas", "Courier New") if f in families),
                         self.family)
        self._page = None
        self._flush = None
        self._preview_lbl = None
        self._status_lbl = None
        self._status_reset = None
        self._prefs_msg = None
        self._hk_rows = {}
        self._hk_status_lbl = None
        self._sobre_msg = None
        self._update_msg = None
        self._copy_sha_btn = None
        self._last_update_info = None
        self._update_running = False
        self._compat_running = False
        self._nav_items = {}
        self._build()
        self.show_page("aparencia")

    # ---- utilidades de escala, fonte e imagens ----

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def font(self, size, weight="normal"):
        return (self.family, size, weight) if weight != "normal" else (self.family, size)

    def _photo(self, img):
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode("ascii"))

    def toggle_image(self, on):
        key = ("toggle", bool(on))
        if key not in self._imgs:
            p = self.pal
            w, h = self.px(44), self.px(24)
            k = 4
            W, Hh = w * k, h * k
            im = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            r = Hh // 2
            track = p["accent"] if on else p["track_off"]
            d.rounded_rectangle((0, 0, W - 1, Hh - 1), radius=r, fill=track)
            pad = max(2 * k, round(Hh * 0.10))
            kd = Hh - 2 * pad
            kx = (Hh // 2 - kd // 2) if not on else (W - Hh // 2 - kd // 2)
            ky = Hh // 2 - kd // 2
            d.ellipse((kx, ky + k, kx + kd, ky + kd + k), fill=(0, 0, 0, 70))
            d.ellipse((kx, ky, kx + kd, ky + kd), fill=(255, 255, 255, 255))
            self._imgs[key] = self._photo(im.resize((w, h), Image.LANCZOS))
        return self._imgs[key]

    def swatch_image(self, hx, size=None, radius=4):
        size = size or self.px(18)
        key = ("swatch", hx, size)
        if key not in self._imgs:
            p = self.pal
            k = 4 if size >= 12 else 6
            S = size * k
            mask = Image.new("L", (S, S), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=radius * k, fill=255)
            if hx is None:
                im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                d.rectangle((0, 0, S // 2, S), fill=(238, 238, 238, 255))
                d.rectangle((S // 2, 0, S, S), fill=(48, 48, 48, 255))
                im.putalpha(mask)
            else:
                rgb = hex_to_rgb(hx) or (128, 128, 128)
                im = Image.new("RGBA", (S, S), rgb + (255,))
                im.putalpha(mask)
            d = ImageDraw.Draw(im)
            edge = p["muted"] if hx is None else (140, 140, 140, 255)
            d.rounded_rectangle((0, 0, S - 1, S - 1), radius=radius * k, outline=edge,
                                width=max(1, k // 2))
            self._imgs[key] = self._photo(im.resize((size, size), Image.LANCZOS))
        return self._imgs[key]

    def color_text(self, hx, auto_label="Automática"):
        if not hx:
            return auto_label
        for label, h in PRESET_COLORS:
            if h.upper() == hx.upper():
                return label
        return hx.upper()

    # ---- construção da janela ----

    def _build(self):
        p = self.pal
        px = self.px
        root = self.root
        root.title("Logi Bateria — Configurações")
        root.configure(bg=p["bg"])
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        minw, minh = min(px(820), sw - px(20)), min(px(560), sh - px(60))
        root.minsize(max(px(640), minw), max(px(480), minh))
        w = min(px(920), sw - px(40))
        h = min(px(660), sh - px(80))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 3)
        root.geometry(f"{w}x{h}+{x}+{y}")

        body = tk.Frame(root, bg=p["bg"])
        body.pack(fill="both", expand=True)

        side = tk.Frame(body, bg=p["sidebar"], width=px(208))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(body, bg=p["border"], width=1).pack(side="left", fill="y")
        tk.Label(side, text="Logi Bateria", bg=p["sidebar"], fg=p["text"],
                 font=self.font(13, "bold")).pack(anchor="w", padx=px(20), pady=(px(22), 0))
        tk.Label(side, text="Configurações", bg=p["sidebar"], fg=p["muted"],
                 font=self.font(9)).pack(anchor="w", padx=px(20), pady=(0, px(18)))
        nav = tk.Frame(side, bg=p["sidebar"])
        nav.pack(fill="x")
        for key, label, glyph in SETTINGS_SECTIONS:
            outer = tk.Frame(nav, bg=p["sidebar"], cursor="hand2")
            outer.pack(fill="x")
            bar = tk.Frame(outer, bg=p["sidebar"], width=px(3))
            bar.pack(side="left", fill="y")
            inner = tk.Frame(outer, bg=p["sidebar"])
            inner.pack(side="left", fill="x", expand=True, padx=(px(13), px(10)), pady=px(9))
            icon = tk.Label(inner, text=glyph, bg=p["sidebar"], fg=p["muted"],
                            font=(self.glyph_family, 11))
            icon.pack(side="left")
            lbl = tk.Label(inner, text=label, bg=p["sidebar"], fg=p["text"],
                           font=self.font(10), anchor="w")
            lbl.pack(side="left", padx=(px(12), 0))
            for wdg in (outer, bar, inner, icon, lbl):
                wdg.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            for wdg in (outer, inner, icon, lbl):
                wdg.bind("<Enter>", lambda e, k=key: self._nav_hover(k, True))
                wdg.bind("<Leave>", lambda e, k=key: self._nav_hover(k, False))
            self._nav_items[key] = {"outer": outer, "bar": bar, "inner": inner,
                                    "icon": icon, "label": lbl}
        tk.Label(side, text=f"Versão {APP_VERSION}", bg=p["sidebar"], fg=p["muted"],
                 font=self.font(8)).pack(side="bottom", anchor="w", padx=px(20), pady=px(16))

        right = tk.Frame(body, bg=p["bg"])
        right.pack(side="left", fill="both", expand=True)
        head = tk.Frame(right, bg=p["bg"])
        head.pack(fill="x", padx=px(26), pady=(px(20), px(8)))
        self.title_lbl = tk.Label(head, text="", bg=p["bg"], fg=p["text"],
                                  font=self.font(16, "bold"), anchor="w")
        self.title_lbl.pack(anchor="w")
        self.sub_lbl = tk.Label(head, text="", bg=p["bg"], fg=p["muted"],
                                font=self.font(9), anchor="w")
        self.sub_lbl.pack(anchor="w", pady=(px(2), 0))

        area = tk.Frame(right, bg=p["bg"])
        area.pack(fill="both", expand=True, padx=(px(26), px(14)))
        self.canvas = tk.Canvas(area, bg=p["bg"], highlightthickness=0, bd=0)
        self.vbar = _SettingsScrollbar(area, self, self.canvas.yview)
        self.vbar.pack(side="right", fill="y", padx=(px(4), 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=p["bg"])
        self._inner_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfigure(self._inner_id, width=e.width))

        foot = tk.Frame(right, bg=p["bg"])
        foot.pack(fill="x", padx=px(26), pady=(px(10), px(16)))
        self._status_lbl = tk.Label(foot, text="As alterações são salvas automaticamente",
                                    bg=p["bg"], fg=p["muted"], font=self.font(9), anchor="w")
        self._status_lbl.pack(side="left")
        close_btn = tk.Button(foot, text="Fechar", command=self.close, font=self.font(9, "bold"),
                              bg=p["accent"], fg=p["accent_text"], activebackground=p["accent_hover"],
                              activeforeground=p["accent_text"], bd=0, relief="flat",
                              padx=px(22), pady=px(7), cursor="hand2", highlightthickness=1,
                              highlightbackground=p["accent"], highlightcolor=p["text"])
        close_btn.pack(side="right")
        help_btn = tk.Button(foot, text="Ajuda / Manual... (F1)", command=open_help,
                             font=self.font(9), bg=p["btn"], fg=p["text"],
                             activebackground=p["hover"], activeforeground=p["text"],
                             bd=0, relief="flat", padx=px(14), pady=px(7), cursor="hand2",
                             highlightthickness=1, highlightbackground=p["border"],
                             highlightcolor=p["accent"])
        help_btn.pack(side="right", padx=(0, px(8)))
        close_btn.bind("<Enter>", lambda e: close_btn.configure(bg=p["accent_hover"],
                                                                activebackground=p["accent_hover"]))
        close_btn.bind("<Leave>", lambda e: close_btn.configure(bg=p["accent"],
                                                                activebackground=p["accent"]))

        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda e: self.close())
        root.bind("<F1>", lambda e: open_help())
        root.bind_all("<MouseWheel>", self._on_wheel)
        try:
            root.attributes("-topmost", True)
            root.after(800, self._release_topmost)
        except Exception:
            pass

    def _release_topmost(self):
        try:
            self.root.attributes("-topmost", False)
        except Exception:
            pass

    # ---- navegação e estado ----

    def _nav_hover(self, key, on):
        if key == self._page:
            return
        self._paint_nav(hover=key if on else None)

    def _paint_nav(self, hover=None):
        p = self.pal
        for key, parts in self._nav_items.items():
            if key == self._page:
                bg, fg, bar = p["accent_soft"], p["accent"], p["accent"]
            elif key == hover:
                bg, fg, bar = p["hover"], p["text"], p["sidebar"]
            else:
                bg, fg, bar = p["sidebar"], p["text"], p["sidebar"]
            for wdg in (parts["outer"], parts["inner"], parts["icon"], parts["label"]):
                wdg.configure(bg=bg)
            parts["icon"].configure(fg=fg if key == self._page else p["muted"])
            parts["label"].configure(fg=fg, font=self.font(10, "bold" if key == self._page else "normal"))
            parts["bar"].configure(bg=bar)

    def show_page(self, key):
        if key not in SETTINGS_PAGE_INFO:
            key = "aparencia"
        if self._flush:
            try:
                self._flush()
            except Exception as e:
                log_error("configurações: aplicar pendências falhou:", e)
            self._flush = None
        self._page = key
        for wdg in self.inner.winfo_children():
            wdg.destroy()
        self._preview_lbl = None
        self._prefs_msg = None
        self._hk_rows = {}
        self._hk_status_lbl = None
        self._sobre_msg = None
        self._update_msg = None
        self._copy_sha_btn = None
        self._last_update_info = None
        self._paint_nav()
        title, sub = SETTINGS_PAGE_INFO[key]
        self.title_lbl.configure(text=title)
        self.sub_lbl.configure(text=sub)
        builder = getattr(self, f"_page_{key}", None)
        if builder:
            builder()
        self.canvas.yview_moveto(0)
        self.refresh_preview()

    def close(self):
        if self._flush:
            try:
                self._flush()
            except Exception:
                pass
            self._flush = None
        if self._status_reset:
            try:
                self.root.after_cancel(self._status_reset)
            except Exception:
                pass
            self._status_reset = None
        try:
            self.root.unbind_all("<MouseWheel>")
        except Exception:
            pass
        self._preview_lbl = None
        self._prefs_msg = None
        self._hk_status_lbl = None
        self._sobre_msg = None
        self._update_msg = None
        self._copy_sha_btn = None
        self._last_update_info = None
        self._nav_items.clear()
        self._hk_rows.clear()
        self._imgs.clear()
        try:
            self.root.destroy()
        except Exception:
            pass

    def _on_wheel(self, event):
        try:
            bbox = self.canvas.bbox("all")
            if not bbox or (bbox[3] - bbox[1]) <= self.canvas.winfo_height():
                return
            delta = int(-event.delta / 120) if event.delta else 0
            if delta:
                self.canvas.yview_scroll(delta * 3, "units")
        except Exception:
            pass

    def flash(self, text="Salvo \u2713", color=None, delay=1800):
        try:
            if self._status_reset:
                self.root.after_cancel(self._status_reset)
                self._status_reset = None
            self._status_lbl.configure(text=text, fg=color or self.pal["ok"])
            self._status_reset = self.root.after(delay, self._reset_status)
        except Exception:
            pass

    def _reset_status(self):
        self._status_reset = None
        try:
            self._status_lbl.configure(text="As alterações são salvas automaticamente",
                                       fg=self.pal["muted"])
        except Exception:
            pass

    def refresh_preview(self, *_):
        if self._preview_lbl is None:
            return
        try:
            img = settings_preview_image(self.cfg, self.taskbar_dark, height=self.px(40))
            photo = self._photo(img)
            self._preview_lbl.configure(image=photo)
            self._preview_lbl.image = photo
        except Exception as e:
            log_error("pré-visualização falhou:", e)

    def _notify_update(self):
        if self.m.on_update:
            try:
                self.m.on_update()
            except Exception as e:
                log_error("atualizar após configuração falhou:", e)

    def _changed(self, saved=True):
        self.refresh_preview()
        self._notify_update()
        if saved:
            self.flash()

    def _set_cfg(self, key, value):
        self.cfg.set(key, value)
        self._changed()

    # ---- blocos visuais (cards, linhas, botões) ----

    def _page_wrap(self):
        wrap = tk.Frame(self.inner, bg=self.pal["bg"])
        wrap.pack(fill="x", padx=(0, self.px(10)), pady=(self.px(2), self.px(8)))
        return wrap

    def _card(self, parent, title=None, desc=None):
        p = self.pal
        px = self.px
        outer = tk.Frame(parent, bg=p["card"], highlightbackground=p["border"],
                         highlightthickness=1)
        outer.pack(fill="x", pady=(0, px(14)))
        inner = tk.Frame(outer, bg=p["card"])
        inner.pack(fill="x", padx=px(18), pady=px(14))
        if title:
            tk.Label(inner, text=title, bg=p["card"], fg=p["text"],
                     font=self.font(10, "bold"), anchor="w").pack(fill="x")
        if desc:
            dl = tk.Label(inner, text=desc, bg=p["card"], fg=p["muted"], font=self.font(9),
                          anchor="w", justify="left", wraplength=px(500))
            dl.pack(fill="x", pady=(px(3), 0))

            def _wrap_desc(e, lbl=dl):
                try:
                    lbl.configure(wraplength=max(px(180), e.width - px(2)))
                except Exception:
                    pass

            inner.bind("<Configure>", _wrap_desc)
        body = tk.Frame(inner, bg=p["card"])
        body.pack(fill="x", pady=(px(10) if (title or desc) else 0, 0))
        return outer, body

    def _setting(self, body, label, hint=None, first=False):
        p = self.pal
        px = self.px
        if not first:
            tk.Frame(body, bg=p["border"], height=1).pack(fill="x", pady=px(12))
        row = tk.Frame(body, bg=p["card"])
        row.pack(fill="x")
        left = tk.Frame(row, bg=p["card"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=label, bg=p["card"], fg=p["text"], font=self.font(10),
                 anchor="w", justify="left").pack(anchor="w")
        hint_lbl = None
        if hint:
            hint_lbl = tk.Label(left, text=hint, bg=p["card"], fg=p["muted"], font=self.font(8),
                                anchor="w", justify="left", wraplength=px(250))
            hint_lbl.pack(anchor="w", pady=(px(2), 0))

            def _wrap_hint(e, lbl=hint_lbl):
                try:
                    lbl.configure(wraplength=max(px(120), e.width - px(2)))
                except Exception:
                    pass

            left.bind("<Configure>", _wrap_hint)
        right = tk.Frame(row, bg=p["card"])
        right.pack(side="right", anchor="n", padx=(px(14), 0))
        return {"row": row, "left": left, "right": right, "hint": hint_lbl}

    def _button(self, parent, text, command, primary=False, padx=14, pady=6):
        p = self.pal
        px = self.px
        if primary:
            b = tk.Button(parent, text=text, command=command, font=self.font(9, "bold"),
                          bg=p["accent"], fg=p["accent_text"], activebackground=p["accent_hover"],
                          activeforeground=p["accent_text"], bd=0, relief="flat", padx=px(padx),
                          pady=px(pady), cursor="hand2", highlightthickness=1,
                          highlightbackground=p["accent"], highlightcolor=p["text"])
            b.bind("<Enter>", lambda e: b.configure(bg=p["accent_hover"]))
            b.bind("<Leave>", lambda e: b.configure(bg=p["accent"]))
            return b
        b = tk.Button(parent, text=text, command=command, font=self.font(9),
                      bg=p["btn"], fg=p["text"], activebackground=p["hover"],
                      activeforeground=p["text"], bd=0, relief="flat", padx=px(padx),
                      pady=px(pady), cursor="hand2", highlightthickness=1,
                      highlightbackground=p["border"], highlightcolor=p["accent"])
        b.bind("<Enter>", lambda e: b.configure(bg=p["hover"]) if str(b["state"]) == "normal" else None)
        b.bind("<Leave>", lambda e: b.configure(bg=p["btn"]) if str(b["state"]) == "normal" else None)
        return b

    def _link(self, parent, text, command):
        p = self.pal
        b = tk.Button(parent, text=text, command=command, font=self.font(9), bg=p["card"],
                      fg=p["accent"], activebackground=p["card"], activeforeground=p["accent_hover"],
                      bd=0, relief="flat", padx=self.px(2), pady=self.px(2), cursor="hand2",
                      highlightthickness=1, highlightbackground=p["card"],
                      highlightcolor=p["accent"])
        b.bind("<Enter>", lambda e: b.configure(fg=p["accent_hover"]))
        b.bind("<Leave>", lambda e: b.configure(fg=p["accent"]))
        return b

    def _card_footer(self, body, text, command):
        p = self.pal
        tk.Frame(body, bg=p["border"], height=1).pack(fill="x", pady=(self.px(12), self.px(9)))
        b = self._link(body, text, command)
        b.pack(anchor="w")
        return b

    # ---- páginas ----

    def _page_aparencia(self):
        p = self.pal
        px = self.px
        wrap = self._page_wrap()
        cfg = self.cfg

        # pré-visualização fixa no topo, com faixa imitando a barra de tarefas
        outer = tk.Frame(wrap, bg=p["card"], highlightbackground=p["border"], highlightthickness=1)
        outer.pack(fill="x", pady=(0, px(14)))
        inner = tk.Frame(outer, bg=p["card"])
        inner.pack(fill="x", padx=px(18), pady=px(14))
        tk.Label(inner, text="Pré-visualização ao vivo", bg=p["card"], fg=p["text"],
                 font=self.font(10, "bold"), anchor="w").pack(fill="x")
        tk.Label(inner, text="Exemplos: fone, mouse e teclado — o teclado está com bateria baixa.",
                 bg=p["card"], fg=p["muted"], font=self.font(8), anchor="w").pack(fill="x",
                                                                                  pady=(px(2), 0))
        tb = "#1C1C1C" if self.taskbar_dark else "#F3F3F3"
        strip = tk.Frame(inner, bg=tb, highlightbackground=p["border"],
                         highlightthickness=1)
        strip.pack(fill="x", pady=(px(10), 0))
        self._preview_lbl = tk.Label(strip, bg=tb)
        self._preview_lbl.pack(side="right", padx=px(16), pady=px(12))

        _, body = self._card(wrap, "Widget")
        r = self._setting(body, "Modo compacto",
                          "Mostra só o ícone e uma barra de nível; passe o mouse para ver a porcentagem.",
                          first=True)
        _SettingsToggle(r["right"], self, cfg.data.get("compact"),
                        lambda v: self._set_cfg("compact", v)).pack(side="left")

        r = self._setting(body, "Tempo estimado no widget",
                          "Mostra um sufixo curto (ex.: ≈35m) ao lado da carga no modo completo; "
                          "o menu e o tooltip continuam mostrando o tempo.")
        _SettingsToggle(r["right"], self, cfg.data.get("show_eta_widget", True),
                        lambda v: self._set_cfg("show_eta_widget", v)).pack(side="left")

        r = self._setting(body, "Animar carga",
                          "Faz a bateria encher enquanto o aparelho carrega. Desligue para manter "
                          "o desenho parado.")
        _SettingsToggle(r["right"], self, cfg.data.get("animate_charge", True),
                        lambda v: self._set_cfg("animate_charge", v)).pack(side="left")

        seg_opts = [(s, f"{s}%") for s in SCALES]
        r = self._setting(body, "Tamanho", "Escala dos ícones e do texto na barra de tarefas.")
        _SettingsSegmented(r["right"], self, seg_opts, cfg.data.get("scale", 100),
                           lambda v: self._set_cfg("scale", int(v))).pack(side="left")

        sort_opts = [(k, SORT_LABELS_SHORT.get(k, label)) for k, label in SORT_MODES]
        r = self._setting(body, "Ordenar aparelhos",
                          "Ordem em que aparecem no widget. No modo manual, use o menu do widget em "
                          "Dispositivos > Mover para cima/baixo.")
        _SettingsSegmented(r["right"], self, sort_opts, cfg.data.get("sort", "icon"),
                           lambda v: self._set_cfg("sort", v)).pack(side="left")

        poll_values = list(POLL_PRESETS)
        cur_poll = cfg.data.get("poll_seconds", POLL_SECONDS)
        if cur_poll not in poll_values:
            poll_values.append(cur_poll)
            poll_values.sort()
        poll_opts = [(s, POLL_LABELS_SHORT.get(s, f"{s} s")) for s in poll_values]
        r = self._setting(body, "Atualizar a cada",
                          "Enquanto algum aparelho carrega, a leitura é feita a cada 15 s.")
        _SettingsSegmented(r["right"], self, poll_opts, cur_poll,
                           lambda v: self._set_cfg("poll_seconds", int(v))).pack(side="left")

        if self.n_monitors > 1:
            mon_opts = [(i, f"Tela {i + 1}") for i in range(self.n_monitors)]
            r = self._setting(body, "Monitor", "Tela em que o widget aparece (Tela 1 = principal).")
            _SettingsSegmented(r["right"], self, mon_opts, cfg.data.get("monitor", 0),
                               lambda v: self._set_cfg("monitor", int(v))).pack(side="left")

        self._card_footer(body, "Restaurar aparência padrão", self._reset_look)

        _, body = self._card(wrap, "Cores")
        r = self._setting(body, "Cor do texto e dos ícones",
                          "Automática segue o tema claro ou escuro da barra de tarefas.", first=True)
        _SettingsColorPicker(r["right"], self, cfg.data.get("color_normal"),
                             lambda v: self._set_color("color_normal", v),
                             auto_label="Automática").pack(side="left")
        r = self._setting(body, "Cor de bateria baixa",
                          "Usada quando a bateria fica no limite de aviso ou abaixo dele.")
        _SettingsColorPicker(r["right"], self, cfg.data.get("color_low"),
                             lambda v: self._set_color("color_low", v),
                             auto_label="Padrão (vermelho)").pack(side="left")

    def _set_color(self, key, value):
        self.cfg.set(key, value)
        self._changed()

    def _reset_look(self):
        self.cfg.reset_look()
        self.show_page("aparencia")
        self._changed()

    def _rename_device_dialog(self, name):
        from tkinter import simpledialog
        try:
            text = simpledialog.askstring(
                "Renomear dispositivo",
                f"Nome a exibir no lugar de:\n{name}\n\nDeixe em branco para usar o nome original.",
                initialvalue=self.cfg.display_name(name), parent=self.root)
        except Exception as e:
            log_error("renomear aparelho falhou:", e)
            return
        if text is None:
            return
        apply_device_rename(self.cfg, name, text)
        self.show_page("dispositivos")
        self._changed()

    def _reset_device_name(self, name):
        self.cfg.set_name(name, "")
        self.show_page("dispositivos")
        self._changed()

    def _toggle_device_hidden(self, name):
        self.cfg.toggle_hidden(name)
        self.show_page("dispositivos")
        self._changed()

    def _move_device(self, name, delta):
        try:
            names = [n for n, _ in self.m.ordered_devices()]
        except Exception:
            names = []
        if self.cfg.move_device(name, names, delta):
            self.show_page("dispositivos")
            self._changed()

    def _use_general_threshold(self, name):
        self.cfg.set_threshold(name, None)
        self.show_page("dispositivos")
        self._changed()

    def _page_dispositivos(self):
        p = self.pal
        px = self.px
        wrap = self._page_wrap()
        cfg = self.cfg
        device_commits = []

        def flush_devices():
            for commit in device_commits:
                commit()

        self._flush = flush_devices

        _, body = self._card(wrap, "Assistente de compatibilidade",
                             "Se algum aparelho não aparece no widget, siga um passo a passo "
                             "com dicas de conexão e, no final, gere o relatório para enviar "
                             "ao projeto.")
        self._button(body, "Meu aparelho não aparece...",
                     lambda: open_troubleshoot_assistant(), primary=True).pack(anchor="w")

        _, legend = self._card(wrap, "Como ler esta página",
                               "\n".join((APPROX_HINT, STALE_HINT, HIDDEN_HINT)))

        try:
            names = list(self.m.config_device_names())
        except Exception:
            names = []

        if not names:
            _, body = self._card(wrap, "Aparelhos",
                                 "Nenhum aparelho conhecido ainda. Assim que o Logi Bateria "
                                 "encontrar algum, as ações por aparelho aparecem aqui.")
            return

        try:
            ordered_names = [n for n, _ in self.m.ordered_devices()]
        except Exception:
            ordered_names = []
        try:
            readings = dict(self.m.devices)
        except Exception:
            readings = {}

        _, body = self._card(wrap, "Aparelhos",
                             "Renomeie, mostre/oculte, escolha o ícone, teste a leitura, "
                             "ajuste a ordem manual e o limite individual de cada aparelho. "
                             "Tudo o que estiver aqui também continua no menu do widget.")
        first_device = True
        for name in names:
            if not first_device:
                tk.Frame(body, bg=p["border"], height=1).pack(fill="x", pady=px(14))
            first_device = False
            hidden = cfg.is_hidden(name)
            r = readings.get(name)
            try:
                kind = self.m.kind_of(name)
            except Exception:
                kind = device_kind(name)
            info = [f"Tipo: {KIND_LABELS.get(kind, kind)}"]
            info += device_settings_info(
                name, r, hidden=hidden, approx=name in APPROX_NAMES,
                original=name in cfg.data.get("names", {}))

            tk.Label(body, text=cfg.display_name(name), bg=p["card"], fg=p["text"],
                     font=self.font(11, "bold"), anchor="w").pack(fill="x")
            tk.Label(body, text=" · ".join(info), bg=p["card"], fg=p["muted"],
                     font=self.font(8), anchor="w", justify="left",
                     wraplength=px(500)).pack(fill="x", pady=(px(2), px(8)))

            row = tk.Frame(body, bg=p["card"])
            row.pack(fill="x")
            self._button(row, "Renomear...",
                         lambda n=name: self._rename_device_dialog(n)).pack(side="left")
            self._button(row, "Mostrar no widget" if hidden else "Ocultar do widget",
                         lambda n=name: self._toggle_device_hidden(n)).pack(
                side="left", padx=(px(6), 0))
            self._button(row, "Testar leitura",
                         lambda n=name: test_device_async(self.m, n)).pack(
                side="left", padx=(px(6), 0))
            if name in cfg.data.get("names", {}):
                self._link(row, "Voltar ao nome original",
                           lambda n=name: self._reset_device_name(n)).pack(side="right")

            if not hidden and name in ordered_names:
                idx = ordered_names.index(name)
                row2 = tk.Frame(body, bg=p["card"])
                row2.pack(fill="x", pady=(px(6), 0))
                up = self._button(row2, "Mover para cima",
                                  lambda n=name: self._move_device(n, -1))
                down = self._button(row2, "Mover para baixo",
                                    lambda n=name: self._move_device(n, 1))
                if idx <= 0:
                    up.configure(state="disabled", disabledforeground=p["muted"],
                                 cursor="arrow")
                if idx >= len(ordered_names) - 1:
                    down.configure(state="disabled", disabledforeground=p["muted"],
                                   cursor="arrow")
                up.pack(side="left")
                down.pack(side="left", padx=(px(6), 0))

            tk.Frame(body, bg=p["border"], height=1).pack(fill="x", pady=(px(10), px(9)))
            tk.Label(body, text="Ícone", bg=p["card"], fg=p["text"],
                     font=self.font(10), anchor="w").pack(fill="x")
            tk.Label(body, text="Ícone exibido no widget para este aparelho.",
                     bg=p["card"], fg=p["muted"], font=self.font(8), anchor="w").pack(
                fill="x", pady=(px(1), px(6)))
            icon_opts = [(None, "Automático")] + [
                (k, SHORT_KIND_LABELS.get(k, KIND_LABELS.get(k, k))) for k in KIND_ORDER]

            def set_icon(v, n=name):
                cfg.set_icon(n, v)
                self._changed()

            _SettingsSegmented(body, self, icon_opts, cfg.data["icons"].get(name),
                               set_icon, compact=True).pack(anchor="w")

            tk.Frame(body, bg=p["border"], height=1).pack(fill="x", pady=(px(10), px(9)))
            thr = tk.Frame(body, bg=p["card"])
            thr.pack(fill="x")
            tleft = tk.Frame(thr, bg=p["card"])
            tleft.pack(side="left", fill="x", expand=True)
            tk.Label(tleft, text="Limite de aviso", bg=p["card"], fg=p["text"],
                     font=self.font(10), anchor="w").pack(anchor="w")
            own = name in cfg.data.get("thresholds", {})
            thr_hint = (f"Limite individual: {cfg.threshold(name)}%" if own
                        else f"Usando o limite geral ({cfg.data['low_threshold']}%)")
            hint_lbl = tk.Label(tleft, text=thr_hint, bg=p["card"], fg=p["muted"],
                                font=self.font(8), anchor="w", justify="left")
            hint_lbl.pack(anchor="w", pady=(px(2), 0))
            tright = tk.Frame(thr, bg=p["card"])
            tright.pack(side="right", anchor="n", padx=(px(12), 0))

            def set_dev(v, n=name, h=hint_lbl):
                cfg.set_threshold(n, int(v))
                h.configure(text=f"Limite individual: {int(v)}%")
                self._changed()

            btn_gen = self._button(tright, "Usar limite geral",
                                   lambda n=name: self._use_general_threshold(n),
                                   padx=9, pady=4)
            btn_gen.pack(side="right", padx=(px(6), 0))
            dev_stepper = _SettingsStepper(tright, self, cfg.threshold(name), set_dev)
            dev_stepper.pack(side="right")
            device_commits.append(dev_stepper.commit)

    def _page_avisos(self):
        p = self.pal
        px = self.px
        wrap = self._page_wrap()
        cfg = self.cfg
        muted = bool(cfg.data.get("mute_all"))
        mode = notify_mode_of(cfg)

        _, body = self._card(wrap, "Notificações",
                             "Como o Logi Bateria avisa quando a bateria fica baixa, quando carrega "
                             "e quando há novidades.")
        r = self._setting(body, "Estilo das notificações", NOTIFY_MODE_HINTS.get(mode, ""),
                          first=True)
        mode_opts = [(k, NOTIFY_MODE_SHORT.get(k, label)) for k, label in NOTIFY_MODES]

        def set_mode(v):
            cfg.set("notify_mode", v)
            if r["hint"] is not None:
                r["hint"].configure(text=NOTIFY_MODE_HINTS.get(v, ""))
            self._changed()

        _SettingsSegmented(r["right"], self, mode_opts, mode, set_mode,
                           disabled=muted).pack(side="left")

        r = self._setting(body, "Testar notificação", "Mostra um aviso de exemplo no estilo escolhido.")
        test_btn = self._button(r["right"], "Testar aviso", self._test_alert)
        if muted:
            test_btn.configure(state="disabled", disabledforeground=p["muted"], cursor="arrow")
        test_btn.pack(side="left")

        def set_mute(v):
            cfg.set("mute_all", v)
            self.show_page("avisos")
            self._changed()

        r = self._setting(body, "Silenciar todos os avisos",
                          "Nenhuma notificação nem som; o widget continua mostrando a bateria.")
        _SettingsToggle(r["right"], self, muted, set_mute).pack(side="left")

        if is_snoozed(cfg):
            try:
                until = float(cfg.data.get("snooze_until", 0) or 0)
                when = time.strftime("%H:%M", time.localtime(until))
            except (TypeError, ValueError, OSError, OverflowError):
                when = "?"
            r = self._setting(body, "Avisos pausados temporariamente",
                              f"Sem notificações até {when} (o widget continua mostrando a bateria).")

            def reactivate():
                cfg.clear_snooze()
                self.show_page("avisos")
                self._changed()

            self._button(r["right"], "Reativar agora", reactivate).pack(side="left")

        def snooze_for(minutes):
            cfg.snooze(minutes)
            self.show_page("avisos")
            self._changed()

        def snooze_tomorrow():
            cfg.snooze_until_tomorrow()
            self.show_page("avisos")
            self._changed()

        snooze_box = tk.Frame(body, bg=p["card"])
        snooze_box.pack(fill="x", pady=(px(10), 0))
        tk.Label(snooze_box, text="Silenciar temporariamente", bg=p["card"], fg=p["text"],
                 font=self.font(9), anchor="w").pack(anchor="w")
        snooze_btns = tk.Frame(snooze_box, bg=p["card"])
        snooze_btns.pack(fill="x", pady=(px(6), 0))
        for minutes, label in SNOOZE_PRESETS:
            if minutes is None:
                cmd = snooze_tomorrow
            else:
                cmd = (lambda mins=minutes: snooze_for(mins))
            self._button(snooze_btns, label, cmd, padx=9, pady=4).pack(side="left",
                                                                       padx=(0, px(6)))

        def set_threshold(v):
            cfg.set("low_threshold", int(v))
            self._changed()

        r = self._setting(body, "Avisar para carregar em",
                          "Limite geral para todos os aparelhos (1 a 99%). "
                          "O limite individual de cada aparelho fica logo abaixo e na página "
                          "Dispositivos.")
        stepper = _SettingsStepper(r["right"], self, cfg.data.get("low_threshold", LOW_BATTERY),
                                   set_threshold)
        stepper.pack(side="left")
        self._flush = stepper.commit

        self._card_footer(body, "Restaurar avisos padrão", self._reset_avisos)

        _, body = self._card(wrap, "Horário silencioso",
                             "Durante o período escolhido, os avisos ficam em silêncio (exceto o de "
                             "bateria baixa, se você permitir).")
        r = self._setting(body, "Ativar horário silencioso",
                          "Ex.: à noite, para não receber notificações enquanto dorme.", first=True)
        _SettingsToggle(r["right"], self, cfg.data.get("quiet_enabled", False),
                        lambda v: self._set_cfg("quiet_enabled", v)).pack(side="left")

        quiet_commits = []

        def make_time(parent, key, default):
            var = tk.StringVar(value=format_hhmm(cfg.data.get(key, default)))
            ent = tk.Entry(parent, textvariable=var, width=5, justify="center",
                           font=self.font(10), bg=p["input_bg"], fg=p["text"],
                           insertbackground=p["text"], relief="flat", highlightthickness=1,
                           highlightbackground=p["border"], highlightcolor=p["accent"], bd=0)

            def commit(event=None, key=key, default=default, var=var):
                parsed = parse_hhmm(var.get())
                if parsed is None:
                    var.set(format_hhmm(cfg.data.get(key, default)))
                    return
                if parsed != cfg.data.get(key):
                    cfg.set(key, parsed)
                    self._changed()
                var.set(format_hhmm(parsed))

            ent.bind("<Return>", commit)
            ent.bind("<FocusOut>", commit)
            quiet_commits.append(commit)
            return ent

        r = self._setting(body, "Das / às", "Início e fim do horário silencioso (formato HH:MM).")
        tk.Label(r["right"], text="Das", bg=p["card"], fg=p["muted"],
                 font=self.font(9)).pack(side="left")
        make_time(r["right"], "quiet_start", QUIET_DEFAULT_START).pack(
            side="left", padx=(px(6), px(10)), ipady=px(3))
        tk.Label(r["right"], text="às", bg=p["card"], fg=p["muted"],
                 font=self.font(9)).pack(side="left")
        make_time(r["right"], "quiet_end", QUIET_DEFAULT_END).pack(
            side="left", padx=(px(6), 0), ipady=px(3))

        r = self._setting(body, "Avisar bateria baixa mesmo assim",
                          "Mantém o aviso crítico de bateria baixa durante o horário silencioso.")
        _SettingsToggle(r["right"], self, cfg.data.get("quiet_keep_low", True),
                        lambda v: self._set_cfg("quiet_keep_low", v)).pack(side="left")

        def flush_avisos():
            stepper.commit()
            for commit in quiet_commits:
                commit()

        self._flush = flush_avisos

        _, body = self._card(wrap, "Por aparelho",
                             "Escolha quais avisos cada aparelho pode disparar e o limite de "
                             "bateria individual de cada um.")
        try:
            names = list(self.m.config_device_names())
        except Exception:
            names = []
        if not names:
            tk.Label(body, text="Nenhum aparelho conhecido ainda.", bg=p["card"], fg=p["muted"],
                     font=self.font(9), anchor="w").pack(fill="x")
            return
        for i, name in enumerate(names):
            own = name in cfg.data.get("thresholds", {})
            hint = f"Avisar em {cfg.threshold(name)}%" + ("" if own else " (limite geral)")
            r = self._setting(body, cfg.display_name(name), hint, first=(i == 0))
            for kind, label in (("baixa", "Baixa"), ("carregada", "Carregada")):
                tk.Label(r["right"], text=label, bg=p["card"], fg=p["muted"],
                         font=self.font(8)).pack(side="left", padx=(px(8), px(5)))

                def toggle_dev(kind=kind, name=name):
                    cfg.toggle(name, kind)
                    self._changed()

                _SettingsToggle(r["right"], self, cfg.enabled_raw(name, kind),
                                toggle_dev).pack(side="left", padx=(0, px(4)))

            lim = tk.Frame(body, bg=p["card"])
            lim.pack(fill="x", pady=(px(7), 0))
            tk.Label(lim, text="Limite individual", bg=p["card"], fg=p["muted"],
                     font=self.font(8)).pack(side="left")

            def use_general(n=name):
                cfg.set_threshold(n, None)
                self.show_page("avisos")
                self._changed()

            self._button(lim, f"Usar limite geral ({cfg.data['low_threshold']}%)",
                         use_general, padx=9, pady=4).pack(side="right", padx=(px(8), 0))

            def set_dev(v, n=name, hint_lbl=r["hint"]):
                cfg.set_threshold(n, int(v))
                if hint_lbl is not None:
                    hint_lbl.configure(text=f"Avisar em {int(v)}% (limite individual)")
                self._changed()

            dev_stepper = _SettingsStepper(lim, self, cfg.threshold(name), set_dev)
            dev_stepper.pack(side="right")
            quiet_commits.append(dev_stepper.commit)

    def _reset_avisos(self):
        d = self.cfg.data
        d["mute_all"] = False
        d["notify_mode"] = "normal"
        d["low_threshold"] = LOW_BATTERY
        d["snooze_until"] = 0
        d["quiet_enabled"] = False
        d["quiet_start"] = QUIET_DEFAULT_START
        d["quiet_end"] = QUIET_DEFAULT_END
        d["quiet_keep_low"] = True
        self.cfg.save()
        self.show_page("avisos")
        self._changed()

    def _test_alert(self):
        if self.cfg.data.get("mute_all") or is_snoozed(self.cfg):
            self.flash("Os avisos estão silenciados.", self.pal["danger"], delay=2800)
            return
        mode = notify_mode_of(self.cfg)
        if mode == "visual":
            self.flash("No estilo “Só visual” nenhuma notificação é exibida.", self.pal["muted"],
                       delay=3200)
            return
        if quiet_hours_active(self.cfg) and not self.cfg.data.get("quiet_keep_low", True):
            self.flash("Horário silencioso ativo: este aviso seria suprimido.",
                       self.pal["warn"], delay=3200)
            return
        try:
            toast("Bateria baixa (exemplo)",
                  "Aparelho de exemplo está com 10% de bateria.", 10, mode=mode)
            self.flash("Aviso de exemplo enviado.", self.pal["ok"], delay=2600)
        except Exception as e:
            log_error("testar aviso falhou:", e)
            self.flash("Não foi possível mostrar o aviso.", self.pal["danger"], delay=2800)

    def _page_atalhos(self):
        p = self.pal
        px = self.px
        wrap = self._page_wrap()
        cfg = self.cfg

        _, body = self._card(wrap, "Atalhos globais (opcionais)",
                             "Funcionam mesmo com o Logi Bateria em segundo plano. Desligue se "
                             "outro programa usar a mesma combinação.")
        hints = {"refresh": "Mostra os aparelhos e atualiza a bateria na hora.",
                 "compact": "Alterna entre o widget completo e o modo compacto."}
        hot = cfg.data.get("hotkeys", {})
        for i, action in enumerate(("refresh", "compact")):
            cur_raw = hot.get(action)
            enabled = bool(parse_hotkey(cur_raw))
            shown = format_hotkey(cur_raw) if enabled else HOTKEY_DEFAULTS[action]
            r = self._setting(body, HOTKEY_LABELS[action], hints[action], first=(i == 0))

            def change(a=action):
                self._change_hotkey(a)

            btn = self._button(r["right"], shown, change, padx=12, pady=6)
            btn.configure(font=(self.mono, 9), width=14)
            if not enabled:
                btn.configure(state="disabled", disabledforeground=p["muted"], cursor="arrow")
            btn.pack(side="left")

            def toggle(on, a=action):
                self._toggle_hotkey(a, on)

            tog = _SettingsToggle(r["right"], self, enabled, toggle)
            tog.pack(side="left", padx=(px(10), 0))
            self._hk_rows[action] = {"btn": btn, "on": tog}

        self._hk_status_lbl = tk.Label(body, text="", bg=p["card"], fg=p["muted"],
                                       font=self.font(8), anchor="w", justify="left",
                                       wraplength=px(480))
        self._hk_status_lbl.pack(fill="x", pady=(px(12), 0))

        def _wrap_status(e):
            try:
                self._hk_status_lbl.configure(wraplength=max(px(200), e.width - px(2)))
            except Exception:
                pass

        body.bind("<Configure>", _wrap_status)

        mgr = getattr(self.m, "hotkeys", None)
        active = getattr(mgr, "active", None)
        failed = []
        if active is not None:
            for action in ("refresh", "compact"):
                cur = hot.get(action)
                if parse_hotkey(cur) and action not in active:
                    failed.append(format_hotkey(cur) or cur)
        if failed:
            self._set_hk_status("Não foi possível registrar: " + ", ".join(failed)
                                + ". Outro programa pode estar usando essa combinação.", "danger")
        elif active:
            self._set_hk_status("Atalhos ativos: " + ", ".join(active.values()) + ".", "ok")
        else:
            self._set_hk_status("Nenhum atalho ativo no momento.", "muted")

    def _set_hk_status(self, text, kind="muted"):
        if self._hk_status_lbl is None:
            return
        try:
            self._hk_status_lbl.configure(text=text, fg=self.pal.get(kind, self.pal["muted"]))
        except Exception:
            pass

    def _finish_hotkey(self, action, value):
        mgr = None
        restart_error = None
        try:
            mgr = restart_hotkeys(self.m)
        except Exception as e:
            restart_error = e
            log_error("atalhos de teclado falharam:", e)
        if mgr is None:
            mgr = getattr(self.m, "hotkeys", None)
        enabled = bool(parse_hotkey(value))
        shown = value if enabled else HOTKEY_DEFAULTS[action]
        row = self._hk_rows.get(action)
        if row:
            p = self.pal
            row["btn"].configure(text=shown)
            if enabled:
                row["btn"].configure(state="normal", fg=p["text"], cursor="hand2")
            else:
                row["btn"].configure(state="disabled", disabledforeground=p["muted"], cursor="arrow")
            row["on"].set_value(enabled)
        self._changed()
        if restart_error is not None:
            self._set_hk_status("Não foi possível registrar o atalho agora.", "danger")
        elif enabled and mgr is not None and hasattr(mgr, "active") and action not in mgr.active:
            self._set_hk_status(f"Não foi possível registrar {shown}: outro programa pode estar "
                                "usando essa combinação.", "danger")
        elif enabled:
            self._set_hk_status(f"Atalho ativo: {shown}.", "ok")
        else:
            self._set_hk_status(f"{HOTKEY_LABELS[action]}: atalho desligado.", "muted")

    def _toggle_hotkey(self, action, on):
        if on:
            cur = self.cfg.data.get("hotkeys", {}).get(action)
            value = format_hotkey(cur) if parse_hotkey(cur) else HOTKEY_DEFAULTS[action]
        else:
            value = None
        self.cfg.data.setdefault("hotkeys", {})[action] = value
        self.cfg.save()
        self._finish_hotkey(action, value)

    def _change_hotkey(self, action):
        cur_raw = self.cfg.data.get("hotkeys", {}).get(action)
        cur = format_hotkey(cur_raw) if parse_hotkey(cur_raw) else HOTKEY_DEFAULTS[action]
        combo = self._capture_hotkey(action, cur)
        if not combo:
            return
        self.cfg.data.setdefault("hotkeys", {})[action] = combo
        self.cfg.save()
        self._finish_hotkey(action, combo)

    def _capture_hotkey(self, action, current):
        p = self.pal
        px = self.px
        dlg = tk.Toplevel(self.root)
        dlg.title("Definir atalho")
        dlg.configure(bg=p["card"])
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.attributes("-topmost", True)
        result = {"value": None}

        tk.Label(dlg, text=HOTKEY_LABELS.get(action, action), bg=p["card"], fg=p["text"],
                 font=self.font(11, "bold")).pack(anchor="w", padx=px(20), pady=(px(18), px(2)))
        tk.Label(dlg, text="Pressione a nova combinação de teclas", bg=p["card"], fg=p["muted"],
                 font=self.font(9)).pack(anchor="w", padx=px(20))
        box = tk.Frame(dlg, bg=p["input_bg"], highlightbackground=p["border"], highlightthickness=1)
        box.pack(fill="x", padx=px(20), pady=(px(12), px(8)))
        shown = tk.Label(box, text=current or "…", bg=p["input_bg"], fg=p["text"],
                         font=(self.mono, 14, "bold"), pady=px(11))
        shown.pack()
        msg = tk.Label(dlg, text="Use Ctrl, Alt ou Shift + letra, número ou F1–F12. Esc cancela.",
                       bg=p["card"], fg=p["muted"], font=self.font(8))
        msg.pack(anchor="w", padx=px(20))

        def close():
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        def on_key(event):
            ks = event.keysym
            if ks == "Escape":
                close()
                return "break"
            if ks in ("Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
                      "Win_L", "Win_R", "Super_L", "Super_R", "Caps_Lock", "Num_Lock"):
                return "break"
            st = int(event.state)
            parts = []
            if st & 0x4:
                parts.append("Ctrl")
            if (st & 0x20000) or (st & 0x8):
                parts.append("Alt")
            if st & 0x1:
                parts.append("Shift")
            if not parts:
                msg.configure(text="Inclua Ctrl, Alt ou Shift na combinação.", fg=p["danger"])
                shown.configure(text="—")
                return "break"
            key = None
            if len(ks) == 1 and ks.isascii() and ks.isalnum():
                key = ks.upper()
            elif ks in _HOTKEY_KEYS:
                key = ks
            if key is None:
                msg.configure(text="Tecla não suportada. Use letras, números ou F1–F12.",
                              fg=p["danger"])
                shown.configure(text="—")
                return "break"
            combo = format_hotkey("+".join(parts + [key]))
            if not combo:
                msg.configure(text="Combinação inválida. Tente outra.", fg=p["danger"])
                return "break"
            result["value"] = combo
            close()
            return "break"

        dlg.bind("<KeyPress>", on_key)
        cancel = self._button(dlg, "Cancelar", close)
        cancel.pack(anchor="e", padx=px(20), pady=(px(10), px(16)))
        dlg.update_idletasks()
        w = max(dlg.winfo_reqwidth(), px(360))
        h = dlg.winfo_reqheight()
        try:
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
            x = max(0, rx + (rw - w) // 2)
            y = max(0, ry + (rh - h) // 2)
        except Exception:
            x = y = 100
        dlg.geometry(f"{w}x{h}+{x}+{y}")
        dlg.grab_set()
        dlg.focus_force()
        self.root.wait_window(dlg)
        return result["value"]

    def _page_preferencias(self):
        p = self.pal
        px = self.px
        wrap = self._page_wrap()

        _, body = self._card(wrap, "Arquivo de preferências",
                             "Exporte um backup em JSON com aparência, avisos e atalhos (sem MACs "
                             "ou seriais). Use Importar para aplicar em outro computador ou "
                             "recuperar uma cópia.")
        r = self._setting(body, "Exportar preferências",
                          "Salva um arquivo .json com as suas preferências atuais.", first=True)
        self._button(r["right"], "Exportar...", self._do_export).pack(side="left")
        r = self._setting(body, "Importar preferências",
                          "Substitui as preferências atuais pelas de um arquivo exportado.")
        self._button(r["right"], "Importar...", self._do_import).pack(side="left")
        self._prefs_msg = tk.Label(body, text="", bg=p["card"], fg=p["muted"], font=self.font(8),
                                   anchor="w", justify="left", wraplength=px(470))

        def _wrap_msg(e):
            try:
                self._prefs_msg.configure(wraplength=max(px(200), e.width - px(2)))
            except Exception:
                pass

        body.bind("<Configure>", _wrap_msg)

        _, body = self._card(wrap, "Sistema")

        def set_auto(v):
            set_autostart(v)
            actual = autostart_enabled()
            if actual != v:
                row["on"].set_value(actual)
                self.flash("Não foi possível alterar a inicialização automática.", p["danger"],
                           delay=3000)
            else:
                self.flash()

        r = self._setting(body, "Iniciar com o Windows",
                          "Abre o Logi Bateria automaticamente ao entrar no Windows.", first=True)
        row = {"on": _SettingsToggle(r["right"], self, autostart_enabled(), set_auto)}
        row["on"].pack(side="left")

        r = self._setting(body, "Pasta de dados", APP_DIR)
        self._button(r["right"], "Abrir pasta", open_data_folder).pack(side="left")

        def refresh_now():
            try:
                self.m.refresh.set()
                self.flash("Leitura solicitada; os aparelhos devem atualizar em instantes.",
                           self.pal["ok"], delay=3200)
            except Exception as e:
                log_error("atualizar agora falhou:", e)
                self.flash("Não foi possível solicitar uma leitura.", self.pal["danger"],
                           delay=3000)

        r = self._setting(body, "Atualizar agora",
                          "Faz uma nova leitura das fontes de bateria em segundo plano.")
        self._button(r["right"], "Atualizar agora", refresh_now).pack(side="left")

    def _prefs_flash(self, text, kind="muted"):
        lbl = self._prefs_msg
        if lbl is None:
            self.flash(text, self.pal.get(kind), delay=3000)
            return
        try:
            lbl.configure(text=text, fg=self.pal.get(kind, self.pal["muted"]))
            if not lbl.winfo_ismapped():
                lbl.pack(fill="x", pady=(self.px(10), 0))
        except Exception:
            pass

    def _do_export(self):
        from tkinter import filedialog
        try:
            path = filedialog.asksaveasfilename(
                parent=self.root, title="Exportar preferências", defaultextension=".json",
                initialfile="logi_bateria_preferencias.json", initialdir=APP_DIR,
                filetypes=[("Preferências (JSON)", "*.json"), ("Todos os arquivos", "*.*")])
            if not path:
                return
            export_config(self.cfg, path)
            self._prefs_flash(f"Preferências exportadas para: {path}", "ok")
        except Exception as e:
            log_error("exportar preferências falhou:", e)
            self._prefs_flash(f"Não foi possível exportar: {e}", "danger")

    def _do_import(self):
        from tkinter import filedialog
        try:
            path = filedialog.askopenfilename(
                parent=self.root, title="Importar preferências", initialdir=APP_DIR,
                filetypes=[("Preferências (JSON)", "*.json"), ("Todos os arquivos", "*.*")])
            if not path:
                return
            import_config(self.cfg, path)
            try:
                restart_hotkeys(self.m)
            except Exception as e:
                log_error("atalhos de teclado falharam:", e)
            self.show_page("preferencias")
            self._prefs_flash("Preferências importadas e aplicadas.", "ok")
            self._changed()
        except Exception as e:
            log_error("importar preferências falhou:", e)
            self._prefs_flash(f"Não foi possível importar: {e}", "danger")

    def _page_sobre(self):
        p = self.pal
        px = self.px
        wrap = self._page_wrap()

        _, body = self._card(wrap)
        top = tk.Frame(body, bg=p["card"])
        top.pack(fill="x")
        try:
            icon = make_tray_icon(100, False).resize((px(56), px(56)), Image.LANCZOS)
            photo = self._photo(icon)
            il = tk.Label(top, image=photo, bg=p["card"])
            il.image = photo
            il.pack(side="left", padx=(0, px(14)))
        except Exception as e:
            log_error("ícone da janela Sobre falhou:", e)
        txt = tk.Frame(top, bg=p["card"])
        txt.pack(side="left", fill="x", expand=True)
        tk.Label(txt, text="Logi Bateria", bg=p["card"], fg=p["text"],
                 font=self.font(15, "bold"), anchor="w").pack(anchor="w")
        tk.Label(txt, text=f"Versão {APP_VERSION}  ·  somente leitura, sem telemetria", bg=p["card"],
                 fg=p["muted"], font=self.font(9), anchor="w").pack(anchor="w", pady=(px(2), 0))
        desc = ("Mostra a bateria de mouses, teclados, fones e controles direto na barra de "
                "tarefas do Windows. O Logi Bateria apenas lê a bateria dos aparelhos: não pareia, "
                "não muda modos e não envia comandos de configuração. Relatórios e logs não "
                "guardam MACs nem seriais completos.")
        dl = tk.Label(body, text=desc, bg=p["card"], fg=p["text"], font=self.font(9),
                      anchor="w", justify="left", wraplength=px(500))
        dl.pack(fill="x", pady=(px(14), 0))

        def _wrap_desc(e):
            try:
                dl.configure(wraplength=max(px(200), e.width - px(2)))
            except Exception:
                pass

        body.bind("<Configure>", _wrap_desc)

        _, body = self._card(wrap, "Compatibilidade",
                             "Gera um relatório com os aparelhos detectados neste computador e abre "
                             "o arquivo ao final (pode levar até 40 segundos).")
        btn = self._button(body, "Gerar relatório", self._run_compat)
        btn.pack(anchor="w")
        self._sobre_msg = tk.Label(body, text="", bg=p["card"], fg=p["muted"], font=self.font(8),
                                   anchor="w", justify="left", wraplength=px(480))
        self._sobre_msg.pack(fill="x", pady=(px(8), 0))

        def _wrap_msg(e):
            try:
                self._sobre_msg.configure(wraplength=max(px(200), e.width - px(2)))
            except Exception:
                pass

        body.bind("<Configure>", _wrap_msg)

        _, body = self._card(wrap, "Atualizações",
                             "Verifica no GitHub qual é a versão mais recente e mostra o link "
                             "e o SHA-256 dos arquivos. A consulta é feita somente quando você "
                             "clica; nada é verificado em segundo plano nem enviado pelo "
                             "Logi Bateria.")
        upd_row = tk.Frame(body, bg=p["card"])
        upd_row.pack(fill="x")
        self._button(upd_row, "Verificar atualizações...", self._run_update_check).pack(
            side="left")
        self._copy_sha_btn = self._button(upd_row, "Copiar SHA-256", self._copy_update_sha)
        self._copy_sha_btn.configure(state="disabled", disabledforeground=p["muted"],
                                     cursor="arrow")
        self._copy_sha_btn.pack(side="left", padx=(px(8), 0))
        link = tk.Label(body, text="Abrir página da release no GitHub", bg=p["card"],
                        fg=p["accent"], font=self.font(9, "underline"), cursor="hand2",
                        anchor="w")
        link.pack(anchor="w", pady=(px(8), 0))
        link.bind("<Button-1>", lambda e: open_url(self._release_link()))
        self._update_msg = tk.Label(body, text="", bg=p["card"], fg=p["muted"],
                                    font=self.font(8), anchor="w", justify="left",
                                    wraplength=px(480))
        self._update_msg.pack(fill="x", pady=(px(8), 0))

        def _wrap_update(e):
            try:
                self._update_msg.configure(wraplength=max(px(200), e.width - px(2)))
            except Exception:
                pass

        body.bind("<Configure>", _wrap_update)

    def _release_link(self):
        return release_page_url(self._last_update_info)

    def _copy_update_sha(self):
        text = update_sha256_text(self._last_update_info)
        if not text:
            return
        if copy_to_clipboard(self.root, text):
            self.flash("SHA-256 copiado ✓")

    def _run_compat(self):
        if self._compat_running:
            return
        self._compat_running = True
        if self._sobre_msg is not None:
            self._sobre_msg.configure(
                text="Gerando relatório... isso pode levar até 40 segundos. O arquivo será aberto "
                     "ao final.", fg=self.pal["muted"])

        def work():
            try:
                open_compat_report()
            except Exception as e:
                log_error("relatório de compatibilidade falhou:", e)

        threading.Thread(target=work, daemon=True, name="compat-config").start()

    def _run_update_check(self):
        if self._update_running:
            return
        self._update_running = True
        if self._update_msg is not None:
            self._update_msg.configure(
                text="Consultando a última versão no GitHub... nada é enviado.",
                fg=self.pal["muted"])
        state = {"result": None}

        def work():
            try:
                state["result"] = fetch_latest_release()
            except Exception as e:
                log_error("verificar atualizações falhou:", e)
                state["result"] = {"ok": False, "error": str(e), "current": APP_VERSION,
                                   "url": RELEASES_URL}
            else:
                trace("atualizar", "consulta manual concluída")

        threading.Thread(target=work, daemon=True, name="atualizacoes-config").start()

        def poll():
            if state["result"] is None:
                if self._update_msg is None:
                    self._update_running = False
                    return
                try:
                    self.root.after(120, poll)
                except Exception:
                    self._update_running = False
                return
            info = state["result"]
            self._update_running = False
            if self._update_msg is None:
                return
            self._last_update_info = info
            ok = bool(info.get("ok"))
            color = self.pal["ok"] if ok and info.get("newer") else (
                self.pal["muted"] if ok else self.pal["danger"])
            try:
                self._update_msg.configure(text=format_update_message(info), fg=color)
                if self._copy_sha_btn is not None:
                    has_sha = bool(update_sha256_text(info))
                    self._copy_sha_btn.configure(
                        state="normal" if has_sha else "disabled",
                        disabledforeground=self.pal["muted"],
                        cursor="hand2" if has_sha else "arrow")
            except Exception:
                pass

        try:
            self.root.after(120, poll)
        except Exception:
            self._update_running = False


def open_settings_window(m, n_monitors=0):
    """Abre a janela de configurações (Tk em thread própria). True se abriu."""
    global _SETTINGS_OPEN
    with _SETTINGS_LOCK:
        if _SETTINGS_OPEN:
            return False
        _SETTINGS_OPEN = True

    def run():
        global _SETTINGS_OPEN
        try:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            root = tk.Tk()
            root.withdraw()
            try:
                dpi = root.winfo_fpixels("1i")
                root.tk.call("tk", "scaling", dpi / 72.0)
            except Exception:
                pass
            win = SettingsWindow(root, m, n_monitors)
            root.deiconify()
            root.lift()
            root.focus_force()
            root.mainloop()
            win = None
            root = None
            gc.collect()
        except Exception as e:
            log_error("janela de configurações falhou:", e)
        finally:
            with _SETTINGS_LOCK:
                _SETTINGS_OPEN = False

    threading.Thread(target=run, daemon=True, name="configuracoes").start()
    return True


def make_tray_icon(pct, charging, low_at=LOW_BATTERY):
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if pct is None:
        color, text = (110, 110, 110), "?"
    else:
        text = str(pct)
        if charging:
            color = (30, 120, 220)
        elif pct <= low_at:
            color = (210, 50, 50)
        elif pct <= 40:
            color = (225, 160, 20)
        else:
            color = (40, 160, 70)

    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=12, fill=color)
    font = load_font(44 if len(text) < 3 else 32)
    try:
        d.text((size / 2, size / 2), text, font=font, fill="white", anchor="mm")
    except ValueError:
        d.text((8, 18), text, font=font, fill="white")
    return img


def notify_mode_of(cfg):
    """Modo de notificação configurado ('normal', 'discreto' ou 'visual')."""
    data = cfg.data if hasattr(cfg, "data") else (cfg if isinstance(cfg, dict) else {})
    mode = data.get("notify_mode", "normal")
    return mode if mode in [k for k, _ in NOTIFY_MODES] else "normal"


def toast(title, message, pct, mode="normal"):
    """Notificação do Windows; o ícone fica na bandeja por 8 s (normal) ou 3 s (discreto).
    No modo 'visual' nenhuma notificação é mostrada."""
    if mode == "visual":
        trace("aviso", f"{title}: {message}")
        return
    seconds = TOAST_VISIBLE.get(mode, TOAST_VISIBLE["normal"])

    def setup(icon):
        try:
            icon.visible = True
            icon.notify(message, title)
            time.sleep(seconds)
        finally:
            icon.stop()

    try:
        icon = pystray.Icon("logi_bateria_aviso", make_tray_icon(pct, False), "Logi Bateria")
        icon.run_detached(setup)
    except Exception as e:
        log_error("toast falhou:", e)



# --------------------------------------------------------------------------
# Menu (um modelo só, usado pelo widget e pela bandeja)
#   ("sep",)  ("label", texto)  ("item", texto, callback, marcado)  ("sub", texto, [itens])
# --------------------------------------------------------------------------

def show_message(text, title="Logi Bateria"):
    """Caixa de mensagem simples (ou terminal fora do Windows)."""
    if IS_WIN:
        try:
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)
            return
        except Exception as e:
            log_error("caixa de mensagem falhou:", e)
    print(f"[{title}] {text}")


def _probe_source(name):
    """Escolhe a fonte certa para testar um aparelho: (título, função)."""
    ident = device_identity(name)
    transport = ident[0] if ident else ""
    if transport in ("logitech", "logitech-centurion"):
        def logi():
            invalidate_hidpp_cache()
            return {**safe(scan), **safe(scan_centurion)}
        return "Logitech", logi
    if transport == "hyperx":
        def hx():
            invalidate_hyperx_cache()
            return scan_hyperx()
        return "HyperX", hx
    if transport.startswith("8bitdo"):
        return "8BitDo", scan_8bitdo
    if transport in ("jbl", "sony-usb", "sony-bt", "nintendo-bt", "razer", "corsair",
                     "steelseries"):
        return "Extras", scan_extra
    if transport == "gamesir":
        def gs():
            invalidate_gamesir_cache()
            return scan_gamesir()
        return "GameSir", gs
    if transport in BRAND_TRANSPORTS:
        scanner = BRAND_SCANNERS.get(transport, scan_brands)
        def brand():
            invalidate_brands_cache()
            return scanner()
        return "Outras marcas", brand
    if transport == "compx":
        invalidate_caches()
        return "Compx", scan_compx
    if transport == "darmoshark":
        return "Darmoshark", scan_darmoshark
    if transport.startswith("hid-"):
        return "HID padrão", scan_hid_battery
    if transport in ("ble", "classic", "ble+classic"):
        def bt():
            invalidate_caches()
            return scan_bluetooth()
        return "Bluetooth/BLE", bt
    if transport in ("wgi", "xinput"):
        def ctrl():
            invalidate_caches()
            return scan_xinput()
        return "Controles", ctrl

    def all_sources():
        invalidate_all_caches()
        results, _ = run_parallel_sources(SOURCES, SOURCE_BUDGET)
        merged = {}
        for res in results.values():
            merged.update(res)
        return merged
    return "Todas as fontes", all_sources


def test_device_reading(name):
    """Lê de novo só a fonte do aparelho. Devolve (pct|None, carregando, segundos, fonte)."""
    title, fn = _probe_source(name)
    t0 = time.perf_counter()
    res = safe(fn) or {}
    dt = time.perf_counter() - t0
    bat = res.get(name)
    if bat is None:
        for other, value in res.items():
            if _is_duplicate(name, [other]):
                bat = value
                break
    if bat is None:
        return None, False, dt, title
    return bat[0], bat[1], dt, title


def test_device_async(m, name):
    """'Testar leitura' no menu: testa em segundo plano e mostra o resultado."""
    def run():
        pct, charging, dt, title = test_device_reading(name)
        nice = m.display(name)
        if pct is None:
            msg = f"{nice}: sem resposta agora.\nFonte testada: {title} ({dt:.2f} s)"
        else:
            approx = " (aproximado)" if name in APPROX_NAMES else ""
            msg = (f"{nice}: {pct}%{approx}" + (" ⚡ (carregando)" if charging else "")
                   + f"\nFonte: {title} · {dt:.2f} s")
        trace("testar", msg.replace("\n", " | "))
        show_message(msg, "Testar leitura")
        m.refresh.set()
    threading.Thread(target=run, daemon=True, name="testar-leitura").start()


# --------------------------------------------------------------------------
# Assistente "Meu aparelho não aparece"
# --------------------------------------------------------------------------

COMPAT_ASSISTANT_STEPS = (
    ("1. O aparelho está ligado e acordado?",
     "Ligue o aparelho e aperte uma tecla ou mexa o mouse para acordá-lo. Em fones e "
     "headsets, confira se a bateria não está descarregada e se o aparelho está ligado."),
    ("2. Receptor/dongle ou cabo USB",
     "Use o receptor ou dongle original, de preferência direto em uma porta USB do "
     "computador (evite hubs e extensores). Se o aparelho funciona com cabo, teste também "
     "com o cabo de dados."),
    ("3. Bluetooth no Windows",
     "Se o aparelho é Bluetooth, abra Configurações > Bluetooth e dispositivos e confirme "
     "que ele aparece pareado e conectado. Se for um controle, ligue-o e mexa para acordar."),
    ("4. Gerar e enviar o relatório",
     "Clique em “Gerar relatório”. O Logi Bateria testa todas as fontes de leitura (pode "
     "levar até 40 segundos), salva o relatório e abre o arquivo ao final. MACs e seriais "
     "completos são mascarados. Envie o conteúdo em "
     "https://github.com/Manhanizika/Logi-Bateria/issues dizendo o modelo do aparelho e "
     "como ele está conectado."),
)

_ASSISTANT_LOCK = threading.Lock()
_ASSISTANT_OPEN = False


def compat_assistant_steps():
    """Passos do assistente 'Meu aparelho não aparece' (lista de (título, texto))."""
    return list(COMPAT_ASSISTANT_STEPS)


def open_troubleshoot_assistant(m=None):
    """Abre o assistente 'Meu aparelho não aparece' (janela Tk em thread própria)."""
    global _ASSISTANT_OPEN
    with _ASSISTANT_LOCK:
        if _ASSISTANT_OPEN:
            return False
        _ASSISTANT_OPEN = True

    def run():
        global _ASSISTANT_OPEN
        root = None
        try:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            root = tk.Tk()
            pal = settings_palette(apps_are_dark())
            try:
                dpi = root.winfo_fpixels("1i")
                scale = max(1.0, dpi / 96.0)
                root.tk.call("tk", "scaling", dpi / 72.0)
            except Exception:
                scale = 1.0

            def px(n):
                return max(1, int(round(n * scale)))

            families = set(tkfont.families(root))
            family = "Segoe UI" if "Segoe UI" in families else "TkDefaultFont"

            def font(size, weight="normal"):
                return (family, size, weight) if weight != "normal" else (family, size)

            steps = compat_assistant_steps()
            state = {"i": 0, "busy": False, "result": None, "copy": None}

            root.title("Meu aparelho não aparece")
            root.configure(bg=pal["bg"])
            w, h = px(640), px(440)
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
            root.minsize(px(480), px(360))

            card = tk.Frame(root, bg=pal["card"], highlightbackground=pal["border"],
                            highlightthickness=1)
            card.pack(fill="both", expand=True, padx=px(18), pady=(px(18), px(10)))
            tk.Label(card, text="Meu aparelho não aparece", bg=pal["card"], fg=pal["text"],
                     font=font(14, "bold"), anchor="w").pack(fill="x", padx=px(18), pady=(px(16), 0))
            tk.Label(card, text="Siga os passos e, no final, geramos o relatório de compatibilidade.",
                     bg=pal["card"], fg=pal["muted"], font=font(9), anchor="w").pack(
                fill="x", padx=px(18), pady=(px(2), px(14)))
            step_lbl = tk.Label(card, text="", bg=pal["card"], fg=pal["accent"],
                                font=font(9, "bold"), anchor="w")
            step_lbl.pack(fill="x", padx=px(18))
            title_lbl = tk.Label(card, text="", bg=pal["card"], fg=pal["text"],
                                 font=font(11, "bold"), anchor="w", justify="left",
                                 wraplength=px(500))
            title_lbl.pack(fill="x", padx=px(18), pady=(px(6), px(6)))
            body_lbl = tk.Label(card, text="", bg=pal["card"], fg=pal["text"],
                                font=font(10), anchor="w", justify="left", wraplength=px(500))
            body_lbl.pack(fill="x", padx=px(18))
            status_lbl = tk.Label(card, text="", bg=pal["card"], fg=pal["muted"],
                                  font=font(9), anchor="w", justify="left", wraplength=px(500))
            status_lbl.pack(fill="x", padx=px(18), pady=(px(14), px(8)))

            bar = tk.Frame(root, bg=pal["bg"])
            bar.pack(fill="x", padx=px(18), pady=(0, px(14)))

            def make_btn(parent, text, command, primary=False):
                return tk.Button(
                    parent, text=text, command=command,
                    font=font(9, "bold" if primary else "normal"),
                    bg=pal["accent"] if primary else pal["btn"],
                    fg=pal["accent_text"] if primary else pal["text"],
                    activebackground=pal["accent_hover"] if primary else pal["hover"],
                    activeforeground=pal["accent_text"] if primary else pal["text"],
                    disabledforeground=pal["muted"], relief="flat", bd=0,
                    highlightthickness=1, highlightbackground=pal["border"],
                    highlightcolor=pal["accent"], padx=px(14), pady=px(6), cursor="hand2")

            def close():
                try:
                    root.destroy()
                except Exception:
                    pass

            def advance():
                if state["busy"]:
                    return
                if state["i"] < len(steps) - 1:
                    state["i"] += 1
                    state["result"] = None
                    status_lbl.configure(text="")
                    render()

            def back():
                if state["busy"]:
                    return
                if state["i"] > 0:
                    state["i"] -= 1
                    state["result"] = None
                    status_lbl.configure(text="")
                    render()

            def render():
                i = state["i"]
                step_lbl.configure(text=f"Passo {i + 1} de {len(steps)}")
                title_lbl.configure(text=steps[i][0])
                body_lbl.configure(text=steps[i][1])
                last = i == len(steps) - 1
                back_btn.configure(state=("normal" if i > 0 and not state["busy"] else "disabled"))
                next_btn.configure(text=("Gerar relatório" if last else "Avançar"),
                                   command=(generate if last else advance),
                                   state=("disabled" if state["busy"] else "normal"))

            def generate():
                if state["busy"]:
                    return
                state["busy"] = True
                state["result"] = None
                next_btn.configure(state="disabled")
                back_btn.configure(state="disabled")
                status_lbl.configure(
                    text="Gerando relatório... isso pode levar até 40 segundos. "
                         "O arquivo será aberto ao final.", fg=pal["muted"])

                def work():
                    try:
                        open_compat_report()
                        state["result"] = ("ok", None)
                    except Exception as e:
                        log_error("relatório de compatibilidade falhou:", e)
                        state["result"] = ("error", str(e))

                threading.Thread(target=work, daemon=True, name="compat-assistente").start()

                def poll():
                    if state["result"] is None:
                        try:
                            root.after(150, poll)
                        except Exception:
                            pass
                        return
                    kind, detail = state["result"]
                    state["busy"] = False
                    if kind == "ok":
                        status_lbl.configure(
                            text=(f"Relatório gerado e aberto: {COMPAT_PATH}\n"
                                  "Envie o arquivo em "
                                  "https://github.com/Manhanizika/Logi-Bateria/issues"),
                            fg=pal["ok"])
                        body_lbl.configure(
                            text="Tudo pronto! O relatório foi salvo e aberto. Ele mascara MACs e "
                                 "seriais completos; revise e envie na issue do projeto com o modelo "
                                 "do aparelho e como ele está conectado.")
                        next_btn.configure(text="Gerar outro", command=generate, state="normal")
                    else:
                        status_lbl.configure(text=f"Não foi possível gerar o relatório: {detail}",
                                             fg=pal["danger"])
                        next_btn.configure(text="Tentar de novo", command=generate, state="normal")
                    back_btn.configure(state="disabled")

                root.after(150, poll)

            def copy_report():
                if state["busy"]:
                    return
                state["copy"] = None
                status_lbl.configure(text="Preparando o relatório para copiar...",
                                     fg=pal["muted"])

                def work_copy():
                    state["copy"] = assistant_report_text()

                threading.Thread(target=work_copy, daemon=True,
                                 name="copiar-relatorio").start()

                def poll_copy():
                    text = state["copy"]
                    if text is None:
                        try:
                            root.after(120, poll_copy)
                        except Exception:
                            pass
                        return
                    if text and copy_to_clipboard(root, text):
                        status_lbl.configure(
                            text="Relatório copiado (MACs e seriais mascarados).",
                            fg=pal["ok"])
                    else:
                        status_lbl.configure(
                            text="Não foi possível copiar o relatório agora.",
                            fg=pal["danger"])

                root.after(120, poll_copy)

            def open_issue():
                url = build_issue_url(APP_VERSION)
                if open_url(url):
                    status_lbl.configure(
                        text="Issue aberta no navegador com versão e sistema preenchidos; "
                             "revise e envie você mesmo — nada é enviado automaticamente.",
                        fg=pal["muted"])
                else:
                    status_lbl.configure(
                        text=f"Não foi possível abrir o navegador. Link: {ISSUES_URL}",
                        fg=pal["danger"])

            close_btn = make_btn(bar, "Fechar", close)
            close_btn.pack(side="left")
            copy_btn = make_btn(bar, "Copiar relatório", copy_report)
            copy_btn.pack(side="left", padx=(px(8), 0))
            issue_btn = make_btn(bar, "Abrir issue no GitHub", open_issue)
            issue_btn.pack(side="left", padx=(px(8), 0))
            next_btn = make_btn(bar, "Avançar", advance, primary=True)
            next_btn.pack(side="right")
            back_btn = make_btn(bar, "Voltar", back)
            back_btn.pack(side="right", padx=(0, px(8)))

            root.protocol("WM_DELETE_WINDOW", close)
            root.bind("<Escape>", lambda e: close())
            root.bind("<F1>", lambda e: open_help())
            root.bind("<Return>", lambda e: (
                generate() if state["i"] == len(steps) - 1 else advance()))
            render()
            root.mainloop()
            root = None
            gc.collect()
        except Exception as e:
            log_error("assistente 'Meu aparelho não aparece' falhou:", e)
        finally:
            with _ASSISTANT_LOCK:
                _ASSISTANT_OPEN = False

    threading.Thread(target=run, daemon=True, name="assistente-compat").start()
    return True


def build_menu_model(m, quit_cb, appearance=False, n_monitors=0):
    cfg = m.config

    def changed():
        if m.on_update:
            m.on_update()

    def rename(name):
        ask_text("Renomear dispositivo", f"Nome a exibir no lugar de:\n{name}",
                 cfg.display_name(name),
                 lambda text: (cfg.set_name(name, text), changed()))

    model = []
    visible = m.ordered_devices()
    visible_names = [n for n, _ in visible]
    for name, r in visible:
        model.append(("label", m.label(name, r)))
    if not visible:
        model.append(("label", "Nenhum dispositivo visível" if m.devices
                      else "Nenhum dispositivo encontrado"))
    if HEADSET_NAME not in m.devices and not cfg.is_hidden(HEADSET_NAME) \
            and headset_dongle_present():
        model.append(("label", f"{cfg.display_name(HEADSET_NAME)}: aguardando resposta do fone"))
    model.append(("sep",))
    model.append(("item", "Configurações...",
                  lambda: open_settings_window(m, n_monitors), None))
    model.append(("sep",))

    names = m.config_device_names()

    def set_cfg(key, value):
        cfg.set(key, value)
        changed()

    def set_icon(name, kind):
        cfg.set_icon(name, kind)
        changed()

    def icon_items(name):
        cur = cfg.data["icons"].get(name)
        items = [("item", "Automático (" + KIND_LABELS[device_kind(name)] + ")",
                  (lambda n=name: set_icon(n, None)), cur not in KIND_ORDER)]
        for kind, label in KIND_LABELS.items():
            items.append(("item", label, (lambda n=name, k=kind: set_icon(n, k)),
                          cur == kind))
        return items

    devices_menu = [("item", "Meu aparelho não aparece...",
                     lambda: open_troubleshoot_assistant(), None),
                    ("sep",)]
    for name in names:
        sub = [("item", "Mostrar no widget", (lambda n=name: cfg.toggle_hidden(n)),
                not cfg.is_hidden(name)),
               ("item", "Testar leitura", (lambda n=name: test_device_async(m, n)), None),
               ("item", "Renomear...", (lambda n=name: rename(n)), None),
               ("sub", "Ícone", icon_items(name))]
        if name in cfg.data["names"]:
            sub.append(("item", "Voltar ao nome original",
                        (lambda n=name: cfg.set_name(n, "")), None))

        def move(delta, name=name):
            if cfg.move_device(name, visible_names, delta):
                changed()

        if name in visible_names:
            sub.append(("item", "Mover para cima", lambda f=move: f(-1), None))
            sub.append(("item", "Mover para baixo", lambda f=move: f(1), None))
        devices_menu.append(("sub", cfg.display_name(name), sub))
    model.append(("sub", "Dispositivos", devices_menu))

    def ask_threshold(name):
        cur = cfg.data["low_threshold"] if name is None else cfg.threshold(name)

        def done(text):
            digits = "".join(ch for ch in text if ch.isdigit())
            if digits and 1 <= int(digits) <= 99:
                cfg.set_threshold(name, int(digits))
                changed()

        ask_text("Limite de bateria",
                 "Avisar para carregar quando a bateria chegar a quantos %?\n(de 1 a 99)",
                 str(cur), done)

    def threshold_items(name):
        """name=None: limite geral; senão, limite só deste aparelho."""
        cur = cfg.data["low_threshold"] if name is None else cfg.data["thresholds"].get(name)
        items = []
        if name is not None:
            items.append(("item", f"Usar o limite geral ({cfg.data['low_threshold']}%)",
                          (lambda n=name: cfg.set_threshold(n, None)), cur is None))
        for v in THRESHOLD_PRESETS:
            items.append(("item", f"{v}%", (lambda n=name, v=v: cfg.set_threshold(n, v)), cur == v))
        custom = cur is not None and cur not in THRESHOLD_PRESETS
        items.append(("item", "Outro valor..." + (f" ({cur}%)" if custom else ""),
                      (lambda n=name: ask_threshold(n)), custom))
        return items

    def snooze_for(minutes):
        cfg.snooze(minutes)
        changed()

    def snooze_tomorrow():
        cfg.snooze_until_tomorrow()
        changed()

    def unsnooze():
        cfg.clear_snooze()
        changed()

    notif = [("sub", "Estilo das notificações",
              [("item", label, (lambda k=k: set_cfg("notify_mode", k)),
                cfg.data.get("notify_mode", "normal") == k)
               for k, label in NOTIFY_MODES])]
    if is_snoozed(cfg):
        try:
            until_txt = time.strftime(
                "%H:%M", time.localtime(float(cfg.data.get("snooze_until", 0) or 0)))
        except (TypeError, ValueError, OSError, OverflowError):
            until_txt = "?"
        notif.append(("label", f"Avisos silenciados até {until_txt}"))
    for minutes, label in SNOOZE_PRESETS:
        if minutes is None:
            notif.append(("item", label, snooze_tomorrow, None))
        else:
            notif.append(("item", label, (lambda mins=minutes: snooze_for(mins)), None))
    if is_snoozed(cfg):
        notif.append(("item", "Reativar avisos agora", unsnooze, None))
    quiet_on = bool(cfg.data.get("quiet_enabled"))
    quiet_period = (f"{format_hhmm(cfg.data.get('quiet_start', QUIET_DEFAULT_START))}–"
                    f"{format_hhmm(cfg.data.get('quiet_end', QUIET_DEFAULT_END))}")
    notif += [
        ("sub", "Horário silencioso", [
            ("item", f"Ativar horário silencioso ({quiet_period})",
             lambda: set_cfg("quiet_enabled", not bool(cfg.data.get("quiet_enabled"))),
             quiet_on),
            ("item", "Avisar bateria baixa mesmo assim",
             lambda: set_cfg("quiet_keep_low", not bool(cfg.data.get("quiet_keep_low", True))),
             bool(cfg.data.get("quiet_keep_low", True))),
            ("label", "Ajuste o horário em Configurações > Avisos"),
        ]),
        ("item", "Silenciar todos os avisos",
         lambda: cfg.set("mute_all", not cfg.data["mute_all"]), cfg.data["mute_all"]),
        ("sub", f"Avisar para carregar em {cfg.data['low_threshold']}% ou menos",
         threshold_items(None)),
        ("sep",)]
    for name in names:
        own = name in cfg.data["thresholds"]
        notif.append(("sub", cfg.display_name(name), [
            ("sub", f"Avisar para carregar em {cfg.threshold(name)}% ou menos"
                    + ("" if own else " (geral)"), threshold_items(name)),
            ("item", "Bateria baixa", (lambda n=name: cfg.toggle(n, "baixa")),
             cfg.enabled_raw(name, "baixa")),
            ("item", "Bateria carregada", (lambda n=name: cfg.toggle(n, "carregada")),
             cfg.enabled_raw(name, "carregada"))]))
    model.append(("sub", "Avisos", notif))

    if appearance:
        def color_menu(key, auto_text):
            cur = cfg.data[key]
            presets = [h for _, h in PRESET_COLORS]
            items = [("item", auto_text, (lambda: set_cfg(key, None)), cur is None)]
            for label, hx in PRESET_COLORS:
                items.append(("item", label, (lambda h=hx: set_cfg(key, h)),
                              cur is not None and cur.upper() == hx))
            custom = cur is not None and cur.upper() not in presets
            items.append(("item", "Outra cor..." + (f" ({cur})" if custom else ""),
                          (lambda: ask_color(cur, "Escolher cor",
                                             lambda hx: set_cfg(key, hx))),
                          custom))
            return items

        poll_items = []
        for seconds in POLL_PRESETS:
            label = f"{seconds} segundos" if seconds < 60 else (
                "1 minuto" if seconds == 60 else f"{seconds // 60} minutos")
            poll_items.append(("item", label, (lambda s=seconds: set_cfg("poll_seconds", s)),
                               cfg.data["poll_seconds"] == seconds))
        if cfg.data["poll_seconds"] not in POLL_PRESETS:
            poll_items.append(("label", f"Atual: {cfg.data['poll_seconds']} s"))
        look = [("item", "Modo compacto (passe o mouse para ver o %)",
                 lambda: set_cfg("compact", not cfg.data["compact"]), cfg.data["compact"]),
                ("item", "Mostrar tempo estimado no widget",
                 lambda: set_cfg("show_eta_widget", not cfg.data.get("show_eta_widget", True)),
                 cfg.data.get("show_eta_widget", True)),
                ("item", "Animar carga",
                 lambda: set_cfg("animate_charge", not cfg.data.get("animate_charge", True)),
                 cfg.data.get("animate_charge", True)),
                ("sub", "Tamanho", [("item", f"{s}%", (lambda s=s: set_cfg("scale", s)),
                                     cfg.data["scale"] == s) for s in SCALES]),
                ("sub", "Cor do texto e dos ícones",
                 color_menu("color_normal", "Automática (segue o tema)")),
                ("sub", "Cor de bateria baixa", color_menu("color_low", "Padrão (vermelho)")),
                ("sub", "Ordenar dispositivos",
                 [("item", label, (lambda k=k: set_cfg("sort", k)), cfg.data["sort"] == k)
                  for k, label in SORT_MODES]),
                ("sub", "Atualizar a cada",
                 poll_items + [("label", "Enquanto carrega: a cada 15 s")])]
        if n_monitors > 1:
            look.append(("sub", "Monitor", [
                ("item", "Monitor 1 (principal)" if i == 0 else f"Monitor {i + 1}",
                 (lambda i=i: set_cfg("monitor", i)), cfg.data["monitor"] == i)
                for i in range(n_monitors)]))
        def reset_look():
            cfg.reset_look()
            changed()

        look += [("sep",), ("item", "Restaurar aparência padrão", reset_look, None)]
        model.append(("sub", "Aparência", look))

    def hotkeys_items():
        cur = cfg.data.get("hotkeys", {})
        items = []
        for action in ("refresh", "compact"):
            active = bool(parse_hotkey(cur.get(action)))
            combo = cur.get(action) if active else HOTKEY_DEFAULTS[action]

            def toggle(a=action, on=active):
                hot = cfg.data.setdefault("hotkeys", {})
                hot[a] = None if on else HOTKEY_DEFAULTS[a]
                cfg.save()
                restart_hotkeys(m)
                changed()

            items.append(("item", f"{HOTKEY_LABELS[action]} ({combo})", toggle, active))
        return items

    prefs = [("item", "Exportar preferências...", lambda: export_config_async(m), None),
             ("item", "Importar preferências...", lambda: import_config_async(m), None),
             ("sub", "Atalhos de teclado", hotkeys_items()),
             ("item", "Abrir pasta de dados", open_data_folder, None)]
    model.append(("sub", "Preferências", prefs))

    model += [
        ("sep",),
        ("item", "Atualizar agora", m.refresh.set, None),
        ("item", "Iniciar com o Windows",
         lambda: set_autostart(not autostart_enabled()), autostart_enabled()),
        ("item", "Verificar compatibilidade...",
         lambda: threading.Thread(target=open_compat_report, daemon=True).start(), None),
        ("item", "Verificar atualizações...", lambda: check_updates_async(), None),
        ("item", "Ajuda / Manual...", open_help, None),
        ("item", "Sair", quit_cb, None),
    ]
    return model


def to_pystray(model):
    """Converte o modelo de menu para itens do pystray."""
    def action(cb):
        return lambda icon, item: (cb(), icon.update_menu())

    def checked(value):
        return None if value is None else (lambda item: bool(value))

    out = []
    for it in model:
        kind = it[0]
        if kind == "sep":
            out.append(pystray.Menu.SEPARATOR)
        elif kind == "label":
            out.append(pystray.MenuItem(it[1], None, enabled=False))
        elif kind == "item":
            out.append(pystray.MenuItem(it[1], action(it[2]), checked=checked(it[3])))
        elif kind == "sub":
            out.append(pystray.MenuItem(it[1], pystray.Menu(*to_pystray(it[2]))))
    return out


# --------------------------------------------------------------------------
# Widget na barra de tarefas (Win32 via ctypes)
# --------------------------------------------------------------------------

if IS_WIN:
    from ctypes import wintypes as wt

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wt.HINSTANCE), ("hIcon", wt.HANDLE),
                    ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE),
                    ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
                    ("hIconSm", wt.HANDLE)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                    ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                    ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                    ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                    ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                    ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 1)]

    class TRACKMOUSEEVENT(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("dwFlags", wt.DWORD),
                    ("hwndTrack", wt.HWND), ("dwHoverTime", wt.DWORD)]

    class TOOLINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("uFlags", wt.UINT), ("hwnd", wt.HWND),
                    ("uId", ctypes.c_size_t), ("rect", wt.RECT),
                    ("hinst", wt.HINSTANCE), ("lpszText", ctypes.c_void_p),
                    ("lParam", ctypes.c_ssize_t), ("lpReserved", ctypes.c_void_p)]

    WS_CHILD, WS_VISIBLE = 0x40000000, 0x10000000
    WS_EX_TOOLWINDOW, WS_EX_LAYERED, WS_EX_NOACTIVATE = 0x80, 0x80000, 0x08000000
    SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x10, 0x40
    WM_DESTROY, WM_TIMER, WM_APP = 0x2, 0x113, 0x8000
    WM_LBUTTONUP, WM_RBUTTONUP, WM_MOUSEMOVE, WM_MOUSELEAVE = 0x202, 0x205, 0x200, 0x2A3
    MF_STRING, MF_GRAYED, MF_CHECKED, MF_SEPARATOR, MF_POPUP = 0x0, 0x1, 0x8, 0x800, 0x10
    TPM_RIGHTALIGN, TPM_BOTTOMALIGN, TPM_RETURNCMD = 0x8, 0x20, 0x100
    ULW_ALPHA, AC_SRC_ALPHA, IDC_ARROW, TME_LEAVE = 2, 1, 32512, 0x2
    WS_POPUP, WS_EX_TOPMOST, TTS_ALWAYSTIP, TTS_NOPREFIX = 0x80000000, 0x8, 0x1, 0x2
    TTF_IDISHWND, TTF_SUBCLASS = 0x1, 0x10
    WM_USER = 0x400
    TTM_ADDTOOLW, TTM_UPDATETIPTEXTW, TTM_SETMAXTIPWIDTH = WM_USER + 50, WM_USER + 57, WM_USER + 24
    TTM_SETDELAYTIME, TTDT_INITIAL = WM_USER + 3, 3
    CW_USEDEFAULT = -1

    def load_win32():
        u = ctypes.WinDLL("user32", use_last_error=True)
        g = ctypes.WinDLL("gdi32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)

        def sig(fn, res, *args):
            fn.restype, fn.argtypes = res, list(args)

        sig(u.RegisterClassExW, wt.ATOM, ctypes.POINTER(WNDCLASSEXW))
        sig(u.CreateWindowExW, wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
        sig(u.DefWindowProcW, LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        sig(u.FindWindowW, wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
        sig(u.FindWindowExW, wt.HWND, wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
        sig(u.GetWindowRect, wt.BOOL, wt.HWND, ctypes.POINTER(wt.RECT))
        sig(u.GetParent, wt.HWND, wt.HWND)
        sig(u.SetParent, wt.HWND, wt.HWND, wt.HWND)
        sig(u.IsWindow, wt.BOOL, wt.HWND)
        sig(u.SetWindowPos, wt.BOOL, wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wt.UINT)
        sig(u.GetMessageW, ctypes.c_int, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
        sig(u.TranslateMessage, wt.BOOL, ctypes.POINTER(wt.MSG))
        sig(u.DispatchMessageW, LRESULT, ctypes.POINTER(wt.MSG))
        sig(u.PostMessageW, wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        sig(u.PostQuitMessage, None, ctypes.c_int)
        sig(u.DestroyWindow, wt.BOOL, wt.HWND)
        sig(u.SetTimer, ctypes.c_size_t, wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p)
        sig(u.KillTimer, wt.BOOL, wt.HWND, ctypes.c_size_t)
        sig(u.TrackMouseEvent, wt.BOOL, ctypes.POINTER(TRACKMOUSEEVENT))
        sig(u.GetDC, wt.HDC, wt.HWND)
        sig(u.ReleaseDC, ctypes.c_int, wt.HWND, wt.HDC)
        sig(u.UpdateLayeredWindow, wt.BOOL, wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT),
            ctypes.POINTER(wt.SIZE), wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
            ctypes.POINTER(BLENDFUNCTION), wt.DWORD)
        sig(u.CreatePopupMenu, wt.HMENU)
        sig(u.AppendMenuW, wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR)
        sig(u.TrackPopupMenu, ctypes.c_int, wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, wt.HWND, ctypes.c_void_p)
        sig(u.DestroyMenu, wt.BOOL, wt.HMENU)
        sig(u.SetForegroundWindow, wt.BOOL, wt.HWND)
        sig(u.GetCursorPos, wt.BOOL, ctypes.POINTER(wt.POINT))
        sig(u.LoadCursorW, wt.HANDLE, wt.HINSTANCE, ctypes.c_void_p)
        sig(u.RegisterWindowMessageW, wt.UINT, wt.LPCWSTR)
        sig(u.SendMessageW, LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        sig(g.CreateCompatibleDC, wt.HDC, wt.HDC)
        sig(g.CreateDIBSection, wt.HANDLE, wt.HDC, ctypes.POINTER(BITMAPINFO), wt.UINT,
            ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD)
        sig(g.SelectObject, wt.HANDLE, wt.HDC, wt.HANDLE)
        sig(g.DeleteObject, wt.BOOL, wt.HANDLE)
        sig(g.DeleteDC, wt.BOOL, wt.HDC)
        sig(k.GetModuleHandleW, wt.HMODULE, wt.LPCWSTR)
        return u, g, k

    class TaskbarWidget:
        """Janela filha da barra de tarefas, à esquerda da área de notificação."""

        CLASS_NAME = "LogiBateriaWidget"
        WM_UPDATE = WM_APP + 1

        def __init__(self, monitor):
            self.m = monitor
            self.u, self.g, self.k = load_win32()
            self.hwnd = None
            self.size = (0, 0)
            self.pos = None
            self.key = None
            self.hover = False
            self.frame = 0                       # quadro da animação de carga
            self.quitting = False
            self.msg_taskbar_created = 0
            self.tip_hwnd = None
            self._next_id = 1000

        # -- barras de tarefas e geometria ------------------------------------
        def _taskbars(self):
            """Barra do monitor principal + uma por monitor secundário."""
            u = self.u
            bars = []
            primary = u.FindWindowW("Shell_TrayWnd", None)
            if primary:
                bars.append(primary)
            prev = None
            while True:
                sec = u.FindWindowExW(None, prev, "Shell_SecondaryTrayWnd", None)
                if not sec:
                    break
                bars.append(sec)
                prev = sec
            return bars

        def _geometry(self):
            """(barra, x da área de notificação, altura, nº de barras) ou None."""
            u = self.u
            bars = self._taskbars()
            if not bars:
                return None
            idx = self.m.config.data["monitor"]
            if idx >= len(bars):
                idx = 0                                   # monitor escolhido sumiu: principal
            bar = bars[idx]
            tr = wt.RECT()
            u.GetWindowRect(bar, ctypes.byref(tr))
            th, tw = tr.bottom - tr.top, tr.right - tr.left
            if th <= 0 or th > tw:                        # barra vertical
                return None
            if idx == 0:
                anchor = u.FindWindowExW(bar, None, "TrayNotifyWnd", None)
                if not anchor:
                    return None
            else:                                         # secundária: à esquerda do relógio
                anchor = (u.FindWindowExW(bar, None, "ClockButton", None)
                          or u.FindWindowExW(bar, None, "TrayNotifyWnd", None))
            if anchor:
                ar = wt.RECT()
                u.GetWindowRect(anchor, ctypes.byref(ar))
                anchor_x = ar.left - tr.left
            else:
                anchor_x = tw - round(th * 2.5)           # sem referência: espaço p/ o relógio
            return bar, anchor_x, th, len(bars)

        def _items(self):
            now = time.time()
            items = []
            for n, r in self.m.ordered_devices():
                stale = now - r.seen > STALE_AFTER
                eta = None
                if not stale:
                    if r.charging:
                        eta = self.m.charge_eta(n, r, now)
                    else:
                        fn = getattr(self.m, "discharge_eta", None)
                        eta = fn(n, r, now) if fn else None
                items.append((self.m.kind_of(n), r.pct, r.charging, stale,
                              r.pct is not None and r.pct <= self.m.threshold(n)
                              and not r.charging, eta))
            return items

        def _style(self):
            c = self.m.config.data
            animate = bool(c.get("animate_charge", True))
            return {"compact": c["compact"], "hover": self.hover, "scale": c["scale"],
                    "color_normal": hex_to_rgb(c["color_normal"]),
                    "color_low": hex_to_rgb(c["color_low"]),
                    "frame": self.frame if animate else None,
                    "show_eta": bool(c.get("show_eta_widget", True)),
                    "animate_charge": animate}

        def _key(self, items, th, dark, style):
            """O que, se mudar, exige redesenhar (o quadro da animação não conta)."""
            fixed = tuple((k, v) for k, v in style.items() if k != "frame")
            return (tuple(items), th, dark, fixed, self.m.config.data["monitor"],
                    self.m.config.data.get("sort", "icon"))

        # -- criação ---------------------------------------------------------
        def create(self):
            u, k = self.u, self.k
            self.msg_taskbar_created = u.RegisterWindowMessageW("TaskbarCreated")
            hinst = k.GetModuleHandleW(None)
            self._proc = WNDPROC(self._wndproc)

            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.lpfnWndProc = self._proc
            wc.hInstance = hinst
            wc.hCursor = u.LoadCursorW(None, IDC_ARROW)
            wc.lpszClassName = self.CLASS_NAME
            u.RegisterClassExW(ctypes.byref(wc))

            geo = self._geometry()
            if not geo:
                return False
            self.hwnd = u.CreateWindowExW(
                WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, self.CLASS_NAME,
                "Logi Bateria", WS_CHILD | WS_VISIBLE, 0, 0, 10, 10, geo[0], None, hinst, None)
            if not self.hwnd:
                log_error("CreateWindowExW falhou, erro", ctypes.get_last_error())
                return False
            u.SetTimer(self.hwnd, 1, 2000, None)
            u.SetTimer(self.hwnd, 2, CHARGE_ANIM_MS, None)          # animação de carga
            self._init_tooltip(hinst)
            self.redraw()
            return True

        # -- dica (tooltip) com última leitura e fonte ------------------------
        def _init_tooltip(self, hinst):
            u = self.u
            try:
                tip = u.CreateWindowExW(
                    WS_EX_TOPMOST, "tooltips_class32", None,
                    WS_POPUP | TTS_ALWAYSTIP | TTS_NOPREFIX,
                    CW_USEDEFAULT, CW_USEDEFAULT, CW_USEDEFAULT, CW_USEDEFAULT,
                    self.hwnd, None, hinst, None)
                if not tip:
                    return
                self.tip_hwnd = tip
                u.SendMessageW(tip, TTM_SETMAXTIPWIDTH, 0, 520)
                u.SendMessageW(tip, TTM_SETDELAYTIME, TTDT_INITIAL, 400)
                ti = TOOLINFOW()
                ti.cbSize = ctypes.sizeof(TOOLINFOW)
                ti.uFlags = TTF_IDISHWND | TTF_SUBCLASS
                ti.hwnd = self.hwnd
                ti.uId = int(self.hwnd)
                self._tip_text = ctypes.create_unicode_buffer("Logi Bateria")
                ti.lpszText = ctypes.addressof(self._tip_text)
                self._tip_info = ti                         # mantém vivas as estruturas
                u.SendMessageW(tip, TTM_ADDTOOLW, 0, ctypes.addressof(ti))
            except Exception as e:
                log_error("tooltip falhou:", e)
                self.tip_hwnd = None

        def _tooltip_text(self):
            lines = []
            for n, r in self.m.ordered_devices():
                src = getattr(r, "source", "") or "—"
                when = time.strftime("%H:%M", time.localtime(r.seen))
                lines.append(f"{self.m.label(n, r)}  ·  lido às {when} ({src})")
            if not lines:
                lines.append("Logi Bateria: nenhum dispositivo encontrado")
            return redact_text("\n".join(lines))[:1000]

        def _update_tooltip(self):
            if not self.tip_hwnd:
                return
            try:
                ti = self._tip_info
                text = self._tooltip_text()
                self._tip_text = ctypes.create_unicode_buffer(text)   # evita GC durante a chamada
                ti.lpszText = ctypes.addressof(self._tip_text)
                self.u.SendMessageW(self.tip_hwnd, TTM_UPDATETIPTEXTW, 0,
                                    ctypes.addressof(ti))
            except Exception as e:
                log_error("tooltip falhou:", e)

        def notify(self):
            if self.hwnd and not self.quitting:
                self.u.PostMessageW(self.hwnd, self.WM_UPDATE, 0, 0)

        def run(self):
            u, msg = self.u, wt.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                u.TranslateMessage(ctypes.byref(msg))
                u.DispatchMessageW(ctypes.byref(msg))

        # -- desenho ---------------------------------------------------------
        def _place(self, bar, x, w, h):
            u = self.u
            if u.GetParent(self.hwnd) != bar:
                u.SetParent(self.hwnd, bar)
            u.SetWindowPos(self.hwnd, None, x, 0, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
            self.pos = (x, 0)

        def redraw(self):
            if self.quitting or not self.hwnd or not self.u.IsWindow(self.hwnd):
                return
            geo = self._geometry()
            if not geo:
                return
            bar, anchor_x, th, _ = geo
            items, dark, style = self._items(), taskbar_is_dark(), self._style()
            img = render_widget(items, th, dark, style)
            w, h = img.size
            x = max(0, anchor_x - w - round(th * 0.05))
            self._place(bar, x, w, h)
            self._paint(img)
            self.size = (w, h)
            self.key = self._key(items, th, dark, style)
            self._update_tooltip()

        def _paint(self, img):
            u, g = self.u, self.g
            w, h = img.size
            r, gr, b, a = img.split()
            data = Image.merge("RGBA", (ImageChops.multiply(b, a), ImageChops.multiply(gr, a),
                                        ImageChops.multiply(r, a), a)).tobytes()

            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth, bmi.bmiHeader.biHeight = w, -h
            bmi.bmiHeader.biPlanes, bmi.bmiHeader.biBitCount = 1, 32

            screen = u.GetDC(None)
            mem = g.CreateCompatibleDC(screen)
            bits = ctypes.c_void_p()
            hbm = g.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
            try:
                ctypes.memmove(bits.value, data, len(data))
                old = g.SelectObject(mem, hbm)
                size, src = wt.SIZE(w, h), wt.POINT(0, 0)
                blend = BLENDFUNCTION(0, 0, 255, AC_SRC_ALPHA)
                ok = u.UpdateLayeredWindow(self.hwnd, screen, None, ctypes.byref(size),
                                           mem, ctypes.byref(src), 0, ctypes.byref(blend),
                                           ULW_ALPHA)
                if not ok:
                    log_error("UpdateLayeredWindow falhou, erro", ctypes.get_last_error())
                g.SelectObject(mem, old)
            finally:
                g.DeleteObject(hbm)
                g.DeleteDC(mem)
                u.ReleaseDC(None, screen)

        def tick(self):
            geo = self._geometry()
            if not geo:
                return
            bar, anchor_x, th, _ = geo
            style = self._style()
            key = self._key(self._items(), th, taskbar_is_dark(), style)
            if key != self.key:
                self.redraw()
                return
            w, h = self.size
            self._place(bar, max(0, anchor_x - w - round(th * 0.05)), w, h)

        def anim_step(self):
            """Animação de carga: só redesenha se estiver ligada e algum aparelho carrega."""
            if self.quitting or not self.hwnd:
                return
            animate = self.m.config.data.get("animate_charge", True)
            if animate and any(item[2] and not item[3] for item in self._items()):
                self.frame = (self.frame + 1) % CHARGE_FRAMES
                self.redraw()
            elif self.frame:
                self.frame = 0
                self.redraw()                    # garante o desenho sem a animação

        # -- mouse -----------------------------------------------------------
        def _mouse_move(self):
            if self.hover:
                return
            self.hover = True
            tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), TME_LEAVE, self.hwnd, 0)
            self.u.TrackMouseEvent(ctypes.byref(tme))
            if self.m.config.data["compact"]:
                self.redraw()

        def _mouse_leave(self):
            self.hover = False
            if self.m.config.data["compact"]:
                self.redraw()

        # -- menu ------------------------------------------------------------
        def _quit(self):
            self.quitting = True
            self.m.stop.set()
            self.m.refresh.set()
            self.u.DestroyWindow(self.hwnd)

        def _build_menu(self, items, cmds):
            u = self.u
            menu = u.CreatePopupMenu()
            for it in items:
                kind = it[0]
                if kind == "sep":
                    u.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                elif kind == "label":
                    u.AppendMenuW(menu, MF_STRING | MF_GRAYED, 0, it[1])
                elif kind == "item":
                    self._next_id += 1
                    cmds[self._next_id] = it[2]
                    u.AppendMenuW(menu, MF_STRING | (MF_CHECKED if it[3] else 0),
                                  self._next_id, it[1])
                elif kind == "sub":
                    u.AppendMenuW(menu, MF_POPUP, self._build_menu(it[2], cmds), it[1])
            return menu

        def show_menu(self):
            u = self.u
            cmds, self._next_id = {}, 1000
            model = build_menu_model(self.m, self._quit, appearance=True,
                                     n_monitors=len(self._taskbars()))
            menu = self._build_menu(model, cmds)

            pt = wt.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            u.SetForegroundWindow(self.hwnd)
            cmd = u.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_BOTTOMALIGN | TPM_RIGHTALIGN,
                                   pt.x, pt.y, 0, self.hwnd, None)
            u.PostMessageW(self.hwnd, 0, 0, 0)
            u.DestroyMenu(menu)

            callback = cmds.get(cmd)
            if callback:
                try:
                    callback()
                except Exception as e:
                    log_error("ação do menu falhou:", e)
                self.key = None
                self.redraw()

        def _wndproc(self, hwnd, msg, wparam, lparam):
            try:
                if self.hwnd is not None:
                    if msg == self.WM_UPDATE:
                        self.redraw()
                        return 0
                    if msg == WM_TIMER:
                        if wparam == 2:
                            self.anim_step()
                        else:
                            self.tick()
                        return 0
                    if msg == WM_MOUSEMOVE:
                        self._mouse_move()
                        return 0
                    if msg == WM_MOUSELEAVE:
                        self._mouse_leave()
                        return 0
                    if msg == WM_LBUTTONUP:
                        open_status_panel(self.m, n_monitors=len(self._taskbars()))
                        return 0
                    if msg == WM_RBUTTONUP:
                        self.show_menu()
                        return 0
                    if msg == self.msg_taskbar_created:
                        self.key = None
                        self.redraw()
                        return 0
                if msg == WM_DESTROY:
                    self.u.PostQuitMessage(0)
                    return 0
            except Exception as e:
                log_error("erro no widget:", e)
            return self.u.DefWindowProcW(hwnd, msg, wparam, lparam)


# --------------------------------------------------------------------------
# Ícone único na bandeja (alternativa)
# --------------------------------------------------------------------------

class TrayApp:
    def __init__(self, monitor):
        self.m = monitor
        self.icon = pystray.Icon("logi_bateria", make_tray_icon(None, False),
                                 "Logi Bateria", pystray.Menu(self._menu_items))
        monitor.on_update = self.refresh_ui
        monitor.on_alert = self.alert

    def alert(self, title, message, pct):
        """Aviso na bandeja; no modo 'visual' nada é mostrado."""
        if notify_mode_of(self.m.config) == "visual":
            trace("aviso", f"{title}: {message}")
            return
        try:
            self.icon.notify(message, title)
        except Exception as e:
            log_error("aviso falhou:", e)

    def _menu_items(self):
        return to_pystray(build_menu_model(self.m, self.quit))

    def refresh_ui(self):
        now = time.time()
        devices = self.m.visible_devices()
        fresh = [(n, r) for n, r in devices if now - r.seen <= STALE_AFTER]
        if fresh:
            name, low = min(fresh, key=lambda x: (x[1].pct is None,
                                                  x[1].pct if x[1].pct is not None else 0))
            self.icon.icon = make_tray_icon(low.pct, low.charging, self.m.threshold(name))
        else:
            self.icon.icon = make_tray_icon(None, False)
        lines = []
        for n, r in devices:
            src = getattr(r, "source", "") or ""
            lines.append(self.m.label(n, r) + (f" · {src}" if src else ""))
        self.icon.title = ("\n".join(lines) or "Nenhum dispositivo encontrado")[:127]
        self.icon.update_menu()

    def quit(self):
        self.m.stop.set()
        self.m.refresh.set()
        self.icon.stop()

    def run(self):
        def setup(icon):
            icon.visible = True
            self.m.start()

        self.icon.run(setup)

