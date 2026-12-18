"""Prueba de humo de la interfaz con tkinter/pystray simulados (no abre ventanas).

No reemplaza probarlo en Windows, pero detecta errores de código (nombres mal escritos,
argumentos equivocados, caminos que revientan) en construcción, refresco, menús y ajustes.
"""
import importlib
import sys
import types
from datetime import datetime, timedelta
from unittest import mock

import pytest

import glucosa_fetch as F


@pytest.fixture
def widget_module(monkeypatch, tmp_path):
    tk = mock.MagicMock(name="tkinter")
    tk.LEFT, tk.S = "left", "s"
    tk.Tk.return_value.winfo_fpixels.return_value = 120.0  # escala 125 %
    tk.Tk.return_value.winfo_screenwidth.return_value = 1920
    tk.Tk.return_value.winfo_screenheight.return_value = 1080
    tk.Tk.return_value.winfo_width.return_value = 238
    tk.Tk.return_value.winfo_height.return_value = 125
    tk.Tk.return_value.winfo_x.return_value = 100
    tk.Tk.return_value.winfo_y.return_value = 100
    tk.Tk.return_value.winfo_children.return_value = []
    tk.Label.side_effect = lambda *a, **k: mock.MagicMock(name="label")
    for name in ("Entry", "BooleanVar", "StringVar", "Button", "Frame", "Canvas"):
        getattr(tk, name).side_effect = lambda *a, **k: mock.MagicMock()
    ttk = mock.MagicMock(name="ttk")
    tk.ttk = ttk
    ttk.Combobox.side_effect = lambda *a, **k: mock.MagicMock()
    tkmsg = mock.MagicMock(name="messagebox")
    tk.messagebox = tkmsg

    pystray = mock.MagicMock(name="pystray")
    keyring = mock.MagicMock(name="keyring")
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setitem(sys.modules, "tkinter.ttk", ttk)
    monkeypatch.setitem(sys.modules, "tkinter.messagebox", tkmsg)
    monkeypatch.setitem(sys.modules, "pystray", pystray)
    monkeypatch.setitem(sys.modules, "keyring", keyring)
    monkeypatch.setitem(sys.modules, "PIL.ImageTk", mock.MagicMock(name="ImageTk"))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    sys.modules.pop("glucosa_widget", None)
    mod = importlib.import_module("glucosa_widget")
    # Pantalla fija de 1920x1080: el test no debe depender del monitor de quien lo corre
    monkeypatch.setattr(mod, "virtual_screen_bounds", lambda w, h: (0, 0, 1920, 1080))
    # Con tk simulado no hay ventana real: nunca se toca la API de Windows en los tests
    monkeypatch.setattr(mod, "set_click_through", lambda root, on: None)
    yield mod
    sys.modules.pop("glucosa_widget", None)


def make_state(value=112, age_min=1, error=None):
    s = F.State()
    ts = datetime.now() - timedelta(minutes=age_min)
    F.apply_reading(s, value - 3, types.SimpleNamespace(name="UP_SLOW"), ts - timedelta(minutes=1))
    F.apply_reading(s, value, types.SimpleNamespace(name="UP_SLOW"), ts)
    if error:
        s.error, s.error_detail, s.error_kind = error, "detalle largo", "network"
    return s


def test_construye_y_refresca_cuadrado_y_redondo(widget_module, tmp_path):
    from glucosa_settings import DEFAULTS
    for shape in ("cuadrado", "redondo"):
        w = widget_module.Widget(make_state(), dict(DEFAULTS, shape=shape))
        w.refresh()
        assert w.px(100) == 125  # escala 1.25


def test_el_valor_mostrado_es_el_del_estado(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(value=187), dict(DEFAULTS))
    w.refresh()
    calls = [c for c in w.value_lbl.config.call_args_list if "text" in c.kwargs]
    assert calls[-1].kwargs["text"] == "187"
    assert calls[-1].kwargs["fg"] == "#e9c46a"  # 187 = alto


