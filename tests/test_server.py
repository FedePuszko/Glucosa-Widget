import http.client
import json
import types
from datetime import datetime, timedelta

import pytest

import glucosa_fetch as F
import glucosa_server as SV
from glucosa_history import HistoryStore
from glucosa_settings import DEFAULTS


@pytest.fixture
def server(tmp_path):
    state = F.State()
    now = datetime.now()
    F.apply_reading(state, 100, types.SimpleNamespace(name="UP_SLOW"), now - timedelta(minutes=3))
    F.apply_reading(state, 112, types.SimpleNamespace(name="UP_SLOW"), now - timedelta(minutes=2))
    hist = HistoryStore(tmp_path / "h.jsonl")
    for i in range(6):
        hist.append(now - timedelta(minutes=5 * (6 - i)), 100 + i)
    srv = SV.LocalServer(state, lambda: dict(DEFAULTS), hist, port=0)
    ok, msg = srv.start()
    assert ok, msg
    yield srv, state
    srv.stop()


def get(srv, path, host=None, method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    conn.request(method, path, headers={"Host": host or f"127.0.0.1:{srv.port}"})
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp.status, dict(resp.getheaders()), body


def test_current(server):
    srv, _ = server
    status, headers, body = get(srv, "/api/current")
    data = json.loads(body)
    assert status == 200
    assert data["value"] == "112" and data["value_mgdl"] == 112 and data["unit"] == "mg/dL"
    assert data["arrow"] == "↗" and data["stale"] is False and data["zone"] == "in_range"
    assert data["delta_text"] == " (+12)"
    assert headers["Cache-Control"] == "no-store"
    assert "Access-Control-Allow-Origin" not in headers  # otras páginas web no pueden leerlo


def test_current_en_mmol(server):
    srv, _ = server
    data = json.loads(get(srv, "/api/current?unit=mmol/L")[2])
    assert data["value"] == "6.2" and data["value_mgdl"] == 112


def test_unidad_invalida_cae_a_mgdl(server):
    srv, _ = server
    assert json.loads(get(srv, "/api/current?unit=<script>")[2])["unit"] == "mg/dL"


def test_dato_viejo_figura_como_stale(server):
    srv, state = server
    F.apply_reading(state, 90, None, datetime.now() - timedelta(minutes=30))
    data = json.loads(get(srv, "/api/current")[2])
    assert data["stale"] is True and data["color"] == "#6c757d"


def test_sin_lectura(tmp_path):
    srv = SV.LocalServer(F.State(), lambda: dict(DEFAULTS), None, port=0)
    assert srv.start()[0]
    try:
        data = json.loads(get(srv, "/api/current")[2])
        assert data["value"] == "--" and data["stale"] is True and data["value_mgdl"] is None
        assert json.loads(get(srv, "/api/stats")[2]) == {"days": 7, "available": False}
    finally:
        srv.stop()


def test_history_y_stats(server):
    srv, _ = server
    h = json.loads(get(srv, "/api/history?hours=1")[2])
    assert h["hours"] == 1 and len(h["readings"]) >= 1
    s = json.loads(get(srv, "/api/stats?days=7")[2])
    assert s["available"] and s["count"] == 6 and 99 < s["mean_mgdl"] < 106
    assert abs(sum(s["time_in_range_percent"].values()) - 100) < 0.5


def test_parametros_absurdos_se_recortan(server):
    srv, _ = server
    assert json.loads(get(srv, "/api/history?hours=99999")[2])["hours"] == 24
    assert json.loads(get(srv, "/api/history?hours=abc")[2])["hours"] == 3
    assert json.loads(get(srv, "/api/stats?days=-5")[2])["days"] == 1


def test_overlay_html(server):
    srv, _ = server
    status, headers, body = get(srv, "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    assert b"/api/current" in body
    assert b"innerHTML" not in body  # el texto se inserta con textContent


def test_host_ajeno_se_rechaza(server):
    srv, _ = server
    assert get(srv, "/api/current", host="evil.example.com")[0] == 403
    assert get(srv, "/api/current", host=f"evil.com:{srv.port}")[0] == 403
    assert get(srv, "/api/current", host=f"localhost:{srv.port}")[0] == 200


def test_solo_get(server):
    srv, _ = server
    for method in ("POST", "PUT", "DELETE"):
        assert get(srv, "/api/current", method=method)[0] == 405


def test_rutas_inexistentes_y_health(server):
    srv, _ = server
    assert get(srv, "/nada")[0] == 404
    assert get(srv, "/../../etc/passwd")[0] == 404
    assert json.loads(get(srv, "/health")[2]) == {"ok": True}


def test_solo_escucha_en_loopback(server):
    srv, _ = server
    assert srv._httpd.server_address[0] == "127.0.0.1"


def test_puerto_ocupado_da_mensaje_claro(server):
    srv, _ = server
    other = SV.LocalServer(F.State(), lambda: dict(DEFAULTS), None, port=srv.port)
    ok, msg = other.start()
    assert not ok and str(srv.port) in msg


def test_stop_y_reinicio(tmp_path):
    srv = SV.LocalServer(F.State(), lambda: dict(DEFAULTS), None, port=0)
    assert srv.start()[0] and srv.running
    srv.stop()
    assert not srv.running
    srv.stop()  # parar dos veces no falla
    assert srv.start()[0]
    srv.stop()


def test_overlay_url():
    srv = SV.LocalServer(F.State(), lambda: {}, None, port=8765)
    assert srv.overlay_url("light", 120) == "http://127.0.0.1:8765/?theme=light&size=120"
    assert "theme=transparent" in srv.overlay_url("hack", 1)


def test_en_windows_el_puerto_se_reserva_en_exclusiva():
    # En Windows SO_REUSEADDR deja que dos programas compartan el puerto: no debe usarse
    import sys
    assert SV._ExclusiveServer.allow_reuse_address == (sys.platform != "win32")
