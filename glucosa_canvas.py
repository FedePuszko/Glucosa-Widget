"""Herramientas de dibujo con Pillow para las carátulas.

Todo se dibuja en "unidades de diseño" (por ejemplo, una carátula de 260 x 150) y se
multiplica por un factor de escala. Las carátulas se dibujan a mayor tamaño y se reducen,
así los bordes y las letras salen suavizados.

Este módulo no sabe nada de glucosa: solo dibuja formas, texto y flechas.
"""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from glucosa_fonts import get_font

# Flecha de tendencia -> (ángulo en grados, cantidad de puntas). 0 = derecha, 90 = arriba.
ARROWS = {"↗": (45, 1), "→": (0, 1), "↘": (-45, 1), "⇈": (90, 2), "⇊": (-90, 2)}


def rgba(color, alpha=255):
    """'#rrggbb' o (r, g, b[, a]) -> (r, g, b, a)."""
    if color is None:
        return None
    if isinstance(color, str):
        c = color.lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
        a = int(c[6:8], 16) if len(c) == 8 else alpha
        return (r, g, b, a)
    if len(color) == 3:
        return (*color, alpha)
    return tuple(color)


def mix(c1, c2, t):
    """Mezcla dos colores (t=0 -> c1, t=1 -> c2). Devuelve '#rrggbb'."""
    a, b = rgba(c1), rgba(c2)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Cv:
    """Lienzo RGBA con coordenadas de diseño."""

    def __init__(self, w, h, R):
        self.w, self.h, self.R = w, h, R
        self.im = Image.new("RGBA", (max(1, round(w * R)), max(1, round(h * R))), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    # --- utilidades
    def k(self, v):
        return v * self.R

    def box(self, b):
        return tuple(self.k(v) for v in b)

    def _w(self, width):
        return max(1, round(self.k(width))) if width else 0

    def sub(self):
        """Capa vacía del mismo tamaño, para brillos y sombras."""
        layer = Cv(self.w, self.h, self.R)
        return layer

    def paste_layer(self, layer):
        self.im.alpha_composite(layer.im)
        self.d = ImageDraw.Draw(self.im)

    # --- mezcla con transparencia (ImageDraw sobre RGBA reemplaza píxeles, no los mezcla)
    def _dr(self, *colors):
        if any(c is not None and c[3] < 255 for c in colors):
            layer = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
            return ImageDraw.Draw(layer), layer
        return self.d, None

    def _commit(self, layer):
        if layer is not None:
            self.im.alpha_composite(layer)

    # --- formas
    def rect(self, b, fill=None, outline=None, width=0, r=0):
        f, o = rgba(fill), rgba(outline)
        d, layer = self._dr(f, o)
        kw = dict(fill=f, outline=o, width=self._w(width) if outline else 0)
        if r:
            d.rounded_rectangle(self.box(b), radius=self.k(r), **kw)
        else:
            d.rectangle(self.box(b), **kw)
        self._commit(layer)

    def ellipse(self, b, fill=None, outline=None, width=0):
        f, o = rgba(fill), rgba(outline)
        d, layer = self._dr(f, o)
        d.ellipse(self.box(b), fill=f, outline=o, width=self._w(width) if outline else 0)
        self._commit(layer)

    def circle(self, cx, cy, r, fill=None, outline=None, width=0):
        self.ellipse((cx - r, cy - r, cx + r, cy + r), fill, outline, width)

    def line(self, pts, fill, width=1, caps=True):
        f = rgba(fill)
        d, layer = self._dr(f)
        p = [(self.k(x), self.k(y)) for x, y in pts]
        wpx = self._w(width)
        d.line(p, fill=f, width=wpx, joint="curve")
        if caps:
            r = wpx / 2
            for x, y in (p[0], p[-1]):
                d.ellipse((x - r, y - r, x + r, y + r), fill=f)
        self._commit(layer)

    def poly(self, pts, fill):
        f = rgba(fill)
        d, layer = self._dr(f)
        d.polygon([(self.k(x), self.k(y)) for x, y in pts], fill=f)
        self._commit(layer)

    def arc(self, b, a0, a1, fill, width):
        f = rgba(fill)
        d, layer = self._dr(f)
        d.arc(self.box(b), a0, a1, fill=f, width=self._w(width))
        self._commit(layer)

    def gradient(self, b, c0, c1, r=0, horizontal=False):
        """Rectángulo con degradado entre dos colores (arriba -> abajo, o izquierda -> derecha)."""
        x0, y0, x1, y1 = (round(v) for v in self.box(b))
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        ramp = Image.linear_gradient("L")  # 256x256, negro arriba -> blanco abajo
        ramp = ramp.rotate(90, expand=True) if horizontal else ramp
        ramp = ramp.resize((w, h), Image.BILINEAR)
        img = Image.composite(Image.new("RGBA", (w, h), rgba(c1)), Image.new("RGBA", (w, h), rgba(c0)), ramp)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=self.k(r), fill=255)
        img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
        self.im.alpha_composite(img, (x0, y0))
        self.d = ImageDraw.Draw(self.im)

    def clip_layer(self, layer, mask_fn):
        """Pega 'layer' solo donde 'mask_fn(ImageDraw)' pinta (blanco). Sirve para recortar con formas."""
        mask = Image.new("L", layer.im.size, 0)
        mask_fn(ImageDraw.Draw(mask), self.k)
        layer.im.putalpha(ImageChops.multiply(layer.im.getchannel("A"), mask))
        self.paste_layer(layer)

    def shadow(self, b, r=0, blur=8, dx=0, dy=4, alpha=120, color="#000000"):
        layer = self.sub()
        layer.rect((b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy), fill=rgba(color, alpha), r=r)
        layer.im = layer.im.filter(ImageFilter.GaussianBlur(self.k(blur)))
        self.paste_layer(layer)

    def glow(self, draw_fn, blur=6, times=1):
        """Dibuja con 'draw_fn(capa)' y suma un resplandor difuminado debajo."""
        layer = self.sub()
        draw_fn(layer)
        layer.im = layer.im.filter(ImageFilter.GaussianBlur(self.k(blur)))
        for _ in range(times):
            self.im.alpha_composite(layer.im)
        self.d = ImageDraw.Draw(self.im)

    # --- texto
    def text(self, xy, t, font, size, fill, anchor="mm", max_w=None, stroke=0, stroke_fill=None, tracking=0):
        """Dibuja texto. Si 'max_w' (en unidades de diseño) no alcanza, achica la letra.
        Un ▲ o ▼ dentro del texto se dibuja como triángulo vectorial (las fuentes no lo traen).
        Devuelve el tamaño de letra usado (en unidades de diseño)."""
        t = str(t)
        if not t:
            return size
        if "▲" in t or "▼" in t:
            return self._text_con_triangulo(xy, t, font, size, fill, anchor, max_w, stroke, stroke_fill, tracking)
        px = self.k(size)
        f = get_font(font, px)
        if max_w:
            limit = self.k(max_w)
            guard = 0
            while self._len(f, t, tracking) > limit and px > 6 and guard < 40:
                px *= 0.92
                f = get_font(font, px)
                guard += 1
        x, y = self.k(xy[0]), self.k(xy[1])
        kw = {}
        if stroke:
            kw = dict(stroke_width=max(1, round(self.k(stroke))), stroke_fill=rgba(stroke_fill or "#000000"))
        d, layer = self._dr(rgba(fill))
        if tracking:
            self._tracked(d, x, y, t, f, fill, anchor, self.k(tracking))
        else:
            d.text((x, y), t, font=f, fill=rgba(fill), anchor=anchor, **kw)
        self._commit(layer)
        return px / self.R

    def _text_con_triangulo(self, xy, t, font, size, fill, anchor, max_w, stroke, stroke_fill, tracking):
        import re
        parts = [p for p in re.split("([▲▼])", t) if p != ""]
        px = self.k(size)
        guard = 0
        while True:
            f = get_font(font, px)
            tri_w, gap = px * 0.62, px * 0.32
            widths = [tri_w if p in "▲▼" else self._len(f, p, tracking) for p in parts]
            total = sum(widths) + gap * sum(1 for p in parts if p in "▲▼" and len(parts) > 1)
            if not max_w or total <= self.k(max_w) or px <= 6 or guard >= 40:
                break
            px *= 0.92
            guard += 1
        x = self.k(xy[0])
        if anchor[0] == "m":
            x -= total / 2
        elif anchor[0] == "r":
            x -= total
        l, tp, r, bt = f.getbbox("+8", anchor="l" + anchor[1])
        cy = self.k(xy[1]) + (tp + bt) / 2
        for p, w in zip(parts, widths):
            if p in "▲▼":
                def tri(x0, wd, hh):
                    if p == "▲":
                        pts = [(x0 + wd / 2, cy - hh / 2), (x0 + wd, cy + hh / 2), (x0, cy + hh / 2)]
                    else:
                        pts = [(x0, cy - hh / 2), (x0 + wd, cy - hh / 2), (x0 + wd / 2, cy + hh / 2)]
                    return [(a_ / self.R, b_ / self.R) for a_, b_ in pts]
                h = px * 0.5
                if stroke:
                    g = self.k(stroke) * 1.2
                    self.poly(tri(x - g, w + 2 * g, h + 2 * g), stroke_fill or "#000000")
                self.poly(tri(x, w, h), fill)
                x += w + gap
            else:
                self.text((x / self.R, self.k(xy[1]) / self.R), p, font, px / self.R, fill, anchor="l" + anchor[1],
                          stroke=stroke, stroke_fill=stroke_fill, tracking=tracking)
                x += w
        return px / self.R

    def _len(self, f, t, tracking):
        n = f.getlength(t)
        return n + self.k(tracking) * (len(t) - 1) if tracking else n

    def _tracked(self, d, x, y, t, f, fill, anchor, track):
        total = sum(f.getlength(ch) for ch in t) + track * (len(t) - 1)
        if anchor[0] == "m":
            x -= total / 2
        elif anchor[0] == "r":
            x -= total
        for ch in t:
            d.text((x, y), ch, font=f, fill=rgba(fill), anchor="l" + anchor[1])
            x += f.getlength(ch) + track

    def text_w(self, t, font, size):
        """Ancho del texto en unidades de diseño."""
        return get_font(font, self.k(size)).getlength(str(t)) / self.R

    def pixel_text(self, xy, t, font, size, fill, block=2, anchor="mm"):
        """Texto "pixelado" (estilo 8 bits): se dibuja chico, sin suavizado, y se agranda."""
        t = str(t)
        small = max(6, round(self.k(size) / block))
        f = get_font(font, small)
        l, tp, r, bt = f.getbbox(t, anchor="lt")
        w, h = max(1, r - l + 2), max(1, bt - tp + 2)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((1 - l, 1 - tp), t, font=f, fill=255, anchor="lt")
        mask = mask.point(lambda a: 255 if a >= 110 else 0)
        mask = mask.resize((w * round(block), h * round(block)), Image.NEAREST)
        x, y = self.k(xy[0]), self.k(xy[1])
        mw, mh = mask.size
        if anchor[0] == "m":
            x -= mw / 2
        elif anchor[0] == "r":
            x -= mw
        if anchor[1] == "m":
            y -= mh / 2
        elif anchor[1] == "b":
            y -= mh
        self.im.paste(Image.new("RGBA", mask.size, rgba(fill)), (round(x), round(y)), mask)
        return mw / self.R

    # --- flechas de tendencia
    def arrow(self, cx, cy, length, glyph, fill, width=None):
        spec = ARROWS.get(glyph or "")
        if not spec:
            return False
        ang, n = spec
        a = math.radians(ang)
        ux, uy = math.cos(a), -math.sin(a)  # dirección en pantalla (y hacia abajo)
        px, py = -uy, ux
        width = width or length * 0.17
        head = length * (0.46 if n == 1 else 0.36)
        tip = (cx + ux * length / 2, cy + uy * length / 2)
        tail = (cx - ux * length / 2, cy - uy * length / 2)
        if n == 1:
            end = (tip[0] - ux * head * 0.5, tip[1] - uy * head * 0.5)
            self.line([tail, end], fill, width)
            self.poly([
                tip,
                (tip[0] - ux * head + px * head * 0.62, tip[1] - uy * head + py * head * 0.62),
                (tip[0] - ux * head - px * head * 0.62, tip[1] - uy * head - py * head * 0.62),
            ], fill)
        else:
            # dos puntas abiertas (chevrones), una detrás de otra
            for off in (0.0, head * 1.05):
                t = (tip[0] - ux * off, tip[1] - uy * off)
                self.line([
                    (t[0] - ux * head + px * head * 0.95, t[1] - uy * head + py * head * 0.95),
                    t,
                    (t[0] - ux * head - px * head * 0.95, t[1] - uy * head - py * head * 0.95),
                ], fill, width)
        return True


