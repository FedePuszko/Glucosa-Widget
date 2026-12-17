"""Avisos opcionales a un canal de Discord mediante un webhook.

PRIVACIDAD: lo que se envía lo puede leer cualquier persona con acceso a ese canal, y queda
guardado en Discord. Está apagado por defecto y la dirección del webhook se guarda en el
Administrador de credenciales de Windows (no en config.json ni en el log).
"""
from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, timedelta

from glucosa_logic import STALE_MINUTES, minutes_since
from glucosa_units import MGDL, format_value

log = logging.getLogger("glucosa.discord")

WEBHOOK_RE = re.compile(r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/webhooks/\d{5,25}/[A-Za-z0-9_\-]{20,120}$")
MIN_SECONDS_BETWEEN = 30
FAILURE_PAUSE = timedelta(minutes=5)
MAX_LABEL = 32
ALERT_ICONS = {"urgent_low": "🚨", "low": "⚠️", "high": "⚠️", "stale": "📡", "test": "🔔"}


def validate_webhook_url(url):
    return bool(url) and bool(WEBHOOK_RE.match(url.strip()))


def _clean_label(label):
    label = re.sub(r"[@#`*_~|>\[\]()<\n\r]", "", (label or ""))[:MAX_LABEL].strip()
    return label


def build_payload(kind, title, snap, unit=MGDL, include_value=True, label=""):
    """Mensaje para Discord. Nunca menciona a nadie (allowed_mentions vacío)."""
    icon = ALERT_ICONS.get(kind, "🩸")
    who = _clean_label(label)
    prefix = f"{who}: " if who else ""
    if include_value and snap.value is not None:
        detail = f"{format_value(snap.value, unit)} {unit} {snap.arrow or ''}".strip()
        text = f"{icon} {prefix}{title} - {detail}"
    else:
        text = f"{icon} {prefix}{title}"
    return {"username": "Glucosa Widget", "content": text[:1900], "allowed_mentions": {"parse": []}}


def default_sender(url, payload):
    import requests

    resp = requests.post(url, json=payload, timeout=10)
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"Discord respondió {resp.status_code}")


class DiscordNotifier:
    """Se engancha a los servicios como 'listener' (recibe snapshot, alerts, settings)."""

    def __init__(self, get_url, sender=None, clock=None, background=True):
        self.get_url = get_url
        self.sender = sender or default_sender
        self.clock = clock or datetime.now
        self.background = background
        self._last_sent = None
        self._last_status = None
        self._paused_until = None

    # ---------- listener ----------
    def on_tick(self, snap, alerts, settings):
        if not settings.get("discord_enabled", False):
            return
        url = self.get_url()
        if not validate_webhook_url(url or ""):
            return
        unit = settings.get("unit", MGDL)
        include = settings.get("discord_include_value", True)
        label = settings.get("discord_label", "")

        if settings.get("discord_alerts", True):
            for alert in alerts:
                if alert.kind == "test":
                    continue
                self._send(url, build_payload(alert.kind, alert.title.replace("Glucemia", "glucemia", 1), snap, unit, include, label))

        minutes = settings.get("discord_status_minutes", 0)
        if isinstance(minutes, int) and not isinstance(minutes, bool) and minutes > 0:
            self._maybe_status(url, snap, unit, include, label, minutes)

    def _maybe_status(self, url, snap, unit, include, label, minutes):
        now = self.clock()
        if snap.value is None or snap.timestamp is None or minutes_since(snap.timestamp) > STALE_MINUTES:
            return  # no se publica un estado con dato viejo
        if self._last_status is not None and (now - self._last_status) < timedelta(minutes=minutes):
            return
        if self._send(url, build_payload("status", "Estado", snap, unit, include, label)):
            self._last_status = now

    def send_test(self, url, snap, unit=MGDL, include_value=True, label=""):
        """Envío de prueba desde la ventana de configuración (devuelve (ok, mensaje))."""
        if not validate_webhook_url(url or ""):
            return False, "La dirección del webhook no es válida."
        try:
            self.sender(url, build_payload("test", "mensaje de prueba", snap, unit, include_value, label))
            return True, "Enviado. Revisá el canal."
        except Exception as exc:
            log.warning("Fallo el envío de prueba a Discord: %s", type(exc).__name__)
            return False, "No se pudo enviar (revisá la dirección y tu conexión)."

    # ---------- envío ----------
    def _send(self, url, payload):
        now = self.clock()
        if self._paused_until is not None and now < self._paused_until:
            return False
        if self._last_sent is not None and (now - self._last_sent).total_seconds() < MIN_SECONDS_BETWEEN:
            return False
        self._last_sent = now

        def work():
            try:
                self.sender(url, payload)
            except Exception as exc:  # no se registra la URL
                self._paused_until = self.clock() + FAILURE_PAUSE
                log.warning("Fallo el envío a Discord (%s); se pausa 5 min", type(exc).__name__)

        if self.background:
            threading.Thread(target=work, daemon=True).start()
        else:
            work()
        return True
