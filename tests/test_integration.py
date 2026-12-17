"""Recorrido completo sin pantalla: consulta -> estado -> servicios -> API/OBS/Discord/historial."""
import http.client
import json
import threading
import time
import types
from datetime import datetime, timedelta

import glucosa_fetch as F
from glucosa_discord import DiscordNotifier
from glucosa_history import HistoryStore
from glucosa_obs import ObsFileWriter
from glucosa_server import LocalServer
from glucosa_services import Services
from glucosa_settings import DEFAULTS

URL = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 40


class Client:
    def __init__(self, values):
        self.values = list(values)
        self.n = 0

    def latest(self, patient_identifier=None):
        v = self.values[min(self.n, len(self.values) - 1)]
        self.n += 1
        ts = datetime.now() - timedelta(minutes=1) + timedelta(seconds=self.n)
        return types.SimpleNamespace(value=v, timestamp=ts, trend=types.SimpleNamespace(name="DOWN_SLOW"))


def test_de_punta_a_punta(tmp_path):
    state = F.State()
    settings = dict(DEFAULTS, alerts_enabled=True, obs_file_enabled=True, discord_enabled=True)
    sent = []
    history = HistoryStore(tmp_path / "h.jsonl")
    shown = []
    svc = Services(state, lambda: settings, history, shown.append)
    svc.extra_listeners.append(DiscordNotifier(lambda: URL, sender=lambda u, p: sent.append(p), background=False).on_tick)
    svc.extra_listeners.append(ObsFileWriter(tmp_path / "obs.txt").on_tick)
    server = LocalServer(state, lambda: settings, history, 0)
    assert server.start()[0]
    try:
        client = Client([65])
        t = threading.Thread(
            target=F.fetch_loop, args=(state, lambda *a: (client, "p"), "a", "b"),
            kwargs=dict(poll_seconds=0.05, log_readings=False), daemon=True,
        )
        t.start()
        for _ in range(100):
            if state.value is not None:
                break
            time.sleep(0.02)
        svc.tick()
        state.stop.set()
        t.join(2)

        conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
        conn.request("GET", "/api/current", headers={"Host": f"127.0.0.1:{server.port}"})
        data = json.loads(conn.getresponse().read())
    finally:
        server.stop()

    # El mismo valor en todas partes
    assert state.value == 65
    assert data["value_mgdl"] == 65 and data["arrow"] == "↘" and data["zone"] == "low"
    assert (tmp_path / "obs.txt").read_text(encoding="utf-8") == "65 ↘"
    assert history.count() == 1 and history.readings()[0][1] == 65
    assert [a.kind for a in shown] == ["low"]
    assert len(sent) == 1 and "65 mg/dL" in sent[0]["content"]
