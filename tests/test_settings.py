import json

import glucosa_settings as S


def test_sin_archivo_usa_valores_por_defecto(tmp_path):
    assert S.load_settings(tmp_path / "config.json") == S.DEFAULTS


def test_guardar_y_cargar(tmp_path):
    p = tmp_path / "config.json"
    cfg = dict(S.DEFAULTS, theme="light", shape="redondo", show_delta5=True, show_graph=True, pos_x=100, pos_y=200, region="US")
    assert S.save_settings(cfg, p)
    assert S.load_settings(p) == cfg
    assert not list(tmp_path.glob("*.tmp"))


def test_archivo_dañado_se_aparta_y_no_rompe(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{no es json", encoding="utf-8")
    assert S.load_settings(p) == S.DEFAULTS
    assert (tmp_path / "config.json.bad").exists()


def test_valores_invalidos_se_reemplazan():
    got = S.sanitize({"theme": "rosa", "shape": 5, "show_delta5": "si", "show_graph": 1, "region": "xx", "pos_x": "a", "pos_y": 3})
    assert got == S.DEFAULTS


def test_posicion_incompleta_se_ignora():
    got = S.sanitize({"pos_x": 10})
    assert got["pos_x"] is None and got["pos_y"] is None


def test_bool_no_cuenta_como_posicion():
    assert S.sanitize({"pos_x": True, "pos_y": False})["pos_x"] is None


def test_json_que_no_es_objeto(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("[1,2]", encoding="utf-8")
    assert S.load_settings(p) == S.DEFAULTS


def test_region_minuscula_y_auto():
    assert S.sanitize({"region": "us"})["region"] == "US"
    assert S.api_region_name("AUTO") == "LA"
    assert S.api_region_name("eu") == "EU"
    assert S.api_region_name(None) == "LA"


def test_regiones_coinciden_con_la_libreria():
    import pytest
    pll = pytest.importorskip("pylibrelinkup")
    for code in S.REGIONS:
        if code != "AUTO":
            assert pll.APIUrl.from_string(code), code


def test_clamp_position():
    bounds = (0, 0, 1920, 1080)
    assert S.clamp_position(100, 100, 190, 100, bounds) == (100, 100)
    assert S.clamp_position(5000, 5000, 190, 100, bounds) == (1730, 980)
    assert S.clamp_position(-300, -50, 190, 100, bounds) == (0, 0)
    # monitor secundario a la izquierda
    assert S.clamp_position(-1000, 10, 190, 100, (-1920, 0, 3840, 1080)) == (-1000, 10)


def test_caratula_valida_se_conserva_e_invalida_vuelve_a_clasica():
    from glucosa_settings import DEFAULTS, sanitize
    assert sanitize(dict(DEFAULTS, caratula="ecg"))["caratula"] == "ecg"
    assert sanitize(dict(DEFAULTS, caratula="inventada"))["caratula"] == "clasica"
    assert sanitize(dict(DEFAULTS, caratula=None))["caratula"] == "clasica"
