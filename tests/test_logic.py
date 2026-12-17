import types
from datetime import datetime, timedelta

import pytest
import requests

import glucosa_logic as L


# ---------- colores y flechas ----------
@pytest.mark.parametrize(
    "value,key",
    [
        (40, "very_low"), (53, "very_low"),
        (54, "low"), (69, "low"),
        (70, "ok"), (112, "ok"), (180, "ok"),
        (181, "high"), (250, "high"),
        (251, "very_high"), (400, "very_high"),
    ],
)
def test_color_for_en_los_limites(value, key):
    assert L.color_for(value) == L.COLORS[key]


@pytest.mark.parametrize(
    "name,arrow",
    [("DOWN_FAST", "⇊"), ("DOWN_SLOW", "↘"), ("STABLE", "→"), ("UP_SLOW", "↗"), ("UP_FAST", "⇈"), ("UNKNOWN", "")],
)
def test_trend_arrow_con_los_nombres_de_pylibrelinkup(name, arrow):
    assert L.trend_arrow(types.SimpleNamespace(name=name)) == arrow


def test_trend_arrow_none_y_desconocido():
    assert L.trend_arrow(None) == ""
    assert L.trend_arrow(types.SimpleNamespace(name="ALGO_NUEVO")) == ""


def test_trend_arrow_coincide_con_el_enum_real():
    pytest.importorskip("pylibrelinkup")
    from pylibrelinkup.models.data import Trend

    expected = {1: "⇊", 2: "↘", 3: "→", 4: "↗", 5: "⇈"}
    for trend in Trend:
        if trend.value in expected:
            assert L.trend_arrow(trend) == expected[trend.value], trend.name


# ---------- tiempos y deltas ----------
def test_minutes_since_con_y_sin_zona_horaria():
    assert abs(L.minutes_since(datetime.now() - timedelta(minutes=3)) - 3) < 0.1
    from datetime import timezone
    assert abs(L.minutes_since(datetime.now(timezone.utc) - timedelta(minutes=7)) - 7) < 0.1
    assert L.minutes_since(None) == 0


def test_valor_hace_elige_la_lectura_mas_cercana():
    now = datetime(2026, 12, 17, 12, 0, 0)
    history = [(now - timedelta(minutes=m), 100 + m) for m in (0, 1, 2, 3, 4, 5, 6)]
    assert L.valor_hace(history, 5, now) == 105


def test_valor_hace_devuelve_none_si_no_hay_lectura_cercana():
    now = datetime(2026, 12, 17, 12, 0, 0)
    history = [(now, 100), (now - timedelta(minutes=1), 101)]
    assert L.valor_hace(history, 5, now) is None
    assert L.valor_hace([], 5, now) is None
    assert L.valor_hace(history, 5, None) is None


def test_format_delta():
    assert L.format_delta(100, 103) == " (+3)"
    assert L.format_delta(103, 100) == " (-3)"
    assert L.format_delta(100, 100) == " (=)"
    assert L.format_delta(None, 100) == ""


def test_format_delta5():
    assert L.format_delta5(110, 100) == "+10 (5 min)"
    assert L.format_delta5(95, 100) == "-5 (5 min)"
    assert L.format_delta5(100, 100) == "= (5 min)"
    assert L.format_delta5(100, None) == ""


# ---------- clasificación de errores ----------
class AuthenticationError(Exception):  # mismo nombre que el de pylibrelinkup
    pass


def _http_error(code):
    response = requests.Response()
    response.status_code = code
    return requests.HTTPError(f"{code} error", response=response)


def _login_error(payload_text):
    try:
        try:
            raise ValueError(f"1 validation error ... input_value={payload_text}")
        except ValueError:
            raise AuthenticationError("Invalid login credentials")
    except AuthenticationError as exc:
        return exc


def test_credenciales_incorrectas():
    exc = _login_error("{'status': 2, 'error': {'message': 'notAuthenticated'}}")
    assert L.classify_error(exc).kind == "credentials"


def test_cuenta_bloqueada_que_pylibrelinkup_disfraza_de_credenciales():
    exc = _login_error("{'status': 60, 'error': {'message': 'locked'}}")
    info = L.classify_error(exc)
    assert info.kind == "locked"
    assert info.short == "Cuenta bloqueada"


