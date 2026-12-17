import pytest

PIL = pytest.importorskip("PIL")
from glucosa_shapes import render_shape  # noqa: E402

BG, RING, KEY = "#1e1e1e", "#3a3a3a", "#010203"


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


@pytest.mark.parametrize("kind,w,h", [("redondo", 160, 160), ("pildora", 176, 60), ("redondo", 200, 200)])
def test_forma_basica(kind, w, h):
    img = render_shape(kind, w, h, BG, RING, 2, KEY)
    assert img.size == (w, h)
    assert img.getpixel((0, 0)) == rgb(KEY)           # esquina: transparente
    assert img.getpixel((w // 2, h // 2)) == rgb(BG)  # centro: fondo


@pytest.mark.parametrize("kind,w,h", [("redondo", 160, 160), ("pildora", 176, 60)])
def test_no_hay_halo_del_color_de_transparencia(kind, w, h):
    img = render_shape(kind, w, h, BG, RING, 2, KEY)
    lo, hi = rgb(RING), rgb(BG)
    for pixel in zip(*[iter(img.tobytes())] * 3):
        if pixel == rgb(KEY):
            continue
        # todo píxel visible está entre el color del aro y el del fondo
        for c, a, b in zip(pixel, lo, hi):
            assert min(a, b) - 1 <= c <= max(a, b) + 1, pixel


def test_el_aro_se_ve_en_el_borde():
    img = render_shape("redondo", 160, 160, BG, RING, 3, KEY)
    assert img.getpixel((80, 2)) == rgb(RING)


def test_pildora_tiene_esquinas_redondeadas():
    img = render_shape("pildora", 176, 60, BG, RING, 2, KEY)
    assert img.getpixel((2, 2)) == rgb(KEY)
    assert img.getpixel((88, 30)) == rgb(BG)
