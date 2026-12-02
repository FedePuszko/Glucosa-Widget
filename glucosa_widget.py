import queue
import threading
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox

import keyring
import pystray
from PIL import Image, ImageDraw, ImageFont
from pylibrelinkup import PyLibreLinkUp, APIUrl

POLL_SECONDS = 60
CREDENTIAL_RETRY_SECONDS = 300  # espera tras un error de credenciales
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

# Identificador del servicio en el Administrador de credenciales de Windows
KEYRING_SERVICE = "WidgetGlucemiaLibreLinkUp"


# ---------- CREDENCIALES ----------
def cargar_credenciales():
    try:
        email = keyring.get_password(KEYRING_SERVICE, "email")
        password = keyring.get_password(KEYRING_SERVICE, "password")
        return email, password
    except Exception:
        return None, None


def guardar_credenciales(email, password):
    """Devuelve True si se pudo guardar en Windows, False si no."""
    try:
        keyring.set_password(KEYRING_SERVICE, "email", email)
        keyring.set_password(KEYRING_SERVICE, "password", password)
        return True
    except Exception:
        return False


def borrar_credenciales():
    # Cada entrada por separado: si falla una, la otra se borra igual
    for clave in ("email", "password"):
        try:
            keyring.delete_password(KEYRING_SERVICE, clave)
        except Exception:
            pass


def es_error_de_credenciales(exc):
    """True solo si el error indica email/clave incorrectos.
    Otros errores (sin internet, límite de intentos 430, etc.) NO cuentan."""
    texto = str(exc).lower()
    return (
        "invalid login" in texto
        or "invalid credentials" in texto
        or type(exc).__name__ == "AuthenticationError"
    )


def conectar(email, password):
    client = PyLibreLinkUp(email=email, password=password, api_url=APIUrl.LA)
    client.authenticate()
    patients = client.get_patients()
    if not patients:
        raise RuntimeError("La cuenta no tiene ningún paciente vinculado")
    return client, patients[0]


def validar_credenciales(email, password):
    """Devuelve (estado, mensaje, client, patient).
    estado: 'ok' | 'invalid' (credenciales mal) | 'error' (otro problema)."""
    try:
        client, patient = conectar(email, password)
        return "ok", "", client, patient
    except Exception as exc:
        estado = "invalid" if es_error_de_credenciales(exc) else "error"
        return estado, str(exc)[:150], None, None


