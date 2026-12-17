import pytest

import glucosa_units as U


def test_format_value():
    assert U.format_value(112) == "112"
    assert U.format_value(112, U.MMOL) == "6.2"
    assert U.format_value(54, U.MMOL) == "3.0"
    assert U.format_value(400, U.MMOL) == "22.2"
    assert U.format_value(None) == "--"
    assert U.format_value(None, U.MMOL) == "--"


def test_conversion_ida_y_vuelta():
    for v in (40, 70, 100, 180, 250, 400):
        assert abs(U.to_mgdl(U.to_mmol(v)) - v) < 1e-9


def test_valores_de_referencia():
    assert U.format_value(70, U.MMOL) == "3.9"
    assert U.format_value(180, U.MMOL) == "10.0"
    assert U.format_value(250, U.MMOL) == "13.9"


def test_delta_mgdl_coincide_con_la_version_anterior():
    import glucosa_logic as L
    for prev, cur in [(100, 103), (103, 100), (100, 100), (None, 100)]:
        assert U.format_delta(prev, cur) == L.format_delta(prev, cur)
    for cur, old in [(110, 100), (95, 100), (100, 100), (100, None)]:
        assert U.format_delta5(cur, old) == L.format_delta5(cur, old)


def test_delta_mmol_cierra_con_lo_que_se_ve():
    # 112 -> 6.2 ; 115 -> 6.4 : la diferencia mostrada es la de los valores mostrados
    assert U.format_delta(112, 115, U.MMOL) == " (+0.2)"
    assert U.format_delta(115, 112, U.MMOL) == " (-0.2)"
    assert U.format_delta(112, 112, U.MMOL) == " (=)"
    assert U.format_delta5(120, 100, U.MMOL) == "+1.1 (5 min)"
    assert U.format_delta5(100, 100, U.MMOL) == "= (5 min)"
    assert U.format_delta5(None, 100, U.MMOL) == ""


def test_format_number():
    assert U.format_number(123.4) == "123"
    assert U.format_number(123.4, U.MMOL) == "6.8"
    assert U.format_number(35.2, decimals=1) == "35.2"
    assert U.format_number(None) == "--"
