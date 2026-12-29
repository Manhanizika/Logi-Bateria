"""Logi Bateria: núcleo comum (constantes, estado compartilhado e utilidades)."""
import base64
import collections
import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import traceback

APP_VERSION = "2.20"
IS_WIN = sys.platform == "win32"
FROZEN = getattr(sys, "frozen", False)          # True quando roda como .exe (PyInstaller)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _app_dir():
    base = os.environ.get("APPDATA") or (os.path.dirname(sys.executable) if FROZEN else SCRIPT_DIR)
    path = os.path.join(base, "LogiBateria")
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return SCRIPT_DIR


APP_DIR = _app_dir()
CONFIG_PATH = os.path.join(APP_DIR, "logi_bateria_config.json")
LEGACY_CONFIG_PATH = os.path.join(SCRIPT_DIR, "logi_bateria_config.json")   # versões antigas
ERROR_LOG = os.path.join(APP_DIR, "logi_bateria_erro.log")
COMPAT_PATH = os.path.join(APP_DIR, "compatibilidade.txt")
COMPAT_JSON_PATH = os.path.join(APP_DIR, "diagnostico.json")

# ---- configurações fixas --------------------------------------------------
POLL_SECONDS = 60           # intervalo de atualização geral (configurável no menu)
CHARGING_POLL_SECONDS = 15  # intervalo reduzido enquanto algum aparelho carrega
POLL_MIN, POLL_MAX = 10, 600
POLL_PRESETS = (15, 30, 60, 120, 300)
SORT_MODES = (("icon", "Ícone"), ("pct", "Menor bateria primeiro"), ("name", "Nome"),
              ("manual", "Ordem manual"))
SOURCE_BUDGET = 9.0         # tempo máximo de espera pelas fontes em paralelo
HIDPP_PING_TIMEOUT = 0.18   # slot vazio do receptor custa só esse tempo (era 0,8 s)
LOW_BATTERY = 15            # vermelho / aviso abaixo disso (%)
STALE_AFTER = 5 * 60        # sem resposta há mais que isso: esmaecido
FORGET_AFTER = 2 * 3600     # sem resposta há mais que isso: some do widget
LOG_MAX_BYTES = 512 * 1024  # log de erros: ao passar disso, gira ( .1, .2 )
LOG_BACKUPS = 2
PS_HOST_LOCK_WAIT = 1.5     # espera máxima pelo PowerShell persistente antes de usar um avulso
PS_HOST_COOLDOWN = 60       # após um travamento, o host fica de fora por esse tempo
NOTIFY_MODES = (("normal", "Normal (notificação do Windows)"),
                ("discreto", "Discreta (some em poucos segundos)"),
                ("visual", "Só visual (sem notificação)"))
# ---------------------------------------------------------------------------

LOGITECH_VID = 0x046D
EIGHTBITDO_VID = 0x2DC8
SW_ID = 0x0A
TRACE = "--trace" in sys.argv
DEBUG = "--debug" in sys.argv or TRACE

HEADSET_PID = 0x0B21
HEADSET_PAGE = 0xFFA0
HEADSET_NAME = "G325 LIGHTSPEED"
HEADSET_POLL_SECONDS = 30

VOLTAGE_TABLE = [
    (4186, 100), (4067, 90), (3989, 80), (3922, 70), (3859, 60),
    (3811, 50), (3778, 40), (3751, 30), (3717, 20), (3671, 10),
    (3646, 5), (3579, 2), (3500, 0),
]

Reading = collections.namedtuple("Reading", "pct charging seen source", defaults=("",))


# ---- estimativa de tempo até a carga completa ------------------------------
CHARGE_RATE_WINDOW = 30 * 60     # janela recente usada para a taxa (%/min)
CHARGE_MIN_SPAN = 6 * 60         # amostras cobrindo menos que isso ainda não estimam
CHARGE_MIN_RISE = 2              # precisa ter subido pelo menos 2 pontos percentuais
CHARGE_MAX_GAP = 10 * 60         # intervalo maior que isso separa sessões de carga
CHARGE_MAX_MINUTES = 12 * 60     # acima disso a estimativa não é confiável

