"""Estadísticas de glucosa (tiempo en rango, promedio, GMI, variabilidad). Todo en mg/dL."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from glucosa_logic import HIGH, LOW, VERY_HIGH, VERY_LOW

GAP_CAP = timedelta(minutes=15)  # un hueco más largo no se cuenta como si hubiera datos
LAST_WEIGHT = timedelta(minutes=5)


@dataclass
class Stats:
    count: int
    hours_covered: float          # tiempo con datos (suma de pesos)
    coverage: float               # % del período con datos
    mean: float
    sd: float
    cv: float                     # coeficiente de variación, %
    gmi: float                    # indicador de manejo de glucosa, %
    minimum: int
    maximum: int
    tir: dict = field(default_factory=dict)  # % por zona


ZONES = ("very_low", "low", "in_range", "high", "very_high")


def zone_of(value):
    """Misma clasificación que los colores del widget."""
    if value < VERY_LOW:
        return "very_low"
    if value < LOW:
        return "low"
    if value <= HIGH:
        return "in_range"
    if value <= VERY_HIGH:
        return "high"
    return "very_high"


def compute_stats(readings, since, until):
    """Estadísticas ponderadas por tiempo para las lecturas entre 'since' y 'until'.

    Cada lectura pesa lo que dura hasta la siguiente (con tope de 15 min), así un período
    con muchas lecturas seguidas no pesa más que uno con pocas. Devuelve None si no hay datos.
    """
    try:
        items = sorted((r for r in readings if since <= r[0] <= until), key=lambda r: r[0])
    except TypeError:
        return None
    if not items:
        return None

    weights = []
    for i, (ts, _v) in enumerate(items):
        nxt = items[i + 1][0] if i + 1 < len(items) else ts + LAST_WEIGHT
        weights.append(min((nxt - ts), GAP_CAP).total_seconds())
    total = sum(weights)
    if total <= 0:
        return None

    mean = sum(w * v for w, (_t, v) in zip(weights, items)) / total
    var = sum(w * (v - mean) ** 2 for w, (_t, v) in zip(weights, items)) / total
    sd = var ** 0.5

    tir = {z: 0.0 for z in ZONES}
    for w, (_t, v) in zip(weights, items):
        tir[zone_of(v)] += w
    tir = {z: t / total * 100 for z, t in tir.items()}

    start = max(since, items[0][0])
    window = max((until - start).total_seconds(), total)
    values = [v for _t, v in items]
    return Stats(
        count=len(items),
        hours_covered=total / 3600,
        coverage=min(total / window * 100, 100.0),
        mean=mean,
        sd=sd,
        cv=(sd / mean * 100) if mean else 0.0,
        gmi=3.31 + 0.02392 * mean,
        minimum=min(values),
        maximum=max(values),
        tir=tir,
    )


def now_like(ts):
    """'Ahora' con la misma convención de zona horaria que la lectura (con o sin zona)."""
    return datetime.now(ts.tzinfo) if getattr(ts, "tzinfo", None) else datetime.now()


def stats_for_days(readings, days):
    """Estadísticas de los últimos 'days' días respecto de 'ahora'."""
    if not readings:
        return None
    until = now_like(readings[-1][0])
    return compute_stats(readings, until - timedelta(days=days), until)


def stats_for_hours(readings, hours):
    """Estadísticas de las últimas 'hours' horas respecto de la última lectura."""
    if not readings:
        return None
    until = now_like(readings[-1][0])
    return compute_stats(readings, until - timedelta(hours=hours), until)


def merge_readings(*series):
    """Une varias listas de lecturas [(ts, valor)] en una sola ordenada y sin repetidos.

    Si hay marcas de tiempo repetidas, gana la última lista. Si mezclan zonas horarias
    (con y sin zona) que no se pueden comparar, se usa la última lista no vacía.
    """
    merged = {}
    try:
        for items in series:
            for ts, value in items:
                merged[ts] = value
        return sorted(merged.items(), key=lambda item: item[0])
    except TypeError:
        for items in reversed(series):
            if items:
                return sorted(items, key=lambda item: item[0])
        return []
