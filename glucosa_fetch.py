"""Hilo de consulta a LibreLinkUp y estado compartido con la interfaz."""
from __future__ import annotations

import logging
import threading
import time
import types
from datetime import timedelta

from glucosa_logic import (
    HISTORY_HOURS,
    MAX_VALID_MGDL,
    MIN_VALID_MGDL,
    POLL_SECONDS,
    LecturaInvalida,
    classify_error,
    next_wait,
    should_reset_session,
    trend_arrow,
    valor_hace,
)

log = logging.getLogger("glucosa.fetch")


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()  # para frenar el hilo de consulta
        self.value = None
        self.prev_value = None
        self.value_5min_ago = None
        self.arrow = ""
        self.timestamp = None
        self.error = None         # texto corto para mostrar en el widget
        self.error_kind = None
        self.error_detail = None  # texto largo para el tooltip y el log
        self.retry_at = None      # time.time() del próximo intento (solo si hay error)
        self.history = []         # [(ts, value), ...]


def snapshot(state):
    """Copia coherente del estado (tomada con el candado) para quien solo lee."""
    with state.lock:
        return types.SimpleNamespace(
            value=state.value, prev_value=state.prev_value, value_5min_ago=state.value_5min_ago,
            arrow=state.arrow, timestamp=state.timestamp, error=state.error,
            error_kind=state.error_kind, error_detail=state.error_detail,
            history=list(state.history),
        )


def apply_reading(state, value, raw_trend, ts):
    """Guarda una lectura en el estado.

    La diferencia con la lectura anterior ('prev_value') solo cambia cuando llega una
    lectura NUEVA (otro timestamp): si Abbott repite la misma lectura, el delta no se pisa.
    """
    with state.lock:
        es_nueva = ts is None or ts != state.timestamp
        if es_nueva and state.value is not None:
            state.prev_value = state.value
        state.value = value
        state.arrow = trend_arrow(raw_trend)
        state.timestamp = ts
        state.error = None
        state.error_kind = None
        state.error_detail = None
        state.retry_at = None

        # Historial de lecturas para el delta de 5 min
        if ts is not None:
            if not state.history or state.history[-1][0] != ts:
                state.history.append((ts, value))
            # Mantener solo las últimas horas
            cutoff = ts - timedelta(hours=HISTORY_HOURS)
            state.history = [h for h in state.history if h[0] >= cutoff]

        state.value_5min_ago = valor_hace(state.history, 5, ts)
    return es_nueva


def merge_history(state, items):
    """Suma lecturas pasadas (por ejemplo las de graph()) al historial en memoria.

    Solo completa el gráfico y el delta de 5 min: NO toca el valor actual, la flecha,
    la hora ni la diferencia con la lectura anterior. Las lecturas inválidas se ignoran.
    """
    added = 0
    with state.lock:
        known = {t for t, _ in state.history}
        for item in items:
            try:
                ts = item.timestamp
                value = int(round(float(item.value)))
            except (AttributeError, TypeError, ValueError):
                continue
            if not (MIN_VALID_MGDL <= value <= MAX_VALID_MGDL) or ts in known:
                continue
            state.history.append((ts, value))
            known.add(ts)
            added += 1
        if added and state.timestamp is not None:
            try:
                state.history.sort(key=lambda item: item[0])
                cutoff = state.timestamp - timedelta(hours=HISTORY_HOURS)
                state.history = [h for h in state.history if cutoff <= h[0] <= state.timestamp]
                state.value_5min_ago = valor_hace(state.history, 5, state.timestamp)
            except TypeError:
                pass  # marcas de tiempo mezcladas (con y sin zona horaria): se deja como estaba
    return added


def _backfill(state, client, patient):
    """Una sola consulta extra por sesión para completar el gráfico. Nunca debe molestar."""
    if not hasattr(client, "graph"):
        return
    try:
        added = merge_history(state, client.graph(patient_identifier=patient))
        log.info("Historial completado con %d lecturas", added)
    except Exception as exc:
        log.info("No se pudo completar el historial (%s); el gráfico se arma con las lecturas nuevas", type(exc).__name__)


def fetch_loop(
    state,
    connect,
    email,
    password,
    region="AUTO",
    client=None,
    patient=None,
    poll_seconds=POLL_SECONDS,
    wait=None,
    log_readings=True,
):
    """Consulta LibreLinkUp en bucle hasta que state.stop se active.

    - La sesión se reutiliza: un error de red NO fuerza un login nuevo (el login es
      lo que Abbott limita). Solo se vuelve a iniciar sesión si venció, si las
      credenciales fallan o tras varios errores seguidos.
    - Cada error espera más que el anterior (ver glucosa_logic.next_wait).
    - Una lectura imposible se descarta: nunca se muestra.
    """
    wait = wait or state.stop.wait
    failures = 0
    backfilled = False

    while not state.stop.is_set():
        espera = poll_seconds
        try:
            if client is None:
                client, patient = connect(email, password, region)

            latest_reading = client.latest(patient_identifier=patient)
            current_val = int(latest_reading.value)
            if not (MIN_VALID_MGDL <= current_val <= MAX_VALID_MGDL):
                raise LecturaInvalida(f"{current_val} mg/dL")

            raw_trend = getattr(latest_reading, "trend", None)
            ts = getattr(latest_reading, "timestamp", None)
            es_nueva = apply_reading(state, current_val, raw_trend, ts)

            if not backfilled:
                backfilled = True
                _backfill(state, client, patient)

            if failures:
                log.info("Conexión recuperada tras %d error(es) seguidos", failures)
            failures = 0
            registrar = log_readings() if callable(log_readings) else log_readings
            if es_nueva and registrar:
                log.info("Lectura: %s mg/dL %s (marca de tiempo %s)", current_val, trend_arrow(raw_trend) or "-", ts)

        except Exception as exc:
            failures += 1
            info = classify_error(exc)
            espera = next_wait(info.kind, failures, poll_seconds)
            if should_reset_session(info.kind, failures):
                client = None
            with state.lock:
                state.error = info.short
                state.error_kind = info.kind
                state.error_detail = info.detail
                state.retry_at = time.time() + espera
            log.warning(
                "Error %s (%d seguido/s): %s. Próximo intento en %ds",
                info.kind, failures, info.detail, espera,
            )
            log.debug("Detalle técnico", exc_info=True)

        wait(espera)
