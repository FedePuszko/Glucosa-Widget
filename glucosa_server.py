"""Servidor local de solo lectura para OBS u otros programas de TU PC.

- Escucha únicamente en 127.0.0.1 (no es accesible desde otras computadoras ni desde el celular).
- Es opcional y está apagado por defecto.
- Solo responde a GET. No acepta datos ni permite cambiar nada.
- Rechaza pedidos cuyo encabezado Host no sea 127.0.0.1 o localhost con el puerto correcto
  (defensa contra páginas web maliciosas que intentan leerlo desde tu navegador).

Ojo: cualquier programa que corra en tu PC puede leer estos datos mientras esté activado.
"""
from __future__ import annotations

import json
import logging
import socket
import sys
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from glucosa_fetch import snapshot
from glucosa_logic import COLORS, STALE_MINUTES, color_for, minutes_since
from glucosa_stats import stats_for_days, zone_of
from glucosa_units import MGDL, UNITS, format_delta, format_value

log = logging.getLogger("glucosa.server")

DEFAULT_PORT = 8765
THEMES = ("dark", "light", "transparent")
ZONE_KEYS = {"very_low": "very_low", "low": "low", "in_range": "ok", "high": "high", "very_high": "very_high"}

OVERLAY_HTML = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Glucemia</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
  html,body{margin:0;height:100%;background:transparent;font-family:"Segoe UI",Arial,sans-serif}
  body.dark{background:#1e1e1e;color:#adb5bd} body.light{background:#f5f5f5;color:#495057}
  body.transparent{color:#e0e0e0;text-shadow:0 0 4px #000}
  #card{display:flex;flex-direction:column;align-items:center;justify-content:center;height:100%}
  #row{display:flex;align-items:baseline;gap:.15em}
  #value{font-size:var(--size,96px);font-weight:700;line-height:1}
  #arrow{font-size:calc(var(--size,96px)*.6);font-weight:700}
  #info{font-size:calc(var(--size,96px)*.18);margin-top:.3em}
</style></head>
<body class="dark"><div id="card"><div id="row"><span id="value">--</span><span id="arrow"></span></div>
<div id="info">conectando...</div></div>
<script>
const q = new URLSearchParams(location.search);
const theme = ["dark","light","transparent"].includes(q.get("theme")) ? q.get("theme") : "transparent";
document.body.className = theme;
const size = Math.min(400, Math.max(20, parseInt(q.get("size")) || 96));
document.documentElement.style.setProperty("--size", size + "px");
const unitParam = q.get("unit");
async function tick(){
  const v = document.getElementById("value"), a = document.getElementById("arrow"), i = document.getElementById("info");
  try{
    const r = await fetch("/api/current" + (unitParam ? "?unit=" + encodeURIComponent(unitParam) : ""), {cache:"no-store"});
    const d = await r.json();
    v.textContent = d.value; a.textContent = d.arrow || "";
    const c = d.stale ? "#6c757d" : d.color; v.style.color = c; a.style.color = c;
    i.textContent = d.error ? d.error + " · hace " + Math.floor(d.age_minutes) + " min"
                            : (d.age_minutes === null ? "" : "hace " + Math.floor(d.age_minutes) + " min" + d.delta_text);
  }catch(e){ v.textContent = "--"; v.style.color = "#6c757d"; a.textContent = ""; i.textContent = "sin conexión con el widget"; }
}
tick(); setInterval(tick, 5000);
</script></body></html>
"""


def build_current(snap, unit=MGDL):
    """Datos actuales en un diccionario listo para JSON. 'value_mgdl' siempre en mg/dL."""
    value = snap.value
    age = None
    if snap.timestamp is not None:
        age = round(minutes_since(snap.timestamp), 1)
    stale = value is None or (age is not None and age > STALE_MINUTES)
    ts_iso = snap.timestamp.isoformat() if snap.timestamp is not None else None
    return {
        "value": format_value(value, unit),
        "value_mgdl": value,
        "unit": unit,
        "arrow": snap.arrow or "",
        "timestamp": ts_iso,
        "age_minutes": age,
        "stale": bool(stale),
        "color": COLORS["stale"] if stale else (color_for(value) if value is not None else COLORS["error"]),
        "zone": zone_of(value) if value is not None else None,
        "delta_text": format_delta(snap.prev_value, value, unit) if not snap.error else "",
        "error": snap.error,
        "error_kind": snap.error_kind,
    }


def build_history(snap, hours):
    cutoff = snap.timestamp - timedelta(hours=hours) if snap.timestamp is not None else None
    items = []
    for ts, value in snap.history:
        try:
            if cutoff is not None and ts < cutoff:
                continue
        except TypeError:
            continue
        items.append({"t": ts.isoformat(), "mgdl": value})
    return {"hours": hours, "readings": items}


def build_stats(history_store, days):
    st = stats_for_days(history_store.readings(), days) if history_store is not None else None
    if st is None:
        return {"days": days, "available": False}
    return {
        "days": days, "available": True, "count": st.count, "coverage_percent": round(st.coverage, 1),
        "mean_mgdl": round(st.mean, 1), "sd_mgdl": round(st.sd, 1), "cv_percent": round(st.cv, 1),
        "gmi_percent": round(st.gmi, 2), "min_mgdl": st.minimum, "max_mgdl": st.maximum,
        "time_in_range_percent": {ZONE_KEYS[z]: round(p, 1) for z, p in st.tir.items()},
    }


def _clamped_int(query, key, default, lo, hi):
    try:
        return min(max(int(query.get(key, [default])[0]), lo), hi)
    except (ValueError, TypeError):
        return default


class _Handler(BaseHTTPRequestHandler):
    server_version = "GlucosaWidget"
    sys_version = ""

    def log_message(self, fmt, *args):  # silencia el log por consola
        log.debug("http: " + fmt, *args)

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        owner = self.server.owner
        if self.headers.get("Host", "") not in owner.allowed_hosts():
            self._json(403, {"error": "host no permitido"})
            return
        url = urlparse(self.path)
        query = parse_qs(url.query)
        try:
            if url.path == "/":
                self._send(200, OVERLAY_HTML, "text/html; charset=utf-8")
            elif url.path == "/health":
                self._json(200, {"ok": True})
            elif url.path == "/api/current":
                unit = query.get("unit", [owner.get_settings().get("unit", MGDL)])[0]
                self._json(200, build_current(snapshot(owner.state), unit if unit in UNITS else MGDL))
            elif url.path == "/api/history":
                self._json(200, build_history(snapshot(owner.state), _clamped_int(query, "hours", 3, 1, 24)))
            elif url.path == "/api/stats":
                self._json(200, build_stats(owner.history, _clamped_int(query, "days", 7, 1, 90)))
            else:
                self._json(404, {"error": "no existe"})
        except Exception:
            log.exception("Error atendiendo %s", url.path)
            self._json(500, {"error": "error interno"})

    def _not_allowed(self):
        self._json(405, {"error": "solo GET"})

    do_POST = do_PUT = do_DELETE = do_PATCH = _not_allowed


class _ExclusiveServer(ThreadingHTTPServer):
    """Servidor que no comparte el puerto con otro programa.

    En Windows, SO_REUSEADDR (que Python activa por defecto) permite que DOS programas escuchen
    en el mismo puerto, y el segundo no recibe error: otro proceso podría quedarse con las
    conexiones. Ahí se usa SO_EXCLUSIVEADDRUSE, que reserva el puerto para este servidor.
    """

    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class LocalServer:
    def __init__(self, state, get_settings, history=None, port=DEFAULT_PORT):
        self.state = state
        self.get_settings = get_settings
        self.history = history
        self.port = port
        self._httpd = None
        self._thread = None

    def allowed_hosts(self):
        return {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}

    def start(self):
        """Devuelve (ok, mensaje)."""
        if self._httpd is not None:
            return True, "ya estaba activo"
        try:
            httpd = _ExclusiveServer(("127.0.0.1", self.port), _Handler)
        except OSError as exc:
            log.warning("No se pudo abrir el puerto %s: %s", self.port, exc)
            return False, f"No se pudo usar el puerto {self.port} (¿otro programa lo está usando?)"
        httpd.daemon_threads = True
        httpd.owner = self
        self.port = httpd.server_address[1]  # por si se pidió el puerto 0
        self._httpd = httpd
        self._thread = threading.Thread(target=lambda: httpd.serve_forever(poll_interval=0.1), daemon=True, name="glucosa-server")
        self._thread.start()
        log.info("Servidor local activo en http://127.0.0.1:%s/", self.port)
        return True, f"http://127.0.0.1:{self.port}/"

    def stop(self):
        httpd, self._httpd = self._httpd, None
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
            log.info("Servidor local detenido")

    @property
    def running(self):
        return self._httpd is not None

    def overlay_url(self, theme="transparent", size=96):
        theme = theme if theme in THEMES else "transparent"
        return f"http://127.0.0.1:{self.port}/?theme={theme}&size={int(size)}"
