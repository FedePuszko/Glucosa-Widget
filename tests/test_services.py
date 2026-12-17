import types
from datetime import datetime, timedelta

import glucosa_fetch as F
from glucosa_history import HistoryStore
from glucosa_services import Services
from glucosa_settings import DEFAULTS


def make(tmp_path, settings=None, value=100, age=1):
    state = F.State()
    ts = datetime.now() - timedelta(minutes=age)
    F.apply_reading(state, value, types.SimpleNamespace(name="STABLE"), ts)
    sent = []
    cfg = dict(DEFAULTS, **(settings or {}))
    svc = Services(state, lambda: cfg, HistoryStore(tmp_path / "h.jsonl"), sent.append)
    return state, svc, sent


def test_guarda_historial_y_no_avisa_si_esta_apagado(tmp_path):
    state, svc, sent = make(tmp_path, value=40)
    svc.tick()
    assert svc.history.count() == 1 and sent == []


def test_avisa_si_esta_activado(tmp_path):
    state, svc, sent = make(tmp_path, {"alerts_enabled": True}, value=40)
    svc.tick()
    assert [a.kind for a in sent] == ["urgent_low"]
    svc.tick()
    assert len(sent) == 1  # no repite al instante


def test_no_guarda_si_se_desactivo_el_historial(tmp_path):
    state, svc, sent = make(tmp_path, {"save_history": False})
    svc.tick()
    assert svc.history.count() == 0


def test_los_servicios_no_modifican_el_estado(tmp_path):
    state, svc, sent = make(tmp_path, {"alerts_enabled": True}, value=40)
    before = F.snapshot(state)
    svc.tick()
    after = F.snapshot(state)
    assert vars(before) == vars(after)


def test_un_error_adentro_no_se_propaga(tmp_path):
    state, svc, sent = make(tmp_path, {"alerts_enabled": True}, value=40)

    def boom(alert):
        raise RuntimeError("falló la notificación")

    svc.notify = boom
    svc.extra_listeners.append(lambda *a: 1 / 0)
    svc.tick()  # no lanza


def test_sin_lectura_no_hace_nada(tmp_path):
    state = F.State()
    svc = Services(state, lambda: dict(DEFAULTS, alerts_enabled=True), HistoryStore(tmp_path / "h.jsonl"), lambda a: 1 / 0)
    assert svc.tick() == []


def test_lectura_invalida_no_entra_al_historial(tmp_path):
    state, svc, sent = make(tmp_path)
    state.error_kind = "invalid_reading"
    svc.tick()
    assert svc.history.count() == 0
