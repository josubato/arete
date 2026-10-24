"""
Klient HTTP do API Arete, wspolny dla wszystkich skryptow workera.

Worker przedstawia sie API jako usluga:
  - lokalnie (docker compose): wspolny sekret SERVICE_TOKEN,
  - na GCP: token tozsamosci Google (OIDC) konta serwisowego workera, brany
    z serwera metadanych (ARETE_SERVICE_AUDIENCE). API sprawdza podpis
    Google i adres konta - zadnych sekretow na maszynie. Dopoki przed API
    stoi Identity-Aware Proxy, ten sam token idzie tez w Proxy-Authorization.

W imieniu kogo: naglowek X-Arete-User = ARETE_USER_ID (demon ustawia go
osobno dla kazdego konta przy uruchamianiu skryptow) albo wartosc podana
w for_user().
"""
import os
import time

import requests

SERVICE_TOKEN = os.getenv("SERVICE_TOKEN", "")
AUDIENCE = os.getenv("ARETE_SERVICE_AUDIENCE", "")
BEHIND_IAP = os.getenv("ARETE_BEHIND_IAP", "") == "1"
METADATA_IDENTITY = ("http://metadata.google.internal/computeMetadata/v1/instance/"
                     "service-accounts/default/identity")
TOKEN_TTL_S = 50 * 60          # tokeny wazne sa godzine, odswiezamy z zapasem

_token = ""
_token_at = 0.0


def _google_token() -> str:
    global _token, _token_at
    if time.time() - _token_at > TOKEN_TTL_S:
        r = requests.get(METADATA_IDENTITY, params={"audience": AUDIENCE, "format": "full"},
                         headers={"Metadata-Flavor": "Google"}, timeout=5)
        r.raise_for_status()
        _token, _token_at = r.text, time.time()
    return _token


def service_headers() -> dict:
    if AUDIENCE:
        tok = _google_token()
        h = {"Authorization": f"Bearer {tok}"}
        if BEHIND_IAP:
            h["Proxy-Authorization"] = f"Bearer {tok}"
        return h
    if SERVICE_TOKEN:
        return {"Authorization": f"Bearer {SERVICE_TOKEN}"}
    return {}


class ApiSession(requests.Session):
    def __init__(self, user_id: str | None = None):
        super().__init__()
        self.user_id = user_id

    def request(self, method, url, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        headers.update(service_headers())
        uid = self.user_id or os.getenv("ARETE_USER_ID")
        if uid:
            headers["X-Arete-User"] = uid
        kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


def for_user(user_id: str | None) -> ApiSession:
    """Sesja w imieniu konkretnego konta (None = sama usluga, np. lista kont)."""
    return ApiSession(user_id)


api = ApiSession()
