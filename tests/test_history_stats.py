from datetime import datetime, timedelta

import pytest

import glucosa_stats as S
from glucosa_history import HistoryStore

T0 = datetime(2026, 12, 1, 0, 0, 0)


def store(tmp_path, **kw):
    return HistoryStore(tmp_path / "h.jsonl", **kw)


# ---------- historial ----------
def test_guarda_y_recarga(tmp_path):
    h = store(tmp_path)
    assert h.append(T0, 100) and h.append(T0 + timedelta(minutes=5), 110)
    h2 = store(tmp_path)
    assert h2.load() == 2
    assert h2.readings() == [(T0, 100), (T0 + timedelta(minutes=5), 110)]


def test_no_guarda_mas_de_una_lectura_cada_5_min_ni_repetidas_ni_viejas(tmp_path):
    h = store(tmp_path)
    assert h.append(T0, 100)
    assert not h.append(T0, 100)
    assert not h.append(T0 + timedelta(minutes=4), 101)
    assert h.append(T0 + timedelta(minutes=5), 102)
    assert not h.append(T0 + timedelta(minutes=1), 103)  # anterior a la última


def test_valores_invalidos_no_se_guardan(tmp_path):
    h = store(tmp_path)
    assert not h.append(T0, 0) and not h.append(T0, 9999) and not h.append(None, 100)
    assert h.count() == 0


def test_lineas_danadas_se_ignoran(tmp_path):
    p = tmp_path / "h.jsonl"
    p.write_text('{"t":"2026-12-01T00:00:00","v":100}\nbasura\n{"t":"x","v":1}\n{"t":"2026-12-01T00:05:00","v":0}\n'
                 '{"t":"2026-12-01T00:10:00","v":120}\n', encoding="utf-8")
    h = HistoryStore(p)
    assert h.load() == 2


def test_se_conservan_solo_90_dias(tmp_path):
    h = store(tmp_path)
    h.append(T0, 100)
    h.append(T0 + timedelta(days=100), 110)
    h2 = store(tmp_path)
    assert h2.load() == 1
    assert store(tmp_path).load() == 1  # el archivo se reescribió


def test_borrar(tmp_path):
    h = store(tmp_path)
    h.append(T0, 100)
    assert h.clear()
    assert h.count() == 0 and not (tmp_path / "h.jsonl").exists()
    assert h.clear()  # borrar de nuevo no falla


def test_readings_filtra_por_fecha(tmp_path):
    h = store(tmp_path)
    for i in range(4):
        h.append(T0 + timedelta(minutes=5 * i), 100 + i)
    assert len(h.readings(since=T0 + timedelta(minutes=5), until=T0 + timedelta(minutes=10))) == 2


# ---------- estadísticas ----------
def series(values, step=5):
    return [(T0 + timedelta(minutes=step * i), v) for i, v in enumerate(values)]


def test_stats_valor_constante():
    r = series([100] * 12)
    st = S.compute_stats(r, T0, T0 + timedelta(hours=1))
    assert st.count == 12
    assert st.mean == pytest.approx(100)
    assert st.sd == pytest.approx(0) and st.cv == pytest.approx(0)
    assert st.tir["in_range"] == pytest.approx(100)
    assert st.minimum == st.maximum == 100
    assert st.gmi == pytest.approx(3.31 + 0.02392 * 100)


def test_gmi_de_referencia():
    # promedio 154 mg/dL -> GMI ~ 7.0 %
    st = S.compute_stats(series([154] * 6), T0, T0 + timedelta(hours=1))
    assert st.gmi == pytest.approx(6.99, abs=0.01)


def test_tir_por_zonas_y_suma_100():
    vals = [50, 60, 100, 100, 200, 300]
    st = S.compute_stats(series(vals), T0, T0 + timedelta(hours=1))
    assert st.tir["very_low"] == pytest.approx(100 / 6)
    assert st.tir["low"] == pytest.approx(100 / 6)
    assert st.tir["in_range"] == pytest.approx(200 / 6)
    assert st.tir["high"] == pytest.approx(100 / 6)
    assert st.tir["very_high"] == pytest.approx(100 / 6)
    assert sum(st.tir.values()) == pytest.approx(100)


def test_zonas_en_los_limites_igual_que_los_colores():
    import glucosa_logic as L
    for v in (53, 54, 69, 70, 180, 181, 250, 251):
        zone = S.zone_of(v)
        expected = {"very_low": "very_low", "low": "low", "in_range": "ok", "high": "high", "very_high": "very_high"}[zone]
        assert L.color_for(v) == L.COLORS[expected], v


def test_peso_por_tiempo_un_hueco_no_pesa_de_mas():
    # 100 durante 5 min, luego un hueco de 3 horas, luego 200 durante 5 min
    r = [(T0, 100), (T0 + timedelta(hours=3), 200)]
    st = S.compute_stats(r, T0, T0 + timedelta(hours=4))
    assert st.mean == pytest.approx((100 * 900 + 200 * 300) / 1200)  # el hueco cuenta máx. 15 min
    assert st.coverage < 10


def test_cv_y_sd():
    st = S.compute_stats(series([80, 120] * 6), T0, T0 + timedelta(hours=2))
    assert st.mean == pytest.approx(100)
    assert st.sd == pytest.approx(20)
    assert st.cv == pytest.approx(20)


def test_sin_datos_o_fuera_de_ventana():
    assert S.compute_stats([], T0, T0 + timedelta(days=1)) is None
    assert S.compute_stats(series([100]), T0 + timedelta(days=1), T0 + timedelta(days=2)) is None
    assert S.stats_for_days([], 7) is None


def test_stats_for_days_usa_los_ultimos_dias():
    now = datetime.now()
    r = [(now - timedelta(days=10), 300), (now - timedelta(minutes=10), 100), (now, 100)]
    st = S.stats_for_days(r, 7)
    assert st.count == 2 and st.mean == pytest.approx(100)
