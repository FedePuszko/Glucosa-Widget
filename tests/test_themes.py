"""Pruebas de las carátulas: dibujan en todos los estados, muestran EXACTAMENTE el valor recibido
(nunca lo calculan), siempre muestran la antigüedad de la lectura y no dejan halos."""
import datetime as dt

import pytest

PIL = pytest.importorskip("PIL")

import glucosa_canvas as C  # noqa: E402
import glucosa_fonts as FONTS  # noqa: E402
import glucosa_logic as L  # noqa: E402
import glucosa_themes as T  # noqa: E402
from glucosa_units import MGDL, MMOL, format_change5, format_last, format_value  # noqa: E402

NOW = dt.datetime(2026, 12, 17, 22, 0)
KEY = (1, 2, 3)


def hist(values):
    n = len(values)
    return tuple((NOW - dt.timedelta(minutes=5 * (n - 1 - i)), v) for i, v in enumerate(values))


def make(value, arrow="↗", prev5=None, unit=MGDL, stale=False, none=False, age=1):
    if none:
        return T.ThemeInput("--", zone="none", unit=unit, info="conectando...")
    zone = "stale" if stale else L.zone_key(value)
    color = L.COLORS["stale"] if stale else L.color_for(value)
    series = [value - 4, value - 2, value - 1, value]
    return T.ThemeInput(
        value_text=format_value(value, unit), arrow=arrow, zone=zone, color=color, value=value,
        delta5=format_change5(value, prev5, unit),
        info=format_last(age, value - 4, value, unit, with_delta=not stale), unit=unit,
        history=hist(series), now_ts=NOW,
    )


CASES = {
    "baja": make(62, "⇊", 77),
    "muy_baja": make(48, "⇊", 60),
    "rango": make(112, "↗", 104),
    "alta": make(215, "↗", 203),
    "muy_alta": make(310, "⇈", 290),
    "estable": make(100, "→", 100),
    "vieja": make(112, "→", 112, stale=True, age=14),
    "sin_datos": make(0, none=True),
    "mmol": make(112, "↗", 104, unit=MMOL),
    "mmol_largo": make(22.2 * 18.0156, "⇈", 20 * 18.0156, unit=MMOL),
    "sin_flecha": make(112, "", 104),
    "sin_delta": make(112, "↗", None),
    "muy_bajo_borde": make(40, "⇊", 55),
    "alto_extremo": make(600, "⇈", 580),
}


def test_hay_24_caratulas_y_la_clasica():
    assert len(T.THEME_IDS) == 24
    assert T.CARATULA_NAMES[0] == "clasica"
    assert set(T.THEME_LABELS) == set(T.CARATULA_NAMES)
    assert len(set(T.THEME_IDS)) == 24


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
@pytest.mark.parametrize("case", sorted(CASES))
def test_dibuja_en_todos_los_estados(theme_id, case):
    img = T.render_theme(theme_id, CASES[case], 1.0)
    assert img.mode == "RGB"
    assert img.size == T.theme_size(theme_id, 1.0)
    colors = img.getcolors(maxcolors=100000)
    assert colors is not None and len(colors) > 6, "la carátula salió casi vacía"


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
@pytest.mark.parametrize("scale", [1.25, 1.5, 2.0])
def test_escala_de_pantalla(theme_id, scale):
    img = T.render_theme(theme_id, CASES["rango"], scale)
    assert img.size == T.theme_size(theme_id, scale)
    assert img.size[0] > T.theme_size(theme_id, 1.0)[0]


@pytest.fixture
def recorder(monkeypatch):
    """Anota todos los textos que una carátula dibuja."""
    seen = []
    real_text, real_pixel = C.Cv.text, C.Cv.pixel_text

    def text(self, xy, t, *a, **k):
        seen.append(str(t))
        return real_text(self, xy, t, *a, **k)

    def pixel(self, xy, t, *a, **k):
        seen.append(str(t))
        return real_pixel(self, xy, t, *a, **k)

    monkeypatch.setattr(C.Cv, "text", text)
    monkeypatch.setattr(C.Cv, "pixel_text", pixel)
    return seen


