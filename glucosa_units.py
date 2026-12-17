"""Unidades de glucosa. Internamente TODO es mg/dL; la unidad solo cambia lo que se muestra."""
from __future__ import annotations

MGDL = "mg/dL"
MMOL = "mmol/L"
UNITS = (MGDL, MMOL)
MGDL_PER_MMOL = 18.0156  # 1 mmol/L de glucosa = 18,0156 mg/dL


def to_mmol(mgdl):
    return mgdl / MGDL_PER_MMOL


def to_mgdl(mmol):
    return mmol * MGDL_PER_MMOL


def _shown(mgdl, unit):
    """El número tal como se muestra (entero en mg/dL, un decimal en mmol/L)."""
    return round(to_mmol(mgdl), 1) if unit == MMOL else int(round(mgdl))


def format_value(mgdl, unit=MGDL):
    if mgdl is None:
        return "--"
    shown = _shown(mgdl, unit)
    return f"{shown:.1f}" if unit == MMOL else str(shown)


def format_number(mgdl, unit=MGDL, decimals=None):
    """Número para estadísticas (promedio, desvío): mg/dL sin decimales, mmol/L con uno."""
    if mgdl is None:
        return "--"
    if unit == MMOL:
        return f"{to_mmol(mgdl):.{1 if decimals is None else decimals}f}"
    return f"{mgdl:.{0 if decimals is None else decimals}f}"


def _diff_text(diff, unit):
    if unit == MMOL:
        if abs(diff) < 0.05:
            return "="
        return f"{diff:+.1f}"
    if diff == 0:
        return "="
    return f"{diff:+d}"


def _diff(a, b, unit):
    """b - a calculado sobre los valores que se ven, para que la cuenta cierre en pantalla."""
    if unit == MMOL:
        return round(_shown(b, unit) - _shown(a, unit), 1)
    return _shown(b, unit) - _shown(a, unit)


def format_delta(prev_value, value, unit=MGDL):
    """' (+2)', ' (-0.3)', ' (=)' o ''."""
    if prev_value is None or value is None:
        return ""
    return f" ({_diff_text(_diff(prev_value, value, unit), unit)})"


def format_delta5(value, value_5min_ago, unit=MGDL):
    """'+4 (5 min)', '-0.2 (5 min)', '= (5 min)' o ''."""
    if value is None or value_5min_ago is None:
        return ""
    return f"{_diff_text(_diff(value_5min_ago, value, unit), unit)} (5 min)"