# ---- estimativa de autonomia enquanto está usando bateria -----------------
DISCHARGE_RATE_WINDOW = 90 * 60   # janela recente usada para a taxa de queda (%/min)
DISCHARGE_MIN_SPAN = 20 * 60      # amostras cobrindo menos que isso ainda não estimam
DISCHARGE_MIN_DROP = 2            # precisa ter caído pelo menos 2 pontos percentuais
DISCHARGE_MAX_GAP = 20 * 60       # intervalo maior que isso separa sessões de uso
DISCHARGE_MAX_MINUTES = 72 * 60   # acima disso a estimativa não é confiável
DISCHARGE_ROUND = 15              # arredondamento mais largo (minutos)


def format_eta_short(minutes):
    """Tempo restante curto para o widget: '≈35m', '≈1h10m', '≈2h'."""
    m = max(5, int(minutes))
    if m < 60:
        return f"≈{m}m"
    h, rem = divmod(m, 60)
    return f"≈{h}h{rem:02d}m" if rem else f"≈{h}h"


def format_eta_text(minutes):
    """Tempo restante por extenso para menu/tooltip: '≈35 min restantes'."""
    m = max(5, int(minutes))
    if m < 60:
        return f"≈{m} min restantes"
    h, rem = divmod(m, 60)
    if rem:
        return f"≈{h} h {rem} min restantes"
    return f"≈{h} h restante"


def _hist_window(hist, now, window):
    """Amostras da janela recente, com a última anterior como âncora do nível."""
    cutoff = now - window
    win = [s for s in hist if s[0] >= cutoff]
    before = [s for s in hist if s[0] < cutoff]
    if before:
        win.insert(0, before[-1])
    return win


def _hist_rate(win, min_span, min_change):
    """Taxa (pontos %/min) por regressão linear; None se a janela for fraca.

    min_change > 0 exige subida (carga); min_change < 0 exige queda de pelo
    menos |min_change| pontos (descarga).
    """
    if len(win) < 2:
        return None
    t0 = win[0][0]
    span = win[-1][0] - t0
    if span < min_span:
        return None
    change = win[-1][1] - win[0][1]
    if (min_change > 0 and change < min_change) or (min_change < 0 and -change < -min_change):
        return None
    n = len(win)
    mean_t = sum(t - t0 for t, _ in win) / n
    mean_p = sum(p for _, p in win) / n
    var = sum(((t - t0) - mean_t) ** 2 for t, _ in win)
    if var <= 0:
        return None
    cov = sum(((t - t0) - mean_t) * (p - mean_p) for t, p in win)
    return (cov / var) * 60.0


