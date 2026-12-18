"""Ajustes del widget guardados en un archivo (posición, tema, forma, región)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from glucosa_units import MGDL, UNITS

APP_FOLDER = "GlucosaWidget"
SETTINGS_FILE = "config.json"

THEME_NAMES = ("dark", "light")
SHAPE_NAMES = ("cuadrado", "redondo", "pildora", "juego")
from glucosa_themes import CARATULA_NAMES  # noqa: E402  ("clasica" + las demás carátulas)

# código -> nombre para mostrar. AUTO empieza en Latinoamérica y sigue la redirección de Abbott.
REGIONS = {
    "AUTO": "Automática (recomendado)",
    "LA": "Latinoamérica",
    "US": "Estados Unidos",
    "CA": "Canadá",
    "EU": "Europa",
    "EU2": "Europa 2",
    "DE": "Alemania",
    "FR": "Francia",
    "AP": "Asia-Pacífico",
    "AU": "Australia",
    "JP": "Japón",
    "AE": "Emiratos Árabes",
    "RU": "Rusia",
}

DEFAULTS = {
    "theme": "dark",
    "shape": "cuadrado",
    "caratula": "clasica",
    "show_delta5": False,
    "show_graph": False,
    "unit": MGDL,
    "range_ring": False,
    "visual_alert": False,
    "click_panel": True,
    "panel_hours": 6,
    "save_history": True,
    "alerts_enabled": False,
    "alert_urgent_low": 54,
    "alert_low": 70,
    "alert_high": 250,
    "alert_stale_minutes": 20,
    "alert_sound": True,
    "server_enabled": False,
    "server_port": 8765,
    "obs_file_enabled": False,
    "obs_template": "$value $arrow",
    "discord_enabled": False,
    "discord_alerts": True,
    "discord_include_value": True,
    "discord_status_minutes": 0,
    "discord_label": "",
    "pos_x": None,
    "pos_y": None,
    "region": "AUTO",
    "log_readings": False,  # guardar cada lectura en el log (solo para diagnóstico)
}


def app_data_dir():
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / ".config"
    folder = root / APP_FOLDER
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return folder


def _settings_path(path=None):
    return Path(path) if path else app_data_dir() / SETTINGS_FILE


def _int_or_none(value):
    if isinstance(value, bool):
        return None
    return value if isinstance(value, int) else None


def sanitize(raw):
    """Devuelve ajustes válidos: lo que falta o está mal se reemplaza por el valor por defecto."""
    data = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return data
    if raw.get("theme") in THEME_NAMES:
        data["theme"] = raw["theme"]
    if raw.get("shape") in SHAPE_NAMES:
        data["shape"] = raw["shape"]
    if raw.get("caratula") in CARATULA_NAMES:
        data["caratula"] = raw["caratula"]
    if isinstance(raw.get("show_delta5"), bool):
        data["show_delta5"] = raw["show_delta5"]
    if raw.get("unit") in UNITS:
        data["unit"] = raw["unit"]
    for key in ("range_ring", "visual_alert", "click_panel", "save_history", "alerts_enabled", "alert_sound",
                "server_enabled", "obs_file_enabled",
                "discord_enabled", "discord_alerts", "discord_include_value"):
        if isinstance(raw.get(key), bool):
            data[key] = raw[key]
    for key in ("alert_urgent_low", "alert_low", "alert_high", "alert_stale_minutes"):
        value = _int_or_none(raw.get(key))
        if value is not None:
            data[key] = value
    if raw.get("panel_hours") in (3, 6, 12, 24):
        data["panel_hours"] = raw["panel_hours"]
    port = _int_or_none(raw.get("server_port"))
    if port is not None and 1024 <= port <= 65535:
        data["server_port"] = port
    minutes = _int_or_none(raw.get("discord_status_minutes"))
    if minutes is not None and minutes in (0, 15, 30, 60, 120):
        data["discord_status_minutes"] = minutes
    if isinstance(raw.get("obs_template"), str) and 0 < len(raw["obs_template"]) <= 120:
        data["obs_template"] = raw["obs_template"]
    if isinstance(raw.get("discord_label"), str):
        data["discord_label"] = raw["discord_label"][:32]
    if isinstance(raw.get("show_graph"), bool):
        data["show_graph"] = raw["show_graph"]
    if isinstance(raw.get("log_readings"), bool):
        data["log_readings"] = raw["log_readings"]
    region = str(raw.get("region", "")).upper()
    if region in REGIONS:
        data["region"] = region
    x, y = _int_or_none(raw.get("pos_x")), _int_or_none(raw.get("pos_y"))
    if x is not None and y is not None:
        data["pos_x"], data["pos_y"] = x, y
    return data


def load_settings(path=None):
    p = _settings_path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return dict(DEFAULTS)
    except (OSError, ValueError):
        # Archivo dañado: se guarda aparte y se arranca con los valores por defecto.
        try:
            p.replace(p.with_suffix(".json.bad"))
        except OSError:
            pass
        return dict(DEFAULTS)
    return sanitize(raw)


def save_settings(settings, path=None):
    """Guarda de forma atómica. Devuelve True si pudo."""
    p = _settings_path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix="config-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(sanitize(settings), fh, indent=2)
            os.replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return True
    except OSError:
        return False


def api_region_name(region):
    """Región con la que se hace el primer intento de login."""
    region = (region or "AUTO").upper()
    return "LA" if region == "AUTO" else region


def clamp_position(x, y, width, height, bounds):
    """Ajusta (x, y) para que la ventana quede dentro de la pantalla virtual.

    bounds = (izquierda, arriba, ancho, alto). Sirve cuando se desconectó un monitor
    o cambió la resolución y la posición guardada quedó fuera de pantalla.
    """
    left, top, bw, bh = bounds
    max_x = left + max(bw - width, 0)
    max_y = top + max(bh - height, 0)
    return min(max(x, left), max_x), min(max(y, top), max_y)
