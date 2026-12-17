"""Historial local de lecturas, guardado en un archivo de texto (una lectura por línea).

Es solo local: no se envía a ningún lado. Se guarda una lectura cada 5 minutos como máximo
y se conservan 90 días. Si una línea está dañada se ignora; el resto sigue funcionando.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

from glucosa_logic import MAX_VALID_MGDL, MIN_VALID_MGDL

log = logging.getLogger("glucosa.history")

HISTORY_FILE = "history.jsonl"
MIN_GAP = timedelta(minutes=5)
KEEP_DAYS = 90


class HistoryStore:
    def __init__(self, path=None, keep_days=KEEP_DAYS, min_gap=MIN_GAP):
        if path is None:
            from glucosa_settings import app_data_dir

            path = app_data_dir() / HISTORY_FILE
        self.path = Path(path)
        self.keep_days = keep_days
        self.min_gap = min_gap
        self._lock = threading.Lock()
        self._items = []  # [(datetime, int)] ordenado
        self._loaded = False

    # ---------- carga ----------
    def load(self):
        with self._lock:
            self._items = self._read_file()
            self._loaded = True
            self._prune_locked(rewrite=True)
            return len(self._items)

    def _read_file(self):
        items = []
        try:
            with open(self.path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        raw = json.loads(line)
                        ts = datetime.fromisoformat(raw["t"])
                        value = int(raw["v"])
                    except (ValueError, KeyError, TypeError):
                        continue  # línea dañada
                    if MIN_VALID_MGDL <= value <= MAX_VALID_MGDL:
                        items.append((ts, value))
        except FileNotFoundError:
            pass
        except OSError as exc:
            log.warning("No se pudo leer el historial: %s", exc)
        try:
            items.sort(key=lambda item: item[0])
        except TypeError:
            items = [i for i in items if i[0].tzinfo is None]
            items.sort(key=lambda item: item[0])
        return items

    def _prune_locked(self, rewrite=False):
        if not self._items:
            return
        newest = self._items[-1][0]
        cutoff = newest - timedelta(days=self.keep_days)
        kept = [i for i in self._items if i[0] >= cutoff]
        if len(kept) != len(self._items):
            self._items = kept
            if rewrite:
                self._rewrite_locked()

    def _rewrite_locked(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix="history-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    for ts, value in self._items:
                        fh.write(json.dumps({"t": ts.isoformat(), "v": value}) + "\n")
                os.replace(tmp, self.path)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        except OSError as exc:
            log.warning("No se pudo reescribir el historial: %s", exc)

    # ---------- uso ----------
    def append(self, ts, value):
        """Guarda una lectura si es nueva y pasaron al menos 5 minutos desde la última guardada."""
        if ts is None or not (MIN_VALID_MGDL <= value <= MAX_VALID_MGDL):
            return False
        with self._lock:
            if not self._loaded:
                self._items = self._read_file()
                self._loaded = True
            if self._items:
                try:
                    last = self._items[-1][0]
                    if ts <= last or (ts - last) < self.min_gap:
                        return False
                except TypeError:
                    return False
            self._items.append((ts, int(value)))
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"t": ts.isoformat(), "v": int(value)}) + "\n")
            except OSError as exc:
                log.warning("No se pudo guardar en el historial: %s", exc)
            return True

    def readings(self, since=None, until=None):
        with self._lock:
            items = list(self._items)
        if since is None and until is None:
            return items
        out = []
        for ts, value in items:
            try:
                if since is not None and ts < since:
                    continue
                if until is not None and ts > until:
                    continue
            except TypeError:
                continue
            out.append((ts, value))
        return out

    def count(self):
        with self._lock:
            return len(self._items)

    def clear(self):
        with self._lock:
            self._items = []
            self._loaded = True
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:
                log.warning("No se pudo borrar el historial: %s", exc)
                return False
        return True
