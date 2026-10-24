"""
Kto pyta. Dwie drogi:
  - przegladarka: ciasteczko sesji (HttpOnly, SameSite=Lax),
  - worker: Bearer = token tozsamosci Google konta serwisowego workera
    (w chmurze) albo wspolny sekret SERVICE_TOKEN (lokalnie); w imieniu konta
    z naglowka X-Arete-User.

get_user_db zwraca sesje bazy z ustawionym kontem - od tej chwili Postgres
sam odcina cudze wiersze (row level security).
"""
import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .crypto import token_hash
from .db import get_db, set_context
from .models import AuthSession, User

COOKIE = "__Host-arete_session" if settings.cookie_secure else "arete_session"
SEEN_EVERY = timedelta(minutes=5)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class Principal:
    user_id: uuid.UUID | None
    role: str = "user"
    username: str = ""
    service: bool = False
    session_hash: str | None = None


def _allowed_origins() -> set[str]:
    origins = {settings.public_url.rstrip("/")}
    origins |= {o.strip().rstrip("/") for o in settings.extra_origins.split(",") if o.strip()}
    return origins


def check_origin(request: Request) -> None:
    """
    Ochrona przed CSRF dla zadan z ciasteczkiem: zmieniac dane mozna tylko
    ze strony Arete. SameSite=Lax to pierwsza warstwa, ta - druga.
    """
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin:
        if origin.rstrip("/") not in _allowed_origins():
            raise HTTPException(403, "Niedozwolone źródło żądania")
        return
    if request.headers.get("sec-fetch-site") not in (None, "same-origin"):
        raise HTTPException(403, "Niedozwolone źródło żądania")


# ---------- worker ----------

_google_request = None


def _verify_google_token(token: str) -> str | None:
    """E-mail konta serwisowego z poprawnego tokenu Google, inaczej None."""
    global _google_request
    if not settings.service_audience:
        return None
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    if _google_request is None:
        _google_request = google_requests.Request()
    try:
        info = id_token.verify_oauth2_token(token, _google_request,
                                            audience=settings.service_audience)
    except ValueError:
        return None
    if not info.get("email_verified"):
        return None
    return info.get("email")


def _service_principal(request: Request) -> bool:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return False
    token = auth[7:].strip()
    if settings.service_token and hmac.compare_digest(token, settings.service_token):
        return True
    allowed = {a.strip() for a in settings.service_accounts.split(",") if a.strip()}
    email = _verify_google_token(token) if allowed else None
    return email is not None and email in allowed


def _principal(request: Request, db: Session) -> Principal | None:
    if _service_principal(request):
        raw = request.headers.get("x-arete-user")
        if not raw:
            return Principal(user_id=None, role="service", service=True)
        try:
            uid = uuid.UUID(raw)
        except ValueError:
            raise HTTPException(400, "Zły X-Arete-User")
        user = db.get(User, uid)
        if not user:
            raise HTTPException(404, "Nie ma takiego konta")
        return Principal(user_id=user.id, role=user.role, username=user.username, service=True)

    token = request.cookies.get(COOKIE)
    if not token:
        return None
    now = datetime.now(timezone.utc)
    h = token_hash(token)
    row = db.execute(
        select(AuthSession, User).join(User, User.id == AuthSession.user_id)
        .where(AuthSession.id_hash == h)
    ).first()
    if not row:
        return None
    sess, user = row
    idle_limit = timedelta(days=14)
    if sess.expires_at <= now or now - sess.last_seen_at > idle_limit or not user.email_verified_at:
        db.delete(sess)
        db.commit()
        return None
    if now - sess.last_seen_at > SEEN_EVERY:
        sess.last_seen_at = now
        db.commit()
    check_origin(request)
    return Principal(user_id=user.id, role=user.role, username=user.username, session_hash=h)


def optional_principal(request: Request, db: Session = Depends(get_db)) -> Principal | None:
    p = _principal(request, db)
    db.commit()   # koniec transakcji bez kontekstu - nastepna dostanie juz konto
    return p


def current_principal(p: Principal | None = Depends(optional_principal)) -> Principal:
    if p is None or p.user_id is None:
        raise HTTPException(401, "Zaloguj się")
    return p


def get_user_db(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> Session:
    set_context(db, user_id=p.user_id, scope="")
    return db


def require_owner(p: Principal = Depends(current_principal)) -> Principal:
    if p.role != "owner":
        raise HTTPException(403, "Tylko dla właściciela")
    return p


def require_service(p: Principal | None = Depends(optional_principal)) -> Principal:
    if p is None or not p.service:
        raise HTTPException(401, "Tylko dla workera")
    return p