class ChargeEstimator:
    """Estima tempo restante pela velocidade recente da bateria.

    - Carregando: tempo até 100% pela subida recente (janela de 30 min,
      arredondado para 5 min, teto de 12 h).
    - Usando bateria: autonomia até 0% pela queda recente (janela de 90 min,
      precisa de pelo menos 20 min de histórico, arredondado para 15 min, teto
      de 72 h).

    A taxa sai de uma regressão linear simples; leituras aproximadas em saltos
    (5%/10%) e a desaceleração perto de 100% deixam o valor naturalmente
    impreciso, por isso ele é sempre exibido com "≈". O histórico fica só em
    memória e é reiniciado quando o estado muda ou os dados ficam suspeitos.
    """

    def __init__(self):
        self._changes = {}      # carga: nome -> [(instante, pct)] só mudanças
        self._last = {}         # carga: nome -> (último instante observado, pct)
        self._eta = {}          # carga: nome -> minutos restantes
        self._dis_changes = {}  # descarga: nome -> [(instante, pct)] só mudanças
        self._dis_last = {}     # descarga: nome -> (último instante observado, pct)
        self._dis_eta = {}      # descarga: nome -> minutos de autonomia

    def reset_discharge(self, name):
        self._dis_changes.pop(name, None)
        self._dis_last.pop(name, None)
        self._dis_eta.pop(name, None)

    def reset(self, name):
        self._changes.pop(name, None)
        self._last.pop(name, None)
        self._eta.pop(name, None)
        self.reset_discharge(name)

    def clear(self):
        self._changes.clear()
        self._last.clear()
        self._eta.clear()
        self._dis_changes.clear()
        self._dis_last.clear()
        self._dis_eta.clear()

    def eta(self, name):
        """Última estimativa de carga para o aparelho, ou None."""
        return self._eta.get(name)

    def discharge_eta(self, name):
        """Última estimativa de autonomia (usando bateria) para o aparelho, ou None."""
        return self._dis_eta.get(name)

    def observe(self, name, pct, charging, now):
        """Registra uma leitura de carga e devolve os minutos até 100% (ou None)."""
        if not charging or pct is None or isinstance(pct, bool):
            self._changes.pop(name, None)
            self._last.pop(name, None)
            self._eta.pop(name, None)
            return None
        try:
            pct = int(pct)
            now = float(now)
        except (TypeError, ValueError):
            self._changes.pop(name, None)
            self._last.pop(name, None)
            self._eta.pop(name, None)
            return None
        self.reset_discharge(name)               # carregando: sem histórico de descarga
        if not 0 <= pct < 100:
            self._changes.pop(name, None)
            self._last.pop(name, None)
            self._eta.pop(name, None)
            return None

        hist = self._changes.get(name)
        last = self._last.get(name)
        if last:
            last_t, last_pct = last
            if now <= last_t:                 # leitura repetida/fora de ordem
                return self._eta.get(name)
            if now - last_t > CHARGE_MAX_GAP or pct < last_pct:
                self._changes.pop(name, None)  # nova sessão ou leitura inconsistente
                self._eta.pop(name, None)
                hist = None
        if hist is None:
            hist = []
            self._changes[name] = hist
        if not hist or hist[-1][1] != pct:
            hist.append((now, pct))           # guarda o instante em que o nível mudou
        self._last[name] = (now, pct)

        eta = self._estimate(hist, pct, now)
        if eta is None:
            self._eta.pop(name, None)
        else:
            self._eta[name] = eta
        return eta

    def _estimate(self, hist, pct, now):
        win = _hist_window(hist, now, CHARGE_RATE_WINDOW)
        rate = _hist_rate(win, CHARGE_MIN_SPAN, CHARGE_MIN_RISE)
        if rate is None or rate <= 0:
            return None
        minutes = (100.0 - pct) / rate
        if not 0 < minutes <= CHARGE_MAX_MINUTES:
            return None
        # arredonda para 5 min (para cima em caso de empate, sem surpresas do round)
        return max(5, int(minutes / 5.0 + 0.5) * 5)

    def observe_discharge(self, name, pct, charging, now):
        """Registra uma leitura em uso de bateria e devolve a autonomia (min) ou None."""
        if charging or pct is None or isinstance(pct, bool):
            self.reset_discharge(name)
            return None
        try:
            pct = int(pct)
            now = float(now)
        except (TypeError, ValueError):
            self.reset_discharge(name)
            return None
        if not 0 < pct <= 100:
            self.reset_discharge(name)
            return None

        hist = self._dis_changes.get(name)
        last = self._dis_last.get(name)
        if last:
            last_t, last_pct = last
            if now <= last_t:                 # leitura repetida/fora de ordem
                return self._dis_eta.get(name)
            if now - last_t > DISCHARGE_MAX_GAP or pct > last_pct:
                self.reset_discharge(name)    # nova sessão ou leitura inconsistente
                hist = None
        if hist is None:
            hist = []
            self._dis_changes[name] = hist
        if not hist or hist[-1][1] != pct:
            hist.append((now, pct))           # guarda o instante em que o nível mudou
        self._dis_last[name] = (now, pct)

        eta = self._estimate_discharge(hist, pct, now)
        if eta is None:
            self._dis_eta.pop(name, None)
        else:
            self._dis_eta[name] = eta
        return eta

    def _estimate_discharge(self, hist, pct, now):
        win = _hist_window(hist, now, DISCHARGE_RATE_WINDOW)
        rate = _hist_rate(win, DISCHARGE_MIN_SPAN, -DISCHARGE_MIN_DROP)
        if rate is None or rate >= 0:
            return None
        drop_rate = -rate                     # pontos percentuais por minuto
        minutes = pct / drop_rate
        if not 0 < minutes <= DISCHARGE_MAX_MINUTES:
            return None
        return max(DISCHARGE_ROUND,
                   int(minutes / DISCHARGE_ROUND + 0.5) * DISCHARGE_ROUND)


