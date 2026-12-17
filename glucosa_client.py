"""Conexión con LibreLinkUp (única parte que usa pylibrelinkup)."""
from __future__ import annotations

import logging

from glucosa_logic import SinPacientes
from glucosa_settings import api_region_name

log = logging.getLogger("glucosa.client")

MAX_REDIRECTS = 2
_resolved_regions = {}  # región pedida -> región a la que Abbott redirigió


def conectar(email, password, region="AUTO", factory=None, api_url_cls=None):
    """Inicia sesión y devuelve (client, patient).

    Si Abbott responde que la cuenta está en otra región, se reintenta una vez con
    esa región (no se prueban regiones al azar: muchos logins seguidos bloquean la cuenta).
    """
    if factory is None or api_url_cls is None:
        from pylibrelinkup import APIUrl, PyLibreLinkUp

        factory = factory or PyLibreLinkUp
        api_url_cls = api_url_cls or APIUrl

    region = (region or "AUTO").upper()
    name = _resolved_regions.get(region) or api_region_name(region)
    target = api_url_cls.from_string(name)

    for attempt in range(MAX_REDIRECTS + 1):
        client = factory(email=email, password=password, api_url=target)
        try:
            client.authenticate()
            break
        except Exception as exc:
            new_region = getattr(exc, "region", None)
            if type(exc).__name__ != "RedirectError" or new_region is None or attempt == MAX_REDIRECTS:
                raise
            log.info("Abbott redirigió la cuenta a la región %s", getattr(new_region, "name", new_region))
            target = new_region
            _resolved_regions[region] = getattr(new_region, "name", str(new_region))

    patients = client.get_patients()
    if not patients:
        raise SinPacientes("La cuenta no tiene ningún paciente vinculado")
    return client, patients[0]
