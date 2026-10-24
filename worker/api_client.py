"""
Klient HTTP do API Arete, wspolny dla wszystkich skryptow workera.

Lokalnie (docker compose) to zwykla sesja requests - API stoi pod
http://api:8000 bez zadnej autoryzacji.

Na GCP API jest za load balancerem z Identity-Aware Proxy. Worker wchodzi tam
jako swoje konto serwisowe: bierze z serwera metadanych token tozsamosci (OIDC)
z audience = ID klienta OAuth IAP i dokleja go jako Bearer. Wlacza to zmienna
ARETE_IAP_AUDIENCE - bez niej nic sie nie zmienia.
"""
import os
import time

import requests

IAP_AUDIENCE = os.getenv("ARETE_IAP_AUDIENCE", "")
METADATA_IDENTITY = ("http://metadata.google.internal/computeMetadata/v1/instance/"
                     "service-accounts/default/identity")
TOKEN_TTL_S = 50 * 60          # tokeny wazne sa godzine, odswiezamy z zapasem

_token = ""
_token_at = 0.0


def _iap_token() -> str:
    global _token, _token_at
    if time.time() - _token_at > TOKEN_TTL_S:
        r = requests.get(METADATA_IDENTITY, params={"audience": IAP_AUDIENCE, "format": "full"},
                         headers={"Metadata-Flavor": "Google"}, timeout=5)
        r.raise_for_status()
        _token, _token_at = r.text, time.time()
    return _token


class ApiSession(requests.Session):
    def request(self, method, url, **kwargs):
        if IAP_AUDIENCE:
            headers = dict(kwargs.pop("headers", None) or {})
            headers["Authorization"] = f"Bearer {_iap_token()}"
            kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


api = ApiSession()