def _value_shown(seen, value_text):
    if value_text in seen:
        return True
    # el panel de aeropuerto dibuja una ficha por carácter
    singles = "".join(s for s in seen if len(s) == 1)
    return value_text in singles


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
@pytest.mark.parametrize("case", ["baja", "rango", "alta", "vieja", "sin_datos", "mmol", "mmol_largo"])
def test_muestra_exactamente_el_valor_recibido(theme_id, case, recorder):
    ti = CASES[case]
    T.render_theme(theme_id, ti, 1.0)
    assert _value_shown(recorder, ti.value_text), f"{theme_id}: no dibuja el valor {ti.value_text!r}: {recorder}"


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
@pytest.mark.parametrize("case", ["baja", "rango", "alta", "vieja", "sin_datos"])
def test_siempre_muestra_la_antiguedad(theme_id, case, recorder):
    ti = CASES[case]
    T.render_theme(theme_id, ti, 1.0)
    assert any(ti.info in s for s in recorder), f"{theme_id}: no muestra la antigüedad ({ti.info!r})"


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
def test_muestra_el_cambio_a_5_minutos(theme_id, recorder):
    ti = CASES["rango"]
    assert ti.delta5 == "▲ +8 / 5 min"
    T.render_theme(theme_id, ti, 1.0)
    assert any(ti.delta5 in s for s in recorder), f"{theme_id}: no muestra el cambio a 5 minutos"


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
def test_no_inventa_numeros(theme_id, recorder):
    """Los únicos números dibujados salen del valor, del cambio y de la antigüedad que se recibieron."""
    import re
    ti = CASES["rango"]
    T.render_theme(theme_id, ti, 1.0)
    allowed = set(re.findall(r"\d+(?:\.\d+)?", " ".join([ti.value_text, ti.delta5, ti.info, "5"])))
    allowed |= {"1", "5"}  # '(5 min)' / '1'
    for s in recorder:
        if set(s) == {"8"}:                       # dígitos fantasma de la pantalla LCD
            continue
        if len(s) == 1 and s in ti.value_text:    # una ficha por carácter (panel de aeropuerto)
            continue
        for number in re.findall(r"\d+(?:\.\d+)?", s):
            assert number in allowed or number in ("", ), f"{theme_id}: aparece un número inesperado {number!r} en {s!r}"


@pytest.mark.parametrize("theme_id", T.THEME_IDS)
@pytest.mark.parametrize("case", ["rango", "baja", "alta", "vieja", "sin_datos"])
def test_el_color_clave_solo_aparece_por_fuera_de_la_forma(theme_id, case):
    """tkinter vuelve transparente todo píxel EXACTAMENTE igual al color clave. Si apareciera dentro de la
    carátula (un agujero) se vería el escritorio a través del número. Debe estar conectado al borde."""
    from PIL import Image, ImageDraw
    if theme_id == "solo":
        pytest.skip("'Solo número' es texto con contorno sobre fondo transparente a propósito")
    img = T.render_theme(theme_id, CASES[case], 1.0)
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    mask.putdata([255 if p == KEY else 0 for p in img.get_flattened_data()])
    total = sum(1 for p in mask.get_flattened_data() if p)
    outside = mask.copy()
    # lo que NO está conectado al borde queda sin marcar: rellenamos desde cada píxel clave del borde
    m = 4  # franja del borde: las esquinas redondeadas dejan un píxel propio en la punta
    for y in range(h):
        for x in range(w):
            if (x < m or y < m or x >= w - m or y >= h - m) and outside.getpixel((x, y)) == 255:
                ImageDraw.floodfill(outside, (x, y), 128)
    holes = sum(1 for p in outside.get_flattened_data() if p == 255)
    assert holes == 0, f"{theme_id}/{case}: {holes} de {total} píxeles transparentes quedaron DENTRO de la forma"


@pytest.mark.parametrize("theme_id", [t.id for t in T.THEME_REGISTRY.values() if t.radius >= 10 and t.shape == "rect"])
def test_esquinas_redondeadas_son_transparentes(theme_id):
    img = T.render_theme(theme_id, CASES["rango"], 1.0)
    assert img.getpixel((0, 0)) == KEY


