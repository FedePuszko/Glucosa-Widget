"""Archivo de texto para OBS (fuente de texto "Leer desde archivo")."""
from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from string import Template

from glucosa_logic import STALE_MINUTES, minutes_since
from glucosa_units import MGDL, format_delta, format_value

log = logging.getLogger("glucosa.obs")

OBS_FILE = "glucosa_obs.txt"
DEFAULT_TEMPLATE = "$value $arrow"
MAX_TEMPLATE = 120


def format_obs_text(snap, unit=MGDL, template=DEFAULT_TEMPLATE):
    """Texto para OBS. Variables: $value $arrow $unit $age $delta. Si el dato es viejo, "--"."""
    template = (template or DEFAULT_TEMPLATE)[:MAX_TEMPLATE]
    if snap.value is None:
        return "--"
    age = int(minutes_since(snap.timestamp)) if snap.timestamp is not None else 0
    if age > STALE_MINUTES:
        return "--"
    return Template(template).safe_substitute(
        value=format_value(snap.value, unit), arrow=snap.arrow or "", unit=unit, age=str(age),
        delta=format_delta(snap.prev_value, snap.value, unit).strip(),
    ).strip()


class ObsFileWriter:
    """Escribe el archivo solo cuando el texto cambia."""

    def __init__(self, path=None):
        if path is None:
            from glucosa_settings import app_data_dir

            path = app_data_dir() / OBS_FILE
        self.path = Path(path)
        self._last = None

    def on_tick(self, snap, alerts, settings):
        if not settings.get("obs_file_enabled", False):
            self._last = None
            return
        text = format_obs_text(snap, settings.get("unit", MGDL), settings.get("obs_template", DEFAULT_TEMPLATE))
        if text == self._last:
            return
        if self._write(text):
            self._last = text

    def _write(self, text):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix="obs-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(text)
                os.replace(tmp, self.path)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            return True
        except OSError as exc:
            log.warning("No se pudo escribir el archivo para OBS: %s", exc)
            return False
