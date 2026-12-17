import math

import pytest

import glucosa_logic as L
import glucosa_stats as S
from glucosa_shapes import render_gauge, render_shape

KEY, BG, TRACK = "#010203", "#1e1e1e", "#3a3a3a"


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------- anillo ----------
def test_fraccion_del_anillo():
    assert L.gauge_fraction(40) == 0 and L.gauge_fraction(400) == 1
    assert L.gauge_fraction(0) == 0 and L.gauge_fraction(900) == 1
    assert L.gauge_fraction(220) == pytest.approx(0.5)
    assert L.gauge_fraction(112) == pytest.approx(72 / 360)


def test_tramos_cubren_todo_el_anillo_en_orden_y_con_las_zonas_del_widget():
    segs = L.gauge_segments()
    assert [k for _a, _b, k in segs] == ["very_low", "low", "ok", "high", "very_high"]
    assert segs[0][0] == 0 and segs[-1][1] == 1
    for (a0, b0, _), (a1, _b1, _) in zip(segs, segs[1:]):
        assert b0 == pytest.approx(a1)
    # un valor cae en el tramo del color que le corresponde
    for value in (45, 54, 69, 70, 112, 180, 181, 250, 251, 390):
        f = L.gauge_fraction(value)
        key = next(k for a, b, k in segs if a <= f < b or (b == 1 and f == 1))
        expected = {"very_low": "very_low", "low": "low", "ok": "ok", "high": "high", "very_high": "very_high"}[key]
        assert L.color_for(value) == L.COLORS[expected], value


def test_puntos_del_anillo():
    cx = cy = 100
    x0, y0 = L.gauge_point(cx, cy, 50, 0)      # abajo a la izquierda
    assert x0 == pytest.approx(100 - 50 * math.sqrt(0.5)) and y0 == pytest.approx(100 + 50 * math.sqrt(0.5))
    x5, y5 = L.gauge_point(cx, cy, 50, 0.5)    # arriba
    assert x5 == pytest.approx(100) and y5 == pytest.approx(50)
    x1, y1 = L.gauge_point(cx, cy, 50, 1)      # abajo a la derecha
    assert x1 == pytest.approx(100 + 50 * math.sqrt(0.5)) and y1 == pytest.approx(y0)
    assert L.gauge_point(cx, cy, 50, 2) == L.gauge_point(cx, cy, 50, 1)  # se recorta


def test_render_gauge():
    img = render_gauge(160, BG, TRACK, KEY, 10, [(0.0, 0.5, "#d62828"), (0.5, 1.0, "#2a9d8f")])
    assert img.size == (160, 160)
    assert img.getpixel((0, 0)) == rgb(KEY)          # esquina: transparente
    assert img.getpixel((80, 80)) == rgb(BG)         # centro: fondo
    top = img.getpixel((80, 5))                      # arriba (fracción 0.5): empieza el tramo verde
    assert top[1] > top[0]
    left = img.getpixel((5, 80))                     # izquierda (fracción ~0.17): tramo rojo
    assert left[0] > left[1]
    bottom = img.getpixel((80, 155))                 # abajo: el anillo está abierto
    assert bottom in (rgb(TRACK), rgb(KEY)) or all(abs(a - b) <= 3 for a, b in zip(bottom, rgb(TRACK)))


def test_gauge_sin_halo_de_transparencia():
    img = render_gauge(160, BG, TRACK, KEY, 10, [(a, b, L.COLORS[k]) for a, b, k in L.gauge_segments()])
    key = rgb(KEY)
    for px in zip(*[iter(img.tobytes())] * 3):
        if px == key:
            continue
        assert sum(abs(a - b) for a, b in zip(px, key)) > 40, px  # nada "casi transparente"


# ---------- aviso visual ----------
def test_banner_por_zonas():
    assert L.alert_banner(112, "→", 1) is None
    assert L.alert_banner(200, "↗", 1) is None            # alta pero sin aviso (como las alertas por defecto)
    k, text, color = L.alert_banner(62, "⇊", 1)
    assert (k, text) == ("low", "Baja y bajando rápido") and color == L.COLORS["low"]
    k, text, color = L.alert_banner(50, "↘", 1)
    assert (k, text, color) == ("urgent_low", "MUY BAJA y bajando", L.COLORS["very_low"])
    assert L.alert_banner(260, "⇈", 1)[1] == "Muy alta y subiendo rápido"
    assert L.alert_banner(260, "→", 1)[1] == "Muy alta"


def test_banner_limites():
    assert L.alert_banner(54, "→", 1)[0] == "low" and L.alert_banner(53, "→", 1)[0] == "urgent_low"
    assert L.alert_banner(70, "→", 1) is None and L.alert_banner(69, "→", 1)[0] == "low"
    assert L.alert_banner(250, "→", 1) is None and L.alert_banner(251, "→", 1)[0] == "high"


def test_banner_no_afirma_nada_con_datos_viejos_o_sin_datos():
    assert L.alert_banner(40, "⇊", 30) is None
    assert L.alert_banner(None, "", 1) is None
    assert L.alert_banner(40, "⇊", None) is None


def test_banner_con_umbrales_personalizados():
    assert L.alert_banner(75, "→", 1, low=80)[0] == "low"
    assert L.alert_banner(190, "→", 1, high=180)[0] == "high"


def test_trend_word():
    assert L.trend_word("→") == "estable" and L.trend_word("⇈") == "subiendo rápido" and L.trend_word("") == ""


# ---------- segmentos del gráfico ----------
def test_split_segments():
    pts = [(0, 1), (5, 1), (10, 1), (100, 1), (105, 1)]
    segs = L.split_segments(pts, 3, 181)          # 1 px por minuto: hueco > 20 px
    assert [len(s) for s in segs] == [3, 2]
    assert L.split_segments([], 3, 100) == []
    assert len(L.split_segments([(0, 1), (10, 1)], 3, 181)) == 1


def test_stats_por_horas():
    from datetime import datetime, timedelta
    now = datetime.now()
    r = [(now - timedelta(hours=10), 300), (now - timedelta(minutes=30), 100), (now, 100)]
    st = S.stats_for_hours(r, 3)
    assert st.count == 2 and st.mean == pytest.approx(100)
    assert S.stats_for_hours([], 3) is None


def test_ajustes_nuevos():
    import glucosa_settings as G
    assert G.sanitize({"shape": "juego"})["shape"] == "juego"
    d = G.sanitize({"panel_hours": 12, "range_ring": True, "visual_alert": True, "click_panel": False})
    assert d["panel_hours"] == 12 and d["range_ring"] and d["visual_alert"] and not d["click_panel"]
    assert G.sanitize({"panel_hours": 5})["panel_hours"] == 6
    assert G.DEFAULTS["range_ring"] is False and G.DEFAULTS["visual_alert"] is False


def test_merge_readings():
    from datetime import datetime, timedelta
    t = datetime(2026, 12, 17, 12)
    a = [(t, 100), (t + timedelta(minutes=5), 110)]
    b = [(t + timedelta(minutes=5), 111), (t + timedelta(minutes=1), 101)]
    assert S.merge_readings(a, b) == [(t, 100), (t + timedelta(minutes=1), 101), (t + timedelta(minutes=5), 111)]
    assert S.merge_readings([], []) == []
    from datetime import timezone
    mixed = S.merge_readings(a, [(datetime.now(timezone.utc), 99)])
    assert mixed  # no lanza