def log(*args):
    if DEBUG:
        print("[debug]", *args)


def mask_mac(mac):
    """Endereço Bluetooth mascarado (nunca grava o MAC completo)."""
    clean = re.sub(r"[^0-9A-Fa-f]", "", str(mac or "")).upper()
    if len(clean) < 4:
        return "**:**:**:**:??:??"
    return "**:**:**:" + ":".join(clean[-4:][i:i + 2] for i in (0, 2))


def mask_serial(serial):
    """Serial/identificador mascarado: guarda só os 3 últimos caracteres."""
    s = str(serial or "").strip()
    if not s:
        return ""
    if len(s) <= 3:
        return "*" * len(s)
    return "***" + s[-3:]


_MAC_TEXT_RE = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
_MAC_DEV_RE = re.compile(r"(DEV_)([0-9A-Fa-f]{12})(?![0-9A-Fa-f])")


def redact_text(text):
    """Remove MACs e seriais completos de qualquer texto antes de salvar/exportar."""
    def _mac(m):
        return mask_mac(m.group(0))

    def _dev(m):
        return m.group(1) + mask_mac(m.group(2))

    out = _MAC_TEXT_RE.sub(_mac, str(text or ""))
    return _MAC_DEV_RE.sub(_dev, out)


def trace(tag, message):
    """--trace: tempos e quadros crus no terminal (não grava em arquivo)."""
    if TRACE:
        print(f"[trace] {tag}: {message}")


def trace_hex(tag, data, limit=48):
    if TRACE:
        b = bytes(data or b"")[:limit]
        trace(tag, f"{len(data or b'')} bytes: {b.hex(' ')}")


_STUCK_SOURCES = {}          # título -> thread ainda viva de uma rodada anterior
_STUCK_LOCK = threading.Lock()


def run_parallel_sources(sources, budget=SOURCE_BUDGET):
    """Executa fontes de bateria em paralelo, cada uma em sua thread.

    `sources`: lista de (título, função) na ordem de prioridade (a primeira que
    encontrar um aparelho fica com ele). Devolve (resultados, tempos): dicionários
    {título: {nome: (pct, carregando)}} e {título: segundos}. Fontes que não
    terminarem dentro de `budget` são abandonadas (threads daemon) e a mesma
    fonte não é iniciada de novo enquanto a thread antiga continuar travada.
    """
    results, timings = {}, {}
    lock = threading.Lock()

    def worker(title, fn):
        t0 = time.perf_counter()
        try:
            try:
                res = fn() or {}
            except Exception as e:
                log_error("fonte", title, "falhou:", e)
                res = {}
            dt = time.perf_counter() - t0
            trace(title, f"{dt:.2f}s, {len(res)} aparelho(s)")
            with lock:
                results[title] = dict(res)
                timings[title] = dt
        finally:
            with _STUCK_LOCK:
                if _STUCK_SOURCES.get(title) is threading.current_thread():
                    _STUCK_SOURCES.pop(title, None)

    threads = []
    with _STUCK_LOCK:
        for title, fn in sources:
            old = _STUCK_SOURCES.get(title)
            if old is not None and old.is_alive():
                trace("fontes", f"{title} ainda travada da rodada anterior; ignorada")
                continue
            t = threading.Thread(target=worker, args=(title, fn), daemon=True,
                                 name=f"fonte-{title}")
            _STUCK_SOURCES[title] = t
            threads.append((title, t))
            t.start()
    deadline = time.time() + budget
    for title, t in threads:
        t.join(max(0.0, deadline - time.time()))
    late = [title for title, t in threads if t.is_alive()]
    if late:
        trace("fontes", "sem resposta no orçamento: " + ", ".join(late))
    with lock:
        order = [title for title, _ in sources]
        return ({k: results[k] for k in order if k in results},
                {k: timings[k] for k in order if k in timings})


