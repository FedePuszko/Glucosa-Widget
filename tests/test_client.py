import types

import pytest

import glucosa_client as C
from glucosa_logic import SinPacientes, classify_error


class FakeUrl:
    def __init__(self, name):
        self.name = name

    @classmethod
    def from_string(cls, name):
        return cls(name)


class RedirectError(Exception):
    def __init__(self, region):
        self.region = region
        super().__init__("redirect")


def make_factory(script, log):
    def factory(email, password, api_url):
        log.append(api_url.name)
        client = types.SimpleNamespace(api_url=api_url)

        def authenticate():
            step = script.pop(0)
            if isinstance(step, Exception):
                raise step

        client.authenticate = authenticate
        client.get_patients = lambda: ["pac1"]
        return client

    return factory


@pytest.fixture(autouse=True)
def limpiar():
    C._resolved_regions.clear()


def test_auto_empieza_en_la():
    log = []
    client, patient = C.conectar("a", "b", "AUTO", make_factory([None], log), FakeUrl)
    assert log == ["LA"] and patient == "pac1"


def test_region_elegida():
    log = []
    C.conectar("a", "b", "us", make_factory([None], log), FakeUrl)
    assert log == ["US"]


def test_redireccion_se_sigue_una_vez_y_se_recuerda():
    log = []
    C.conectar("a", "b", "AUTO", make_factory([RedirectError(FakeUrl("EU")), None], log), FakeUrl)
    assert log == ["LA", "EU"]
    log2 = []
    C.conectar("a", "b", "AUTO", make_factory([None], log2), FakeUrl)
    assert log2 == ["EU"]  # no repite el rebote


def test_redirecciones_infinitas_se_cortan():
    log = []
    script = [RedirectError(FakeUrl("EU")), RedirectError(FakeUrl("US")), RedirectError(FakeUrl("AP"))]
    with pytest.raises(RedirectError):
        C.conectar("a", "b", "AUTO", make_factory(script, log), FakeUrl)
    assert len(log) == 3


def test_otros_errores_se_propagan_sin_reintentar():
    log = []
    with pytest.raises(RuntimeError):
        C.conectar("a", "b", "AUTO", make_factory([RuntimeError("x")], log), FakeUrl)
    assert len(log) == 1


def test_sin_pacientes():
    def factory(email, password, api_url):
        return types.SimpleNamespace(authenticate=lambda: None, get_patients=lambda: [])

    with pytest.raises(SinPacientes) as e:
        C.conectar("a", "b", "AUTO", factory, FakeUrl)
    assert classify_error(e.value).kind == "no_patient"


def test_con_la_libreria_real():
    pll = pytest.importorskip("pylibrelinkup")
    from glucosa_settings import REGIONS

    for code in REGIONS:
        if code != "AUTO":
            assert pll.APIUrl.from_string(code)
