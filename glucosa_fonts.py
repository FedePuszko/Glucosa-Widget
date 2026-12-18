"""Búsqueda y carga de las tipografías libres que usan las carátulas.

Las fuentes viajan dentro del programa (carpeta 'fonts'). Si falta alguna, se usa una de
reemplazo (de Windows o la que trae Pillow) para que el valor se vea igual: las carátulas
nunca dependen de que una fuente exista.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache

from PIL import ImageFont

# nombre lógico -> archivo dentro de fonts/
FILES = {
    "poppins-light": "Poppins-Light.ttf",
    "poppins": "Poppins-Regular.ttf",
    "poppins-medium": "Poppins-Medium.ttf",
    "poppins-bold": "Poppins-Bold.ttf",
    "anton": "Anton-Regular.ttf",
    "archivo-black": "ArchivoBlack-Regular.ttf",
    "crimson": "CrimsonText-Regular.ttf",
    "crimson-bold": "CrimsonText-Bold.ttf",
    "crimson-italic": "CrimsonText-Italic.ttf",
    "mono": "AnonymousPro-Regular.ttf",
    "mono-bold": "AnonymousPro-Bold.ttf",
    "hand": "ComicRelief-Regular.ttf",
    "hand-bold": "ComicRelief-Bold.ttf",
}

# Fuentes de Windows (y de Linux, para probar) que sirven de reemplazo
FALLBACKS = (
    "segoeuib.ttf", "segoeui.ttf", "arialbd.ttf", "arial.ttf",
    "DejaVuSans-Bold.ttf", "DejaVuSans.ttf",
)


def fonts_dir():
    """Carpeta 'fonts' junto al programa (o dentro del .exe de PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "fonts")


def available():
    """Nombres lógicos cuyo archivo existe de verdad."""
    folder = fonts_dir()
    return [name for name, file in FILES.items() if os.path.isfile(os.path.join(folder, file))]


@lru_cache(maxsize=256)
def get_font(name, size):
    """Devuelve una fuente de Pillow del tamaño pedido (en píxeles). Nunca falla."""
    size = max(int(round(size)), 1)
    file = FILES.get(name)
    if file:
        path = os.path.join(fonts_dir(), file)
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    for fallback in FALLBACKS:
        try:
            return ImageFont.truetype(fallback, size)
        except Exception:
            continue
    return ImageFont.load_default()