def hard_mask(alpha, threshold=128):
    """Máscara de todo o nada (la transparencia de Windows con tkinter no admite grados intermedios)."""
    return alpha.point(lambda a: 255 if a >= threshold else 0)


def flatten_on_key(im_rgba, key_rgb):
    """RGBA -> RGB sobre el color de transparencia. Los píxeles del borde conservan su propio color
    (nunca se mezclan con el color clave), así no queda un halo."""
    mask = hard_mask(im_rgba.getchannel("A"))
    rgb = im_rgba.convert("RGB")
    # Un píxel VISIBLE que por casualidad fuera idéntico al color clave se volvería un agujero
    # transparente (pasa en fondos casi negros con grillas o brillos). Se corre un punto de azul.
    kr, kg, kb = key_rgb
    clash = Image.merge("RGB", [rgb.getchannel(0).point(lambda v: 255 if v == kr else 0),
                                rgb.getchannel(1).point(lambda v: 255 if v == kg else 0),
                                rgb.getchannel(2).point(lambda v: 255 if v == kb else 0)])
    r, g, b = clash.split()
    hit = ImageChops.multiply(ImageChops.multiply(r, g), b)
    shifted = rgb.copy()
    shifted.paste(Image.new("RGB", rgb.size, (kr, kg, min(255, kb + 1))), mask=hit)
    key = Image.new("RGB", im_rgba.size, key_rgb)
    return Image.composite(shifted, key, mask)


__all__ = ["Cv", "rgba", "mix", "ARROWS", "hard_mask", "flatten_on_key"]
