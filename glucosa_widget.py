import logging
import time
import queue
import sys
import webbrowser
import threading
from datetime import datetime
import tkinter as tk
from tkinter import messagebox, ttk

import keyring
import pystray
from PIL import Image, ImageDraw, ImageFont, ImageTk

from _version import VERSION
from glucosa_client import conectar
from glucosa_fetch import State, fetch_loop
from glucosa_alerts import Alert, config_from_settings
from glucosa_discord import DiscordNotifier, validate_webhook_url
from glucosa_fetch import snapshot
from glucosa_history import HistoryStore
from glucosa_obs import ObsFileWriter
from glucosa_server import LocalServer
from glucosa_services import Services
from glucosa_stats import ZONES, merge_readings, stats_for_days, stats_for_hours
from glucosa_units import MGDL, UNITS, format_change5, format_delta, format_last, format_number, format_value
from glucosa_logic import (
    COLORS,
    HIGH,
    LOW,
    STALE_MINUTES,
    VERY_LOW,
    alert_banner,
    classify_error,
    color_for,
    gauge_fraction,
    gauge_point,
    gauge_segments,
    graph_y,
    minutes_since,
    sparkline_points,
    split_segments,
    trend_word,
    zone_key,
    HISTORY_HOURS,
)
from glucosa_platform import (
    acquire_single_instance,
    app_data_dir_open,
    enable_dpi_awareness,
    install_default_timeout,
    set_click_through,
    setup_logging,
    virtual_screen_bounds,
)
from glucosa_shapes import render_gauge, render_shape
from glucosa_themes import CARATULA_NAMES, CLASSIC, THEME_IDS, THEME_LABELS as CARATULA_LABELS, ThemeInput, render_theme, theme_size
from glucosa_settings import (
    REGIONS,
    SHAPE_NAMES,
    THEME_NAMES,
    app_data_dir,
    clamp_position,
    load_settings,
    save_settings,
)

log = logging.getLogger("glucosa.ui")

LOW_LINE = 70    # límites de la banda del gráfico (mg/dL)
HIGH_LINE = 180

THEMES = {
    "dark": {"bg": "#1e1e1e", "info": "#adb5bd", "ring": "#3a3a3a"},
    "light": {"bg": "#f5f5f5", "info": "#495057", "ring": "#d0d0d0"},
}
THEME_LABELS = {"dark": "Oscuro", "light": "Claro"}
SHAPE_LABELS = {"cuadrado": "Cuadrado", "redondo": "Redondo", "pildora": "Píldora", "juego": "Modo juego (solo número)"}
TRANSPARENT_KEY = "#010203"
ROUND_SHAPES = ("redondo", "pildora", "juego")   # formas dibujadas sobre un canvas transparente
PANEL_HOURS = (3, 6, 12, 24)
SNOOZE_CHOICES = ((30, "30 minutos"), (60, "1 hora"), (120, "2 horas"))

# Identificador del servicio en el Administrador de credenciales de Windows.
# (No cambia entre versiones: la v1.0.1 y la v1.1 comparten las credenciales guardadas.)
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


def cargar_webhook_discord():
    try:
        return keyring.get_password(KEYRING_SERVICE, "discord_webhook") or ""
    except Exception:
        return ""


def guardar_webhook_discord(url):
    """Guarda (o borra, si url está vacía) el webhook en el Administrador de credenciales."""
    try:
        if url:
            keyring.set_password(KEYRING_SERVICE, "discord_webhook", url)
        else:
            try:
                keyring.delete_password(KEYRING_SERVICE, "discord_webhook")
            except Exception:
                pass
        return True
    except Exception:
        return False


def validar_credenciales(email, password, region):
    """Devuelve (estado, mensaje, client, patient).
    estado: 'ok' | 'invalid' (credenciales mal) | 'error' (otro problema)."""
    try:
        client, patient = conectar(email, password, region)
        return "ok", "", client, patient
    except Exception as exc:
        info = classify_error(exc)
        log.warning("Login fallido (%s): %s", info.kind, info.detail)
        estado = "invalid" if info.kind == "credentials" else "error"
        return estado, info.detail, None, None