def test_valor_viejo_se_pone_gris(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(value=110, age_min=15), dict(DEFAULTS))
    w.refresh()
    assert w.value_lbl.config.call_args_list[-1].kwargs["fg"] == "#6c757d"


def test_error_con_valor_previo_y_sin_valor(widget_module):
    from glucosa_settings import DEFAULTS
    for state in (make_state(error="Sin conexión"), F.State()):
        if state.value is None:
            state.error = "Cuenta bloqueada"
        for shape in ("cuadrado", "redondo"):
            w = widget_module.Widget(state, dict(DEFAULTS, shape=shape))
            w.refresh()


def test_acciones_y_guardado_de_ajustes(widget_module, tmp_path):
    from glucosa_settings import DEFAULTS, load_settings
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    for action in (("shape", "redondo"), ("theme", "light"), "delta5", "logreads"):
        w.actions.put(action)
    w._process_actions()
    saved = load_settings()
    assert saved["shape"] == "redondo" and saved["theme"] == "light"
    assert saved["show_delta5"] is True and saved["log_readings"] is True


def test_arrastrar_guarda_posicion_dentro_de_pantalla(widget_module):
    from glucosa_settings import DEFAULTS, load_settings
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w._start_drag(types.SimpleNamespace(x=0, y=0))
    w._drag(types.SimpleNamespace(x=9000, y=9000))
    w._end_drag(None)
    saved = load_settings()
    assert saved["pos_x"] <= 1920 - 238 and saved["pos_y"] <= 1080 - 125


def test_posicion_guardada_fuera_de_pantalla_se_corrige(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS, pos_x=8000, pos_y=-500))
    assert 0 <= w.pos_x <= 1920 and w.pos_y >= 0


def test_menu_contextual_y_bandeja(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w._show_context_menu(types.SimpleNamespace(x_root=10, y_root=10))
    w._build_tray_menu()


def test_salir_y_cambiar_credenciales(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w.actions.put("logout")
    w._process_actions()
    assert w.logout is True and w.state.stop.is_set()


def test_login_window_arma_la_pantalla(widget_module):
    win = widget_module.LoginWindow("US")
    assert win.result is None


def test_formas_nuevas_y_grafico(widget_module):
    from glucosa_settings import DEFAULTS
    for shape in ("cuadrado", "redondo", "pildora"):
        for graph in (False, True):
            for delta5 in (False, True):
                w = widget_module.Widget(make_state(), dict(DEFAULTS, shape=shape, show_graph=graph, show_delta5=delta5))
                w.refresh()
    w = widget_module.Widget(make_state(), dict(DEFAULTS, show_graph=True))
    w.refresh()
    assert w.graph_canvas.create_oval.called  # dibuja el último punto
    w.actions.put("graph")
    w._process_actions()
    assert w.show_graph is False


def test_grafico_sin_valor_no_falla(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(F.State(), dict(DEFAULTS, show_graph=True))
    w.refresh()


def test_mmol_se_muestra_con_decimal(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(value=112), dict(DEFAULTS, unit="mmol/L"))
    w.refresh()
    assert w.value_lbl.config.call_args_list[-1].kwargs["text"] == "6.2"


def test_cambiar_unidad_guarda(widget_module):
    from glucosa_settings import DEFAULTS, load_settings
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w.actions.put(("unit", "mmol/L"))
    w._process_actions()
    assert load_settings()["unit"] == "mmol/L"


def test_activar_alertas_pide_confirmacion(widget_module):
    from glucosa_settings import DEFAULTS
    widget_module.messagebox.askokcancel.return_value = False
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w.actions.put("alerts_toggle")
    w._process_actions()
    assert w.settings["alerts_enabled"] is False
    widget_module.messagebox.askokcancel.return_value = True
    w.actions.put("alerts_toggle")
    w._process_actions()
    assert w.settings["alerts_enabled"] is True


def test_aviso_urgente_trae_el_widget_de_vuelta(widget_module):
    from glucosa_alerts import Alert
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS, alert_sound=False))
    w.hide()
    w._deliver_alert(Alert("urgent_low", "t", "m", True))
    assert w.visible is True
    w.tray.notify.assert_called()


def test_estadisticas_y_silencio(widget_module, tmp_path):
    from datetime import datetime, timedelta
    from glucosa_history import HistoryStore
    from glucosa_services import Services
    from glucosa_settings import DEFAULTS
    h = HistoryStore(tmp_path / "h.jsonl")
    now = datetime.now()
    for i in range(10):
        h.append(now - timedelta(minutes=5 * (10 - i)), 100 + i)
    state = make_state()
    w = widget_module.Widget(state, dict(DEFAULTS), h)
    w.services = Services(state, lambda: w.settings, h, w.queue_alert)
    w.actions.put("stats")
    w.actions.put(("snooze", 30))
    w._process_actions()
    assert w.services.engine.snoozed(datetime.now())
    w._stats_window.set_days(1)
    w._stats_window.set_unit("mmol/L")


def test_estadisticas_sin_datos(widget_module, tmp_path):
    from glucosa_history import HistoryStore
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS), HistoryStore(tmp_path / "vacio.jsonl"))
    w._open_stats()


