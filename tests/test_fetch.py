import types
from datetime import datetime, timedelta

import requests

import glucosa_fetch as F
from glucosa_logic import LecturaInvalida

T0 = datetime(2026, 12, 17, 12, 0, 0)


class AuthenticationError(Exception):
    pass


def reading(value, minutes=0, trend="STABLE"):
    return types.SimpleNamespace(
        value=value, timestamp=T0 + timedelta(minutes=minutes), trend=types.SimpleNamespace(name=trend)
    )


def http_error(code):
    r = requests.Response()
    r.status_code = code
    return requests.HTTPError(str(code), response=r)


class FakeClient:
    """Cada llamada a latest() consume un paso: una lectura o una excepción."""

    def __init__(self, steps, state=None, last=True):
        self.steps = list(steps)
        self.calls = 0
        self.state = state
        self.last = last  # si es el último cliente, al agotar los pasos se corta el bucle

    def latest(self, patient_identifier=None):
        self.calls += 1
        step = self.steps.pop(0)
        if not self.steps and self.state is not None and self.last:
            self.state.stop.set()
        if isinstance(step, Exception):
            raise step
        return step


def run(steps, connect=None, client=None, state=None):
    state = state or F.State()
    waits = []
    connects = []
    fake = client or FakeClient(steps, state)
    fake.state = state

    def default_connect(email, password, region):
        connects.append(region)
        return fake, "pac"

    F.fetch_loop(state, connect or default_connect, "a@b.c", "x", region="AUTO", wait=waits.append)
    return state, waits, connects, fake


def test_lectura_normal_muestra_valor_flecha_y_hora():
    s, waits, connects, _ = run([reading(112, trend="UP_SLOW")])
    assert (s.value, s.arrow, s.error) == (112, "↗", None)
    assert s.timestamp == T0
    assert waits == [60]
    assert connects == ["AUTO"]


def test_delta_solo_cambia_con_lectura_nueva():
    steps = [reading(100, 0), reading(100, 0), reading(100, 0), reading(105, 1), reading(105, 1)]
    s, *_ = run(steps)
    assert s.value == 105
    assert s.prev_value == 100  # la repetición de la misma lectura no lo pisó


def test_misma_lectura_repetida_no_borra_el_delta():
    s = F.State()
    F.apply_reading(s, 100, None, T0)
    F.apply_reading(s, 110, None, T0 + timedelta(minutes=1))
    assert s.prev_value == 100
    F.apply_reading(s, 110, None, T0 + timedelta(minutes=1))
    assert s.prev_value == 100


def test_delta_5min():
    s = F.State()
    for i, v in enumerate([100, 102, 104, 106, 108, 110]):
        F.apply_reading(s, v, None, T0 + timedelta(minutes=i))
    assert s.value_5min_ago == 100


def test_un_error_de_red_conserva_el_ultimo_valor_y_la_sesion():
    s, waits, connects, fake = run([reading(120), requests.ConnectionError("x"), reading(125, 2)])
    assert s.value == 125 and s.error is None
    assert connects == ["AUTO"]  # NO volvió a iniciar sesión
    assert waits[0] == 60 and waits[1] == 60  # espera normal, luego del error la primera espera es 60


def test_error_conserva_valor_anterior_y_marca_error():
    s, waits, _, _ = run([reading(120), requests.ConnectionError("x")])
    assert s.value == 120 and s.timestamp == T0
    assert s.error == "Sin conexión" and s.error_kind == "network"
    assert s.retry_at is not None


def test_backoff_creciente_en_errores_seguidos():
    errs = [requests.ConnectionError("x")] * 5
    s, waits, *_ = run(errs)
    assert waits == [60, 120, 300, 600, 600]


def test_sesion_se_descarta_tras_tres_errores_seguidos():
    state = F.State()
    clients = []

    def connect(email, password, region):
        first = not clients
        c = FakeClient([requests.ConnectionError("x")] * 3 if first else [reading(130)], state, last=not first)
        clients.append(c)
        return c, "pac"

    waits = []
    F.fetch_loop(state, connect, "a", "b", wait=waits.append)
    assert len(clients) == 2
    assert state.value == 130


