import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path

import pystray
from PIL import Image, ImageDraw, ImageFont
from pylibrelinkup import PyLibreLinkUp, APIUrl

POLL_SECONDS = 60
STALE_MINUTES = 10
VERY_LOW = 54
LOW = 70
HIGH = 180
VERY_HIGH = 250

COLORS = {
    "very_low": "#d62828",
    "low": "#f77f00",
    "ok": "#2a9d8f",
    "high": "#e9c46a",
    "very_high": "#e76f51",
    "stale": "#6c757d",
    "error": "#6c757d",
}

THEMES = {
    "dark": {"bg": "#1e1e1e", "info": "#adb5bd", "ring": "#3a3a3a"},
    "light": {"bg": "#f5f5f5", "info": "#495057", "ring": "#d0d0d0"},
}

SHAPES = ("cuadrado", "redondo")


def app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


def load_credentials():
    cfg = app_dir() / "config.json"
    if cfg.exists():
        data = json.loads(cfg.read_text(encoding="utf-8"))
        return data["email"], data["password"]
    return os.environ["LLU_EMAIL"], os.environ["LLU_PASSWORD"]


def trend_arrow(trend):
    if trend is None:
        return ""

    name = getattr(trend, "name", None)
    if name is None:
        name = str(trend)
    name = name.strip().upper()

    mapping = {
        "DOWN_FAST":   "⇊",
        "DOWN_SLOW":   "↘",
        "DOWN_MEDIUM": "↓",
        "STABLE":      "→",
        "FLAT":        "→",
        "UP_SLOW":     "↗",
        "UP_MEDIUM":   "↑",
        "UP_FAST":     "⇈",
        "UNKNOWN":     "",
        "NONE":        "",
    }
    return mapping.get(name, "")


def minutes_since(ts):
    try:
        now = datetime.now(ts.tzinfo) if ts.tzinfo else datetime.now()
        return (now - ts).total_seconds() / 60
    except Exception:
        return 0


def color_for(value):
    if value < VERY_LOW:
        return COLORS["very_low"]
    if value < LOW:
        return COLORS["low"]
    if value <= HIGH:
        return COLORS["ok"]
    if value <= VERY_HIGH:
        return COLORS["high"]
    return COLORS["very_high"]


def make_icon_image(value, color):
    size = 64
    img = Image.new("RGBA", (size, size), color)
    draw = ImageDraw.Draw(img)
    text = "--" if value is None else str(value)
    font_size = 44 if len(text) <= 2 else 34
    try:
        font = ImageFont.truetype("segoeuib.ttf", font_size)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    text_color = "black" if color == COLORS["high"] else "white"
    draw.text(
        ((size - w) / 2 - bbox[0], (size - h) / 2 - bbox[1]),
        text, font=font, fill=text_color,
    )
    return img


def valor_hace(history, minutos, ahora_ts):
    """Devuelve el valor de la lectura más cercana a 'hace N minutos'."""
    if ahora_ts is None or not history:
        return None
    objetivo = ahora_ts - timedelta(minutes=minutos)
    mejor = min(history, key=lambda item: abs((item[0] - objetivo).total_seconds()))
    if abs((mejor[0] - objetivo).total_seconds()) / 60 <= 2:
        return mejor[1]
    return None


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.value = None
        self.prev_value = None
        self.value_5min_ago = None
        self.arrow = ""
        self.timestamp = None
        self.error = None
        self.history = []   # [(ts, value), ...]


def fetch_loop(state):
    email, password = load_credentials()
    client = None
    patient = None

    while True:
        try:
            if client is None:
                client = PyLibreLinkUp(email=email, password=password, api_url=APIUrl.LA)
                client.authenticate()
                patient = client.get_patients()[0]

            latest_reading = client.latest(patient_identifier=patient)
            current_val = int(latest_reading.value)
            raw_trend = getattr(latest_reading, "trend", None)

            with state.lock:
                if state.value is not None:
                    state.prev_value = state.value
                state.value = current_val
                state.arrow = trend_arrow(raw_trend)
                state.timestamp = getattr(latest_reading, "timestamp", None)
                state.error = None

                # Historial de lecturas para el delta de 5 min
                if state.timestamp is not None:
                    if not state.history or state.history[-1][0] != state.timestamp:
                        state.history.append((state.timestamp, current_val))
                    # Mantener solo las últimas 2 horas
                    cutoff = state.timestamp - timedelta(hours=2)
                    state.history = [h for h in state.history if h[0] >= cutoff]

                state.value_5min_ago = valor_hace(state.history, 5, state.timestamp)

        except Exception as exc:
            client = None
            with state.lock:
                state.error = str(exc)[:80]

        time.sleep(POLL_SECONDS)


