"""Carátulas (diseños completos) del widget, dibujadas con Pillow.

REGLA DE ORO: una carátula solo DIBUJA. Recibe el valor ya formateado ('112', '6.2', '--')
y los colores que decidió la lógica del widget; nunca calcula, redondea ni corrige la
glucosa. Si una carátula falla al dibujarse, el widget vuelve solo a la "Clásica".

Cada carátula muestra siempre: el valor, la flecha de tendencia, el cambio a 5 minutos
(cuando hay dato) y la antigüedad de la lectura. Un valor viejo se ve en gris.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from PIL import Image

from glucosa_canvas import Cv, flatten_on_key, mix
from glucosa_logic import GAUGE_MAX, GAUGE_MIN, GRAPH_MAX, GRAPH_MIN, gauge_fraction, gauge_segments, sparkline_points

KEY_RGB = (1, 2, 3)          # igual a TRANSPARENT_KEY ("#010203") del widget
SUPERSAMPLE = 3              # se dibuja al triple y se reduce (bordes suaves)
BASE_SCALE = 0.85            # tamaño real = diseño x 0.85 (por defecto 260 x 150 -> 221 x 128)
CLASSIC = "clasica"

ZONE_LABEL = {
    "very_low": "MUY BAJA", "low": "BAJA", "ok": "EN RANGO", "high": "ALTA", "very_high": "MUY ALTA",
    "stale": "SIN DATOS", "none": "SIN DATOS",
}
ZONE_WORD = {k: v.lower() for k, v in ZONE_LABEL.items()}
GREY = "#7d8791"


@dataclass(frozen=True)
class ThemeInput:
    """Todo lo que una carátula necesita para dibujar. Ya viene decidido por la lógica del widget."""
    value_text: str                  # '112', '6.2' o '--' (ya redondeado y en la unidad elegida)
    arrow: str = ""                  # '⇊ ↘ → ↗ ⇈' o ''
    zone: str = "none"               # very_low, low, ok, high, very_high, stale (dato viejo) o none (sin dato)
    color: str = GREY                # color del valor según la lógica del widget
    value: float | None = None       # mg/dL, solo para posicionar agujas, barras y niveles
    delta5: str = ""                 # '+8 (5 min)' o ''
    info: str = ""                   # 'hace 1 min (+4)' o el mensaje de error
    unit: str = "mg/dL"
    history: tuple = field(default=())   # ((datetime, mg/dL), ...) para las carátulas con línea
    now_ts: object = None

    @property
    def live(self):
        return self.zone not in ("stale", "none")


@dataclass(frozen=True)
class Theme:
    id: str
    label: str
    desc: str
    size: tuple                       # tamaño de diseño (ancho, alto)
    draw: Callable                    # draw(cv, ti) -> None
    radius: float = 0                 # esquinas redondeadas del recuadro (diseño)
    shape: str = "rect"               # 'rect' | 'ellipse' | 'free' (sin recuadro: el fondo queda transparente)
    pad: float = 0                    # margen entre el borde de la ventana y el recuadro


def pal(ti, ok, low, high, very_low=None, very_high=None, none=GREY):
    """Elige el color según la zona. Muy baja y muy alta tienen su propio color de alarma."""
    table = {
        "ok": ok, "low": low, "high": high,
        "very_low": very_low or "#ff3b30", "very_high": very_high or "#ff6a3d",
        "stale": none, "none": none,
    }
    return table.get(ti.zone, none)


def fit_text(cv, xy, ti_text, font, size, fill, **kw):
    return cv.text(xy, ti_text, font, size, fill, **kw)


# ----------------------------------------------------------------------------------------------
# Helpers de diseño
# ----------------------------------------------------------------------------------------------
def _info_line(cv, xy, ti, font, size, fill, anchor="mm", max_w=230):
    """Antigüedad de la lectura / mensaje de error: SIEMPRE visible."""
    cv.text(xy, ti.info, font, size, fill, anchor=anchor, max_w=max_w)


def _delta(cv, xy, ti, font, size, fill, anchor="mm", max_w=120):
    if ti.delta5:
        cv.text(xy, ti.delta5, font, size, fill, anchor=anchor, max_w=max_w)


def _val_arrow(cv, cx, cy, ti, font, size, fill, arrow_len=None, gap=8, max_w=150, arrow_fill=None):
    """Número + flecha centrados juntos."""
    arrow_len = arrow_len or size * 0.55
    has_arrow = bool(ti.arrow) and ti.arrow in "↗→↘⇈⇊"
    budget = max_w - ((arrow_len + gap) if has_arrow else 0)
    used = cv.text((cx, cy), ti.value_text, font, size, fill, anchor="mm", max_w=budget)
    w = cv.text_w(ti.value_text, font, used)
    total = w + ((arrow_len + gap) if has_arrow else 0)
    left = cx - total / 2
    return left, w, used, total


def _centered_val_arrow(cv, cx, cy, ti, font, size, fill, arrow_len=None, gap=8, max_w=150, arrow_fill=None, arrow_dy=0):
    arrow_len = arrow_len or size * 0.55
    has_arrow = ti.arrow in ("↗", "→", "↘", "⇈", "⇊")
    gap_total = (arrow_len + gap) if has_arrow else 0
    # medir con el tamaño que realmente va a entrar
    used = size
    for _ in range(40):
        w = cv.text_w(ti.value_text, font, used)
        if w + gap_total <= max_w or used < 8:
            break
        used *= 0.92
        arrow_len = min(arrow_len, used * 0.6)
        gap_total = (arrow_len + gap) if has_arrow else 0
    w = cv.text_w(ti.value_text, font, used)
    total = w + gap_total
    x0 = cx - total / 2
    cv.text((x0 + w / 2, cy), ti.value_text, font, used, fill, anchor="mm")
    if has_arrow:
        cv.arrow(x0 + w + gap + arrow_len / 2, cy + arrow_dy, arrow_len, ti.arrow, arrow_fill or fill)
    return used


# ----------------------------------------------------------------------------------------------
# 1. Terminal de fósforo
# ----------------------------------------------------------------------------------------------
def draw_terminal(cv, ti):
    c = pal(ti, "#39ff6a", "#ffb000", "#ff7a59", "#ff4d4d", "#ff5d3d")
    cv.rect((0, 0, 260, 150), fill="#030a04", r=14)
    for y in range(6, 146, 4):                                  # líneas de barrido
        cv.line([(4, y), (256, y)], (0, 0, 0, 70), 1.2, caps=False)
    cv.rect((1.5, 1.5, 258.5, 148.5), outline=mix(c, "#030a04", .55), width=2, r=13)
    tag = {"ok": "OK", "stale": "SIN DATOS", "none": "SIN DATOS"}.get(ti.zone, ZONE_LABEL.get(ti.zone, ""))
    cv.text((16, 20), f"> GLU --live [{tag}]", "mono", 13, mix(c, "#030a04", .2), anchor="lm", max_w=228)

    def big(layer):
        _centered_val_arrow(layer, 130, 76, ti, "mono-bold", 64, c, arrow_len=34, gap=10, max_w=210)
    cv.glow(big, blur=6)
    _centered_val_arrow(cv, 130, 76, ti, "mono-bold", 64, c, arrow_len=34, gap=10, max_w=210)
    d5 = ti.delta5 or ""
    cv.text((16, 117), f"{ti.unit} {d5}".strip(), "mono", 14, mix(c, "#030a04", .15), anchor="lm", max_w=228)
    cv.text((16, 135), ti.info + " _", "mono", 12, mix(c, "#030a04", .4), anchor="lm", max_w=228)


# ----------------------------------------------------------------------------------------------
# 2. Post-it
# ----------------------------------------------------------------------------------------------
def draw_postit(cv, ti):
    bg = pal(ti, "#fff176", "#ff9eb5", "#ffbe6b", "#ff7a8c", "#ff9a55", "#d5d5d0")
    cv.shadow((20, 14, 240, 136), r=3, blur=7, dy=7, alpha=110)
    cv.rect((20, 14, 240, 136), fill=bg, r=3)
    cv.rect((20, 14, 240, 34), fill=mix(bg, "#000000", .06), r=3)    # tira adhesiva
    ink = "#2b2b2b"
    _centered_val_arrow(cv, 130, 66, ti, "hand-bold", 58, ink, arrow_len=30, gap=8, max_w=190)
    cv.text((130, 100), ti.delta5, "hand", 15, "#444444", max_w=190)
    cv.text((130, 121), ti.info, "hand", 13, "#555555", max_w=190)


# ----------------------------------------------------------------------------------------------
# 3. Synthwave
# ----------------------------------------------------------------------------------------------
def draw_synthwave(cv, ti):
    c = pal(ti, "#2ef2ff", "#ff3d81", "#ffd23d", "#ff2a55", "#ff8a3d")
    cv.rect((0, 0, 260, 150), fill="#12052b", r=12)
    cv.gradient((2, 2, 258, 148), "#2b0a4a", "#0b0420", r=11)
    # sol (medio disco con degradado, recortado en el horizonte)
    sun = cv.sub()
    sun.gradient((78, 60, 182, 112), "#ffd23d", "#ff3d81")
    cv.clip_layer(sun, lambda d, k: d.ellipse((k(78), k(60), k(182), k(164)), fill=255))
    # suelo con grilla
    cv.rect((2, 112, 258, 148), fill="#1a0838")
    for i in range(-6, 7):
        cv.line([(130 + i * 8, 112), (130 + i * 40, 148)], (214, 60, 255, 150), 1, caps=False)
    for y in (118, 126, 137):
        cv.line([(2, y), (258, y)], (214, 60, 255, 150), 1, caps=False)
    cv.rect((1, 1, 259, 149), outline="#8d3fb8", width=2, r=12)

    def big(layer):
        _centered_val_arrow(layer, 130, 54, ti, "archivo-black", 58, c, arrow_len=32, gap=8, max_w=210)
    cv.glow(big, blur=7, times=2)
    _centered_val_arrow(cv, 130, 54, ti, "archivo-black", 58, c, arrow_len=32, gap=8, max_w=210)
    cv.text((130, 96), ti.delta5, "poppins-bold", 13, "#ffffff", tracking=1, max_w=200, stroke=1.2, stroke_fill="#12052b")
    cv.text((130, 133), ti.info, "poppins-medium", 11, "#ffe9ff", max_w=230, stroke=1.2, stroke_fill="#12052b")


# ----------------------------------------------------------------------------------------------
# 4. Solo número (sin caja: fondo transparente con contorno)
# ----------------------------------------------------------------------------------------------
def draw_solo(cv, ti):
    c = pal(ti, "#b9ffe8", "#ffb26b", "#fff0a0", "#ff6b6b", "#ff9a7a", "#c3cad1")
    o = 3.2
    _centered_val_arrow_outlined(cv, 130, 52, ti, "poppins-light", 86, c, o)
    cv.text((130, 100), ti.delta5, "poppins-medium", 15, "#ffffff", max_w=200, stroke=2.2, stroke_fill="#000000")
    cv.text((130, 124), ti.info, "poppins", 12, "#e8edf2", max_w=230, stroke=2.2, stroke_fill="#000000")


def _centered_val_arrow_outlined(cv, cx, cy, ti, font, size, fill, outline):
    arrow_len, gap = size * .42, 8
    has_arrow = ti.arrow in ("↗", "→", "↘", "⇈", "⇊")
    used = size
    for _ in range(40):
        w = cv.text_w(ti.value_text, font, used)
        extra = (arrow_len + gap) if has_arrow else 0
        if w + extra <= 230 or used < 8:
            break
        used *= .92
        arrow_len = used * .42
    w = cv.text_w(ti.value_text, font, used)
    extra = (arrow_len + gap) if has_arrow else 0
    x0 = cx - (w + extra) / 2
    cv.text((x0 + w / 2, cy), ti.value_text, font, used, fill, stroke=outline, stroke_fill="#000000")
    if has_arrow:
        ax, ay = x0 + w + gap + arrow_len / 2, cy + used * .08
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            cv.arrow(ax + dx * outline * .8, ay + dy * outline * .8, arrow_len, ti.arrow, "#000000", width=arrow_len * .2)
        cv.arrow(ax, ay, arrow_len, ti.arrow, fill, width=arrow_len * .2)


# ----------------------------------------------------------------------------------------------
# 5. Velocímetro
# ----------------------------------------------------------------------------------------------
def _dial_arc(cv, cx, cy, r, width, a_from, a_to, colors_for):
    """Zonas de color sobre un semicírculo (180 a 0 grados)."""
    for lo, hi, key in gauge_segments():
        cv.arc((cx - r, cy - r, cx + r, cy + r), 180 + a_from + (a_to - a_from) * lo, 180 + a_from + (a_to - a_from) * hi, colors_for(key), width)


def _needle(cv, cx, cy, length, frac, a_from, a_to, fill, width):
    ang = math.radians(180 - (a_from + (a_to - a_from) * frac))
    tip = (cx + length * math.cos(ang), cy - length * math.sin(ang))
    cv.line([(cx, cy), tip], fill, width)
    cv.circle(cx, cy, width * 1.6, fill=fill)


def draw_velocimetro(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#12161b", r=16)
    zones = {"very_low": "#c1121f", "low": "#f77f00", "ok": "#2a9d8f", "high": "#e9c46a", "very_high": "#e76f51"}
    _dial_arc(cv, 130, 100, 78, 15, 0, 180, lambda key: zones[key] if ti.live or True else GREY)
    # marcas
    for i in range(0, 11):
        a = math.radians(180 - i * 18)
        cv.line([(130 + 62 * math.cos(a), 100 - 62 * math.sin(a)), (130 + 55 * math.cos(a), 100 - 55 * math.sin(a))], "#4b5560", 1.2, caps=False)
    if ti.value is not None and ti.live:
        _needle(cv, 130, 100, 62, gauge_fraction(ti.value), 0, 180, "#f4f4f4", 3.6)
    else:
        cv.circle(130, 100, 5, fill=GREY)
    _centered_val_arrow(cv, 118, 123, ti, "poppins-bold", 28, "#ffffff", arrow_len=17, gap=6, max_w=140, arrow_fill=ti.color)
    cv.text((196, 118), ti.delta5, "poppins-medium", 10, ti.color, anchor="mm", max_w=100)
    cv.text((130, 142), ti.info, "poppins", 9.5, "#9aa5b1", max_w=240)


# ----------------------------------------------------------------------------------------------
# 6. LCD de glucómetro
# ----------------------------------------------------------------------------------------------
def draw_lcd(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#3a3f44", r=16)
    cv.gradient((8, 8, 252, 142), "#bccaa6", "#a2b18b", r=10)
    ink = "#1d2614" if ti.live else "#5d6850"
    ghost = (38, 48, 28, 34)
    tag = {"very_low": "MUY BAJA", "low": "BAJA", "ok": "EN RANGO", "high": "ALTA", "very_high": "MUY ALTA"}.get(ti.zone, "SIN DATOS")
    cv.text((18, 22), tag, "mono-bold", 13, ink, anchor="lm")
    if ti.arrow:
        cv.arrow(232, 22, 14, ti.arrow, ink)
    # dígitos fantasma + valor
    digits = ti.value_text
    cv.text((236, 66), "8" * max(3, len(digits)), "mono-bold", 74, ghost, anchor="rm", max_w=200)
    cv.text((236, 66), digits, "mono-bold", 74, ink, anchor="rm", max_w=200)
    cv.text((18, 112), ti.unit, "mono-bold", 13, ink, anchor="lm")
    cv.text((236, 112), ti.delta5, "mono-bold", 13, ink, anchor="rm", max_w=140)
    cv.text((130, 130), ti.info, "mono", 11.5, ink, max_w=216)


# ----------------------------------------------------------------------------------------------
# 7. Semáforo
# ----------------------------------------------------------------------------------------------
def draw_semaforo(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#1d1f22", r=16)
    cv.rect((16, 14, 70, 136), fill="#0e0e0e", outline="#454a50", width=3, r=18)
    lamps = (("very_high", "high"), ("ok",), ("low", "very_low"))
    cols = ("#ffc233", "#2fd16b", "#ff3b3b")
    on = None
    for i, keys in enumerate(lamps):
        if ti.zone in keys and ti.live:
            on = i
    for i, (y, c) in enumerate(zip((38, 75, 112), cols)):
        if i == on:
            cv.glow(lambda layer, y=y, c=c: layer.circle(43, y, 14, fill=c), blur=6)
            cv.circle(43, y, 14, fill=c)
            cv.circle(40, y - 4, 4, fill=mix(c, "#ffffff", .5))
        else:
            cv.circle(43, y, 14, fill="#2a2a2a")
    # texto
    arrow_len = 22
    cx = 160
    w = cv.text_w(ti.value_text, "poppins-bold", 60)
    used = cv.text((86, 52), ti.value_text, "poppins-bold", 60, "#ffffff", anchor="lm", max_w=118 if ti.arrow else 160)
    w = cv.text_w(ti.value_text, "poppins-bold", used)
    if ti.arrow:
        cv.arrow(min(86 + w + 22, 238), 52, arrow_len, ti.arrow, ti.color)
    cv.text((86, 90), ti.delta5, "poppins-medium", 14, "#dfe3e7", anchor="lm", max_w=160)
    cv.text((86, 112), ti.info, "poppins", 11, "#aab2ba", anchor="lm", max_w=166)
    cv.text((86, 130), ZONE_WORD[ti.zone] if ti.zone in ZONE_WORD else "", "poppins-medium", 10.5, ti.color, anchor="lm", max_w=160)


# ----------------------------------------------------------------------------------------------
# 8. Vidrio esmerilado
# ----------------------------------------------------------------------------------------------
def draw_vidrio(cv, ti):
    c = pal(ti, "#5df2c3", "#ff9f43", "#ffe066", "#ff6b6b", "#ff8a65", "#cfd6dd")
    cv.shadow((10, 10, 250, 140), r=26, blur=9, dy=8, alpha=90)
    cv.gradient((10, 10, 250, 140), "#7c8cb8", "#4b5a86", r=26)
    cv.gradient((10, 10, 250, 75), "#ffffff30", "#ffffff08", r=26)
    cv.rect((10.5, 10.5, 249.5, 139.5), outline="#ffffff80", width=1.4, r=26)
    _centered_val_arrow(cv, 130, 56, ti, "poppins-light", 62, "#ffffff", arrow_len=30, gap=10, max_w=200, arrow_fill=c)
    cv.rect((70, 90, 190, 110), fill="#ffffff38", r=10)
    cv.circle(82, 100, 4.2, fill=c)
    cv.text((136, 100), ti.delta5 or ZONE_WORD.get(ti.zone, ""), "poppins-medium", 11.5, "#ffffff", max_w=100)
    cv.text((130, 126), ti.info, "poppins", 10.5, "#f3f6ff", max_w=200)


# ----------------------------------------------------------------------------------------------
# 9. Barra de vida 8 bits
# ----------------------------------------------------------------------------------------------
def _zone_color_for_value(v):
    from glucosa_logic import color_for
    return color_for(v)


def draw_vida8(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#1a1c2c", r=6)
    cv.rect((3, 3, 257, 147), outline="#f4f4f4", width=3, r=3)
    cv.rect((7, 7, 253, 143), outline="#f4f4f4", width=1, r=1)
    cv.text((18, 26), "GLU", "mono-bold", 16, "#f4f4f4", anchor="lm")
    cv.text((242, 26), ti.delta5, "mono-bold", 14, "#f4f4f4", anchor="rm", max_w=150)
    shadow_dx = 2
    size = 60
    for _ in range(20):
        w = cv.text_w(ti.value_text, "mono-bold", size)
        if w <= 130 or size < 14:
            break
        size *= .92
    cv.pixel_text((20 + shadow_dx, 66 + shadow_dx), ti.value_text, "mono-bold", size, "#000000", block=3, anchor="lm")
    wpx = cv.pixel_text((20, 66), ti.value_text, "mono-bold", size, ti.color, block=3, anchor="lm")
    if ti.arrow:
        cv.arrow(min(20 + wpx + 30, 236), 66, 34, ti.arrow, ti.color)
    # barra de segmentos
    n, x0, y0, bw, gap = 24, 18, 94, 7.4, 2.4
    frac = gauge_fraction(ti.value) if (ti.value is not None and ti.live) else 0
    fill = round(frac * n)
    cv.rect((x0 - 4, y0 - 4, x0 + n * (bw + gap) + 1.6, y0 + 22), fill="#0e1020", outline="#f4f4f4", width=2)
    for i in range(n):
        v = GAUGE_MIN + (i + .5) / n * (GAUGE_MAX - GAUGE_MIN)
        cv.rect((x0 + i * (bw + gap), y0, x0 + i * (bw + gap) + bw, y0 + 18), fill=_zone_color_for_value(v) if i < fill else "#333a55")
    cv.text((130, 130), ti.info, "mono-bold", 13, "#cfd3e6", max_w=230)


# ----------------------------------------------------------------------------------------------
# 10. Termómetro
# ----------------------------------------------------------------------------------------------
def draw_termometro(cv, ti):
    c = pal(ti, "#2a9d8f", "#f77f00", "#d4a017", "#d62828", "#e76f51")
    cv.rect((0, 0, 260, 150), fill="#f4f1ea", r=16)
    cv.rect((1.5, 1.5, 258.5, 148.5), outline="#cfc8b6", width=2, r=15)
    # tubo
    top, bot = 16, 112
    cv.rect((36, top, 56, bot), fill="#e4dfd3", outline="#3b3b3b", width=2, r=10)
    if ti.value is not None and ti.live:
        level = bot - 2 - (bot - top - 12) * gauge_fraction(ti.value)
    else:
        level = bot - 4
    cv.rect((39, level, 53, bot), fill=c, r=0)
    cv.circle(46, 122, 15, fill=c, outline="#3b3b3b", width=2)
    cv.rect((39, level, 53, bot + 2), fill=c)
    for v in (70, 100, 140, 180, 250):
        y = bot - 2 - (bot - top - 12) * gauge_fraction(v)
        cv.line([(60, y), (68, y)], "#3b3b3b", 1.2, caps=False)
    ink = "#2b2b2b"
    _centered_val_arrow(cv, 160, 52, ti, "crimson-bold", 58, ink, arrow_len=26, gap=8, max_w=150)
    cv.text((160, 88), ti.delta5, "crimson-bold", 17, "#555555", max_w=150)
    cv.text((160, 112), ti.info, "crimson", 14, "#666666", max_w=160)
    cv.text((160, 132), ZONE_WORD.get(ti.zone, ""), "crimson-italic", 14, c, max_w=150)


# ----------------------------------------------------------------------------------------------
# 11. Líquido
# ----------------------------------------------------------------------------------------------
def draw_liquido(cv, ti):
    c = pal(ti, "#33c9dc", "#ff8c42", "#f2c94c", "#ff4d4d", "#ff7a4d")
    cv.rect((0, 0, 260, 150), fill="#0d1b2a", r=16)
    cx, cy, r = 76, 75, 60
    cv.circle(cx, cy, r + 3, fill="#6b7f95")
    cv.circle(cx, cy, r, fill="#0d1b2a")
    frac = gauge_fraction(ti.value) if (ti.value is not None and ti.live) else 0.05
    level = (cy + r) - (2 * r) * frac
    liq = cv.sub()
    for dy, alpha in ((0, 255), (6, 130)):
        pts = [(cx - r - 2, 160)]
        for i in range(0, 41):
            x = cx - r - 2 + i * (2 * r + 4) / 40
            pts.append((x, level + dy + math.sin(i / 40 * 2 * math.pi * 2 + (0 if dy == 0 else 2)) * 3.2))
        pts.append((cx + r + 2, 160))
        layer = cv.sub()
        layer.poly(pts, (*[int(c.lstrip('#')[j:j + 2], 16) for j in (0, 2, 4)], alpha))
        liq.im.alpha_composite(layer.im)
    from PIL import Image as _I, ImageDraw as _D
    mask = _I.new("L", liq.im.size, 0)
    _D.Draw(mask).ellipse((cv.k(cx - r), cv.k(cy - r), cv.k(cx + r), cv.k(cy + r)), fill=255)
    alpha = liq.im.getchannel("A")
    from PIL import ImageChops
    liq.im.putalpha(ImageChops.multiply(alpha, mask))
    cv.paste_layer(liq)
    # textos a la derecha
    has = ti.arrow in ("↗", "→", "↘", "⇈", "⇊")
    used = cv.text((146, 54), ti.value_text, "poppins-bold", 46, "#ffffff", anchor="lm", max_w=(80 if has else 106))
    w = cv.text_w(ti.value_text, "poppins-bold", used)
    if has:
        cv.arrow(146 + w + 12, 54, 16, ti.arrow, ti.color if ti.live else GREY)
    cv.text((148, 88), ti.delta5, "poppins-medium", 13, c, anchor="lm", max_w=104)
    cv.text((148, 108), ti.info, "poppins", 9.5, "#a9b6c3", anchor="lm", max_w=106)
    cv.text((148, 126), ZONE_WORD.get(ti.zone, ""), "poppins-medium", 10, c, anchor="lm", max_w=100)


# ----------------------------------------------------------------------------------------------
# 12. Flecha primero
# ----------------------------------------------------------------------------------------------
def draw_flecha(cv, ti):
    c = pal(ti, "#41d6b0", "#ff8c42", "#f5d04c", "#ff4d4d", "#ff7a4d")
    cv.rect((0, 0, 260, 150), fill="#111417", r=16)
    if ti.arrow:
        cv.arrow(70, 70, 92, ti.arrow, c, width=18)
    else:
        cv.text((70, 70), "?", "poppins-bold", 80, GREY)
    used = cv.text((138, 52), ti.value_text, "poppins-bold", 52, "#ffffff", anchor="lm", max_w=112)
    cv.text((138, 86), ti.delta5, "poppins-medium", 14, "#dfe5ea", anchor="lm", max_w=114)
    cv.text((138, 106), ti.info, "poppins", 10.5, "#9aa5b0", anchor="lm", max_w=116)
    from glucosa_logic import trend_word
    word = trend_word(ti.arrow) or ZONE_WORD.get(ti.zone, "")
    cv.text((138, 126), word, "poppins-medium", 12, c, anchor="lm", max_w=114)


# ----------------------------------------------------------------------------------------------
# 13. Panel de aeropuerto (fichas)
# ----------------------------------------------------------------------------------------------
def draw_aeropuerto(cv, ti):
    c = pal(ti, "#f4f4f4", "#ff9a3c", "#ffd84d", "#ff5d5d", "#ff8a5d", "#9aa1a7")
    cv.rect((0, 0, 260, 150), fill="#0b0b0b", r=12)
    cv.rect((1.5, 1.5, 258.5, 148.5), outline="#333333", width=2, r=11)
    chars = list(ti.value_text)[:4]
    widths = [14 if ch in ".," else 52 for ch in chars]
    gap = 6
    total = sum(widths) + gap * (len(chars) - 1)
    x = 130 - total / 2
    for ch, w in zip(chars, widths):
        if w > 20:
            cv.rect((x, 20, x + w, 98), fill="#1f1f1f", r=7)
            cv.rect((x, 20, x + w, 59), fill="#272727", r=7)
            cv.rect((x, 56, x + w, 98), fill="#191919", r=7)
            cv.text((x + w / 2, 60), ch, "anton", 68, c, max_w=w - 6)
            cv.rect((x, 58.2, x + w, 60.2), fill="#000000")
        else:
            cv.text((x + w / 2, 80), ch, "anton", 60, c)
        x += w + gap
    if ti.arrow:
        cv.arrow(236, 38, 20, ti.arrow, c)
    cv.text((12, 112), ti.delta5, "poppins-medium", 13, "#e3e3e3", anchor="lm", max_w=130)
    cv.text((248, 112), ti.unit, "poppins-medium", 13, "#e3e3e3", anchor="rm")
    cv.text((130, 134), ti.info, "poppins", 10.5, "#9a9a9a", max_w=240)


# ----------------------------------------------------------------------------------------------
# 14. HUD de cabina
# ----------------------------------------------------------------------------------------------
def draw_hud(cv, ti):
    c = pal(ti, "#4de1ff", "#ffb347", "#ff9f5d", "#ff5d73", "#ff7a5d", "#9fb0bb")
    cv.rect((0, 0, 260, 150), fill="#071823", r=6)
    cv.rect((0.8, 0.8, 259.2, 149.2), outline=mix(c, "#071823", .62), width=1, r=6)
    for i in range(14):                                         # regla lateral
        y = 14 + i * 9
        cv.line([(14, y), (14 + (12 if i % 2 == 0 else 6), y)], mix(c, "#071823", .25), 1.2, caps=False)
    for (x, y, sx, sy) in ((6, 6, 1, 1), (254, 6, -1, 1), (6, 144, 1, -1), (254, 144, -1, -1)):   # corchetes
        cv.line([(x, y + 16 * sy), (x, y), (x + 16 * sx, y)], c, 2, caps=False)
    def big(layer):
        _centered_val_arrow(layer, 138, 58, ti, "poppins-light", 66, c, arrow_len=32, gap=8, max_w=190)
    cv.glow(big, blur=6)
    _centered_val_arrow(cv, 138, 58, ti, "poppins-light", 66, c, arrow_len=32, gap=8, max_w=190)
    cv.text((138, 102), ("GLU  " + (ti.delta5 or "")).strip(), "mono", 14, c, tracking=1, max_w=200)
    cv.text((138, 126), ti.info, "mono", 12, mix(c, "#071823", .25), max_w=200)


# ----------------------------------------------------------------------------------------------
# 15. Plano técnico
# ----------------------------------------------------------------------------------------------
def draw_plano(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#17468f", r=6)
    for x in range(0, 261, 20):
        cv.line([(x, 0), (x, 150)], (255, 255, 255, 36), 1, caps=False)
    for y in range(0, 151, 20):
        cv.line([(0, y), (260, y)], (255, 255, 255, 36), 1, caps=False)
    cv.rect((2, 2, 258, 148), outline="#ffffff", width=2, r=5)
    # cota superior
    cv.line([(24, 34), (236, 34)], "#ffffff", 1, caps=False)
    cv.poly([(24, 34), (32, 31), (32, 37)], "#ffffff")
    cv.poly([(236, 34), (228, 31), (228, 37)], "#ffffff")
    cv.rect((96, 27, 164, 41), fill="#17468f")
    cv.text((130, 34), f"NIVEL · {ti.unit}", "mono", 11, "#ffffff", max_w=66)
    _centered_val_arrow(cv, 130, 78, ti, "mono-bold", 62, "#ffffff", arrow_len=32, gap=8, max_w=210)
    cv.text((18, 124), ti.info, "mono", 11, "#ffffff", anchor="lm", max_w=130)
    cv.rect((150, 113, 246, 138), outline="#ffffff", width=1)
    cv.text((198, 125.5), ("GLU · " + ti.delta5).strip(" ·"), "mono", 10, "#ffffff", max_w=90)


# ----------------------------------------------------------------------------------------------
# 16. Amanecer
# ----------------------------------------------------------------------------------------------
def draw_amanecer(cv, ti):
    sky = {
        "ok": ("#1f6fa5", "#fff3c4"), "low": ("#3d1e6d", "#ff9a3c"), "very_low": ("#2b0f4f", "#e5446d"),
        "high": ("#ff7b2e", "#ffe27a"), "very_high": ("#d94a1f", "#ffb84d"),
    }.get(ti.zone, ("#4b5563", "#cbd5df"))
    cv.gradient((0, 0, 260, 150), sky[0], sky[1], r=20)
    cv.circle(244, 18, 34, fill=(255, 247, 214, 210))
    cv.glow(lambda layer: layer.circle(244, 18, 34, fill=(255, 247, 214, 200)), blur=10)
    shadow = "#00000066"
    _centered_val_arrow(cv, 120, 58, ti, "poppins-bold", 64, "#ffffff", arrow_len=32, gap=8, max_w=200)
    for txt, y, font, size, mw in ((ti.delta5, 102, "poppins-medium", 15, 200), (ti.info, 126, "poppins", 11.5, 220)):
        cv.text((120.8, y + 0.9), txt, font, size, (0, 0, 0, 95), max_w=mw)
        cv.text((120, y), txt, font, size, "#ffffff", max_w=mw)


# ----------------------------------------------------------------------------------------------
# 17. Alto contraste
# ----------------------------------------------------------------------------------------------
def draw_contraste(cv, ti):
    z = ti.zone
    if z in ("very_low", "low"):
        bg, fg, border, dash, tag = "#000000", "#ffe600", "#ffe600", False, "BAJA" if z == "low" else "MUY BAJA"
    elif z in ("high", "very_high"):
        bg, fg, border, dash, tag = "#ffffff", "#000000", "#000000", True, "ALTA" if z == "high" else "MUY ALTA"
    elif z == "ok":
        bg, fg, border, dash, tag = "#ffe600", "#000000", "#000000", False, "EN RANGO"
    else:
        bg, fg, border, dash, tag = "#d0d0d0", "#000000", "#000000", False, "SIN DATOS"
    cv.rect((0, 0, 260, 150), fill="#000000", r=10)
    cv.rect((5, 5, 255, 145), fill=bg, r=6)
    if dash:
        for i in range(0, 250, 14):
            cv.rect((5 + i, 5, 5 + i + 7, 10), fill="#000000")
            cv.rect((5 + i, 140, 5 + i + 7, 145), fill="#000000")
        for j in range(0, 140, 14):
            cv.rect((5, 5 + j, 10, 5 + j + 7), fill="#000000")
            cv.rect((250, 5 + j, 255, 5 + j + 7), fill="#000000")
    else:
        cv.rect((5, 5, 255, 145), outline=border, width=6, r=6)
    _centered_val_arrow(cv, 130, 56, ti, "archivo-black", 78, fg, arrow_len=36, gap=8, max_w=216)
    cv.text((130, 102), f"{ti.delta5}  {tag}".strip(), "poppins-bold", 15, fg, max_w=220)
    cv.text((130, 126), ti.info, "poppins-medium", 12, fg, max_w=220)


# ----------------------------------------------------------------------------------------------
# 18. Tinta electrónica
# ----------------------------------------------------------------------------------------------
def draw_tinta(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#ecebe5", r=4)
    cv.rect((1.5, 1.5, 258.5, 148.5), outline="#222222", width=3, r=3)
    sym = {"very_low": "▼▼ muy baja", "low": "▼ baja", "ok": "● en rango", "high": "▲ alta", "very_high": "▲▲ muy alta"}.get(ti.zone, "sin datos")
    cv.text((18, 24), "Glucosa", "crimson-italic", 16, "#222222", anchor="lm")
    # símbolos dibujados (la fuente no trae ▲ ▼ ●)
    x = 242
    has_mark = sym[0] in "●▲▼"
    label = sym.split(" ", 1)[1] if has_mark else sym
    mark = sym.split(" ", 1)[0] if has_mark else ""
    cv.text((x, 24), label, "crimson-italic", 16, "#222222", anchor="rm")
    tw = cv.text_w(label, "crimson-italic", 16)
    mx = x - tw - 12
    if mark.startswith("●"):
        cv.circle(mx, 24, 5, fill="#222222")
    elif mark.startswith("▲"):
        for i in range(len(mark)):
            cv.poly([(mx - 5 - i * 12, 29), (mx + 5 - i * 12, 29), (mx - i * 12, 19)], "#222222")
    elif mark.startswith("▼"):
        for i in range(len(mark)):
            cv.poly([(mx - 5 - i * 12, 19), (mx + 5 - i * 12, 19), (mx - i * 12, 29)], "#222222")
    _centered_val_arrow(cv, 130, 70, ti, "crimson-bold", 72, "#111111", arrow_len=34, gap=8, max_w=210)
    cv.line([(18, 106), (242, 106)], "#222222", 1.2, caps=False)
    cv.text((130, 120), f"{ti.unit} · {ti.delta5}".strip(" ·"), "crimson", 15, "#222222", max_w=220)
    cv.text((130, 138), ti.info, "crimson-italic", 13, "#333333", max_w=220)


# ----------------------------------------------------------------------------------------------
# 19. Neumórfico
# ----------------------------------------------------------------------------------------------
def draw_neumorfico(cv, ti):
    from PIL import ImageFilter as F
    c = pal(ti, "#2ecc9a", "#ff8a3d", "#f0c419", "#ff4d4d", "#ff7a4d", "#9aa4b1")
    base = "#e0e5ec"
    cv.rect((0, 0, 260, 150), fill=base, r=18)
    box = (26, 22, 234, 130)
    dark = cv.sub(); dark.rect(box, fill=(163, 177, 198, 120), r=26)
    dark.im = _shift(dark.im.filter(F.GaussianBlur(cv.k(7))), cv.k(6), cv.k(6))
    light = cv.sub(); light.rect(box, fill="#ffffff", r=26)
    light.im = _shift(light.im.filter(F.GaussianBlur(cv.k(7))), -cv.k(6), -cv.k(6))
    cv.im.alpha_composite(dark.im)
    cv.im.alpha_composite(light.im)
    cv.d = __import__("PIL.ImageDraw", fromlist=["x"]).Draw(cv.im)
    cv.rect(box, fill=base, r=26)
    cv.glow(lambda layer: layer.circle(46, 62, 6.5, fill=c), blur=4)
    cv.circle(46, 62, 6.5, fill=c)
    _centered_val_arrow(cv, 142, 62, ti, "poppins-bold", 46, "#3d4a5c", arrow_len=24, gap=6, max_w=160, arrow_fill=c)
    cv.text((142, 94), ti.delta5, "poppins-medium", 12, "#6b7a90", max_w=170)
    cv.text((130, 114), ti.info, "poppins", 10, "#7a889c", max_w=190)


def _shift(im, dx, dy):
    from PIL import Image as I, ImageChops
    out = I.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (round(dx), round(dy)))
    return out


# ----------------------------------------------------------------------------------------------
# 20. Ticker bursátil (tira angosta)
# ----------------------------------------------------------------------------------------------
def draw_ticker(cv, ti):
    c = pal(ti, "#26d07c", "#ff8c42", "#ffd23d", "#ff4d4d", "#ff7a4d")
    cv.rect((0, 0, 260, 84), fill="#0f1318", r=4)
    cv.rect((0, 0, 260, 4), fill=c)
    cv.rect((0, 80, 260, 84), fill=c)
    cv.text((12, 30), "GLU", "mono-bold", 17, "#e7e7e7", anchor="lm")
    used = cv.text((52, 32), ti.value_text, "poppins-bold", 30, c, anchor="lm", max_w=80 if ti.arrow else 100)
    w = cv.text_w(ti.value_text, "poppins-bold", used)
    if ti.arrow:
        cv.arrow(52 + w + 14, 32, 16, ti.arrow, c)
    cv.text((248, 30), ti.delta5, "mono-bold", 14, c, anchor="rm", max_w=100)
    cv.text((12, 60), f"{ti.unit} · {ti.info}", "mono", 12, "#9aa5b1", anchor="lm", max_w=236)


# ----------------------------------------------------------------------------------------------
# 21. Reloj AMOLED
# ----------------------------------------------------------------------------------------------
def draw_amoled(cv, ti):
    c = pal(ti, "#38e0b0", "#ff8c42", "#ffd23d", "#ff4d4d", "#ff7a4d")
    cx = cy = 75
    cv.circle(cx, cy, 74, fill="#000000", outline="#262626", width=2)
    cv.circle(cx, cy, 63, outline="#1e1e1e", width=8)
    if ti.value is not None and ti.live:
        frac = gauge_fraction(ti.value)
        # arco de progreso (desde arriba, sentido horario)
        cv.arc((cx - 63, cy - 63, cx + 63, cy + 63), -90, -90 + 360 * max(frac, 0.01), c, 8)
        a = math.radians(-90 + 360 * max(frac, 0.01))
        cv.circle(cx + 63 * math.cos(a), cy + 63 * math.sin(a), 4.6, fill="#ffffff")
    if ti.arrow:
        cv.arrow(cx, 33, 15, ti.arrow, c)
    cv.text((cx, 69), ti.value_text, "poppins-bold", 40, "#ffffff", max_w=92)
    cv.text((cx, 95), ti.delta5, "poppins-medium", 11, c, max_w=96)
    cv.text((cx, 112), ti.info, "poppins", 8.6, "#a0a6ad", max_w=96)


# ----------------------------------------------------------------------------------------------
# 22. Carita
# ----------------------------------------------------------------------------------------------
def draw_carita(cv, ti):
    z = ti.zone
    face_bg = {"ok": "#8fe3c6", "low": "#ffb26b", "very_low": "#ff8a7a", "high": "#ffe08a", "very_high": "#ffb199"}.get(z, "#d3d0dc")
    ink = "#3a2e5f"
    cv.rect((0, 0, 260, 150), fill="#fff3e6", r=30)
    cv.rect((2, 2, 258, 148), outline=ink, width=4, r=28)
    cx, cy, r = 56, 62, 36
    cv.circle(cx, cy, r, fill=face_bg, outline=ink, width=3.2)
    if z in ("low", "very_low"):                      # preocupada
        cv.circle(cx - 12, cy - 6, 3.8, fill=ink); cv.circle(cx + 12, cy - 6, 3.8, fill=ink)
        cv.line([(cx - 19, cy - 11), (cx - 7, cy - 16)], ink, 2.8); cv.line([(cx + 19, cy - 11), (cx + 7, cy - 16)], ink, 2.8)
        cv.arc((cx - 14, cy + 8, cx + 14, cy + 30), 200, 340, ink, 3.2)
    elif z in ("high", "very_high"):                  # incómoda
        cv.circle(cx - 12, cy - 6, 3.8, fill=ink); cv.circle(cx + 12, cy - 6, 3.8, fill=ink)
        cv.line([(cx - 13, cy + 16), (cx + 13, cy + 16)], ink, 3.2)
        cv.poly([(cx + 24, cy - 30), (cx + 30, cy - 20), (cx + 18, cy - 20)], "#6fb7ff")
    elif z == "ok":                                   # contenta
        cv.circle(cx - 12, cy - 6, 4, fill=ink); cv.circle(cx + 12, cy - 6, 4, fill=ink)
        cv.arc((cx - 17, cy - 2, cx + 17, cy + 22), 20, 160, ink, 3.2)
    else:                                             # sin datos
        cv.line([(cx - 16, cy - 6), (cx - 8, cy - 6)], ink, 3); cv.line([(cx + 8, cy - 6), (cx + 16, cy - 6)], ink, 3)
        cv.line([(cx - 11, cy + 14), (cx + 11, cy + 14)], ink, 3)
    used = cv.text((108, 52), ti.value_text, "poppins-bold", 52, ink, anchor="lm", max_w=100 if ti.arrow else 130)
    w = cv.text_w(ti.value_text, "poppins-bold", used)
    if ti.arrow:
        cv.arrow(min(108 + w + 16, 238), 52, 22, ti.arrow, "#6a5a9c")
    cv.text((108, 90), ti.delta5, "poppins-medium", 13, "#6a5a9c", anchor="lm", max_w=140)
    cv.text((130, 124), ti.info, "poppins", 10.5, "#6a5a9c", max_w=220)


# ----------------------------------------------------------------------------------------------
# 23. Vúmetro vintage
# ----------------------------------------------------------------------------------------------
def draw_vumetro(cv, ti):
    cv.rect((0, 0, 260, 150), fill="#6b4423", r=12)
    cv.rect((7, 7, 253, 143), fill="#f0e2bd", r=6)
    ink = "#3b2a1a"
    zones = {"very_low": "#b3261e", "low": "#d97a1d", "ok": "#3f7d4e", "high": "#c8a21b", "very_high": "#b3261e"}
    cx, cy = 130, 98
    _dial_arc(cv, cx, cy, 74, 7, 0, 180, lambda key: zones[key])
    for i in range(11):
        a = math.radians(180 - i * 18)
        r0, r1 = 80, (91 if i % 5 == 0 else 87)
        cv.line([(cx + r0 * math.cos(a), cy - r0 * math.sin(a)), (cx + r1 * math.cos(a), cy - r1 * math.sin(a))], ink, 2 if i % 5 == 0 else 1.2, caps=False)
    cv.text((cx, 52), "GLUCOSA", "crimson-italic", 15, ink)
    if ti.value is not None and ti.live:
        _needle(cv, cx, cy, 76, gauge_fraction(ti.value), 0, 180, "#2b1b10", 2.6)
    else:
        cv.circle(cx, cy, 4, fill="#2b1b10")
    cv.rect((84, 110, 176, 130), fill="#2b1b10", r=3)
    _centered_val_arrow(cv, 130, 120, ti, "mono-bold", 17, "#f0e2bd", arrow_len=10, gap=5, max_w=84)
    cv.text((16, 122), ti.delta5, "crimson-bold", 12, ink, anchor="lm", max_w=64)
    cv.text((244, 122), ti.info, "crimson", 11, ink, anchor="rm", max_w=62)


# ----------------------------------------------------------------------------------------------
# 24. Monitor cardíaco (línea de las últimas horas)
# ----------------------------------------------------------------------------------------------
def draw_ecg(cv, ti):
    c = pal(ti, "#4cff7a", "#ffa94d", "#ff9a5d", "#ff5d5d", "#ff7a5d")
    cv.rect((0, 0, 260, 150), fill="#050806", r=8)
    for x in range(0, 261, 20):
        cv.line([(x, 0), (x, 150)], "#12351c", .8, caps=False)
    for y in range(0, 151, 20):
        cv.line([(0, y), (260, y)], "#12351c", .8, caps=False)
    cv.rect((1.5, 1.5, 258.5, 148.5), outline="#1c4a2a", width=2, r=7)
    gx, gy, gw, gh = 10, 74, 240, 54
    pts = sparkline_points(list(ti.history), ti.now_ts, 3, gw, gh) if ti.live else []
    if pts:
        from glucosa_logic import split_segments
        for seg in split_segments(pts, 3, gw):
            line = [(gx + x, gy + y) for x, y in seg]
            if len(line) == 1:
                cv.circle(line[0][0], line[0][1], 2, fill=c)
            else:
                cv.glow(lambda layer, line=line: layer.line(line, c, 2.2), blur=3)
                cv.line(line, c, 2.2)
        lx, ly = gx + pts[-1][0], gy + pts[-1][1]
        cv.circle(lx, ly, 3.6, fill="#ffffff")
    else:
        cv.line([(gx, gy + gh / 2), (gx + gw, gy + gh / 2)], mix(c, "#050806", .55), 1.5, caps=False)
    cv.text((12, 18), f"GLU {ti.unit}", "mono-bold", 13, c, anchor="lm", max_w=120)
    if ti.arrow:
        cv.arrow(104, 18, 12, ti.arrow, c)
    cv.text((12, 38), ti.delta5, "mono", 12, mix(c, "#050806", .05), anchor="lm", max_w=120)
    cv.text((248, 36), ti.value_text, "mono-bold", 50, c, anchor="rm", max_w=120)
    cv.text((130, 140), ti.info, "mono", 11, mix(c, "#050806", .3), max_w=236)


# ----------------------------------------------------------------------------------------------
# Registro
# ----------------------------------------------------------------------------------------------
_LIST = [
    Theme("terminal", "Terminal de fósforo", "Pantalla CRT verde con líneas de barrido y texto tipo consola.", (260, 150), draw_terminal, 14),
    Theme("postit", "Post-it", "Nota adhesiva con letra a mano; cambia de color según el rango.", (260, 150), draw_postit, 3, "free"),
    Theme("synthwave", "Synthwave", "Neón de los 80: sol, horizonte con grilla y número con brillo.", (260, 150), draw_synthwave, 12),
    Theme("solo", "Solo número", "Sin caja: solo el número, fino y grande, con contorno para leerse sobre cualquier fondo.", (260, 140), draw_solo, 0, "free"),
    Theme("velocimetro", "Velocímetro", "Medio reloj con las zonas de color y una aguja que apunta a tu valor.", (260, 150), draw_velocimetro, 16),
    Theme("lcd", "LCD de glucómetro", "Pantalla gris-verdosa de equipo médico, con dígitos fantasma detrás.", (260, 150), draw_lcd, 16),
    Theme("semaforo", "Semáforo", "Tres luces: arriba alta, al medio en rango, abajo baja.", (260, 150), draw_semaforo, 16),
    Theme("vidrio", "Vidrio esmerilado", "Tarjeta de aspecto translúcido con borde de luz.", (260, 150), draw_vidrio, 26, "free"),
    Theme("vida8", "Barra de vida 8 bits", "Estilo videojuego: la barra se llena según tu glucosa, por tramos de color.", (260, 150), draw_vida8, 6),
    Theme("termometro", "Termómetro", "Un tubo vertical que se llena; el nivel y el color dependen del valor.", (260, 150), draw_termometro, 16),
    Theme("liquido", "Líquido", "Un círculo que se llena de líquido con una ola; sube y baja con la glucosa.", (260, 150), draw_liquido, 16),
    Theme("flecha", "Flecha primero", "La tendencia manda: flecha gigante y el número al lado.", (260, 150), draw_flecha, 16),
    Theme("aeropuerto", "Panel de aeropuerto", "Fichas mecánicas, como los tableros de salidas.", (260, 150), draw_aeropuerto, 12),
    Theme("hud", "HUD de cabina", "Líneas finas, esquinas con corchetes y regla lateral.", (260, 150), draw_hud, 6),
    Theme("plano", "Plano técnico", "Azul de blueprint con grilla, cotas y recuadro de rótulo.", (260, 150), draw_plano, 6),
    Theme("amanecer", "Amanecer", "El fondo es un cielo que cambia: sereno en rango, ocaso cálido si baja, sol fuerte si sube.", (260, 150), draw_amanecer, 20),
    Theme("contraste", "Alto contraste", "Para baja visión: bloques enormes, borde grueso y el estado también en texto y forma.", (260, 150), draw_contraste, 10),
    Theme("tinta", "Tinta electrónica", "Blanco y negro con símbolos (● ▲ ▼): se entiende aunque no distingas colores.", (260, 150), draw_tinta, 4),
    Theme("neumorfico", "Neumórfico", "Relieve suave de plástico, con un LED de estado.", (260, 150), draw_neumorfico, 18),
    Theme("ticker", "Ticker bursátil", "Una tira angosta como la de la bolsa: ideal para dejar al borde de la pantalla.", (260, 84), draw_ticker, 4),
    Theme("amoled", "Reloj AMOLED", "Círculo negro con un anillo de progreso, como la esfera de un reloj inteligente.", (150, 150), draw_amoled, 0, "ellipse"),
    Theme("carita", "Carita", "Una cara que cambia de ánimo según el rango; simpática para chicos.", (260, 150), draw_carita, 30),
    Theme("vumetro", "Vúmetro vintage", "Aguja de medidor analógico sobre papel crema, con marco de madera.", (260, 150), draw_vumetro, 12),
    Theme("ecg", "Monitor cardíaco", "Línea de las últimas horas estilo ECG, con el número arriba a la derecha.", (260, 150), draw_ecg, 8),
]

THEME_REGISTRY = {t.id: t for t in _LIST}
THEME_IDS = tuple(t.id for t in _LIST)
THEME_LABELS = {CLASSIC: "Clásica (la de siempre)", **{t.id: t.label for t in _LIST}}
CARATULA_NAMES = (CLASSIC,) + THEME_IDS


def theme_size(theme_id, scale=1.0):
    """Tamaño real de la ventana en píxeles para esa carátula."""
    t = THEME_REGISTRY[theme_id]
    return max(1, round(t.size[0] * BASE_SCALE * scale)), max(1, round(t.size[1] * BASE_SCALE * scale))


def render_theme(theme_id, ti, scale=1.0):
    """Dibuja la carátula. Devuelve una imagen RGB; el color clave (#010203) es lo transparente."""
    t = THEME_REGISTRY[theme_id]
    W, H = theme_size(theme_id, scale)
    R = W / t.size[0] * SUPERSAMPLE
    cv = Cv(t.size[0], t.size[1], R)
    t.draw(cv, ti)
    big = cv.im
    small = big.resize((W, H), Image.LANCZOS)
    if t.shape == "rect" and t.radius == 0:
        # sin esquinas: todo opaco (por si algún píxel quedó transparente)
        pass
    return flatten_on_key(small, KEY_RGB)
