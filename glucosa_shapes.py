"""Dibujo suavizado de las formas redonda y píldora (con Pillow).

Tkinter dibuja los óvalos sin suavizado y se ven escalonados. Acá se dibuja la forma
al cuádruple de tamaño y se reduce. El borde interior del aro queda suavizado de verdad.
El borde exterior sigue siendo "todo o nada" (la transparencia de Windows con tkinter no
admite grados intermedios), pero los píxeles del borde llevan el color del aro, así que
no queda un halo del color de transparencia.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

SUPERSAMPLE = 4


def _hex_to_rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _mask(width, height, kind, inset, scale):
    big = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(big)
    box = (inset * scale, inset * scale, (width - inset) * scale - 1, (height - inset) * scale - 1)
    if kind == "pildora":
        radius = (box[3] - box[1]) / 2
        draw.rounded_rectangle(box, radius=radius, fill=255)
    else:
        draw.ellipse(box, fill=255)
    return big.resize((width, height), Image.LANCZOS)


def render_shape(kind, width, height, bg, ring, ring_px, key, margin=1):
    """Devuelve una imagen RGB de la forma sobre el color de transparencia 'key'."""
    outer = _mask(width, height, kind, margin, SUPERSAMPLE)
    inner = _mask(width, height, kind, margin + max(ring_px, 1), SUPERSAMPLE)

    bg_img = Image.new("RGB", (width, height), _hex_to_rgb(bg))
    ring_img = Image.new("RGB", (width, height), _hex_to_rgb(ring))
    key_img = Image.new("RGB", (width, height), _hex_to_rgb(key))

    shape = Image.composite(bg_img, ring_img, inner)  # aro suavizado entre fondo y borde
    hard = outer.point(lambda a: 255 if a >= 128 else 0)  # la transparencia es todo o nada
    return Image.composite(shape, key_img, hard)


def render_gauge(size, bg, track, key, thickness, segments, margin=1, scale=SUPERSAMPLE):
    """Disco con un anillo de colores abierto abajo (270 grados).

    segments: [(desde, hasta, color_hex)] con fracciones de 0 a 1. El resto del anillo
    (y el borde) lleva el color 'track', así los píxeles del borde nunca se mezclan con el
    color de transparencia 'key'.
    """
    from glucosa_logic import GAUGE_START_DEG, GAUGE_SWEEP_DEG

    big = size * scale
    t = max(thickness, 2) * scale
    box = (margin * scale, margin * scale, big - margin * scale - 1, big - margin * scale - 1)

    img = Image.new("RGB", (big, big), _hex_to_rgb(track))
    draw = ImageDraw.Draw(img)
    draw.ellipse(box, fill=_hex_to_rgb(track))
    for start, end, color in segments:
        a0 = GAUGE_START_DEG + GAUGE_SWEEP_DEG * start
        a1 = GAUGE_START_DEG + GAUGE_SWEEP_DEG * end
        draw.arc(box, a0, a1, fill=_hex_to_rgb(color), width=t)
    inner = (box[0] + t, box[1] + t, box[2] - t, box[3] - t)
    draw.ellipse(inner, fill=_hex_to_rgb(bg))
    color_img = img.resize((size, size), Image.LANCZOS)

    outer = _mask(size, size, "redondo", margin, scale)
    hard = outer.point(lambda a: 255 if a >= 128 else 0)
    key_img = Image.new("RGB", (size, size), _hex_to_rgb(key))
    return Image.composite(color_img, key_img, hard)
