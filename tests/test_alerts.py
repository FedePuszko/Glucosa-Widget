from datetime import datetime, timedelta

import pytest

from glucosa_alerts import AlertConfig, AlertEngine, config_from_settings

NOW = datetime(2026, 12, 17, 12, 0, 0)
ON = AlertConfig(enabled=True)


def ev(engine, value, minutes=0, age=1, arrow="→", config=ON, unit="mg/dL"):
    now = NOW + timedelta(minutes=minutes)
    return engine.evaluate(value, now - timedelta(minutes=age), arrow, config, now, unit)


def kinds(alerts):
    return [a.kind for a in alerts]


def test_apagado_no_avisa_nunca():
    e = AlertEngine()
    assert ev(e, 40, config=AlertConfig(enabled=False)) == []
    assert ev(e, None) == []


def test_en_rango_no_avisa():
    e = AlertEngine()
    for v in (70, 100, 180, 250):
        assert ev(e, v) == []


def test_baja_avisa_una_vez_y_repite_cada_15_min():
    e = AlertEngine()
    assert kinds(ev(e, 65, 0)) == ["low"]
    assert ev(e, 64, 1) == []
    assert ev(e, 63, 14) == []
    assert kinds(ev(e, 62, 15)) == ["low"]


def test_muy_baja_tiene_prioridad_y_es_urgente():
    e = AlertEngine()
    a = ev(e, 50, 0, arrow="⇊")
    assert kinds(a) == ["urgent_low"] and a[0].urgent
    assert "50 mg/dL ⇊" in a[0].message
    assert ev(e, 50, 4) == []
    assert kinds(ev(e, 50, 5)) == ["urgent_low"]


def test_limites_exactos():
    for value, expected in [(53, ["urgent_low"]), (54, ["low"]), (69, ["low"]), (70, []), (250, []), (251, ["high"])]:
        assert kinds(ev(AlertEngine(), value)) == expected, value


def test_alta():
    e = AlertEngine()
    assert kinds(ev(e, 300, 0)) == ["high"]
    assert ev(e, 300, 30) == []
    assert kinds(ev(e, 300, 60)) == ["high"]


def test_recuperacion_con_margen_rearma_el_aviso():
    e = AlertEngine()
    assert kinds(ev(e, 65, 0)) == ["low"]
    assert ev(e, 72, 1) == []       # 72 < 70 + 5: sigue el mismo episodio
    assert ev(e, 66, 2) == []       # vuelve a bajar: no repite, mismo episodio
    assert ev(e, 80, 3) == []       # recuperó (>= 75): fin del episodio
    assert kinds(ev(e, 65, 4)) == ["low"]  # episodio nuevo: avisa enseguida


def test_pausa_silencia_baja_y_alta_pero_no_muy_baja():
    e = AlertEngine()
    e.snooze(60, NOW)
    assert ev(e, 65, 1) == []
    assert ev(e, 300, 2) == []
    assert kinds(ev(e, 50, 3)) == ["urgent_low"]
    assert e.snoozed(NOW + timedelta(minutes=30))
    assert kinds(ev(e, 65, 61)) == ["low"]  # terminó la pausa
    e.snooze(30, NOW + timedelta(minutes=61))
    e.clear_snooze()
    assert not e.snoozed(NOW + timedelta(minutes=62))


def test_lectura_vieja_solo_avisa_sin_datos_y_no_por_valor():
    e = AlertEngine()
    a = ev(e, 40, 0, age=30)
    assert kinds(a) == ["stale"]
    assert "30 min" in a[0].message
    assert ev(e, 40, 10, age=40) == []         # cooldown de 30 min
    assert kinds(ev(e, 40, 30, age=60)) == ["stale"]


def test_lectura_entre_10_y_20_min_no_alerta_por_valor():
    assert ev(AlertEngine(), 40, age=15) == []


def test_al_volver_los_datos_se_rearma_todo():
    e = AlertEngine()
    ev(e, 40, 0, age=30)
    assert kinds(ev(e, 100, 1, age=1)) == []
    assert kinds(ev(e, 40, 2, age=1)) == ["urgent_low"]


def test_mensaje_en_mmol():
    a = ev(AlertEngine(), 65, unit="mmol/L")
    assert "3.6 mmol/L" in a[0].message


def test_umbrales_personalizados():
    cfg = AlertConfig(enabled=True, urgent_low=60, low=80, high=200)
    assert kinds(ev(AlertEngine(), 59, config=cfg)) == ["urgent_low"]
    assert kinds(ev(AlertEngine(), 75, config=cfg)) == ["low"]
    assert kinds(ev(AlertEngine(), 201, config=cfg)) == ["high"]


def test_config_desde_ajustes_con_valores_raros():
    c = config_from_settings({"alerts_enabled": True, "alert_urgent_low": 999, "alert_low": 5,
                              "alert_high": "x", "alert_stale_minutes": 1})
    assert c.enabled and c.urgent_low == 100 and c.low >= c.urgent_low
    assert c.high == 250 and c.stale_minutes == 10
    assert not config_from_settings({}).enabled


def test_zona_horaria_mezclada_no_rompe():
    from datetime import timezone
    e = AlertEngine()
    now = datetime(2026, 12, 17, 12, 0, 0)
    ts = datetime.now(timezone.utc) - timedelta(minutes=1)
    e.evaluate(50, ts, "", ON, now)  # no debe lanzar excepción
