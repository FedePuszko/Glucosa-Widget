"""Lógica pura del widget: sin interfaz, sin red y sin dependencias de Windows.

Todo lo que decide qué número, color o mensaje se muestra vive acá, para poder
probarlo con tests automáticos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

POLL_SECONDS = 60
CREDENTIAL_RETRY_SECONDS = 300  # espera tras un error de credenciales
STALE_MINUTES = 10
HISTORY_HOURS = 3  # horas de lecturas que se guardan en memoria (gráfico y delta de 5 min)
VERY_LOW = 54
LOW = 70
HIGH = 180
VERY_HIGH = 250

# Lecturas fuera de este rango se descartan (nunca se muestran como si fueran reales).
MIN_VALID_MGDL = 20
MAX_VALID_MGDL = 600

# Esperas tras errores consecutivos (segundos).
BACKOFF_SECONDS = (POLL_SECONDS, 120, 300, 600)
LIMIT_BACKOFF_SECONDS = (300, 600, 900)  # cuenta bloqueada o límite de intentos
SESSION_BACKOFF_SECONDS = (5, 60, 300, 600)  # sesión vencida: primero se reintenta rápido
SESSION_RESET_AFTER = 3  # errores seguidos antes de volver a iniciar sesión

COLORS = {
    "very_low": "#d62828",
    "low": "#f77f00",
    "ok": "#2a9d8f",
    "high": "#e9c46a",
    "very_high": "#e76f51",
    "stale": "#6c757d",
    "error": "#6c757d",
}


def color_for(value):
    if value < VERY_LOW:
        return COLORS["very_low"]
    if value < LOW:
        return COLORS["low"]
    if value <= HIGH:
        return COLORS["ok"]
    if value <= VERY_HIGH:
        return COLORS["high"]
    return COLORS["very_high"]


def zone_key(value):
    """Zona de un valor (clave de COLORS): very_low, low, ok, high o very_high. Sin valor: 'none'."""
    if value is None:
        return "none"
    if value < VERY_LOW:
        return "very_low"
    if value < LOW:
        return "low"
    if value <= HIGH:
        return "ok"
    if value <= VERY_HIGH:
        return "high"
    return "very_high"


def trend_arrow(trend):
    """Flecha de tendencia. Nombres según pylibrelinkup 0.11 (Trend)."""
    if trend is None:
        return ""

    name = getattr(trend, "name", None)
    if name is None:
        name = str(trend)
    name = name.strip().upper()

    mapping = {
        "DOWN_FAST": "⇊",
        "DOWN_SLOW": "↘",
        "STABLE": "→",
        "FLAT": "→",
        "UP_SLOW": "↗",
        "UP_FAST": "⇈",
        "UNKNOWN": "",
        "NONE": "",
    }
    return mapping.get(name, "")


def minutes_since(ts):
    try:
        now = datetime.now(ts.tzinfo) if ts.tzinfo else datetime.now()
        return (now - ts).total_seconds() / 60
    except Exception:
        return 0


def valor_hace(history, minutos, ahora_ts):
    """Devuelve el valor de la lectura más cercana a 'hace N minutos'."""
    if ahora_ts is None or not history:
        return None
    objetivo = ahora_ts - timedelta(minutes=minutos)
    mejor = min(history, key=lambda item: abs((item[0] - objetivo).total_seconds()))
    if abs((mejor[0] - objetivo).total_seconds()) / 60 <= 2:
        return mejor[1]
    return None


def format_delta(prev_value, value):
    """Texto de la diferencia con la lectura anterior: ' (+2)', ' (-3)', ' (=)' o ''."""
    if prev_value is None or value is None:
        return ""
    diff = value - prev_value
    if diff > 0:
        return f" (+{diff})"
    if diff < 0:
        return f" ({diff})"
    return " (=)"


def format_delta5(value, value_5min_ago):
    """Texto de la diferencia a 5 minutos: '+4 (5 min)', '-2 (5 min)', '= (5 min)' o ''."""
    if value is None or value_5min_ago is None:
        return ""
    d5 = value - value_5min_ago
    if d5 > 0:
        return f"+{d5} (5 min)"
    if d5 < 0:
        return f"{d5} (5 min)"
    return "= (5 min)"


# ---------- ERRORES ----------
class SinPacientes(Exception):
    """La cuenta de LibreLinkUp no tiene ninguna persona compartiendo datos."""


class LecturaInvalida(ValueError):
    """Abbott devolvió un valor imposible (se descarta)."""


@dataclass(frozen=True)
class ErrorInfo:
    kind: str    # credentials, locked, rate_limit, session, action, network, no_patient, invalid_reading, service, other
    short: str   # cabe en el widget
    detail: str  # para el log y el tooltip de la bandeja


_MESSAGES = {
    "credentials": ("Credenciales inválidas", "Email o contraseña incorrectos (o región equivocada)"),
    "locked": ("Cuenta bloqueada", "Abbott bloqueó el acceso temporalmente; se reintenta más tarde"),
    "rate_limit": ("Límite de Abbott", "Demasiados intentos (error 430/429); se reintenta más tarde"),
    "session": ("Sesión vencida", "La sesión venció; se vuelve a iniciar"),
    "action": ("Acción requerida", "Abrí la app LibreLinkUp para aceptar los términos o verificar el email"),
    "network": ("Sin conexión", "No se pudo conectar con LibreLinkUp"),
    "no_patient": ("Sin pacientes", "La cuenta no tiene ninguna persona compartiendo datos"),
    "invalid_reading": ("Lectura inválida", "Abbott devolvió un valor fuera de rango; se descartó"),
    "service": ("Servicio caído", "El servicio de Abbott no está respondiendo bien"),
    "other": ("Error de servicio", "Error inesperado"),
}


def _info(kind, extra=""):
    short, detail = _MESSAGES[kind]
    if extra:
        detail = f"{detail} ({extra})"
    return ErrorInfo(kind, short, detail)


def _chain(exc):
    """La excepción y sus causas/contextos (máximo 6)."""
    seen = []
    current = exc
    while current is not None and len(seen) < 6 and not any(current is s for s in seen):
        seen.append(current)
        current = current.__cause__ or current.__context__
    return seen


def _status_code(chain):
    for exc in chain:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if isinstance(code, int):
            return code
        code = getattr(exc, "response_code", None)
        if isinstance(code, int):
            return code
    return None


def classify_error(exc):
    """Clasifica un error de red/API en una categoría con mensajes en castellano.

    Detecta por nombre de clase para no depender de pylibrelinkup. Ojo: pylibrelinkup
    muestra una cuenta bloqueada ('locked') como "Invalid login credentials"; la
    palabra queda en el error original encadenado, y se busca ahí.
    """
    chain = _chain(exc)
    names = {cls.__name__ for e in chain for cls in type(e).__mro__}
    texts = [str(e) for e in chain]
    code = _status_code(chain)

    if isinstance(exc, SinPacientes):
        return _info("no_patient")
    if isinstance(exc, LecturaInvalida):
        return _info("invalid_reading", str(exc))
    if names & {"TermsOfUseError", "PrivacyPolicyError", "EmailVerificationError"}:
        return _info("action")
    if code in (429, 430) or "LLUAPIRateLimitError" in names:
        return _info("rate_limit")
    if any(re.search(r"\blocked\b", t, re.IGNORECASE) for t in texts):
        return _info("locked")
    if "AuthenticationError" in names:
        if any("not authenticated" in t.lower() for t in texts):
            return _info("session")
        return _info("credentials")
    if code in (401, 403):
        return _info("session")
    if code is not None and code >= 500:
        return _info("service", str(code))
    if code is not None:
        return _info("other", f"HTTP {code}")
    if names & {"ConnectionError", "Timeout", "SSLError", "ProxyError"} or isinstance(exc, (OSError, TimeoutError)):
        return _info("network")
    return _info("other", f"{type(exc).__name__}: {str(exc)[:60]}")


def next_wait(kind, failures, poll_seconds=POLL_SECONDS):
    """Segundos a esperar antes del próximo intento, según el error y cuántos van seguidos."""
    index = max(failures - 1, 0)
    if kind in ("credentials", "action"):
        return CREDENTIAL_RETRY_SECONDS
    if kind in ("locked", "rate_limit"):
        return LIMIT_BACKOFF_SECONDS[min(index, len(LIMIT_BACKOFF_SECONDS) - 1)]
    if kind == "session":
        return SESSION_BACKOFF_SECONDS[min(index, len(SESSION_BACKOFF_SECONDS) - 1)]
    steps = (poll_seconds,) + BACKOFF_SECONDS[1:]
    return steps[min(index, len(steps) - 1)]


def should_reset_session(kind, failures):
    """True si hay que descartar la sesión y volver a iniciar sesión en el próximo intento."""
    if kind in ("credentials", "session"):
        return True
    if kind in ("locked", "rate_limit", "action"):
        return False
    return failures >= SESSION_RESET_AFTER


# ---------- GRÁFICO ----------
GRAPH_MIN = 40    # mg/dL en el borde inferior del gráfico
GRAPH_MAX = 300   # mg/dL en el borde superior


def graph_y(value, height, lo=GRAPH_MIN, hi=GRAPH_MAX):
    """Posición vertical (0 = arriba) de un valor, recortada a los bordes del gráfico."""
    value = min(max(value, lo), hi)
    return (hi - value) / (hi - lo) * (height - 1)


def sparkline_points(history, now_ts, hours, width, height, lo=GRAPH_MIN, hi=GRAPH_MAX):
    """Puntos (x, y) en píxeles de las lecturas de las últimas 'hours' horas.

    El eje horizontal es el tiempo (el borde derecho es 'now_ts'), así que los huecos
    por falta de datos se ven como huecos y no se unen como si fueran una línea continua.
    """
    if not history or now_ts is None or width < 2 or height < 2:
        return []
    start = now_ts - timedelta(hours=hours)
    span = (now_ts - start).total_seconds()
    points = []
    for ts, value in history:
        try:
            offset = (ts - start).total_seconds()
        except TypeError:
            continue
        if offset < 0 or offset > span:
            continue
        points.append((offset / span * (width - 1), graph_y(value, height, lo, hi)))
    return points


def split_segments(points, hours, width, gap_minutes=20):
    """Parte la lista de puntos del gráfico donde hay un hueco de más de 'gap_minutes' sin datos,
    para no dibujar una línea que invente valores entre medio."""
    if not points:
        return []
    px_per_minute = (width - 1) / (hours * 60.0)
    segments, current, last_x = [], [], None
    for x, y in points:
        if last_x is not None and (x - last_x) > gap_minutes * px_per_minute:
            segments.append(current)
            current = []
        current.append((x, y))
        last_x = x
    segments.append(current)
    return segments


# ---------- ANILLO DE RANGOS ----------
GAUGE_MIN = 40
GAUGE_MAX = 400
GAUGE_START_DEG = 135   # ángulo de inicio (abajo a la izquierda), medido en sentido horario desde el este
GAUGE_SWEEP_DEG = 270   # el arco abarca 270 grados y queda abierto abajo


def gauge_fraction(value):
    """Posición de un valor en el anillo (0 a 1). Fuera de 40-400 se recorta al borde."""
    value = min(max(value, GAUGE_MIN), GAUGE_MAX)
    return (value - GAUGE_MIN) / float(GAUGE_MAX - GAUGE_MIN)


def gauge_segments():
    """Tramos de color del anillo: [(desde, hasta, clave de color)], con las mismas zonas que el widget."""
    edges = [GAUGE_MIN, VERY_LOW, LOW, HIGH + 1, VERY_HIGH + 1, GAUGE_MAX]
    keys = ["very_low", "low", "ok", "high", "very_high"]
    span = float(GAUGE_MAX - GAUGE_MIN)
    return [((edges[i] - GAUGE_MIN) / span, (edges[i + 1] - GAUGE_MIN) / span, keys[i]) for i in range(5)]


def gauge_point(cx, cy, radius, fraction):
    """Punto (x, y) en pantalla (y hacia abajo) del anillo para una fracción de 0 a 1."""
    import math

    angle = math.radians(GAUGE_START_DEG + GAUGE_SWEEP_DEG * min(max(fraction, 0.0), 1.0))
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


# ---------- AVISO VISUAL ----------
_TREND_WORDS = {"⇊": "bajando rápido", "↘": "bajando", "→": "estable", "↗": "subiendo", "⇈": "subiendo rápido"}


def trend_word(arrow):
    return _TREND_WORDS.get(arrow or "", "")


def alert_banner(value, arrow, age_minutes, urgent_low=VERY_LOW, low=LOW, high=VERY_HIGH):
    """Estado de alerta visual: (clave, texto, color) o None si no corresponde mostrar nada.

    Solo con lecturas recientes (con un dato viejo el widget ya se pone gris y no se afirma nada).
    """
    if value is None or age_minutes is None or age_minutes > STALE_MINUTES:
        return None
    falling = {"⇊": " y bajando rápido", "↘": " y bajando"}.get(arrow or "", "")
    rising = {"⇈": " y subiendo rápido", "↗": " y subiendo"}.get(arrow or "", "")
    if value < urgent_low:
        return ("urgent_low", "MUY BAJA" + falling, COLORS["very_low"])
    if value < low:
        return ("low", "Baja" + falling, color_for(value))
    if value > high:
        return ("high", "Muy alta" + rising, color_for(value))
    return None