# ---------- VENTANA DE LOGIN ----------
class LoginWindow:
    """Pide email y contraseña. Al cerrarse, 'result' queda en None si se
    cancela, o (email, password, client, patient) si el login fue válido."""

    def __init__(self):
        self.result = None
        self._resultado = None

        self.root = tk.Tk()
        self.root.title("Configuración inicial - Glucemia")
        self.root.geometry("340x290")
        self.root.resizable(False, False)

        bg = THEMES["dark"]["bg"]
        fg = "#e0e0e0"
        self.root.configure(bg=bg)

        tk.Label(
            self.root, text="Ingresá tus datos de LibreLinkUp",
            font=("Segoe UI", 11, "bold"), bg=bg, fg=fg,
        ).pack(pady=(16, 10))

        tk.Label(self.root, text="Email:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(anchor="w", padx=30)
        self.email_entry = tk.Entry(self.root, width=36)
        self.email_entry.pack(padx=30, pady=(2, 8))

        tk.Label(self.root, text="Contraseña:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(anchor="w", padx=30)
        self.pass_entry = tk.Entry(self.root, width=36, show="*")
        self.pass_entry.pack(padx=30, pady=(2, 8))

        self.status_lbl = tk.Label(
            self.root, text="", bg=bg, fg="#f77f00",
            font=("Segoe UI", 8), wraplength=290, height=3, justify="center",
        )
        self.status_lbl.pack(pady=(0, 6))

        self.btn = tk.Button(
            self.root, text="Ingresar", command=self._intentar_login,
            font=("Segoe UI", 10, "bold"), bg="#2a9d8f", fg="white",
            activebackground="#21867a", bd=0, padx=20, pady=6,
        )
        self.btn.pack(pady=(0, 10))

        self.root.bind("<Return>", lambda e: self._intentar_login())
        self.email_entry.focus_set()
        self.root.mainloop()

    def _intentar_login(self):
        if str(self.btn["state"]) == "disabled":
            return  # ya hay una verificación en curso

        email = self.email_entry.get().strip()
        password = self.pass_entry.get()  # sin strip: la clave puede tener espacios

        if not email or not password:
            self.status_lbl.config(text="Completá todos los campos", fg="#f77f00")
            return

        self.status_lbl.config(text="Verificando credenciales...", fg="#adb5bd")
        self.btn.config(state="disabled")
        self._resultado = None

        # La validación corre en un hilo aparte; la ventana la consulta con
        # after() para que todo lo de tkinter ocurra en el hilo principal.
        def worker():
            self._resultado = (email, password) + validar_credenciales(email, password)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(150, self._revisar_resultado)

    def _revisar_resultado(self):
        if self._resultado is None:
            self.root.after(150, self._revisar_resultado)
            return

        email, password, estado, msg, client, patient = self._resultado
        self.btn.config(state="normal")

        if estado == "ok":
            if not guardar_credenciales(email, password):
                messagebox.showwarning(
                    "No se pudo guardar",
                    "No se pudieron guardar las credenciales en Windows.\n"
                    "Se usarán solo en esta sesión.",
                    parent=self.root,
                )
            self.result = (email, password, client, patient)
            self.root.destroy()
        elif estado == "invalid":
            self.status_lbl.config(text="Email o contraseña incorrectos.", fg="#d62828")
        else:
            self.status_lbl.config(text=f"No se pudo verificar: {msg}", fg="#f77f00")


# ---------- RESTO DE LA APP ----------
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
        self.stop = threading.Event()  # para frenar el hilo de consulta
        self.value = None
        self.prev_value = None
        self.value_5min_ago = None
        self.arrow = ""
        self.timestamp = None
        self.error = None
        self.history = []   # [(ts, value), ...]


def fetch_loop(state, email, password, client=None, patient=None):
    while not state.stop.is_set():
        espera = POLL_SECONDS
        try:
            if client is None:
                client, patient = conectar(email, password)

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
                if es_error_de_credenciales(exc):
                    # No insistir cada minuto con una clave incorrecta
                    state.error = "Credenciales inválidas"
                    espera = CREDENTIAL_RETRY_SECONDS
                else:
                    state.error = str(exc)[:80]

        state.stop.wait(espera)


class Widget:
    def __init__(self, state):
        self.state = state
        self.actions = queue.Queue()
        self.visible = True
        self.last_tray = None
        self.theme = "dark"
        self.shape = "cuadrado"
        self.show_delta5 = False  # opción apagada al iniciar
        self.logout = False       # True si se pidió cambiar credenciales
        self._refresh_job = None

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
                pystray.MenuItem("Cambiar credenciales", self._tray_logout),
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

    def _tray_logout(self, icon, item):
        self.actions.put("logout")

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
                elif action == "logout":
                    borrar_credenciales()
                    self.logout = True
                    self.quit()
                    return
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
        self.state.stop.set()  # frena el hilo de consulta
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
        if self._refresh_job is not None:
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

            # Delta de 1 min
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
        return self.logout


def arrancar_widget(email, password, client=None, patient=None):
    """Corre el widget. Devuelve True si se pidió cambiar credenciales."""
    state = State()
    threading.Thread(
        target=fetch_loop, args=(state, email, password, client, patient), daemon=True
    ).start()
    return Widget(state).run()


def main():
    while True:
        email, password = cargar_credenciales()
        client = patient = None

        if not email or not password:
            # No hay credenciales guardadas: pedirlas con la ventana de login
            login = LoginWindow()
            if not login.result:
                return  # cerró la ventana sin ingresar
            email, password, client, patient = login.result

        cambiar_credenciales = arrancar_widget(email, password, client, patient)
        if not cambiar_credenciales:
            return  # "Salir": termina el programa


if __name__ == "__main__":
    main()