def test_bloqueo_real_con_la_libreria():
    pll = pytest.importorskip("pylibrelinkup")
    from pydantic import ValidationError
    from pylibrelinkup.models.login import LoginResponse

    def attempt(payload):
        try:
            try:
                LoginResponse.model_validate(payload)
            except ValidationError:
                raise pll.AuthenticationError("Invalid login credentials")
        except pll.AuthenticationError as exc:
            return exc

    assert L.classify_error(attempt({"status": 60, "error": {"message": "locked"}})).kind == "locked"
    assert L.classify_error(attempt({"status": 2, "error": {"message": "notAuthenticated"}})).kind == "credentials"


def test_errores_http():
    assert L.classify_error(_http_error(430)).kind == "rate_limit"
    assert L.classify_error(_http_error(429)).kind == "rate_limit"
    assert L.classify_error(_http_error(401)).kind == "session"
    assert L.classify_error(_http_error(503)).kind == "service"
    assert L.classify_error(_http_error(404)).kind == "other"


def test_errores_de_red():
    assert L.classify_error(requests.ConnectionError("sin red")).kind == "network"
    assert L.classify_error(requests.Timeout("lento")).kind == "network"
    assert L.classify_error(TimeoutError()).kind == "network"


def test_acciones_requeridas_y_otros():
    class TermsOfUseError(Exception):
        pass

    assert L.classify_error(TermsOfUseError("tou")).kind == "action"
    assert L.classify_error(L.SinPacientes("x")).kind == "no_patient"
    assert L.classify_error(L.LecturaInvalida("0 mg/dL")).kind == "invalid_reading"
    assert L.classify_error(RuntimeError("raro")).kind == "other"


def test_sesion_no_autenticada_no_es_credenciales():
    assert L.classify_error(AuthenticationError("PyLibreLinkUp not authenticated")).kind == "session"


def test_los_mensajes_cortos_caben_en_el_widget():
    for kind, (short, _detail) in L._MESSAGES.items():
        assert len(short) <= 22, kind


# ---------- esperas ----------
def test_esperas_crecen_y_tienen_tope():
    assert [L.next_wait("network", n) for n in (1, 2, 3, 4, 9)] == [60, 120, 300, 600, 600]
    assert [L.next_wait("rate_limit", n) for n in (1, 2, 3, 9)] == [300, 600, 900, 900]
    assert [L.next_wait("locked", n) for n in (1, 2)] == [300, 600]
    assert L.next_wait("credentials", 1) == 300
    assert [L.next_wait("session", n) for n in (1, 2, 3)] == [5, 60, 300]


def test_cuando_se_descarta_la_sesion():
    assert L.should_reset_session("credentials", 1)
    assert L.should_reset_session("session", 1)
    assert not L.should_reset_session("locked", 5)
    assert not L.should_reset_session("rate_limit", 5)
    assert not L.should_reset_session("network", 1)
    assert not L.should_reset_session("network", 2)
    assert L.should_reset_session("network", 3)


# ---------- gráfico ----------
def test_graph_y_limites():
    assert L.graph_y(300, 100) == 0
    assert L.graph_y(40, 100) == 99
    assert L.graph_y(999, 100) == 0   # se recorta
    assert L.graph_y(0, 100) == 99
    assert L.graph_y(170, 100) == pytest.approx(49.5)


def test_sparkline_puntos_por_tiempo():
    now = datetime(2026, 12, 17, 12, 0, 0)
    hist = [(now - timedelta(minutes=m), 100) for m in (180, 90, 0)]
    pts = L.sparkline_points(hist, now, 3, 201, 50)
    assert [round(x) for x, _ in pts] == [0, 100, 200]


def test_sparkline_descarta_fuera_de_ventana_y_vacios():
    now = datetime(2026, 12, 17, 12, 0, 0)
    hist = [(now - timedelta(hours=5), 100), (now + timedelta(minutes=5), 100), (now, 120)]
    assert len(L.sparkline_points(hist, now, 3, 100, 50)) == 1
    assert L.sparkline_points([], now, 3, 100, 50) == []
    assert L.sparkline_points(hist, None, 3, 100, 50) == []