def test_430_espera_mas_y_no_reinicia_sesion():
    s, waits, connects, _ = run([http_error(430), reading(100)])
    assert connects == ["AUTO"]
    assert waits[0] == 300
    assert s.value == 100


def test_credenciales_invalidas_reconectan_y_esperan_5_min():
    state = F.State()
    count = {"n": 0}

    def connect(e, p, r):
        count["n"] += 1
        first = count["n"] == 1
        return FakeClient([AuthenticationError("Invalid login credentials")] if first else [reading(99)], state, last=not first), "p"

    waits = []
    F.fetch_loop(state, connect, "a", "b", wait=waits.append)
    assert waits[0] == 300 and count["n"] == 2
    assert state.value == 99


def test_error_al_conectar_se_trata_igual():
    state = F.State()
    n = {"c": 0}

    def connect(e, p, r):
        n["c"] += 1
        if n["c"] == 1:
            raise requests.ConnectionError("sin red")
        return FakeClient([reading(101)], state), "p"

    waits = []
    F.fetch_loop(state, connect, "a", "b", wait=waits.append)
    assert state.value == 101 and n["c"] == 2


def test_lecturas_imposibles_se_descartan():
    for bad in (0, -5, 19, 601, 9999):
        s, *_ = run([reading(112, 0), reading(bad, 1)])
        assert s.value == 112, bad  # se mantiene la última lectura válida
        assert s.timestamp == T0
        assert s.error_kind == "invalid_reading"


def test_lectura_valida_en_los_limites():
    for ok in (20, 600):
        s, *_ = run([reading(ok)])
        assert s.value == ok and s.error is None


def test_recuperacion_limpia_el_error():
    s, *_ = run([requests.ConnectionError("x"), reading(110)])
    assert s.error is None and s.retry_at is None and s.value == 110


def test_stop_corta_el_bucle():
    state = F.State()
    state.stop.set()
    F.fetch_loop(state, lambda *a: (_ for _ in ()).throw(AssertionError("no debía conectar")), "a", "b")
    assert state.value is None


def test_el_historial_se_recorta_a_2_horas():
    s = F.State()
    for m in range(0, 200, 5):
        F.apply_reading(s, 100, None, T0 + timedelta(minutes=m))
    assert max(t for t, _ in s.history) - min(t for t, _ in s.history) <= timedelta(hours=3)


# ---------- historial completado con graph() ----------
def graph_item(minutes, value):
    return types.SimpleNamespace(timestamp=T0 + timedelta(minutes=minutes), value=value)


def test_merge_history_no_toca_el_valor_actual():
    s = F.State()
    F.apply_reading(s, 120, types.SimpleNamespace(name="STABLE"), T0 + timedelta(minutes=60))
    before = (s.value, s.prev_value, s.arrow, s.timestamp)
    added = F.merge_history(s, [graph_item(m, 100 + m // 5) for m in range(0, 60, 5)])
    assert added == 12
    assert (s.value, s.prev_value, s.arrow, s.timestamp) == before
    assert [t for t, _ in s.history] == sorted(t for t, _ in s.history)


def test_merge_history_ignora_invalidos_y_duplicados():
    s = F.State()
    F.apply_reading(s, 120, None, T0 + timedelta(minutes=60))
    items = [graph_item(10, 0), graph_item(11, 700), graph_item(12, "x"), graph_item(13, 105), graph_item(13, 105),
             types.SimpleNamespace(timestamp=T0)]
    assert F.merge_history(s, items) == 1


def test_merge_history_mejora_el_delta_de_5_min():
    s = F.State()
    F.apply_reading(s, 130, None, T0 + timedelta(minutes=60))
    assert s.value_5min_ago is None
    F.merge_history(s, [graph_item(55, 118)])
    assert s.value_5min_ago == 118


def test_el_historial_se_completa_una_sola_vez_y_un_fallo_no_afecta_la_lectura():
    state = F.State()
    graph_calls = []

    class C(FakeClient):
        def graph(self, patient_identifier=None):
            graph_calls.append(1)
            raise requests.ConnectionError("x")

    client = C([reading(100, 0), reading(101, 1), reading(102, 2)], state)
    run(None, client=client, state=state)
    assert state.value == 102 and state.error is None
    assert len(graph_calls) == 1