# ---------- VENTANA DE LOGIN ----------
class LoginWindow:
    """Pide email, contraseña y región. Al cerrarse, 'result' queda en None si se
    cancela, o (email, password, client, patient, region) si el login fue válido."""

    def __init__(self, region="AUTO"):
        self.result = None
        self._resultado = None
        self._region_codes = list(REGIONS.keys())

        self.root = tk.Tk()
        self.root.title("Configuración inicial - Glucemia")
        self.root.resizable(False, False)

        bg = THEMES["dark"]["bg"]
        fg = "#e0e0e0"
        self.root.configure(bg=bg)

        tk.Label(
            self.root, text="Ingresá tus datos de LibreLinkUp",
            font=("Segoe UI", 11, "bold"), bg=bg, fg=fg,
        ).pack(padx=30, pady=(16, 10))

        tk.Label(self.root, text="Email:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(anchor="w", padx=30)
        self.email_entry = tk.Entry(self.root, width=36)
        self.email_entry.pack(padx=30, pady=(2, 8))

        tk.Label(self.root, text="Contraseña:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(anchor="w", padx=30)
        self.pass_entry = tk.Entry(self.root, width=36, show="*")
        self.pass_entry.pack(padx=30, pady=(2, 8))

        tk.Label(self.root, text="Región de la cuenta:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(anchor="w", padx=30)
        self.region_box = ttk.Combobox(
            self.root, state="readonly", width=33,
            values=[REGIONS[c] for c in self._region_codes],
        )
        if region not in self._region_codes:
            region = "AUTO"
        self.region_box.current(self._region_codes.index(region))
        self.region_box.pack(padx=30, pady=(2, 8))

        self.status_lbl = tk.Label(
            self.root, text="", bg=bg, fg="#f77f00",
            font=("Segoe UI", 8), wraplength=300, height=3, justify="center",
        )
        self.status_lbl.pack(padx=30, pady=(0, 6))

        self.btn = tk.Button(
            self.root, text="Ingresar", command=self._intentar_login,
            font=("Segoe UI", 10, "bold"), bg="#2a9d8f", fg="white",
            activebackground="#21867a", bd=0, padx=20, pady=6,
        )
        self.btn.pack(pady=(0, 14))

        self.root.bind("<Return>", lambda e: self._intentar_login())
        self.email_entry.focus_set()
        self.root.mainloop()

    def _region_elegida(self):
        index = self.region_box.current()
        return self._region_codes[index] if index >= 0 else "AUTO"

    def _intentar_login(self):
        if str(self.btn["state"]) == "disabled":
            return  # ya hay una verificación en curso

        email = self.email_entry.get().strip()
        password = self.pass_entry.get()  # sin strip: la clave puede tener espacios
        region = self._region_elegida()

        if not email or not password:
            self.status_lbl.config(text="Completá todos los campos", fg="#f77f00")
            return

        self.status_lbl.config(text="Verificando credenciales...", fg="#adb5bd")
        self.btn.config(state="disabled")
        self._resultado = None

        # La validación corre en un hilo aparte; la ventana la consulta con
        # after() para que todo lo de tkinter ocurra en el hilo principal.
        def worker():
            self._resultado = (email, password, region) + validar_credenciales(email, password, region)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(150, self._revisar_resultado)

    def _revisar_resultado(self):
        if self._resultado is None:
            self.root.after(150, self._revisar_resultado)
            return

        email, password, region, estado, msg, client, patient = self._resultado
        self.btn.config(state="normal")

        if estado == "ok":
            if not guardar_credenciales(email, password):
                messagebox.showwarning(
                    "No se pudieron guardar",
                    "No se pudieron guardar las credenciales en Windows.\n"
                    "Se usarán solo en esta sesión.",
                    parent=self.root,
                )
            self.result = (email, password, client, patient, region)
            self.root.destroy()
        elif estado == "invalid":
            self.status_lbl.config(text=f"{msg}.", fg="#d62828")
        else:
            self.status_lbl.config(text=f"No se pudo verificar: {msg}", fg="#f77f00")


# ---------- ÍCONO DE BANDEJA ----------
def make_icon_image(text, color):
    size = 64
    img = Image.new("RGBA", (size, size), color)
    draw = ImageDraw.Draw(img)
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


def _play_alert_sound(urgent):
    """Sonido del aviso (solo Windows). Corre en un hilo aparte para no trabar la ventana."""
    if sys.platform != "win32":
        return
    try:
        import winsound

        if urgent:
            for _ in range(3):
                winsound.Beep(1000, 300)
        else:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        pass


class StatsWindow:
    """Ventana de estadísticas del historial local."""

    PERIODS = ((1, "24 h"), (7, "7 días"), (14, "14 días"), (30, "30 días"), (90, "90 días"))

    def __init__(self, parent, history, unit, theme):
        self.history = history
        self.unit = unit
        colors = THEMES[theme]
        self.bg, self.fg = colors["bg"], ("#e0e0e0" if theme == "dark" else "#212529")
        self.info_fg = colors["info"]

        self.win = tk.Toplevel(parent)
        self.win.title("Estadísticas de glucemia")
        self.win.configure(bg=self.bg)
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)

        self.days = 7
        bar = tk.Frame(self.win, bg=self.bg)
        bar.pack(padx=14, pady=(12, 6))
        for days, label in self.PERIODS:
            tk.Button(
                bar, text=label, command=lambda d=days: self.set_days(d),
                bg=colors["ring"], fg=self.fg, bd=0, padx=8, pady=3,
            ).pack(side=tk.LEFT, padx=2)

        self.text = tk.Label(
            self.win, text="", justify="left", anchor="w", bg=self.bg, fg=self.fg,
            font=("Consolas", 10),
        )
        self.text.pack(padx=14, pady=(4, 6), anchor="w")

        self.bar = tk.Canvas(self.win, width=340, height=22, bg=self.bg, highlightthickness=0)
        self.bar.pack(padx=14, pady=(0, 4))

        self.legend = tk.Label(
            self.win, text="", justify="left", anchor="w", bg=self.bg, fg=self.fg,
            font=("Consolas", 9),
        )
        self.legend.pack(padx=14, anchor="w")

        tk.Label(
            self.win,
            text="Informativo. No reemplaza los reportes de tu equipo de salud.",
            bg=self.bg, fg=self.info_fg, font=("Segoe UI", 8),
        ).pack(padx=14, pady=(8, 12))
        self.refresh()

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    def focus(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.refresh()
        except Exception:
            pass

    def set_days(self, days):
        self.days = days
        self.refresh()

    def set_unit(self, unit):
        self.unit = unit
        self.refresh()

    def refresh(self):
        u = self.unit
        st = stats_for_days(self.history.readings(), self.days)
        self.bar.delete("all")
        if st is None:
            self.text.config(text=(
                "Todavía no hay datos para este período.\n"
                "El historial se arma de a poco mientras el widget está abierto\n"
                "(una lectura cada 5 minutos)."
            ))
            self.legend.config(text="")
            return
        cv_note = "estable" if st.cv < 36 else "variable"
        self.text.config(text=(
            f"Lecturas: {st.count}   Datos disponibles: {st.coverage:.0f} %\n"
            f"Promedio:        {format_number(st.mean, u)} {u}\n"
            f"Desvío (SD):     {format_number(st.sd, u)} {u}\n"
            f"Variabilidad CV: {st.cv:.0f} %  ({cv_note}, meta < 36 %)\n"
            f"GMI (estimado):  {st.gmi:.1f} %\n"
            f"Mínimo / máximo: {format_value(st.minimum, u)} / {format_value(st.maximum, u)} {u}"
        ))
        keys = {"very_low": "very_low", "low": "low", "in_range": "ok", "high": "high", "very_high": "very_high"}
        names = {
            "very_low": f"Muy bajo  (<{format_value(VERY_LOW, u)})",
            "low": f"Bajo      ({format_value(VERY_LOW, u)}-{format_value(LOW - 1 if u == MGDL else LOW, u)})",
            "in_range": f"En rango  ({format_value(LOW, u)}-{format_value(HIGH, u)})",
            "high": f"Alto      ({format_value(HIGH, u)}-{format_value(250, u)})",
            "very_high": f"Muy alto  (>{format_value(250, u)})",
        }
        x = 0.0
        lines = []
        for zone in ZONES:
            pct = st.tir[zone]
            width = 340 * pct / 100.0
            if width > 0:
                self.bar.create_rectangle(x, 0, x + width, 22, fill=COLORS[keys[zone]], outline="")
            x += width
            lines.append(f"{names[zone]}: {pct:4.1f} %")
        self.legend.config(text="\n".join(lines))


class DiscordWindow:
    """Configuración del aviso opcional a un canal de Discord."""

    MINUTES = ((0, "Nunca"), (15, "Cada 15 min"), (30, "Cada 30 min"), (60, "Cada hora"), (120, "Cada 2 horas"))

    def __init__(self, widget):
        self.w = widget
        s = widget.settings
        colors = THEMES[widget.theme]
        bg = colors["bg"]
        fg = "#e0e0e0" if widget.theme == "dark" else "#212529"

        self.win = tk.Toplevel(widget.root)
        self.win.title("Discord")
        self.win.configure(bg=bg)
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)

        tk.Label(
            self.win, bg=bg, fg="#f77f00", justify="left", wraplength=360, font=("Segoe UI", 9),
            text="Atención: lo que se envíe lo va a poder leer cualquier persona con acceso a ese "
                 "canal y queda guardado en Discord. Usá un canal privado.",
        ).pack(padx=14, pady=(12, 8), anchor="w")

        tk.Label(self.win, text="Dirección del webhook:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(padx=14, anchor="w")
        self.url_entry = tk.Entry(self.win, width=52, show="*")
        self.url_entry.insert(0, widget.discord_url)
        self.url_entry.pack(padx=14, pady=(2, 8))

        tk.Label(self.win, text="Nombre a mostrar (opcional):", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(padx=14, anchor="w")
        self.label_entry = tk.Entry(self.win, width=30)
        self.label_entry.insert(0, s.get("discord_label", ""))
        self.label_entry.pack(padx=14, pady=(2, 8), anchor="w")

        self.enabled = tk.BooleanVar(value=bool(s.get("discord_enabled")))
        self.alerts = tk.BooleanVar(value=bool(s.get("discord_alerts", True)))
        self.include = tk.BooleanVar(value=bool(s.get("discord_include_value", True)))
        for text, var in (
            ("Activar el envío a Discord", self.enabled),
            ("Enviar las alertas (hay que activar también las Alertas)", self.alerts),
            ("Incluir el valor de glucemia en el mensaje", self.include),
        ):
            tk.Checkbutton(
                self.win, text=text, variable=var, bg=bg, fg=fg, selectcolor=colors["ring"],
                activebackground=bg, activeforeground=fg,
            ).pack(padx=14, anchor="w")

        tk.Label(self.win, text="Mensaje de estado periódico:", bg=bg, fg=fg, font=("Segoe UI", 9)).pack(padx=14, pady=(8, 0), anchor="w")
        self.status_box = ttk.Combobox(self.win, state="readonly", width=20, values=[t for _m, t in self.MINUTES])
        current = s.get("discord_status_minutes", 0)
        self.status_box.current([m for m, _t in self.MINUTES].index(current) if current in [m for m, _t in self.MINUTES] else 0)
        self.status_box.pack(padx=14, pady=(2, 8), anchor="w")

        self.msg = tk.Label(self.win, text="", bg=bg, fg="#adb5bd", wraplength=360, font=("Segoe UI", 8), height=2)
        self.msg.pack(padx=14, anchor="w")

        row = tk.Frame(self.win, bg=bg)
        row.pack(padx=14, pady=(4, 12))
        for text, cmd in (("Probar", self._test), ("Guardar", self._save), ("Borrar y desactivar", self._forget)):
            tk.Button(row, text=text, command=cmd, bg=colors["ring"], fg=fg, bd=0, padx=10, pady=4).pack(side=tk.LEFT, padx=3)

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    def focus(self):
        try:
            self.win.deiconify()
            self.win.lift()
        except Exception:
            pass

    def _say(self, text, ok=True):
        self.msg.config(text=text, fg="#2a9d8f" if ok else "#f77f00")

    def _test(self):
        url = self.url_entry.get().strip()
        notifier = self.w.discord or DiscordNotifier(lambda: url)
        ok, text = notifier.send_test(
            url, snapshot(self.w.state), self.w.unit, self.include.get(), self.label_entry.get(),
        )
        self._say(text, ok)

    def _save(self):
        url = self.url_entry.get().strip()
        if self.enabled.get() and not validate_webhook_url(url):
            self._say("La dirección del webhook no es válida (tiene que empezar con https://discord.com/api/webhooks/).", False)
            return
        if self.enabled.get() and not self.w.settings.get("discord_enabled"):
            if not messagebox.askokcancel(
                "Discord",
                "Se van a enviar tus datos de glucemia al canal de Discord configurado.\n"
                "Cualquier persona con acceso a ese canal los va a poder ver.\n\n¿Continuar?",
                parent=self.win,
            ):
                return
        if url and not guardar_webhook_discord(url):
            self._say("No se pudo guardar la dirección en Windows.", False)
            return
        self.w.discord_url = url
        minutes = self.MINUTES[max(self.status_box.current(), 0)][0]
        self.w.settings.update(
            discord_enabled=bool(self.enabled.get()), discord_alerts=bool(self.alerts.get()),
            discord_include_value=bool(self.include.get()), discord_status_minutes=minutes,
            discord_label=self.label_entry.get()[:32],
        )
        self.w._save_settings()
        self._say("Guardado.")

    def _forget(self):
        guardar_webhook_discord("")
        self.w.discord_url = ""
        self.w.settings["discord_enabled"] = False
        self.w._save_settings()
        self.url_entry.delete(0, tk.END)
        self.enabled.set(False)
        self._say("Se borró la dirección y se desactivó el envío.")


def draw_graph(canvas, w, h, history, ts, hours, band_color, line_color, dot_color, line_width, dot_r, pad=3):
    """Gráfico de lecturas: banda del rango objetivo, línea (cortada donde faltan datos) y último punto."""
    canvas.delete("all")
    canvas.create_rectangle(0, graph_y(HIGH_LINE, h), w, graph_y(LOW_LINE, h), fill=band_color, outline="")
    if ts is None:
        return
    points = sparkline_points(history, ts, hours, w - 2 * pad, h)
    for seg in split_segments(points, hours, w - 2 * pad):
        if len(seg) >= 2:
            canvas.create_line(*[c for x, y in seg for c in (x + pad, y)], fill=line_color, width=line_width)
    if points:
        x, y = points[-1]
        canvas.create_oval(x + pad - dot_r, y - dot_r, x + pad + dot_r, y + dot_r, fill=dot_color, outline="")


class DetailPanel:
    """Panel que se abre al hacer clic en el widget: gráfico de 3 a 24 h y estadísticas del período."""

    def __init__(self, widget):
        self.w = widget
        colors = THEMES[widget.theme]
        self.bg = colors["bg"]
        self.ring = colors["ring"]
        self.info_fg = colors["info"]
        self.fg = "#e0e0e0" if widget.theme == "dark" else "#212529"
        px = widget.px
        self.gw, self.gh = px(430), px(130)
        self._job = None

        self.win = tk.Toplevel(widget.root)
        self.win.title("Glucemia")
        self.win.configure(bg=self.bg)
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)
        self._place()

        head = tk.Frame(self.win, bg=self.bg)
        head.pack(fill="x", padx=px(14), pady=(px(12), 0))
        self.value_lbl = tk.Label(head, text="--", font=("Segoe UI", 36, "bold"), bg=self.bg, fg=COLORS["stale"])
        self.value_lbl.pack(side=tk.LEFT)
        self.arrow_lbl = tk.Label(head, text="", font=("Segoe UI Symbol", 20, "bold"), bg=self.bg, fg=COLORS["stale"])
        self.arrow_lbl.pack(side=tk.LEFT, padx=(px(4), px(10)), anchor=tk.S)
        self.info_lbl = tk.Label(head, text="", font=("Segoe UI", 10), bg=self.bg, fg=self.info_fg)
        self.info_lbl.pack(side=tk.LEFT, anchor=tk.S, pady=(0, px(8)))

        buttons = tk.Frame(self.win, bg=self.bg)
        buttons.pack(anchor="e", padx=px(14), pady=(px(6), px(4)))
        self.buttons = {}
        for hours in PANEL_HOURS:
            b = tk.Button(
                buttons, text=f"{hours} h", command=lambda h=hours: self.set_hours(h),
                bg=self.ring, fg=self.fg, bd=0, padx=px(8), pady=px(2),
            )
            b.pack(side=tk.LEFT, padx=2)
            self.buttons[hours] = b

        self.canvas = tk.Canvas(self.win, width=self.gw, height=self.gh, bg=self.bg, highlightthickness=0)
        self.canvas.pack(padx=px(14))
        self.axis_lbl = tk.Label(self.win, text="", font=("Segoe UI", 8), bg=self.bg, fg=self.info_fg)
        self.axis_lbl.pack(fill="x", padx=px(14))

        stats = tk.Frame(self.win, bg=self.bg)
        stats.pack(fill="x", padx=px(14), pady=(px(10), px(4)))
        self.stat_lbls = []
        for _ in range(4):
            col = tk.Frame(stats, bg=self.bg)
            col.pack(side=tk.LEFT, expand=True, fill="x")
            big = tk.Label(col, text="--", font=("Segoe UI", 15), bg=self.bg, fg=self.fg)
            big.pack(anchor="w")
            small = tk.Label(col, text="", font=("Segoe UI", 8), bg=self.bg, fg=self.info_fg)
            small.pack(anchor="w")
            self.stat_lbls.append((big, small))

        tk.Label(
            self.win, text="Informativo. No reemplaza los reportes de tu equipo de salud.",
            font=("Segoe UI", 8), bg=self.bg, fg=self.info_fg,
        ).pack(padx=px(14), pady=(px(6), px(10)), anchor="w")

        self.hours = widget.settings.get("panel_hours", 6)
        self.refresh()

    def _place(self):
        w = self.w
        width, height = w.px(460), w.px(360)
        bounds = virtual_screen_bounds(w.screen_w, w.screen_h)
        x, y = w.pos_x, w.pos_y + w.px(110)
        if y + height > bounds[1] + bounds[3]:     # no entra debajo: se abre arriba
            y = w.pos_y - height - w.px(8)
        x, y = clamp_position(x, y, width, height, bounds)
        self.win.geometry(f"+{x}+{y}")

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    def focus(self):
        try:
            self.win.deiconify()
            self.win.lift()
        except Exception:
            pass

    def close(self):
        try:
            if self._job is not None:
                self.win.after_cancel(self._job)
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    def set_hours(self, hours):
        self.hours = hours
        self.w.settings["panel_hours"] = hours
        self.w._save_settings()
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        w, unit = self.w, self.w.unit
        snap = snapshot(w.state)
        stored = w.history.readings() if w.history is not None else []
        merged = merge_readings(stored, snap.history)

        # Encabezado: el valor y la antigüedad salen del estado, igual que en el widget
        value, ts = snap.value, snap.timestamp
        age = minutes_since(ts) if ts else None
        stale = value is None or age is None or age > STALE_MINUTES
        color = COLORS["stale"] if stale else color_for(value)
        self.value_lbl.config(text=format_value(value, unit), fg=color)
        self.arrow_lbl.config(text=snap.arrow or "", fg=color)
        if value is None:
            self.info_lbl.config(text=snap.error or "conectando...")
        else:
            word = trend_word(snap.arrow)
            self.info_lbl.config(text=f"hace {int(age)} min" + (f" · {word}" if word else "") + (f" · {snap.error}" if snap.error else ""))

        for hours, b in self.buttons.items():
            b.config(fg=(COLORS["ok"] if hours == self.hours else self.fg))

        draw_graph(
            self.canvas, self.gw, self.gh, merged, ts if value is not None else None, self.hours,
            self.ring, self.info_fg, color, max(1, w.px(2)), max(2, w.px(4)),
        )
        self.axis_lbl.config(text=f"hace {self.hours} h" + " " * 6 + f"banda: {format_value(LOW_LINE, unit)}-{format_value(HIGH_LINE, unit)} {unit}" + " " * 6 + "ahora")

        st = stats_for_hours(merged, self.hours)
        labels = [("en rango", None), (f"promedio {unit}", None), ("GMI estimado", None), ("variabilidad", None)]
        if st is None:
            texts = ["--"] * 4
        else:
            texts = [f"{st.tir['in_range']:.0f} %", format_number(st.mean, unit), f"{st.gmi:.1f} %", f"{st.cv:.0f} %"]
        for (big, small), text, (label, _x) in zip(self.stat_lbls, texts, labels):
            big.config(text=text)
            small.config(text=label)
        try:
            self._job = self.win.after(5000, self.refresh)
        except Exception:
            pass


class Widget:
    def __init__(self, state, settings, history=None):
        self.state = state
        self.settings = settings
        self.history = history
        self.services = None   # lo asigna arrancar_widget
        self.server = None     # servidor local (OBS), lo asigna arrancar_widget
        self.discord = None    # notificador de Discord, lo asigna arrancar_widget
        self.discord_url = ""
        self._discord_window = None
        self._stats_window = None
        self._panel = None
        self._game_hint_shown = False
        self._ring_color = None
        self._banner_key = None
        self.unit = settings["unit"]
        self.actions = queue.Queue()
        self.visible = True
        self.last_tray = None
        self.theme = settings["theme"]
        self.shape = settings["shape"]
        self.caratula = settings.get("caratula", CLASSIC)
        self._theme_key = None
        self._theme_photo = None
        self.show_delta5 = settings["show_delta5"]
        self.show_graph = settings["show_graph"]
        self.log_readings = settings["log_readings"]
        self.logout = False       # True si se pidió cambiar credenciales
        self._refresh_job = None
        self._moved = False

        self.root = tk.Tk()
        self.root.title("Glucemia")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.95)

        # Escala de pantalla (100 % = 1.0, 125 % = 1.25, ...)
        try:
            self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        except Exception:
            self.scale = 1.0

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self.pos_x = settings["pos_x"]
        self.pos_y = settings["pos_y"]
        if self.pos_x is None or self.pos_y is None:
            self.pos_x = self.screen_w - self.px(190) - self.px(40)
            self.pos_y = self.screen_h - self.px(120) - self.px(100)

        self._build_ui()

        self.tray = pystray.Icon(
            "glucosa",
            make_icon_image("--", COLORS["stale"]),
            "Glucemia: conectando...",
            menu=self._build_tray_menu(),
        )
        self.tray.run_detached()

        self.root.after(200, self._process_actions)
        self.refresh()

    def px(self, n):
        return int(round(n * self.scale))

    def _short_info(self):
        """Texto de antigüedad corto ('1m (+4)') solo en las formas chicas de la Clásica."""
        return self.shape in ROUND_SHAPES and self.caratula == CLASSIC

    # ---------- AJUSTES ----------
    def _save_settings(self):
        self.settings.update(
            theme=self.theme,
            shape=self.shape,
            caratula=self.caratula,
            show_delta5=self.show_delta5,
            show_graph=self.show_graph,
            unit=self.unit,
            log_readings=self.log_readings,
            pos_x=self.pos_x,
            pos_y=self.pos_y,
        )
        if not save_settings(self.settings):
            log.warning("No se pudo guardar config.json")

    # ---------- MENÚS ----------
    def _build_tray_menu(self):
        def put(action):
            return lambda icon, item: self.actions.put(action)

        shape_items = [
            pystray.MenuItem(
                SHAPE_LABELS[s], put(("shape", s)), radio=True,
                checked=lambda item, s=s: self.shape == s,
            )
            for s in SHAPE_NAMES
        ]
        caratula_items = []
        for c in CARATULA_NAMES:
            caratula_items.append(pystray.MenuItem(
                CARATULA_LABELS[c], put(("caratula", c)), radio=True,
                checked=lambda item, c=c: self.caratula == c,
            ))
            if c == CLASSIC:
                caratula_items.append(pystray.Menu.SEPARATOR)
        theme_items = [
            pystray.MenuItem(
                THEME_LABELS[t], put(("theme", t)), radio=True,
                checked=lambda item, t=t: self.theme == t,
            )
            for t in THEME_NAMES
        ]
        unit_items = [
            pystray.MenuItem(
                u, put(("unit", u)), radio=True, checked=lambda item, u=u: self.unit == u,
            )
            for u in UNITS
        ]
        alert_items = [
            pystray.MenuItem(
                "Activar alertas", put("alerts_toggle"),
                checked=lambda item: bool(self.settings.get("alerts_enabled")),
            ),
            pystray.MenuItem(
                "Sonido en los avisos", put("alerts_sound"),
                checked=lambda item: bool(self.settings.get("alert_sound", True)),
            ),
            pystray.Menu.SEPARATOR,
        ]
        for minutes, label in SNOOZE_CHOICES:
            alert_items.append(pystray.MenuItem(f"Silenciar {label} (excepto muy baja)", put(("snooze", minutes))))
        alert_items += [
            pystray.MenuItem("Quitar silencio", put("snooze_clear")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Probar un aviso", put("alerts_test")),
        ]
        connect_items = [
            pystray.MenuItem(
                "Servidor local para OBS (solo esta PC)", put("server_toggle"),
                checked=lambda item: bool(self.server and self.server.running),
            ),
            pystray.MenuItem("Copiar dirección del overlay para OBS", put("server_copy")),
            pystray.MenuItem("Abrir el overlay en el navegador", put("server_preview")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Archivo de texto para OBS", put("obs_file_toggle"),
                checked=lambda item: bool(self.settings.get("obs_file_enabled")),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Enviar a Discord", put("discord_toggle"),
                checked=lambda item: bool(self.settings.get("discord_enabled")),
            ),
            pystray.MenuItem("Configurar Discord...", put("discord_config")),
        ]
        return pystray.Menu(
            pystray.MenuItem("Mostrar / ocultar", put("toggle"), default=True),
            pystray.MenuItem("Estadísticas...", put("stats")),
            pystray.MenuItem(
                "Mostrar cambio 5 min", put("delta5"),
                checked=lambda item: self.show_delta5,
            ),
            pystray.MenuItem(
                "Mostrar gráfico (forma cuadrada)", put("graph"),
                checked=lambda item: self.show_graph,
            ),
            pystray.MenuItem(
                "Anillo de rangos (forma redonda)", put(("setting", "range_ring")),
                checked=lambda item: bool(self.settings.get("range_ring")),
            ),
            pystray.MenuItem(
                "Aviso visual: borde y franja (forma cuadrada)", put(("setting", "visual_alert")),
                checked=lambda item: bool(self.settings.get("visual_alert")),
            ),
            pystray.MenuItem(
                "Abrir el panel al hacer clic", put(("setting", "click_panel")),
                checked=lambda item: bool(self.settings.get("click_panel", True)),
            ),
            pystray.MenuItem("Carátula (diseño del widget)", pystray.Menu(*caratula_items)),
            pystray.MenuItem("Forma (solo carátula Clásica)", pystray.Menu(*shape_items)),
            pystray.MenuItem("Tema (solo carátula Clásica)", pystray.Menu(*theme_items)),
            pystray.MenuItem("Unidad", pystray.Menu(*unit_items)),
            pystray.MenuItem("Alertas", pystray.Menu(*alert_items)),
            pystray.MenuItem("OBS y Discord", pystray.Menu(*connect_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Guardar historial local (estadísticas)", put("history_toggle"),
                checked=lambda item: bool(self.settings.get("save_history", True)),
            ),
            pystray.MenuItem("Borrar historial...", put("history_clear")),
            pystray.MenuItem(
                "Guardar lecturas en el log (diagnóstico)", put("logreads"),
                checked=lambda item: self.log_readings,
            ),
            pystray.MenuItem("Abrir carpeta de datos y log", put("folder")),
            pystray.MenuItem("Cambiar credenciales", put("logout")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(f"Versión {VERSION}", lambda icon, item: None, enabled=False),
            pystray.MenuItem("Salir", put("quit")),
        )

    def _show_context_menu(self, event):
        # El menú anterior ya está cerrado: se lo descarta para que no se acumulen
        old = getattr(self, "_ctx_menu", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass

        def _later(fn):
            """Ejecuta la opción elegida DESPUÉS de que el menú se cierre. Si se reconstruye la ventana
            mientras el menú sigue abierto, Windows deja un cuadrado en blanco hasta el próximo clic."""
            return lambda: self.root.after(60, fn)

        menu = tk.Menu(self.root, tearoff=0)
        self._ctx_menu = menu
        menu.add_command(label="Ocultar", command=_later(self.hide))
        menu.add_command(label="Estadísticas...", command=_later(self._open_stats))

        delta_var = tk.BooleanVar(value=self.show_delta5)
        menu.add_checkbutton(
            label="Mostrar cambio 5 min", variable=delta_var,
            command=_later(self._toggle_delta5),
        )

        graph_var = tk.BooleanVar(value=self.show_graph)
        menu.add_checkbutton(
            label="Mostrar gráfico (forma cuadrada)", variable=graph_var,
            command=_later(self._toggle_graph),
        )

        for label, key, default in (
            ("Anillo de rangos (forma redonda)", "range_ring", False),
            ("Aviso visual: borde y franja (forma cuadrada)", "visual_alert", False),
            ("Abrir el panel al hacer clic", "click_panel", True),
        ):
            var = tk.BooleanVar(value=bool(self.settings.get(key, default)))
            menu.add_checkbutton(label=label, variable=var, command=_later(lambda k=key: self._toggle_setting(k)))

        caratula_menu = tk.Menu(menu, tearoff=0)
        caratula_var = tk.StringVar(value=self.caratula)
        for c in CARATULA_NAMES:
            caratula_menu.add_radiobutton(
                label=CARATULA_LABELS[c], value=c, variable=caratula_var,
                command=_later(lambda c=c: self._set_caratula(c)),
            )
            if c == CLASSIC:
                caratula_menu.add_separator()
        menu.add_cascade(label="Carátula (diseño del widget)", menu=caratula_menu)

        shape_menu = tk.Menu(menu, tearoff=0)
        shape_var = tk.StringVar(value=self.shape)
        for s in SHAPE_NAMES:
            shape_menu.add_radiobutton(
                label=SHAPE_LABELS[s], value=s, variable=shape_var,
                command=_later(lambda s=s: self._set_shape(s)),
            )
        menu.add_cascade(label="Forma (solo carátula Clásica)", menu=shape_menu)

        theme_menu = tk.Menu(menu, tearoff=0)
        theme_var = tk.StringVar(value=self.theme)
        for t in THEME_NAMES:
            theme_menu.add_radiobutton(
                label=THEME_LABELS[t], value=t, variable=theme_var,
                command=_later(lambda t=t: self._set_theme(t)),
            )
        menu.add_cascade(label="Tema (solo carátula Clásica)", menu=theme_menu)

        unit_menu = tk.Menu(menu, tearoff=0)
        unit_var = tk.StringVar(value=self.unit)
        for u in UNITS:
            unit_menu.add_radiobutton(
                label=u, value=u, variable=unit_var, command=_later(lambda u=u: self._set_unit(u)),
            )
        menu.add_cascade(label="Unidad", menu=unit_menu)

        alert_menu = tk.Menu(menu, tearoff=0)
        alerts_var = tk.BooleanVar(value=bool(self.settings.get("alerts_enabled")))
        alert_menu.add_checkbutton(label="Activar alertas", variable=alerts_var, command=_later(self._toggle_alerts))
        for minutes, label in SNOOZE_CHOICES:
            alert_menu.add_command(
                label=f"Silenciar {label} (excepto muy baja)",
                command=_later(lambda m=minutes: self._snooze(m)),
            )
        alert_menu.add_command(label="Quitar silencio", command=_later(lambda: self._snooze(None)))
        alert_menu.add_command(label="Probar un aviso", command=_later(self._test_alert))
        menu.add_cascade(label="Alertas", menu=alert_menu)

        connect_menu = tk.Menu(menu, tearoff=0)
        server_var = tk.BooleanVar(value=bool(self.server and self.server.running))
        connect_menu.add_checkbutton(
            label="Servidor local para OBS (solo esta PC)", variable=server_var,
            command=_later(self._toggle_server),
        )
        connect_menu.add_command(label="Copiar dirección del overlay para OBS", command=_later(self._copy_overlay_url))
        discord_var = tk.BooleanVar(value=bool(self.settings.get("discord_enabled")))
        connect_menu.add_checkbutton(label="Enviar a Discord", variable=discord_var, command=_later(self._toggle_discord))
        connect_menu.add_command(label="Configurar Discord...", command=_later(self._open_discord))
        menu.add_cascade(label="OBS y Discord", menu=connect_menu)

        menu.add_separator()
        menu.add_command(label="Abrir carpeta de datos y log", command=_later(app_data_dir_open))
        menu.add_command(label="Cambiar credenciales", command=_later(lambda: self.actions.put("logout")))
        menu.add_command(label="Salir", command=_later(lambda: self.actions.put("quit")))
        # En Windows, si la ventana (sin borde y siempre arriba) no tiene el foco, el primer clic sobre el
        # menú solo lo "activa" y la opción no se aplica hasta el segundo clic. Se le da el foco antes.
        try:
            self.root.focus_force()
            self.root.update_idletasks()
        except Exception:
            pass
        try:
            menu.tk_popup(event.x_root, event.y_root)
            menu.focus_set()
        finally:
            menu.grab_release()

    # ---------- CONSTRUCCIÓN DE LA UI ----------
    def _build_ui(self):
        for child in self.root.winfo_children():
            try:
                if child.winfo_class() == "Menu":
                    continue          # el menú contextual se cierra solo; destruirlo abierto deja un cuadrado en blanco
            except Exception:
                pass
            child.destroy()
        self._theme_key = None
        if self.caratula != CLASSIC:
            self._build_caratula_ui()
            return

        px = self.px
        bg = THEMES[self.theme]["bg"]
        ring = THEMES[self.theme]["ring"]
        info_fg = THEMES[self.theme]["info"]

        try:
            self.root.wm_attributes("-transparentcolor", "")
        except Exception:
            pass

        if self.shape == "cuadrado":
            W = px(190)
            H = px(98 if self.show_delta5 else 82)
            if self.show_graph:
                H += px(50)
            if self.settings.get("visual_alert"):
                H += px(24)
            self._apply_geometry(W, H)
            self.root.configure(bg=bg, padx=0, pady=0)

            self.banner_lbl = None
            if self.settings.get("visual_alert"):
                # Se empaqueta primero para quedar siempre en el borde inferior
                self.banner_lbl = tk.Label(self.root, text="", font=("Segoe UI", 9, "bold"), bg=bg, fg="white")
                self.banner_lbl.pack(side=tk.BOTTOM, fill=tk.X)

            self.top_frame = tk.Frame(self.root, bg=bg)
            self.top_frame.pack(expand=True, pady=(px(2), 0))

            self.value_lbl = tk.Label(
                self.top_frame, text="--", font=("Segoe UI", 28, "bold"),
                fg=COLORS["stale"], bg=bg,
            )
            self.value_lbl.pack(side=tk.LEFT, padx=(0, px(4)))

            self.arrow_lbl = tk.Label(
                self.top_frame, text="", font=("Segoe UI Symbol", 17, "bold"),
                fg=COLORS["stale"], bg=bg,
            )
            self.arrow_lbl.pack(side=tk.LEFT, anchor=tk.S, pady=(0, px(4)))

            # Línea de delta de 5 min (solo si la opción está activada)
            self.delta5_lbl = None
            if self.show_delta5:
                self.delta5_lbl = tk.Label(
                    self.root, text="", font=("Segoe UI", 10, "bold"),
                    fg=info_fg, bg=bg,
                )
                self.delta5_lbl.pack(pady=(0, px(1)))

            self.info_lbl = tk.Label(
                self.root, text="conectando...", font=("Segoe UI", 9),
                fg=info_fg, bg=bg,
            )
            self.info_lbl.pack(pady=(0, px(4)))

            widgets = [
                self.root, self.top_frame, self.value_lbl, self.arrow_lbl,
                self.info_lbl,
            ]
            if self.delta5_lbl is not None:
                widgets.append(self.delta5_lbl)
            if self.banner_lbl is not None:
                widgets.append(self.banner_lbl)

            self.graph_canvas = None
            if self.show_graph:
                self.graph_w, self.graph_h = W - px(24), px(38)
                self.graph_canvas = tk.Canvas(
                    self.root, width=self.graph_w, height=self.graph_h,
                    bg=bg, highlightthickness=0,
                )
                self.graph_canvas.pack(pady=(0, px(6)))
                widgets.append(self.graph_canvas)

        else:  # redondo, píldora o modo juego
            if self.shape == "pildora":
                Wc, Hc = px(176), px(60)
            elif self.shape == "juego":
                Wc, Hc = px(150), px(64)
            else:
                Wc = Hc = px(160)
            self._apply_geometry(Wc, Hc)

            self.root.configure(bg=TRANSPARENT_KEY, padx=0, pady=0)
            try:
                self.root.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
            except Exception:
                pass

            self.canvas = tk.Canvas(
                self.root, width=Wc, height=Hc, bg=TRANSPARENT_KEY, highlightthickness=0,
            )
            self.canvas.pack(fill="both", expand=True)
            self._canvas_size = (Wc, Hc)
            self.graph_canvas = None
            self.banner_lbl = None
            self.gauge_marker = None
            self.shape_item = None
            self._outline_value, self._outline_arrow = [], []
            cx, cy = Wc // 2, Hc // 2

            if self.shape == "juego":
                # Solo el número, con contorno para que se lea sobre cualquier fondo
                def outlined(x, y, font, bucket):
                    d = max(1, px(2))
                    for dx, dy in ((-d, 0), (d, 0), (0, -d), (0, d), (-d, -d), (d, -d), (-d, d), (d, d)):
                        bucket.append(self.canvas.create_text(x + dx, y + dy, text="", fill="#000000", font=font))
                    return self.canvas.create_text(x, y, text="--", fill=COLORS["stale"], font=font)

                self.value_id = outlined(int(Wc * 0.38), cy, ("Segoe UI", 30, "bold"), self._outline_value)
                self.arrow_id = outlined(int(Wc * 0.82), cy, ("Segoe UI Symbol", 20, "bold"), self._outline_arrow)
                self.delta5_id = self.canvas.create_text(cx, cy, text="", fill=info_fg)
                self.info_id = self.canvas.create_text(cx, cy, text="", fill=info_fg)
            else:
                use_gauge = self.shape == "redondo" and self.settings.get("range_ring")
                if use_gauge:
                    thick = max(6, px(10))
                    image = render_gauge(
                        Wc, bg, ring, TRANSPARENT_KEY, thick,
                        [(a, b, COLORS[k]) for a, b, k in gauge_segments()],
                    )
                    self.gauge_geom = (cx, cy, Wc / 2 - 1 - thick / 2)
                else:
                    image = render_shape(self.shape, Wc, Hc, bg, ring, max(2, px(2)), TRANSPARENT_KEY)
                    self._ring_color = ring
                # Forma dibujada con Pillow (suavizada). Hay que conservar la referencia.
                self.shape_image = ImageTk.PhotoImage(image)
                self.shape_item = self.canvas.create_image(0, 0, image=self.shape_image, anchor="nw")

                if self.shape == "pildora":
                    self.value_id = self.canvas.create_text(
                        int(Wc * 0.40), cy - px(5), text="--", fill=COLORS["stale"],
                        font=("Segoe UI", 22, "bold"),
                    )
                    self.arrow_id = self.canvas.create_text(
                        int(Wc * 0.70), cy - px(5), text="", fill=COLORS["stale"],
                        font=("Segoe UI Symbol", 16, "bold"),
                    )
                    self.delta5_id = self.canvas.create_text(
                        cx, cy, text="", fill=info_fg, font=("Segoe UI", 8, "bold"),
                    )
                    self.info_id = self.canvas.create_text(
                        cx, Hc - px(13), text="", fill=info_fg, font=("Segoe UI", 7),
                    )
                else:
                    self.value_id = self.canvas.create_text(
                        cx, cy - px(22), text="--", fill=COLORS["stale"],
                        font=("Segoe UI", 24, "bold"),
                    )
                    self.arrow_id = self.canvas.create_text(
                        cx, cy + px(2), text="", fill=COLORS["stale"],
                        font=("Segoe UI Symbol", 13, "bold"),
                    )
                    self.delta5_id = self.canvas.create_text(
                        cx, cy + px(22), text="", fill=info_fg,
                        font=("Segoe UI", 9, "bold"),
                    )
                    info_y = cy + px(42) if self.show_delta5 else cy + px(30)
                    self.info_id = self.canvas.create_text(
                        cx, info_y, text="", fill=info_fg,
                        font=("Segoe UI", 7),
                    )
                if use_gauge:
                    r = max(4, px(5))
                    self.gauge_marker = self.canvas.create_oval(0, 0, 0, 0, fill="#ffffff", outline=bg, width=max(1, px(2)))
                    self._gauge_r = r
                    self.canvas.itemconfig(self.gauge_marker, state="hidden")

            widgets = [self.canvas]

        # Modo juego: los clics atraviesan la ventana (solo Windows)
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        set_click_through(self.root, self.shape == "juego")

        for w in widgets:
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._drag)
            w.bind("<ButtonRelease-1>", self._end_drag)
            w.bind("<Button-3>", self._show_context_menu)

    def _build_caratula_ui(self):
        """Ventana de una carátula: una sola imagen dibujada con Pillow sobre un canvas transparente."""
        W, H = theme_size(self.caratula, self.scale)
        self._apply_geometry(W, H)
        self.root.configure(bg=TRANSPARENT_KEY, padx=0, pady=0)
        try:
            self.root.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.root, width=W, height=H, bg=TRANSPARENT_KEY, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self._canvas_size = (W, H)
        self._theme_item = self.canvas.create_image(0, 0, anchor="nw")
        # Estos elementos solo existen en la carátula Clásica
        self.graph_canvas = None
        self.banner_lbl = None
        self.gauge_marker = None
        self.shape_item = None
        self.delta5_lbl = None
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        set_click_through(self.root, False)
        for event, handler in (
            ("<ButtonPress-1>", self._start_drag), ("<B1-Motion>", self._drag),
            ("<ButtonRelease-1>", self._end_drag), ("<Button-3>", self._show_context_menu),
        ):
            self.canvas.bind(event, handler)

    def _draw_caratula(self, ti):
        """Dibuja la carátula elegida. Si falla, vuelve sola a la Clásica (el valor nunca queda sin mostrarse)."""
        key = (self.caratula, ti, self.scale)
        if key == self._theme_key:
            return True
        try:
            image = render_theme(self.caratula, ti, self.scale)
            self._theme_photo = ImageTk.PhotoImage(image)   # hay que conservar la referencia
            self.canvas.itemconfig(self._theme_item, image=self._theme_photo)
            self._theme_key = key
            return True
        except Exception:
            log.exception("No se pudo dibujar la carátula %s; se vuelve a la Clásica", self.caratula)
            self.caratula = CLASSIC
            self._build_ui()
            return False

    def _apply_geometry(self, width, height):
        """Coloca la ventana, asegurando que quede dentro de la pantalla (por si se
        desconectó un monitor o cambió la resolución desde la última vez)."""
        bounds = virtual_screen_bounds(self.screen_w, self.screen_h)
        self.pos_x, self.pos_y = clamp_position(self.pos_x, self.pos_y, width, height, bounds)
        self.root.geometry(f"{width}x{height}+{self.pos_x}+{self.pos_y}")

    # ---------- ACCIONES ----------
    def _process_actions(self):
        try:
            while True:
                action = self.actions.get_nowait()
                if isinstance(action, tuple) and action[0] == "shape":
                    self._set_shape(action[1])
                elif isinstance(action, tuple) and action[0] == "theme":
                    self._set_theme(action[1])
                elif isinstance(action, tuple) and action[0] == "caratula":
                    self._set_caratula(action[1])
                elif action == "toggle":
                    self.toggle()
                elif action == "delta5":
                    self._toggle_delta5()
                elif isinstance(action, tuple) and action[0] == "setting":
                    self._toggle_setting(action[1])
                elif isinstance(action, tuple) and action[0] == "unit":
                    self._set_unit(action[1])
                elif isinstance(action, tuple) and action[0] == "snooze":
                    self._snooze(action[1])
                elif isinstance(action, tuple) and action[0] == "alert":
                    self._deliver_alert(action[1])
                elif action == "snooze_clear":
                    self._snooze(None)
                elif action == "alerts_toggle":
                    self._toggle_alerts()
                elif action == "alerts_sound":
                    self.settings["alert_sound"] = not self.settings.get("alert_sound", True)
                    self._save_settings()
                    self._update_tray_menu()
                elif action == "alerts_test":
                    self._test_alert()
                elif action == "stats":
                    self._open_stats()
                elif action == "server_toggle":
                    self._toggle_server()
                elif action == "server_copy":
                    self._copy_overlay_url()
                elif action == "server_preview":
                    self._preview_overlay()
                elif action == "obs_file_toggle":
                    self.settings["obs_file_enabled"] = not self.settings.get("obs_file_enabled", False)
                    self._save_settings()
                    self._update_tray_menu()
                elif action == "discord_toggle":
                    self._toggle_discord()
                elif action == "discord_config":
                    self._open_discord()
                elif action == "history_toggle":
                    self.settings["save_history"] = not self.settings.get("save_history", True)
                    self._save_settings()
                    self._update_tray_menu()
                elif action == "history_clear":
                    self._clear_history()
                elif action == "graph":
                    self._toggle_graph()
                elif action == "logreads":
                    self.log_readings = not self.log_readings
                    self._save_settings()
                    self._update_tray_menu()
                elif action == "folder":
                    app_data_dir_open()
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

    def _update_tray_menu(self):
        try:
            self.tray.update_menu()  # actualiza las tildes del menú
        except Exception:
            pass

    def _toggle_setting(self, key):
        default = key == "click_panel"
        self.settings[key] = not self.settings.get(key, default)
        self._banner_key = None
        self._ring_color = None
        self._build_ui()
        self.refresh()
        self._save_settings()
        self._update_tray_menu()

    def _set_shape(self, shape):
        if shape == self.shape:
            return
        if shape == "juego" and not self._game_hint_shown:
            self._game_hint_shown = True
            if not messagebox.askokcancel(
                "Modo juego",
                "En este modo los clics atraviesan el widget (no se puede arrastrar ni abrir el menú "
                "con el mouse).\n\nPara cambiar de forma o salir del modo juego, usá el menú del ícono "
                "de la bandeja (junto al reloj): Forma.\n\n¿Activarlo?",
                parent=self.root,
            ):
                return
        self.shape = shape
        self._banner_key = None
        self._ring_color = None
        self._build_ui()
        self.refresh()
        self._save_settings()
        self._update_tray_menu()

    def _set_caratula(self, caratula):
        if caratula == self.caratula or caratula not in CARATULA_NAMES:
            return
        self.caratula = caratula
        self._banner_key = None
        self._ring_color = None
        self._build_ui()
        self.refresh()
        self._save_settings()
        self._update_tray_menu()

    def _set_theme(self, theme):
        if theme == self.theme:
            return
        self.theme = theme
        self._build_ui()
        self.refresh()
        self._save_settings()
        self._update_tray_menu()

    def _set_unit(self, unit):
        if unit == self.unit or unit not in UNITS:
            return
        self.unit = unit
        self.refresh()
        self._save_settings()
        self._update_tray_menu()
        if self._stats_window is not None:
            self._stats_window.set_unit(unit)

    # ---------- ALERTAS ----------
    def _toggle_alerts(self):
        enabling = not self.settings.get("alerts_enabled", False)
        if enabling:
            ok = messagebox.askokcancel(
                "Alertas de glucemia",
                "Las alertas de este widget son un complemento.\n\n"
                "NO reemplazan las alarmas de tu sensor ni de la app oficial, y no son "
                "un dispositivo médico. Dependen de la conexión a internet, de tu PC encendida "
                "y de que LibreLinkUp entregue datos a tiempo.\n\n¿Activarlas?",
                parent=self.root,
            )
            if not ok:
                return
        self.settings["alerts_enabled"] = enabling
        self._save_settings()
        self._update_tray_menu()

    def _snooze(self, minutes):
        engine = self.services.engine if self.services else None
        if engine is None:
            return
        if minutes is None:
            engine.clear_snooze()
        else:
            engine.snooze(minutes, datetime.now())

    def _test_alert(self):
        self._deliver_alert(Alert("test", "Glucemia: aviso de prueba", "Así se van a ver los avisos.", False))

    def queue_alert(self, alert):
        """Lo llama el hilo de servicios; la entrega ocurre en el hilo de la ventana."""
        self.actions.put(("alert", alert))

    def _deliver_alert(self, alert):
        try:
            self.tray.notify(alert.message, alert.title)
        except Exception:
            log.exception("No se pudo mostrar el aviso")
        if alert.urgent and not self.visible:
            self.show()  # un aviso urgente trae el widget de vuelta
        if self.settings.get("alert_sound", True):
            threading.Thread(target=_play_alert_sound, args=(alert.urgent,), daemon=True).start()

    # ---------- SERVIDOR LOCAL, OBS Y DISCORD ----------
    def start_server(self, quiet=False):
        if self.server is None:
            return False
        ok, msg = self.server.start()
        if not ok and not quiet:
            messagebox.showwarning("Servidor local", msg, parent=self.root)
        return ok

    def _toggle_server(self):
        if self.server is None:
            return
        if self.server.running:
            self.server.stop()
            self.settings["server_enabled"] = False
        else:
            ok = messagebox.askokcancel(
                "Servidor local para OBS",
                "Se va a activar un servidor que escucha SOLO en esta PC (127.0.0.1).\n\n"
                "Mientras esté activo, cualquier programa de tu computadora puede leer tu glucemia "
                "actual. No es accesible desde otras computadoras.\n\n¿Activarlo?",
                parent=self.root,
            )
            if not ok or not self.start_server():
                return
            self.settings["server_enabled"] = True
        self._save_settings()
        self._update_tray_menu()

    def _copy_overlay_url(self):
        if self.server is None:
            return
        if not self.server.running and not self._toggle_and_report():
            return
        url = self.server.overlay_url()
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            self.root.update()
        except Exception:
            log.exception("No se pudo copiar al portapapeles")
            return
        messagebox.showinfo(
            "Dirección copiada",
            f"{url}\n\nEn OBS: Fuentes → + → Navegador, pegá esa dirección y poné el ancho y alto que quieras "
            "(por ejemplo 400 x 200). Con theme=transparent el fondo queda transparente.",
            parent=self.root,
        )

    def _toggle_and_report(self):
        self._toggle_server()
        return bool(self.server and self.server.running)

    def _preview_overlay(self):
        if self.server is None:
            return
        if not self.server.running and not self._toggle_and_report():
            return
        webbrowser.open(self.server.overlay_url("dark"))

    def _toggle_discord(self):
        """Prende o apaga el envío sin perder la dirección guardada."""
        if self.settings.get("discord_enabled"):
            self.settings["discord_enabled"] = False
        else:
            if not self.discord_url:
                self.discord_url = cargar_webhook_discord()
            if not validate_webhook_url(self.discord_url):
                self._open_discord()  # todavía no hay una dirección válida: se configura primero
                return
            if not messagebox.askokcancel(
                "Discord",
                "Se van a enviar tus datos de glucemia al canal de Discord configurado.\n"
                "Cualquier persona con acceso a ese canal los va a poder ver.\n\n¿Activar el envío?",
                parent=self.root,
            ):
                return
            self.settings["discord_enabled"] = True
        self._save_settings()
        self._update_tray_menu()

    def _open_discord(self):
        if self._discord_window is not None and self._discord_window.alive():
            self._discord_window.focus()
            return
        self._discord_window = DiscordWindow(self)

    # ---------- HISTORIAL Y ESTADÍSTICAS ----------
    def _open_stats(self):
        if self.history is None:
            return
        if self._stats_window is not None and self._stats_window.alive():
            self._stats_window.focus()
            return
        self._stats_window = StatsWindow(self.root, self.history, self.unit, self.theme)

    def _clear_history(self):
        if self.history is None:
            return
        if messagebox.askyesno(
            "Borrar historial",
            "Se borra el historial local de lecturas (las estadísticas vuelven a empezar de cero).\n"
            "No afecta a tu cuenta de LibreLinkUp. ¿Borrar?",
            parent=self.root,
        ):
            self.history.clear()

    def _toggle_graph(self):
        self.show_graph = not self.show_graph
        self._build_ui()
        self.refresh()
        self._save_settings()
        self._update_tray_menu()

    def _toggle_delta5(self):
        self.show_delta5 = not self.show_delta5
        self._build_ui()
        self.refresh()
        self._save_settings()
        self._update_tray_menu()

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
        self._save_settings()
        self.state.stop.set()  # frena el hilo de consulta
        if self.server is not None:
            try:
                self.server.stop()
            except Exception:
                pass
        self.tray.stop()
        try:
            self.root.destroy()
        except Exception:
            pass

    # ---------- DRAG ----------
    CLICK_MAX_SECONDS = 0.35   # una pulsación más larga es "agarrar" el widget, no un clic
    DRAG_MIN_PIXELS = 4        # un temblor de la mano no cuenta como arrastre

    def _start_drag(self, event):
        self._dx, self._dy = event.x, event.y
        self._moved = False
        self._press_time = time.monotonic()
        self._press_root = (getattr(event, "x_root", None), getattr(event, "y_root", None))

    def _drag(self, event):
        if not self._moved:
            rx, ry = getattr(event, "x_root", None), getattr(event, "y_root", None)
            px, py = self._press_root
            if None not in (rx, ry, px, py) and abs(rx - px) < self.DRAG_MIN_PIXELS and abs(ry - py) < self.DRAG_MIN_PIXELS:
                return
        x = self.root.winfo_x() + event.x - self._dx
        y = self.root.winfo_y() + event.y - self._dy
        self.pos_x, self.pos_y = x, y
        self._moved = True
        self.root.geometry(f"+{x}+{y}")

    def _end_drag(self, event):
        if not self._moved:
            held = time.monotonic() - getattr(self, "_press_time", time.monotonic())
            if held <= self.CLICK_MAX_SECONDS and self.settings.get("click_panel", True) \
                    and (self.shape != "juego" or self.caratula != CLASSIC):
                self._toggle_panel()
            return
        self._moved = False
        # Si se soltó fuera de la pantalla, se vuelve a meter adentro
        bounds = virtual_screen_bounds(self.screen_w, self.screen_h)
        width, height = self.root.winfo_width(), self.root.winfo_height()
        self.pos_x, self.pos_y = clamp_position(self.pos_x, self.pos_y, width, height, bounds)
        self.root.geometry(f"+{self.pos_x}+{self.pos_y}")
        self._save_settings()

    # ---------- PANEL ----------
    def _toggle_panel(self):
        if self._panel is not None and self._panel.alive():
            self._panel.close()
            self._panel = None
            return
        self._panel = DetailPanel(self)

    # ---------- TRAY ICON ----------
    def update_tray(self, value, color, title):
        key = (value, color, title)
        if key != self.last_tray:
            self.tray.icon = make_icon_image(value, color)
            self.tray.title = title[:120]  # Windows corta el tooltip en ~128 caracteres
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
            error_detail = self.state.error_detail
            history = list(self.state.history)
        value_text = format_value(value, self.unit)
        age = None

        if value is None:
            color = COLORS["error"]
            info_text = error or "conectando..."
            delta5_text = ""
            title = f"Glucemia: {error_detail or 'sin datos'}"
        else:
            age = minutes_since(ts) if ts else 0
            stale = age > STALE_MINUTES
            color = COLORS["stale"] if stale else color_for(value)

            if error:
                # El valor sigue visible (con su antigüedad), pero se avisa del problema
                if self._short_info():
                    info_text = error
                else:
                    info_text = f"{error} · {int(age)} min"
            else:
                # El cambio primero y el tiempo después ('+4 · hace 1 min'); con dato viejo solo el tiempo
                info_text = format_last(age, prev_value, value, self.unit,
                                        short=self._short_info(), with_delta=not stale)

            # Delta de 5 min (se calcula siempre, se muestra solo si está activado)
            delta5_text = format_change5(value, value_5min_ago, self.unit)

            title = f"Glucemia: {value_text} {self.unit} {arrow} (hace {int(age)} min)".replace("  ", " ")
            if error_detail:
                title += f" - {error_detail}"

        delta5_color = color if value is not None else COLORS["error"]

        # Aviso visual (borde y franja) con los mismos umbrales que las alertas
        banner = None
        if value is not None:
            cfg = config_from_settings(self.settings)
            banner = alert_banner(value, arrow, age, cfg.urgent_low, cfg.low, cfg.high)

        drawn = False
        if self.caratula != CLASSIC:
            stale_now = value is not None and age is not None and age > STALE_MINUTES
            zone = "none" if value is None else ("stale" if stale_now else zone_key(value))
            ti = ThemeInput(
                value_text=value_text, arrow=arrow or "", zone=zone, color=color, value=value,
                delta5=delta5_text if self.show_delta5 else "", info=info_text, unit=self.unit,
                history=tuple(history), now_ts=ts if value is not None else None,
            )
            drawn = self._draw_caratula(ti)
            if not drawn:
                self.refresh()   # la carátula falló: se redibuja enseguida en la Clásica
                return
        if drawn:
            pass
        elif self.shape == "cuadrado":
            self.value_lbl.config(text=value_text, fg=color)
            self.arrow_lbl.config(text=arrow, fg=color)
            if self.delta5_lbl is not None:
                self.delta5_lbl.config(text=delta5_text, fg=delta5_color)
            self.info_lbl.config(text=info_text)
            if self.graph_canvas is not None:
                self._draw_graph(history, ts, value is not None, color)
            if self.banner_lbl is not None:
                self._apply_banner(banner if self.settings.get("visual_alert") else None)
        elif self.shape == "juego":
            for item in self._outline_value:
                self.canvas.itemconfig(item, text=value_text)
            for item in self._outline_arrow:
                self.canvas.itemconfig(item, text=arrow)
            self.canvas.itemconfig(self.value_id, text=value_text, fill=color)
            self.canvas.itemconfig(self.arrow_id, text=arrow, fill=color)
        else:
            self.canvas.itemconfig(self.value_id, text=value_text, fill=color)
            self.canvas.itemconfig(self.arrow_id, text=arrow, fill=color)
            self.canvas.itemconfig(
                self.delta5_id,
                text=delta5_text if (self.show_delta5 and self.shape == "redondo") else "",
                fill=delta5_color,
            )
            self.canvas.itemconfig(self.info_id, text=info_text)
            self._update_gauge(value, age if value is not None else None)
            if self.gauge_marker is None and self.shape_item is not None:
                self._apply_ring_color(banner[2] if (banner and self.settings.get("visual_alert")) else None)

        self.update_tray(value_text, color, title)
        self._refresh_job = self.root.after(5000, self.refresh)

    def _apply_banner(self, banner):
        """Borde de color y franja con texto en la forma cuadrada (solo si cambió)."""
        bg = THEMES[self.theme]["bg"]
        key = banner[:2] if banner else None
        if key == self._banner_key:
            return
        self._banner_key = key
        if banner:
            _kind, text, color = banner
            self.root.configure(bg=color, padx=self.px(3), pady=self.px(3))
            self.banner_lbl.config(text=text, bg=color, fg="white")
        else:
            self.root.configure(bg=bg, padx=0, pady=0)
            self.banner_lbl.config(text="", bg=bg)

    def _apply_ring_color(self, alert_color):
        """Aro de la forma redonda/píldora: del color de la alerta cuando corresponde."""
        base = THEMES[self.theme]["ring"]
        want = alert_color or base
        if want == self._ring_color or self.shape_item is None:
            return
        self._ring_color = want
        Wc, Hc = self._canvas_size
        image = render_shape(self.shape, Wc, Hc, THEMES[self.theme]["bg"], want, max(2, self.px(2)) + (self.px(2) if alert_color else 0), TRANSPARENT_KEY)
        self.shape_image = ImageTk.PhotoImage(image)
        self.canvas.itemconfig(self.shape_item, image=self.shape_image)

    def _update_gauge(self, value, age):
        """Mueve el punto blanco del anillo de rangos hasta el valor actual."""
        if self.gauge_marker is None:
            return
        if value is None:
            self.canvas.itemconfig(self.gauge_marker, state="hidden")
            return
        cx, cy, radius = self.gauge_geom
        x, y = gauge_point(cx, cy, radius, gauge_fraction(value))
        r = self._gauge_r
        self.canvas.coords(self.gauge_marker, x - r, y - r, x + r, y + r)
        self.canvas.itemconfig(self.gauge_marker, state="normal")

    def _draw_graph(self, history, ts, has_value, color):
        """Gráfico de las últimas horas: banda del rango objetivo, línea y último punto."""
        draw_graph(
            self.graph_canvas, self.graph_w, self.graph_h, history, ts if has_value else None,
            HISTORY_HOURS, THEMES[self.theme]["ring"], THEMES[self.theme]["info"], color,
            max(1, self.px(1)), max(2, self.px(3)),
        )

    def run(self):
        self.root.mainloop()
        return self.logout


def arrancar_widget(settings, email, password, client=None, patient=None):
    """Corre el widget. Devuelve True si se pidió cambiar credenciales."""
    state = State()
    history = HistoryStore()
    try:
        history.load()
    except Exception:
        log.exception("No se pudo cargar el historial")
    widget = Widget(state, settings, history)
    widget.services = Services(state, lambda: widget.settings, history, widget.queue_alert)

    # Servicios opcionales (todos apagados por defecto)
    widget.server = LocalServer(state, lambda: widget.settings, history, settings["server_port"])
    if settings["server_enabled"]:
        widget.start_server(quiet=True)
    widget.discord_url = cargar_webhook_discord()  # aunque el envío esté apagado, la dirección sigue guardada
    widget.discord = DiscordNotifier(lambda: widget.discord_url)
    widget.services.extra_listeners.append(widget.discord.on_tick)
    widget.services.extra_listeners.append(ObsFileWriter().on_tick)
    threading.Thread(
        target=fetch_loop,
        args=(state, conectar, email, password),
        kwargs=dict(
            region=settings["region"], client=client, patient=patient,
            log_readings=lambda: widget.log_readings,
        ),
        daemon=True,
    ).start()
    threading.Thread(target=widget.services.run, daemon=True).start()
    return widget.run()


def main():
    enable_dpi_awareness()

    mutex = acquire_single_instance()
    if mutex is None:
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            "Glucemia", "El widget ya está abierto.\nBuscalo en la bandeja del sistema (junto al reloj).",
        )
        root.destroy()
        return

    setup_logging(app_data_dir(), VERSION)
    install_default_timeout()
    settings = load_settings()

    while True:
        email, password = cargar_credenciales()
        client = patient = None

        if not email or not password:
            # No hay credenciales guardadas: pedirlas con la ventana de login
            login = LoginWindow(settings["region"])
            if not login.result:
                return  # cerró la ventana sin ingresar
            email, password, client, patient, region = login.result
            settings["region"] = region
            save_settings(settings)

        cambiar_credenciales = arrancar_widget(settings, email, password, client, patient)
        if not cambiar_credenciales:
            return  # "Salir": termina el programa


if __name__ == "__main__":
    main()
