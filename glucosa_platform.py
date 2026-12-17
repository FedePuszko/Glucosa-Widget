"""Detalles de Windows y del sistema: DPI, instancia única, registro (log) y tiempos de espera."""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys

IS_WINDOWS = sys.platform == "win32"


def enable_dpi_awareness():
    """Evita que Windows estire (y desenfoque) la ventana en pantallas con escala 125 %, 150 %, etc."""
    if not IS_WINDOWS:
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # según el monitor principal (tamaño estable)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def acquire_single_instance(name="Local\\GlucosaWidget_SingleInstance"):
    """Devuelve un objeto que hay que mantener vivo, o None si ya hay otra copia abierta."""
    if not IS_WINDOWS:
        return object()
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, name)
    already_exists = kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS
    if not handle or already_exists:
        return None
    return handle


def virtual_screen_bounds(fallback_width, fallback_height):
    """(izquierda, arriba, ancho, alto) del escritorio completo, con todos los monitores."""
    if IS_WINDOWS:
        import ctypes

        metrics = ctypes.windll.user32.GetSystemMetrics
        left, top = metrics(76), metrics(77)    # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
        width, height = metrics(78), metrics(79)  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
        if width > 0 and height > 0:
            return left, top, width, height
    return 0, 0, fallback_width, fallback_height


def install_default_timeout(connect=10, read=20):
    """pylibrelinkup llama a requests sin límite de tiempo: si la red se cuelga, el hilo
    de consulta quedaría esperando para siempre. Se agrega un límite por defecto."""
    import requests

    original = requests.sessions.Session.request
    if getattr(original, "_glucosa_timeout", False):
        return

    def request_with_timeout(self, method, url, **kwargs):
        kwargs.setdefault("timeout", (connect, read))
        return original(self, method, url, **kwargs)

    request_with_timeout._glucosa_timeout = True
    requests.sessions.Session.request = request_with_timeout


def setup_logging(folder, version):
    """Registro rotativo en la carpeta de datos. Nunca incluye credenciales."""
    logger = logging.getLogger("glucosa")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    try:
        handler = logging.handlers.RotatingFileHandler(
            os.path.join(str(folder), "glucosa.log"),
            maxBytes=256 * 1024, backupCount=3, encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())
    logger.info("=== Glucosa Widget %s iniciado ===", version)
    return logger


def open_folder(path):
    if IS_WINDOWS:
        os.startfile(str(path))  # noqa: S606


def app_data_dir_open():
    from glucosa_settings import app_data_dir

    open_folder(app_data_dir())


def set_click_through(tk_window, enabled):
    """Hace que los clics atraviesen la ventana (modo juego). Solo Windows; en otros sistemas no hace nada."""
    if not IS_WINDOWS:
        return False
    import ctypes

    try:
        user32 = ctypes.windll.user32
        wid = tk_window.winfo_id()
        if not isinstance(wid, int):
            return False
        hwnd = user32.GetAncestor(wid, 2)  # GA_ROOT: la ventana de nivel superior
        GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT = -20, 0x00080000, 0x00000020
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enabled:
            style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        return True
    except Exception:
        return False