def _rotate_log():
    """Gira o log de erros ao passar de LOG_MAX_BYTES (mantém LOG_BACKUPS antigos)."""
    try:
        if os.path.getsize(ERROR_LOG) < LOG_MAX_BYTES:
            return
    except OSError:
        return
    for i in range(LOG_BACKUPS, 0, -1):
        src = ERROR_LOG if i == 1 else f"{ERROR_LOG}.{i - 1}"
        dst = f"{ERROR_LOG}.{i}"
        try:
            if os.path.exists(src):
                os.replace(src, dst)
        except OSError:
            pass


def log_error(*args):
    """Grava erros em arquivo (o app roda sem console). MACs/seriais são mascarados."""
    try:
        _rotate_log()
        text = redact_text(" ".join(map(str, args)))
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
            if sys.exc_info()[0]:
                f.write(redact_text(traceback.format_exc()))
    except OSError:
        pass


class _PsHost:
    """Um único processo PowerShell persistente, alimentado por stdin.

    Cada pedido vira uma linha: o script (UTF-8 em base64) é executado entre dois
    marcadores; a saída é lida por uma thread própria. Se o host demorar mais que
    o limite, o processo é encerrado e quem chamou usa o modo avulso (fallback).
    """

    def __init__(self):
        self.proc = None
        self.lines = None
        self.lock = threading.RLock()
        self.seq = 0

    def _start(self):
        self.proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=0x08000000)                                   # sem janela
        self.lines = queue.Queue()
        proc, lines = self.proc, self.lines

        def pump():
            try:
                for raw in iter(proc.stdout.readline, b""):
                    lines.put(raw.decode("utf-8", "replace").rstrip("\r\n"))
            except (OSError, ValueError):
                pass
            lines.put(None)

        threading.Thread(target=pump, daemon=True, name="ps-host-leitura").start()

    def close(self):
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.kill()
        except OSError:
            pass
        for stream in (proc.stdin, proc.stdout):
            try:
                stream.close()
            except (OSError, AttributeError):
                pass

    def request(self, script, timeout):
        """Devolve a saída do script, ou None se o host falhou/estourou o tempo."""
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            self.seq += 1
            begin, end = f"__LOGI_BEGIN_{self.seq}__", f"__LOGI_END_{self.seq}__"
            enc = base64.b64encode(script.encode("utf-8")).decode("ascii")
            cmd = (f"[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
                   f"$__lb=[System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{enc}')); "
                   f"Write-Output '{begin}'; try {{ Invoke-Expression $__lb }} catch {{ }}; "
                   f"Write-Output '{end}'\r\n")
            try:
                self.proc.stdin.write(cmd.encode("utf-8"))
                self.proc.stdin.flush()
            except (OSError, ValueError, AttributeError):
                self.close()
                return None
            deadline = time.time() + timeout
            out = []
            while True:
                left = deadline - time.time()
                if left <= 0:
                    self.close()
                    return None
                try:
                    line = self.lines.get(timeout=left)
                except queue.Empty:
                    self.close()
                    return None
                if line is None:
                    self.close()
                    return None
                if line == end:
                    break
                if line != begin:
                    out.append(line)
            return "\n".join(out) + ("\n" if out else "")


_PS_HOST = None
_PS_HOST_STATE = threading.Lock()
_PS_HOST_DOWN_UNTIL = 0.0


def _ps_host_request(script, timeout):
    """Tenta o PowerShell persistente; None quando o chamador deve usar o avulso."""
    global _PS_HOST, _PS_HOST_DOWN_UNTIL
    if os.environ.get("LOGI_NO_PS_HOST"):
        return None
    if time.time() < _PS_HOST_DOWN_UNTIL:
        return None
    with _PS_HOST_STATE:
        if _PS_HOST is None:
            _PS_HOST = _PsHost()
        host = _PS_HOST
    if not host.lock.acquire(timeout=min(PS_HOST_LOCK_WAIT, timeout)):
        trace("powershell", "host persistente ocupado; usando processo avulso")
        return None
    try:
        res = host.request(script, timeout)
    finally:
        host.lock.release()
    if res is None:
        _PS_HOST_DOWN_UNTIL = time.time() + PS_HOST_COOLDOWN
        trace("powershell", "host persistente reiniciado; usando processo avulso")
    return res


