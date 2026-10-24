"""
Podpinanie Garmina do konta Arete (watek demona). Dwa tryby: login do
Garmin Connect (tokeny sesji, ewentualnie kod MFA) albo klucz oficjalnego
Personal API (sprawdzamy, czy Garmin go przyjmuje).

Przegladarka wysyla login i haslo Garmina do API, API trzyma je
zaszyfrowane do chwili odbioru. Tutaj:
  1. long polling GET /api/internal/garmin/link/next (API kasuje dane
     logowania z bazy w chwili, gdy je oddaje),
  2. logowanie do Garmina. Gdy Garmin chce kodu z maila - stan 'mfa';
     klient z polowa logowania czeka w pamieci (max 15 min), strona pyta
     o kod, kod przychodzi ta sama droga,
  3. tokeny sesji -> API (zaszyfrowane w bazie). Haslo nie jest nigdzie
     zapisywane ani logowane.
"""
import os
import tempfile
import time

from api_client import for_user
from garmin_personal_api import PersonalApiAuthenticator
from garminconnect import Garmin, GarminConnectAuthenticationError

LEGACY_TOKEN_DIR = os.path.expanduser("~/.garth")
PENDING_TTL_S = 15 * 60

# id zgloszenia -> (klient w polowie logowania, kiedy)
_pending: dict[str, tuple[Garmin, float]] = {}


def _report(api, url: str, req_id: str, state: str, message: str | None = None,
            tokens: str | None = None) -> None:
    api.post(f"{url}/api/internal/garmin/link/{req_id}",
             json={"state": state, "message": message, "tokens": tokens}, timeout=20)


def _login(req: dict) -> tuple[str, str | None, Garmin | None]:
    """(stan, komunikat, klient). Stany: linked | mfa | failed."""
    g = Garmin(req["email"], req["password"], return_on_mfa=True)
    try:
        status, _ = g.login()
    except GarminConnectAuthenticationError:
        return "failed", "Garmin nie przyjął loginu albo hasła.", None
    except Exception as e:
        return "failed", f"Garmin nie odpowiada ({e.__class__.__name__}). Spróbuj za kilka minut.", None
    if status == "needs_mfa":
        return "mfa", "Garmin wysłał kod na Twój e-mail - wpisz go tutaj.", g
    return "linked", None, g


def _mfa(g: Garmin, code: str) -> tuple[str, str | None]:
    try:
        g.resume_login(None, code)
    except GarminConnectAuthenticationError:
        return "mfa", "Zły kod - sprawdź maila od Garmina i spróbuj jeszcze raz."
    except Exception as e:
        return "failed", f"Logowanie nie powiodło się ({e.__class__.__name__})."
    return "linked", None


def _personal(key: str) -> tuple[str, str | None]:
    """Sprawdza klucz Personal API - wymiana na token musi sie udac."""
    with tempfile.TemporaryDirectory() as d:
        try:
            with PersonalApiAuthenticator(bearer_token_cache_file=os.path.join(d, "t.json")) as auth:
                auth.obtain_token(key)
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "status_code", None)
            if code in (400, 401, 403):
                return "failed", "Garmin nie przyjął tego klucza. Skopiuj go jeszcze raz w całości."
            return "failed", f"Garmin nie odpowiada ({e.__class__.__name__}). Spróbuj za kilka minut."
    return "linked", None


def handle(api, url: str, req: dict, log) -> None:
    rid = req["id"]
    if req["kind"] == "personal":
        state, message = _personal(req["api_key"])
        _report(api, url, rid, state, message, req["api_key"] if state == "linked" else None)
        req["api_key"] = None
        log(f"podpinanie Garmina (Personal API, {req['user_id'][:8]}): {state}")
        return
    if req["kind"] == "login":
        state, message, g = _login(req)
        req["password"] = None
        if state == "mfa":
            _pending[rid] = (g, time.time())
    else:
        g, _ = _pending.get(rid, (None, 0))
        if g is None:
            state, message = "failed", "Minął czas na kod. Zacznij podpinanie od nowa."
        else:
            state, message = _mfa(g, req["code"])
            if state != "mfa":
                _pending.pop(rid, None)
    tokens = g.client.dumps() if state == "linked" and g else None
    _report(api, url, rid, state, message, tokens)
    log(f"podpinanie Garmina ({req['user_id'][:8]}): {state}")


def serve(url: str, log) -> None:
    api = for_user(None)
    while True:
        for rid, (_, at) in list(_pending.items()):
            if time.time() - at > PENDING_TTL_S:
                _pending.pop(rid, None)
        try:
            r = api.get(f"{url}/api/internal/garmin/link/next", params={"wait": 20}, timeout=40)
            r.raise_for_status()
            req = r.json()
        except Exception as e:
            log(f"podpinanie Garmina: brak polaczenia z API ({str(e)[:60]})")
            time.sleep(15)
            continue
        if req.get("id"):
            try:
                handle(api, url, req, log)
            except Exception as e:
                log(f"podpinanie Garmina: blad {e.__class__.__name__}")
