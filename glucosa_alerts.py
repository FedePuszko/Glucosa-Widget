"""Motor de alertas. Solo decide cuándo avisar; entregar el aviso lo hace la interfaz.

IMPORTANTE: es un complemento, NO reemplaza las alarmas del sensor ni de la app oficial,
y no es un dispositivo médico. Se basa en lecturas de LibreLinkUp, que pueden demorar o faltar.

Reglas:
- Solo se evalúan lecturas recientes; si la lectura es vieja, el único aviso es "sin datos".
- "Muy baja" (urgente) tiene prioridad sobre "baja" y NO se silencia con la pausa.
- Mientras la condición sigue, el aviso se repite cada cierto tiempo (no solo una vez).
- Cuando el valor se recupera (con un margen para evitar rebotes), el próximo episodio avisa enseguida.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from glucosa_logic import STALE_MINUTES, minutes_since
from glucosa_units import MGDL, format_value

COOLDOWN_MINUTES = {"urgent_low": 5, "low": 15, "high": 60, "stale": 30}
REARM_MARGIN = 5  # mg/dL de margen para dar por terminado un episodio


@dataclass(frozen=True)
class AlertConfig:
    enabled: bool = False
    urgent_low: int = 54
    low: int = 70
    high: int = 250
    stale_minutes: int = 20


@dataclass(frozen=True)
class Alert:
    kind: str       # urgent_low, low, high, stale
    title: str
    message: str
    urgent: bool


def config_from_settings(settings):
    """Arma la configuración desde los ajustes, con valores razonables si algo viene mal."""
    def num(key, default, lo, hi):
        v = settings.get(key, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return default
        return int(min(max(v, lo), hi))

    urgent = num("alert_urgent_low", 54, 30, 100)
    low = max(num("alert_low", 70, 40, 120), urgent)
    high = num("alert_high", 250, 120, 400)
    stale = max(num("alert_stale_minutes", 20, STALE_MINUTES, 120), STALE_MINUTES)
    return AlertConfig(bool(settings.get("alerts_enabled", False)), urgent, low, high, stale)


def _age_minutes(ts, now):
    if ts is None:
        return 0
    try:
        return (now - ts).total_seconds() / 60
    except TypeError:  # uno con zona horaria y el otro sin
        return minutes_since(ts)


class AlertEngine:
    def __init__(self):
        self._last_fired = {}   # kind -> datetime
        self._snooze_until = None

    # ---------- pausa ----------
    def snooze(self, minutes, now):
        self._snooze_until = now + timedelta(minutes=minutes)

    def clear_snooze(self):
        self._snooze_until = None

    def snoozed(self, now):
        return self._snooze_until is not None and now < self._snooze_until

    def snooze_until(self):
        return self._snooze_until

    # ---------- evaluación ----------
    def _due(self, kind, now):
        last = self._last_fired.get(kind)
        return last is None or (now - last) >= timedelta(minutes=COOLDOWN_MINUTES[kind])

    def _fire(self, kind, now, title, message, urgent):
        self._last_fired[kind] = now
        return Alert(kind, title, message, urgent)

    def _rearm(self, kind):
        self._last_fired.pop(kind, None)

    def evaluate(self, value, ts, arrow, config, now, unit=MGDL):
        """Devuelve la lista de avisos a entregar ahora (normalmente vacía o con uno)."""
        if not config.enabled or value is None:
            return []
        alerts = []
        age = _age_minutes(ts, now)
        shown = f"{format_value(value, unit)} {unit} {arrow}".strip()

        if age > config.stale_minutes:
            for kind in ("urgent_low", "low", "high"):
                self._rearm(kind)
            if self._due("stale", now) and not self.snoozed(now):
                alerts.append(self._fire(
                    "stale", now, "Glucemia: sin datos",
                    f"Hace {int(age)} min que no llega una lectura. Última: {shown}.", False,
                ))
            return alerts
        self._rearm("stale")

        # Episodios que terminaron (con margen)
        if value >= config.urgent_low + REARM_MARGIN:
            self._rearm("urgent_low")
        if value >= config.low + REARM_MARGIN:
            self._rearm("low")
        if value <= config.high - REARM_MARGIN:
            self._rearm("high")

        if age > STALE_MINUTES:
            return alerts  # lectura algo vieja pero antes del aviso de "sin datos": no se alerta por valor

        if value < config.urgent_low:
            if self._due("urgent_low", now):  # la pausa NO aplica
                alerts.append(self._fire(
                    "urgent_low", now, "Glucemia MUY BAJA", f"{shown}. Revisá ahora.", True,
                ))
        elif value < config.low:
            if self._due("low", now) and not self.snoozed(now):
                alerts.append(self._fire("low", now, "Glucemia baja", f"{shown}.", False))
        elif value > config.high:
            if self._due("high", now) and not self.snoozed(now):
                alerts.append(self._fire("high", now, "Glucemia alta", f"{shown}.", False))
        return alerts
