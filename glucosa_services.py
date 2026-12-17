"""Tareas en segundo plano que SOLO LEEN el estado: guardar historial y avisar.

Nada de lo que hace este módulo modifica la lectura que se muestra.
"""
from __future__ import annotations

import logging
from datetime import datetime

from glucosa_alerts import AlertEngine, config_from_settings
from glucosa_fetch import snapshot
from glucosa_logic import MAX_VALID_MGDL, MIN_VALID_MGDL

log = logging.getLogger("glucosa.services")


class Services:
    def __init__(self, state, get_settings, history, notify, clock=None):
        """
        get_settings(): devuelve los ajustes actuales (dict).
        notify(alert): entrega el aviso (la interfaz decide cómo).
        """
        self.state = state
        self.get_settings = get_settings
        self.history = history
        self.notify = notify
        self.clock = clock or datetime.now
        self.engine = AlertEngine()
        self.extra_listeners = []  # funciones f(snapshot, alerts, settings): Discord, OBS, etc.

    def tick(self):
        """Un ciclo. Nunca lanza excepciones: un error acá no debe afectar al widget."""
        try:
            snap = snapshot(self.state)
            settings = self.get_settings()
            self._save_history(snap, settings)
            alerts = self._alerts(snap, settings)
            for listener in list(self.extra_listeners):
                try:
                    listener(snap, alerts, settings)
                except Exception:
                    log.exception("Error en un servicio adicional")
            return alerts
        except Exception:
            log.exception("Error en las tareas de segundo plano")
            return []

    def _save_history(self, snap, settings):
        if not settings.get("save_history", True):
            return
        if snap.value is None or snap.timestamp is None or snap.error_kind == "invalid_reading":
            return
        if MIN_VALID_MGDL <= snap.value <= MAX_VALID_MGDL:
            self.history.append(snap.timestamp, snap.value)

    def _alerts(self, snap, settings):
        config = config_from_settings(settings)
        now = self.clock()
        alerts = self.engine.evaluate(
            snap.value, snap.timestamp, snap.arrow, config, now, unit=settings.get("unit", "mg/dL"),
        )
        for alert in alerts:
            log.info("Aviso: %s", alert.kind)
            try:
                self.notify(alert)
            except Exception:
                log.exception("No se pudo entregar el aviso")
        return alerts

    def run(self, interval=5):
        while not self.state.stop.wait(interval):
            self.tick()