def close_powershell_host():
    """Encerra o processo PowerShell persistente (usado ao sair e nos testes)."""
    global _PS_HOST
    with _PS_HOST_STATE:
        host, _PS_HOST = _PS_HOST, None
    if host is not None:
        host.close()


def _powershell(script, timeout=20):
    """Executa um script PowerShell embutido e devolve stdout.

    Usa um único processo PowerShell persistente (mais rápido) e, se ele não
    estiver disponível/ocupado, cai para um processo avulso (-EncodedCommand).
    """
    if not IS_WIN:
        return ""
    t0 = time.perf_counter()
    hosted = _ps_host_request(script, timeout)
    if hosted is not None:
        if TRACE:
            trace("powershell", f"{time.perf_counter() - t0:.2f}s, {len(hosted)} bytes "
                                f"(host persistente, limite {timeout}s)")
        return hosted
    try:
        enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
            capture_output=True, timeout=timeout, creationflags=0x08000000)   # sem janela
        if TRACE:
            trace("powershell", f"{time.perf_counter() - t0:.2f}s, {len(out.stdout)} bytes "
                                f"(limite {timeout}s)")
        return out.stdout.decode("utf-8", "ignore")
    except (OSError, subprocess.SubprocessError) as e:
        log("powershell indisponível:", e)
        if TRACE:
            trace("powershell", f"falhou em {time.perf_counter() - t0:.2f}s: {e}")
        return ""


def _powershell_json(script, timeout=20):
    text = _powershell(script, timeout).strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        ini = min([i for i in (text.find("["), text.find("{")) if i >= 0] or [-1])
        if ini < 0:
            return []
        try:
            data = json.loads(text[ini:])
        except ValueError:
            return []
    if data is None:
        return []
    return data if isinstance(data, list) else [data]