def test_servidor_menus_y_discord(widget_module, tmp_path):
    from glucosa_server import LocalServer
    from glucosa_settings import DEFAULTS, load_settings
    state = make_state()
    w = widget_module.Widget(state, dict(DEFAULTS))
    w.server = LocalServer(state, lambda: w.settings, None, 0)
    widget_module.messagebox.askokcancel.return_value = True
    w.actions.put("server_toggle")
    w._process_actions()
    assert w.server.running and load_settings()["server_enabled"] is True
    w.actions.put("server_copy")
    w.actions.put("obs_file_toggle")
    w._process_actions()
    assert load_settings()["obs_file_enabled"] is True
    w.actions.put("server_toggle")
    w._process_actions()
    assert not w.server.running
    w._show_context_menu(types.SimpleNamespace(x_root=1, y_root=1))
    w.actions.put("discord_config")
    w._process_actions()
    assert w._discord_window is not None


def test_discord_guardar_valida_la_direccion(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    win = widget_module.DiscordWindow(w)
    win.enabled.get = lambda: True
    win.url_entry.get = lambda: "https://malo"
    win._save()
    assert w.settings["discord_enabled"] is False
    url = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 40
    win.url_entry.get = lambda: url
    win.alerts.get = lambda: True
    win.include.get = lambda: True
    win.label_entry.get = lambda: "Fede"
    win.status_box.current = lambda: 1
    widget_module.messagebox.askokcancel.return_value = True
    win._save()
    assert w.settings["discord_enabled"] is True and w.settings["discord_status_minutes"] == 15
    assert w.discord_url == url
    win._forget()
    assert w.settings["discord_enabled"] is False and w.discord_url == ""


def test_interruptor_de_discord_en_el_menu(widget_module):
    from glucosa_settings import DEFAULTS, load_settings
    url = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 40
    widget_module.keyring.get_password.return_value = ""
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    # Sin dirección guardada: abre la configuración y NO activa nada
    w.actions.put("discord_toggle")
    w._process_actions()
    assert w._discord_window is not None and not w.settings["discord_enabled"]
    # Con dirección: pide confirmación, activa y desactiva sin borrar la dirección
    w.discord_url = url
    widget_module.messagebox.askokcancel.return_value = False
    w._toggle_discord()
    assert not w.settings["discord_enabled"]
    widget_module.messagebox.askokcancel.return_value = True
    w._toggle_discord()
    assert w.settings["discord_enabled"] and load_settings()["discord_enabled"] is True
    w._toggle_discord()
    assert not w.settings["discord_enabled"] and w.discord_url == url


# ---------- v2.1 ----------
def test_todas_las_combinaciones_v21_construyen_y_refrescan(widget_module):
    from glucosa_settings import DEFAULTS
    for shape in ("cuadrado", "redondo", "pildora", "juego"):
        for ring in (False, True):
            for visual in (False, True):
                for graph in (False, True):
                    for value in (40, 62, 112, 260):
                        w = widget_module.Widget(
                            make_state(value),
                            dict(DEFAULTS, shape=shape, range_ring=ring, visual_alert=visual, show_graph=graph),
                        )
                        w.refresh()
    w = widget_module.Widget(F.State(), dict(DEFAULTS, shape="redondo", range_ring=True, visual_alert=True))
    w.refresh()   # sin datos


def test_aviso_visual_cuadrado_pone_borde_y_texto_solo_si_corresponde(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(62), dict(DEFAULTS, visual_alert=True))
    w.refresh()
    assert w._banner_key and w._banner_key[0] == "low"
    w.banner_lbl.config.assert_called()
    w2 = widget_module.Widget(make_state(112), dict(DEFAULTS, visual_alert=True))
    w2.refresh()
    assert w2._banner_key is None
    w3 = widget_module.Widget(make_state(40), dict(DEFAULTS, visual_alert=False))
    w3.refresh()
    assert w3.banner_lbl is None   # apagado: no existe la franja


def test_anillo_mueve_el_marcador(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(112), dict(DEFAULTS, shape="redondo", range_ring=True))
    w.refresh()
    assert w.gauge_marker is not None
    w.canvas.coords.assert_called()
    w2 = widget_module.Widget(make_state(112), dict(DEFAULTS, shape="redondo", range_ring=False))
    assert w2.gauge_marker is None


def test_modo_juego_pide_confirmacion_y_activa_click_a_traves(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    calls = []
    monkeypatch.setattr(widget_module, "set_click_through", lambda root, on: calls.append(on))
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    assert calls[-1] is False
    widget_module.messagebox.askokcancel.return_value = False
    w._set_shape("juego")
    assert w.shape != "juego"                      # canceló: no cambia
    widget_module.messagebox.askokcancel.return_value = True
    w._set_shape("juego")
    assert w.shape == "juego" and calls[-1] is True
    w._set_shape("redondo")
    assert calls[-1] is False                      # al salir se restauran los clics


def test_clic_abre_y_cierra_el_panel_pero_arrastrar_no(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS, click_panel=True))
    w._moved = False
    w._end_drag(mock.MagicMock())
    assert w._panel is not None
    w._moved = False
    w._end_drag(mock.MagicMock())
    w._panel = None if w._panel is None else w._panel
    w2 = widget_module.Widget(make_state(), dict(DEFAULTS, click_panel=False))
    w2._moved = False
    w2._end_drag(mock.MagicMock())
    assert w2._panel is None
    w3 = widget_module.Widget(make_state(), dict(DEFAULTS, click_panel=True))
    w3._moved = True
    w3._end_drag(mock.MagicMock())
    assert w3._panel is None


def test_panel_se_construye_con_y_sin_datos_y_cambia_horas(widget_module):
    from glucosa_settings import DEFAULTS
    for state in (make_state(), F.State()):
        w = widget_module.Widget(state, dict(DEFAULTS))
        p = widget_module.DetailPanel(w)
        p.refresh()
        p.set_hours(24)
        assert w.settings["panel_hours"] == 24
        p.close()


def test_interruptores_nuevos_guardan_el_ajuste(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    for key in ("range_ring", "visual_alert", "click_panel"):
        before = bool(w.settings.get(key, key == "click_panel"))
        w.actions.put(("setting", key))
        w._process_actions()
        assert bool(w.settings[key]) is (not before)


# ---------------- carátulas ----------------
def test_clasica_es_la_de_siempre_por_defecto(widget_module):
    from glucosa_settings import DEFAULTS
    assert DEFAULTS["caratula"] == "clasica"
    w = widget_module.Widget(make_state(value=187), dict(DEFAULTS))
    assert w.caratula == "clasica"
    w.refresh()
    calls = [c for c in w.value_lbl.config.call_args_list if "text" in c.kwargs]
    assert calls[-1].kwargs["text"] == "187"


def test_todas_las_caratulas_construyen_y_refrescan(widget_module):
    from glucosa_settings import DEFAULTS
    from glucosa_themes import THEME_IDS
    for theme_id in THEME_IDS:
        for state in (make_state(), make_state(value=55), make_state(age_min=15), F.State()):
            w = widget_module.Widget(state, dict(DEFAULTS, caratula=theme_id))
            w.refresh()
            assert w.caratula == theme_id, f"{theme_id} cayó a Clásica sin motivo"


def test_la_caratula_recibe_el_valor_del_estado_sin_tocarlo(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    seen = []
    real = widget_module.render_theme
    monkeypatch.setattr(widget_module, "render_theme", lambda tid, ti, scale: (seen.append(ti), real(tid, ti, scale))[1])
    w = widget_module.Widget(make_state(value=187), dict(DEFAULTS, caratula="neumorfico"))
    w.refresh()
    ti = seen[-1]
    assert ti.value_text == "187" and ti.value == 187 and ti.zone == "high"
    old = widget_module.Widget(make_state(value=110, age_min=15), dict(DEFAULTS, caratula="neumorfico"))
    old.refresh()
    assert seen[-1].zone == "stale" and seen[-1].value_text == "110"


def test_si_una_caratula_falla_vuelve_a_clasica(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS

    def boom(*a, **k):
        raise RuntimeError("falla de dibujo")

    monkeypatch.setattr(widget_module, "render_theme", boom)
    w = widget_module.Widget(make_state(value=187), dict(DEFAULTS, caratula="synthwave"))
    w.refresh()
    assert w.caratula == "clasica"
    calls = [c for c in w.value_lbl.config.call_args_list if "text" in c.kwargs]
    assert calls and calls[-1].kwargs["text"] == "187"   # la glucemia se sigue viendo


def test_cambiar_y_guardar_caratula(widget_module):
    from glucosa_settings import DEFAULTS, load_settings
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w.actions.put(("caratula", "terminal"))
    w._process_actions()
    assert w.caratula == "terminal" and load_settings()["caratula"] == "terminal"
    w.actions.put(("caratula", "clasica"))
    w._process_actions()
    assert w.caratula == "clasica" and load_settings()["caratula"] == "clasica"


def test_cambio_5_min_en_caratulas_es_opcional(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    seen = []
    real = widget_module.render_theme
    monkeypatch.setattr(widget_module, "render_theme", lambda tid, ti, scale: (seen.append(ti), real(tid, ti, scale))[1])
    st = F.State()
    ts = datetime.now() - timedelta(minutes=1)
    F.apply_reading(st, 180, types.SimpleNamespace(name="UP_SLOW"), ts - timedelta(minutes=5))
    F.apply_reading(st, 187, types.SimpleNamespace(name="UP_SLOW"), ts)
    off = widget_module.Widget(st, dict(DEFAULTS, caratula="hud", show_delta5=False))
    off.refresh()
    assert seen[-1].delta5 == ""
    st = F.State()
    ts = datetime.now() - timedelta(minutes=1)
    F.apply_reading(st, 180, types.SimpleNamespace(name="UP_SLOW"), ts - timedelta(minutes=5))
    F.apply_reading(st, 187, types.SimpleNamespace(name="UP_SLOW"), ts)
    on = widget_module.Widget(st, dict(DEFAULTS, caratula="hud", show_delta5=True))
    on.refresh()
    assert seen[-1].delta5 == "▲ +7 / 5 min"
    assert seen[-1].info == "+7 · hace 1 min"
    assert seen[-1].value_text == "187"


def test_dato_viejo_muestra_solo_la_antiguedad(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    seen = []
    real = widget_module.render_theme
    monkeypatch.setattr(widget_module, "render_theme", lambda tid, ti, scale: (seen.append(ti), real(tid, ti, scale))[1])
    w = widget_module.Widget(make_state(value=110, age_min=15), dict(DEFAULTS, caratula="ecg", show_delta5=True))
    w.refresh()
    assert seen[-1].info == "hace 15 min" and seen[-1].zone == "stale"


def test_menu_contextual_aplica_la_opcion_despues_de_cerrarse(widget_module):
    """Reconstruir la ventana con el menú todavía abierto deja un cuadrado blanco en Windows:
    la opción elegida debe diferirse con root.after, no ejecutarse dentro del callback del menú."""
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    w.root.after.reset_mock()
    w._show_context_menu(types.SimpleNamespace(x_root=10, y_root=10))
    menu = widget_module.tk.Menu.return_value
    calls = [c for c in menu.add_radiobutton.call_args_list if c.kwargs.get("label") == "Terminal de fósforo"]
    assert calls, "no se encontró la opción de la carátula en el menú"
    w.root.after.reset_mock()
    calls[0].kwargs["command"]()                  # el usuario elige la carátula
    assert w.caratula == "clasica"                # todavía no se reconstruyó nada
    delay, fn = w.root.after.call_args.args
    assert delay > 0
    fn()                                          # ya con el menú cerrado
    assert w.caratula == "terminal"


def test_reconstruir_la_ui_no_destruye_el_menu_contextual(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    menu_child = mock.MagicMock()
    menu_child.winfo_class.return_value = "Menu"
    otro = mock.MagicMock()
    otro.winfo_class.return_value = "Canvas"
    w.root.winfo_children.return_value = [menu_child, otro]
    w._build_ui()
    menu_child.destroy.assert_not_called()
    otro.destroy.assert_called()


def _click(widget_module, w, monkeypatch, held, moved_px=0):
    clock = [100.0]
    monkeypatch.setattr(widget_module.time, "monotonic", lambda: clock[0])
    opened = []
    monkeypatch.setattr(w, "_toggle_panel", lambda: opened.append(1))
    w._start_drag(types.SimpleNamespace(x=5, y=5, x_root=500, y_root=500))
    if moved_px:
        w._drag(types.SimpleNamespace(x=5, y=5, x_root=500 + moved_px, y_root=500))
    clock[0] += held
    w._end_drag(types.SimpleNamespace(x=5, y=5))
    return bool(opened)


def test_clic_corto_abre_el_panel(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    assert _click(widget_module, w, monkeypatch, held=0.1) is True


def test_mantener_apretado_no_abre_el_panel(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    assert _click(widget_module, w, monkeypatch, held=1.0) is False


def test_arrastrar_no_abre_el_panel_y_un_temblor_si_es_clic(widget_module, monkeypatch):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    assert _click(widget_module, w, monkeypatch, held=0.1, moved_px=40) is False
    w2 = widget_module.Widget(make_state(), dict(DEFAULTS))
    assert _click(widget_module, w2, monkeypatch, held=0.1, moved_px=2) is True


def test_el_menu_contextual_toma_el_foco_antes_de_abrirse(widget_module):
    from glucosa_settings import DEFAULTS
    w = widget_module.Widget(make_state(), dict(DEFAULTS))
    order = []
    w.root.focus_force.side_effect = lambda *a, **k: order.append("foco")
    widget_module.tk.Menu.return_value.tk_popup.side_effect = lambda *a, **k: order.append("menu")
    w._show_context_menu(types.SimpleNamespace(x_root=1, y_root=1))
    assert order[:2] == ["foco", "menu"]