class Widget:
    def __init__(self, state):
        self.state = state
        self.actions = queue.Queue()
        self.visible = True
        self.last_tray = None
        self.theme = "dark"
        self.shape = "cuadrado"
        self.show_delta5 = False  # opción apagada al iniciar

        self.root = tk.Tk()
        self.root.title("Glucemia")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.95)

        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.pos_x = sw - 190 - 40
        self.pos_y = sh - 120 - 100

        self._build_ui()

        self.tray = pystray.Icon(
            "glucosa",
            make_icon_image(None, COLORS["stale"]),
            "Glucemia: conectando...",
            menu=pystray.Menu(
                pystray.MenuItem("Mostrar / ocultar", self._tray_toggle, default=True),
                pystray.MenuItem(
                    "Mostrar cambio 5 min",
                    self._tray_delta5,
                    checked=lambda item: self.show_delta5,
                ),
                pystray.MenuItem("Forma: cuadrado", lambda i, it: self.actions.put(("shape", "cuadrado"))),
                pystray.MenuItem("Forma: redondo", lambda i, it: self.actions.put(("shape", "redondo"))),
                pystray.MenuItem("Tema claro/oscuro", self._tray_theme),
                pystray.MenuItem("Salir", self._tray_quit),
            ),
        )
        self.tray.run_detached()

        self.root.after(200, self._process_actions)
        self.refresh()

    # ---------- CONSTRUCCIÓN DE LA UI ----------
    def _build_ui(self):
        for child in self.root.winfo_children():
            child.destroy()

        bg = THEMES[self.theme]["bg"]
        ring = THEMES[self.theme]["ring"]
        info_fg = THEMES[self.theme]["info"]

        try:
            self.root.wm_attributes("-transparentcolor", "")
        except Exception:
            pass

        if self.shape == "cuadrado":
            W = 190
            H = 120 if self.show_delta5 else 100
            self.root.geometry(f"{W}x{H}+{self.pos_x}+{self.pos_y}")
            self.root.configure(bg=bg)

            self.top_frame = tk.Frame(self.root, bg=bg)
            self.top_frame.pack(expand=True, pady=(6, 0))

            self.value_lbl = tk.Label(
                self.top_frame, text="--", font=("Segoe UI", 32, "bold"),
                fg=COLORS["stale"], bg=bg,
            )
            self.value_lbl.pack(side=tk.LEFT, padx=(0, 4))

            self.arrow_lbl = tk.Label(
                self.top_frame, text="", font=("Segoe UI Symbol", 20, "bold"),
                fg=COLORS["stale"], bg=bg,
            )
            self.arrow_lbl.pack(side=tk.LEFT, anchor=tk.S, pady=(0, 4))

            # Línea de delta de 5 min (solo si la opción está activada)
            self.delta5_lbl = None
            if self.show_delta5:
                self.delta5_lbl = tk.Label(
                    self.root, text="", font=("Segoe UI", 10, "bold"),
                    fg=info_fg, bg=bg,
                )
                self.delta5_lbl.pack(pady=(0, 2))

            self.info_lbl = tk.Label(
                self.root, text="conectando...", font=("Segoe UI", 9),
                fg=info_fg, bg=bg,
            )
            self.info_lbl.pack(pady=(0, 6))

            widgets = [
                self.root, self.top_frame, self.value_lbl, self.arrow_lbl,
                self.info_lbl,
            ]
            if self.delta5_lbl is not None:
                widgets.append(self.delta5_lbl)

        else:  # redondo
            D = 160
            self.root.geometry(f"{D}x{D}+{self.pos_x}+{self.pos_y}")

            TRANSPARENT_KEY = "#010203"
            self.root.configure(bg=TRANSPARENT_KEY)
            try:
                self.root.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
            except Exception:
                pass

            self.canvas = tk.Canvas(
                self.root, width=D, height=D, bg=TRANSPARENT_KEY, highlightthickness=0,
            )
            self.canvas.pack(fill="both", expand=True)

            self.circle = self.canvas.create_oval(
                4, 4, D - 4, D - 4,
                fill=bg, outline=ring, width=2,
            )
            cx = cy = D // 2

            self.value_id = self.canvas.create_text(
                cx, cy - 22, text="--", fill=COLORS["stale"],
                font=("Segoe UI", 24, "bold"),
            )
            self.arrow_id = self.canvas.create_text(
                cx, cy + 2, text="", fill=COLORS["stale"],
                font=("Segoe UI Symbol", 13, "bold"),
            )
            self.delta5_id = self.canvas.create_text(
                cx, cy + 22, text="", fill=info_fg,
                font=("Segoe UI", 9, "bold"),
            )
            info_y = cy + 42 if self.show_delta5 else cy + 30
            self.info_id = self.canvas.create_text(
                cx, info_y, text="", fill=info_fg,
                font=("Segoe UI", 7),
            )

            widgets = [self.canvas]

        for w in widgets:
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._drag)
            w.bind("<Button-3>", lambda e: self.hide())

    # ---------- TRAY / ACCIONES ----------
    def _tray_toggle(self, icon, item):
        self.actions.put("toggle")

    def _tray_delta5(self, icon, item):
        self.actions.put("delta5")

    def _tray_theme(self, icon, item):
        self.actions.put("theme")

    def _tray_quit(self, icon, item):
        self.actions.put("quit")

    def _process_actions(self):
        try:
            while True:
                action = self.actions.get_nowait()
                if isinstance(action, tuple) and action[0] == "shape":
                    self._set_shape(action[1])
                elif action == "toggle":
                    self.toggle()
                elif action == "delta5":
                    self._toggle_delta5()
                elif action == "theme":
                    self._toggle_theme()
                elif action == "quit":
                    self.quit()
                    return
        except queue.Empty:
            pass
        self.root.after(200, self._process_actions)

    def _set_shape(self, shape):
        if shape == self.shape:
            return
        self.shape = shape
        self._build_ui()
        self.refresh()

    def _toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self._build_ui()
        self.refresh()

    def _toggle_delta5(self):
        self.show_delta5 = not self.show_delta5
        self._build_ui()
        self.refresh()
        try:
            self.tray.update_menu()  # actualiza la tilde del menú
        except Exception:
            pass

    # ---------- VISIBILIDAD ----------
    def hide(self):
        self.root.withdraw()
        self.visible = False

    def show(self):
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.visible = True

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()

    def quit(self):
        self.tray.stop()
        try:
            self.root.destroy()
        except Exception:
            pass

    # ---------- DRAG ----------
    def _start_drag(self, event):
        self._dx, self._dy = event.x, event.y

    def _drag(self, event):
        x = self.root.winfo_x() + event.x - self._dx
        y = self.root.winfo_y() + event.y - self._dy
        self.pos_x, self.pos_y = x, y
        self.root.geometry(f"+{x}+{y}")

    # ---------- TRAY ICON ----------
    def update_tray(self, value, color, title):
        key = (value, color, title)
        if key != self.last_tray:
            self.tray.icon = make_icon_image(value, color)
            self.tray.title = title
            self.last_tray = key

    # ---------- REFRESH ----------
    def refresh(self):
        if getattr(self, "_refresh_job", None) is not None:
            try:
                self.root.after_cancel(self._refresh_job)
            except Exception:
                pass
            self._refresh_job = None

        with self.state.lock:
            value = self.state.value
            prev_value = self.state.prev_value
            value_5min_ago = self.state.value_5min_ago
            arrow = self.state.arrow
            ts = self.state.timestamp
            error = self.state.error

        if value is None:
            color = COLORS["error"]
            info_text = error or "conectando..."
            delta5_text = ""
            title = "Glucemia: sin datos"
        else:
            age = minutes_since(ts) if ts else 0
            stale = age > STALE_MINUTES
            color = COLORS["stale"] if stale else color_for(value)

            # Delta de 1 min (el que ya tenías)
            if error:
                info_text = "sin conexión"
            else:
                diff_str = ""
                if prev_value is not None:
                    diff = value - prev_value
                    if diff > 0:
                        diff_str = f" (+{diff})"
                    elif diff < 0:
                        diff_str = f" ({diff})"
                    else:
                        diff_str = " (=)"
                if self.shape == "redondo":
                    info_text = f"{int(age)}m{diff_str}"
                else:
                    info_text = f"hace {int(age)} min{diff_str}"

            # Delta de 5 min (se calcula siempre, se muestra solo si está activado)
            delta5_text = ""
            if value_5min_ago is not None:
                d5 = value - value_5min_ago
                if d5 > 0:
                    delta5_text = f"+{d5} (5 min)"
                elif d5 < 0:
                    delta5_text = f"{d5} (5 min)"
                else:
                    delta5_text = "= (5 min)"

            title = f"Glucemia: {value} mg/dL {arrow}".strip()

        delta5_color = color if value is not None else COLORS["error"]

        if self.shape == "cuadrado":
            self.value_lbl.config(text="--" if value is None else str(value), fg=color)
            self.arrow_lbl.config(text=arrow, fg=color)
            if self.delta5_lbl is not None:
                self.delta5_lbl.config(text=delta5_text, fg=delta5_color)
            self.info_lbl.config(text=info_text)
        else:
            self.canvas.itemconfig(self.value_id, text="--" if value is None else str(value), fill=color)
            self.canvas.itemconfig(self.arrow_id, text=arrow, fill=color)
            self.canvas.itemconfig(
                self.delta5_id,
                text=delta5_text if self.show_delta5 else "",
                fill=delta5_color,
            )
            self.canvas.itemconfig(self.info_id, text=info_text)

        self.update_tray(value, color, title)
        self._refresh_job = self.root.after(5000, self.refresh)

    def run(self):
        self.root.mainloop()


def main():
    state = State()
    threading.Thread(target=fetch_loop, args=(state,), daemon=True).start()
    Widget(state).run()


if __name__ == "__main__":
    main()