def test_la_alta_y_la_baja_se_distinguen_de_en_rango():
    for theme_id in T.THEME_IDS:
        a = T.render_theme(theme_id, CASES["rango"], 1.0).tobytes()
        b = T.render_theme(theme_id, CASES["baja"], 1.0).tobytes()
        c = T.render_theme(theme_id, CASES["alta"], 1.0).tobytes()
        assert a != b and a != c and b != c, theme_id


def test_dato_viejo_se_ve_distinto_a_uno_fresco():
    for theme_id in T.THEME_IDS:
        fresh = T.render_theme(theme_id, make(112, "→", 112), 1.0).tobytes()
        old = T.render_theme(theme_id, CASES["vieja"], 1.0).tobytes()
        assert fresh != old, theme_id


def test_historial_vacio_o_sin_hora_no_rompe():
    ti = T.ThemeInput("112", "↗", "ok", L.COLORS["ok"], 112, "▲ +8 / 5 min", "+4 · hace 1 min", MGDL, (), None)
    for theme_id in T.THEME_IDS:
        T.render_theme(theme_id, ti, 1.0)


# ---------- zonas ----------
@pytest.mark.parametrize("value", [20, 40, 53, 54, 55, 69, 70, 71, 180, 181, 250, 251, 400, 600])
def test_zona_coincide_con_el_color_de_la_logica(value):
    assert L.COLORS[L.zone_key(value)] == L.color_for(value)


def test_zona_sin_valor():
    assert L.zone_key(None) == "none"


# ---------- fuentes ----------
def test_las_fuentes_estan_en_la_carpeta():
    assert set(FONTS.available()) == set(FONTS.FILES), "falta algún archivo en fonts/"


def test_fuente_inexistente_no_rompe():
    assert FONTS.get_font("no-existe", 20) is not None


def test_cada_fuente_tiene_su_licencia():
    import os
    names = os.listdir(FONTS.fonts_dir())
    for family in ("Poppins", "Anton", "ArchivoBlack", "CrimsonText", "AnonymousPro", "ComicRelief"):
        assert f"OFL-{family}.txt" in names


# ---------- flechas ----------
@pytest.mark.parametrize("glyph", list(C.ARROWS))
def test_flechas_se_dibujan(glyph):
    cv = C.Cv(60, 60, 2)
    assert cv.arrow(30, 30, 30, glyph, "#ffffff") is True
    assert cv.im.getbbox() is not None


def test_flecha_desconocida_no_dibuja():
    cv = C.Cv(60, 60, 2)
    assert cv.arrow(30, 30, 30, "?", "#ffffff") is False
    assert cv.im.getbbox() is None


def test_el_triangulo_se_dibuja_como_vector_en_ambos_sentidos():
    for glyph in ("▲", "▼"):
        cv = C.Cv(120, 30, 3)
        size = cv.text((60, 15), f"{glyph} +8 / 5 min", "poppins-medium", 14, "#ffffff")
        assert size > 0 and cv.im.getbbox() is not None


def test_texto_con_triangulo_respeta_el_ancho_maximo():
    cv = C.Cv(200, 30, 3)
    used = cv.text((100, 15), "▲ +12.4 / 5 min", "poppins-medium", 30, "#ffffff", max_w=80)
    assert used < 30


def test_cambio_5_min_y_ultima_lectura_formatos():
    assert format_change5(112, 104) == "▲ +8 / 5 min"
    assert format_change5(78, 93) == "▼ -15 / 5 min"
    assert format_change5(100, 100) == "= / 5 min"
    assert format_change5(100, None) == "" and format_change5(None, 100) == ""
    assert format_change5(120, 100, MMOL) == "▲ +1.1 / 5 min"
    assert format_last(1, 108, 112) == "+4 · hace 1 min"
    assert format_last(1, None, 112) == "hace 1 min"
    assert format_last(14, 108, 112, with_delta=False) == "hace 14 min"
    assert format_last(1, 108, 112, short=True) == "+4 · 1m"
    assert format_last(2, 112, 112) == "= · hace 2 min"