def _as_int(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _coerce_pct(value):
    v = _as_int(value)
    return v if v is not None and 0 <= v <= 100 else None


def _coerce_charge(value):
    v = _as_int(value)
    if v == 1:
        return True
    if v == 0:
        return False
    return None

# ---- estado compartilhado entre os leitores -------------------------------
KNOWN_KINDS = {}             # nome -> tipo, preenchido pela leitura HID++
APPROX_NAMES = set()         # aparelhos cujo % é aproximado (4 níveis)
PROTOCOL_NOTES = {}          # nome -> observação mostrada no relatório


def parse_report_descriptor(desc):
    """Tamanho (em bytes, sem o ID) dos relatórios de entrada/saída por report ID.

    Devolve {"in": {id: bytes}, "out": {id: bytes}}; id 0 = relatório sem ID.
    """
    bits = {"in": {}, "out": {}}
    rid = rsize = rcount = 0
    i, n = 0, len(desc)
    while i < n:
        prefix = desc[i]
        if prefix == 0xFE:                               # item longo
            i += 3 + (desc[i + 1] if i + 1 < n else 0)
            continue
        size = (0, 1, 2, 4)[prefix & 0x03]
        kind, tag = (prefix >> 2) & 0x03, prefix >> 4
        value = int.from_bytes(desc[i + 1:i + 1 + size], "little") if size else 0
        i += 1 + size
        if kind == 1:                                    # global
            if tag == 0x8:
                rid = value
            elif tag == 0x7:
                rsize = value
            elif tag == 0x9:
                rcount = value
        elif kind == 0 and tag in (0x8, 0x9):            # main: Input / Output
            key = "in" if tag == 0x8 else "out"
            bits[key][rid] = bits[key].get(rid, 0) + rsize * rcount
    return {k: {r: (b + 7) // 8 for r, b in v.items()} for k, v in bits.items()}


def _norm(s):
    s = s.lower().replace("logitech", "").replace("wireless", "")
    return "".join(ch for ch in s if ch.isalnum())


def _is_duplicate(name, known):
    a = _norm(name)
    return any(a and _norm(k) and (a in _norm(k) or _norm(k) in a) for k in known)


# Identidade física de cada aparelho: (transporte, âncora/receptor, serial mascarado/slot).
# Serve para não duplicar o mesmo aparelho quando duas fontes o veem com nomes diferentes;
# nunca guarda MAC ou serial completos.
_DEVICE_IDS = {}


def register_identity(name, transport, anchor="", slot=""):
    """Registra a identidade física do aparelho `name` (valores já mascarados)."""
    anchor = str(anchor or "")
    if "*" in anchor:
        pass                                     # já mascarado (mask_mac/mask_serial)
    elif _MAC_TEXT_RE.fullmatch(anchor):
        anchor = mask_mac(anchor)
    elif _MAC_DEV_RE.fullmatch(anchor):
        anchor = mask_mac(anchor)
    elif len(anchor) > 12:                       # serial/identificador comprido: mascara
        anchor = mask_serial(anchor)
    ident = (str(transport or ""), anchor, str(slot or ""))
    if name:
        _DEVICE_IDS[name] = ident
    return ident


def device_identity(name):
    return _DEVICE_IDS.get(name)


def redact_serial(value):
    return mask_serial(value)


def safe(fn, *args):
    try:
        return fn(*args)
    except Exception as e:
        log_error(f"{getattr(fn, '__name__', fn)} falhou:", e)
        return {}

KIND_ORDER = {"headset": 0, "mouse": 1, "keyboard": 2, "gamepad": 3, "other": 4}

KIND_LABELS = {"headset": "Fone / headset", "mouse": "Mouse", "keyboard": "Teclado",
               "gamepad": "Controle", "other": "Bateria (genérico)"}

HEADSET_WORDS = ("headset", "headphone", "earphone", "g325", "fone", "earbud", "buds",
                 "airpods", "wh-1000", "wf-1000", "quietcomfort", "bose", "soundcore",
                 "freebuds", "beats", "jbl", "edifier", "qcy")
HEADSET_MODELS = ("fuxi", "havit h", "cloud", "arctis", "virtuoso", "void", "blackshark", "kraken", "inzone", "barracuda",
                  "astro", "maxwell", "epos", "gsp", "voip", "pulse 3d", "g pro", "g522",
                  "g533", "g535", "g633", "g635", "g733", "g930", "g933", "g935",
                  "g435",
                  "voyager", "jabra", "audeze", "fifine", "mchose")
KEYBOARD_WORDS = ("keyboard", "teclado", "mx keys", "mx mechanical", "k380", "k480", "k780",
                  "k270", "k350", "k400", "k750", "k800", "k360", "k230", "k520", "tkl", "g915", "g913", "g512", "g613", "g815",
                  "keys", "k57", "apex")
MOUSE_WORDS = ("mouse", "mice", "attack shark", "warvank", "darmoshark", "superlight", "pulsefire", "mx master", "mx anywhere",
               "mx ergo", "mx vertical", "pebble", "g502", "g305", "g203", "g403", "g703",
               "g903", "g604", "trackball", "deathadder", "viper", "basilisk", "naga",
               "rival", "aerox", "sabre", "m330", "m331", "m350", "m510", "m590", "m705",
               "m720", "m185", "m220", "m235", "m280", "m325", "m305", "m525", "m545",
               "performance mx", "marathon", "anywhere", "touch mouse", "dark core", "m75", "m65",
               "scimitar", "harpoon", "ironclaw", "katar", "prime wireless", "prime mini")
GAMEPAD_WORDS = ("controle", "controller", "gamepad", "joystick", "xbox", "dualsense",
                 "dualshock", "joy-con", "8bitdo", "gamesir")


def device_kind(name):
    """Tipo do aparelho: o que ele informa (HID++) ou, na falta, pelo nome."""
    if name in KNOWN_KINDS:
        return KNOWN_KINDS[name]
    n = name.lower()
    if name == HEADSET_NAME or any(k in n for k in HEADSET_WORDS):
        return "headset"
    if any(k in n for k in KEYBOARD_WORDS):
        return "keyboard"
    if any(k in n for k in MOUSE_WORDS):
        return "mouse"
    if any(k in n for k in HEADSET_MODELS):
        return "headset"
    if any(k in n for k in GAMEPAD_WORDS):
        return "gamepad"
    return "other"

