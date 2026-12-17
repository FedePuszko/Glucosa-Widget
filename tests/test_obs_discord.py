import types
from datetime import datetime, timedelta

import glucosa_discord as D
import glucosa_obs as O
from glucosa_alerts import Alert

URL = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 40


def snap(value=112, age=1, arrow="↗", prev=110, error=None):
    return types.SimpleNamespace(
        value=value, prev_value=prev, arrow=arrow, error=error, error_kind=None,
        timestamp=None if age is None else datetime.now() - timedelta(minutes=age),
    )


# ---------- OBS ----------
def test_texto_obs_por_defecto():
    assert O.format_obs_text(snap()) == "112 ↗"
    assert O.format_obs_text(snap(), "mmol/L") == "6.2 ↗"


def test_texto_obs_plantilla_y_variables():
    assert O.format_obs_text(snap(), template="$value $unit $delta") == "112 mg/dL (+2)"
    assert O.format_obs_text(snap(), template="$value hace $age min $desconocido") == "112 hace 1 min $desconocido"
    assert O.format_obs_text(snap(), template="${__class__}") == "${__class__}"  # no ejecuta nada


def test_texto_obs_dato_viejo_o_sin_dato():
    assert O.format_obs_text(snap(age=30)) == "--"
    assert O.format_obs_text(snap(value=None)) == "--"


def test_archivo_obs_se_escribe_solo_si_cambia(tmp_path):
    w = O.ObsFileWriter(tmp_path / "o.txt")
    cfg = {"obs_file_enabled": True, "unit": "mg/dL"}
    w.on_tick(snap(), [], cfg)
    assert (tmp_path / "o.txt").read_text(encoding="utf-8") == "112 ↗"
    (tmp_path / "o.txt").write_text("otro", encoding="utf-8")
    w.on_tick(snap(), [], cfg)  # mismo texto: no reescribe
    assert (tmp_path / "o.txt").read_text(encoding="utf-8") == "otro"
    w.on_tick(snap(value=120), [], cfg)
    assert (tmp_path / "o.txt").read_text(encoding="utf-8") == "120 ↗"


def test_archivo_obs_apagado_no_escribe(tmp_path):
    w = O.ObsFileWriter(tmp_path / "o.txt")
    w.on_tick(snap(), [], {"obs_file_enabled": False})
    assert not (tmp_path / "o.txt").exists()


# ---------- Discord ----------
def test_validacion_de_webhook():
    assert D.validate_webhook_url(URL)
    assert D.validate_webhook_url(URL.replace("discord.com", "discordapp.com"))
    assert D.validate_webhook_url(URL.replace("https://", "https://ptb."))
    for bad in ("", "http://discord.com/api/webhooks/123456789012345678/" + "a" * 40,
                "https://evil.com/api/webhooks/123456789012345678/" + "a" * 40,
                "https://discord.com.evil.com/api/webhooks/123456789012345678/" + "a" * 40,
                "https://discord.com/api/webhooks/12/abc", None):
        assert not D.validate_webhook_url(bad or ""), bad


def test_payload_no_menciona_a_nadie_y_limpia_la_etiqueta():
    p = D.build_payload("low", "glucemia baja", snap(65, arrow="↘"), include_value=True, label="@everyone `Fede`")
    assert p["allowed_mentions"] == {"parse": []}
    assert "@" not in p["content"] and "`" not in p["content"]
    assert "65 mg/dL ↘" in p["content"] and "everyone" in p["content"]  # solo texto inofensivo


def test_payload_sin_valor():
    p = D.build_payload("low", "glucemia baja", snap(65), include_value=False)
    assert "65" not in p["content"]


class Recorder:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def __call__(self, url, payload):
        if self.fail:
            raise RuntimeError("caído")
        self.sent.append((url, payload))


def notifier(rec, clock):
    return D.DiscordNotifier(lambda: URL, sender=rec, clock=lambda: clock[0], background=False)


CFG = {"discord_enabled": True, "discord_alerts": True, "discord_include_value": True, "unit": "mg/dL"}


def test_apagado_no_envia():
    rec, clock = Recorder(), [datetime(2026, 12, 17, 12)]
    notifier(rec, clock).on_tick(snap(), [Alert("low", "Glucemia baja", "x", False)], dict(CFG, discord_enabled=False))
    assert rec.sent == []


def test_envia_alertas_y_no_las_de_prueba():
    rec, clock = Recorder(), [datetime(2026, 12, 17, 12)]
    n = notifier(rec, clock)
    n.on_tick(snap(65), [Alert("test", "Prueba", "x", False)], CFG)
    assert rec.sent == []
    n.on_tick(snap(65), [Alert("low", "Glucemia baja", "x", False)], CFG)
    assert len(rec.sent) == 1 and "65 mg/dL" in rec.sent[0][1]["content"]


def test_limite_de_velocidad():
    rec, clock = Recorder(), [datetime(2026, 12, 17, 12)]
    n = notifier(rec, clock)
    a = [Alert("low", "Glucemia baja", "x", False)]
    n.on_tick(snap(65), a, CFG)
    n.on_tick(snap(65), a, CFG)
    assert len(rec.sent) == 1
    clock[0] += timedelta(seconds=31)
    n.on_tick(snap(65), a, CFG)
    assert len(rec.sent) == 2


def test_un_fallo_pausa_5_minutos_y_no_propaga():
    rec, clock = Recorder(fail=True), [datetime(2026, 12, 17, 12)]
    n = notifier(rec, clock)
    a = [Alert("low", "Glucemia baja", "x", False)]
    n.on_tick(snap(65), a, CFG)  # falla, no lanza
    rec.fail = False
    clock[0] += timedelta(minutes=1)
    n.on_tick(snap(65), a, CFG)
    assert rec.sent == []        # en pausa
    clock[0] += timedelta(minutes=5)
    n.on_tick(snap(65), a, CFG)
    assert len(rec.sent) == 1


def test_estado_periodico_y_no_con_dato_viejo():
    rec, clock = Recorder(), [datetime(2026, 12, 17, 12)]
    n = notifier(rec, clock)
    cfg = dict(CFG, discord_status_minutes=30)
    n.on_tick(snap(110), [], cfg)
    assert len(rec.sent) == 1
    clock[0] += timedelta(minutes=10)
    n.on_tick(snap(110), [], cfg)
    assert len(rec.sent) == 1
    clock[0] += timedelta(minutes=25)
    n.on_tick(snap(110, age=30), [], cfg)  # dato viejo: no publica
    assert len(rec.sent) == 1
    n.on_tick(snap(110), [], cfg)
    assert len(rec.sent) == 2


def test_url_invalida_no_envia_y_prueba_reporta():
    rec = Recorder()
    n = D.DiscordNotifier(lambda: "https://malo", sender=rec, background=False)
    n.on_tick(snap(65), [Alert("low", "t", "m", False)], CFG)
    assert rec.sent == []
    assert n.send_test("https://malo", snap())[0] is False
    ok, _ = D.DiscordNotifier(lambda: URL, sender=rec).send_test(URL, snap())
    assert ok and len(rec.sent) == 1
    ok, msg = D.DiscordNotifier(lambda: URL, sender=Recorder(fail=True)).send_test(URL, snap())
    assert not ok and URL not in msg
