"""
Endpointy dla workera (konto serwisowe) i podpinanie Garmina z przegladarki.

Dwa tryby:
  - full: login i haslo Garmin Connect -> tokeny sesji (pelne dane,
    wysylka treningow na zegarek),
  - personal: klucz oficjalnego Garmin Personal API (tylko odczyt, bez
    statusu treningowego, VO2max i prognoz).

Podpinanie: przegladarka wysyla login i haslo Garmina -> API zapisuje je
zaszyfrowane jako zgloszenie -> worker odbiera je (long polling), od razu
kasuje z bazy i loguje sie do Garmina. Gdy Garmin chce kodu z maila, worker
ustawia stan 'mfa', strona pyta o kod, kod wraca ta sama droga. Stan
logowania z MFA zyje tylko w pamieci workera, dlatego to on, a nie API
(kilka instancji), rozmawia z Garminem.
"""
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..crypto import credentials_aad, decrypt, encrypt
from ..db import get_db, set_context
from ..deps import Principal, current_principal, get_user_db, require_service
from ..models import ActivityRoute, GarminLinkRequest, ProviderConnection, SyncState, User, Workout
from ..schemas import Provider
from ..security import limit_or_429

router = APIRouter(tags=["garmin"])

LINK_TTL = timedelta(minutes=15)
MAX_WAIT_S = 25          # load balancer ma limit 60 s na odpowiedz


def now() -> datetime:
    return datetime.now(timezone.utc)


def _link_aad(req_id) -> str:
    return f"garmin-link:{req_id}"


# ---------- przegladarka ----------

class LinkIn(BaseModel):
    mode: str = Field(default="full", pattern=r"^(full|personal)$")
    email: str | None = Field(default=None, max_length=254)
    password: str | None = Field(default=None, max_length=200)
    api_key: str | None = Field(default=None, min_length=10, max_length=500)
    # ile dni historii pobrac na start
    sync_days: int = Field(default=30, ge=7, le=730)


@router.post("/garmin/link")
def garmin_link(payload: LinkIn, p: Principal = Depends(current_principal),
                db: Session = Depends(get_user_db)):
    limit_or_429(db, f"garmin-link:{p.user_id}", 6, timedelta(hours=1),
                 "Za dużo prób podpięcia Garmina. Spróbuj za godzinę.")
    if payload.mode == "personal":
        if not payload.api_key:
            raise HTTPException(422, "Wklej klucz Personal API")
        creds = {"api_key": payload.api_key.strip()}
    else:
        if not payload.email or not payload.password:
            raise HTTPException(422, "Podaj e-mail i hasło do Garmina")
        creds = {"email": payload.email.strip(), "password": payload.password}
    db.execute(delete(GarminLinkRequest).where(GarminLinkRequest.user_id == p.user_id))
    req = GarminLinkRequest(id=uuid.uuid4(), user_id=p.user_id, state="pending", mode=payload.mode,
                            sync_days=payload.sync_days)
    req.creds_enc = encrypt(json.dumps(creds), aad=_link_aad(req.id))
    db.add(req)
    db.commit()
    return {"id": str(req.id), "state": req.state}


@router.get("/garmin/link/{req_id}")
def garmin_link_status(req_id: uuid.UUID, db: Session = Depends(get_user_db)):
    req = db.get(GarminLinkRequest, req_id)
    if not req:
        raise HTTPException(404, "Nie ma takiego zgłoszenia")
    if req.state in ("pending", "working", "mfa") and now() - req.created_at > LINK_TTL:
        req.state, req.message, req.creds_enc, req.mfa_code_enc = "failed", "Minął czas na logowanie.", None, None
        db.commit()
    return {"id": str(req.id), "state": req.state, "message": req.message}


class MfaIn(BaseModel):
    code: str = Field(min_length=4, max_length=12, pattern=r"^\d+$")


@router.post("/garmin/link/{req_id}/mfa")
def garmin_link_mfa(req_id: uuid.UUID, payload: MfaIn, p: Principal = Depends(current_principal),
                    db: Session = Depends(get_user_db)):
    limit_or_429(db, f"garmin-mfa:{p.user_id}", 10, timedelta(minutes=15))
    req = db.get(GarminLinkRequest, req_id)
    if not req or req.state != "mfa":
        raise HTTPException(409, "To zgłoszenie nie czeka na kod")
    req.mfa_code_enc = encrypt(payload.code, aad=_link_aad(req.id))
    req.updated_at = now()
    db.commit()
    return {"ok": True}


@router.delete("/garmin")
def garmin_unlink(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    """Odpina Garmina (kasuje tokeny). Pobrane dane zostaja."""
    db.execute(delete(ProviderConnection).where(ProviderConnection.user_id == p.user_id,
                                                ProviderConnection.provider == "garmin"))
    db.commit()
    return {"ok": True}


# ---------- worker ----------

def _service_db(db: Session) -> Session:
    set_context(db, user_id=None, scope="service")
    return db


@router.get("/internal/garmin/link/next", dependencies=[Depends(require_service)])
def link_next(wait: int = 20, db: Session = Depends(get_db)):
    """
    Nastepne zgloszenie do obsluzenia (logowanie albo kod MFA). Czeka do
    `wait` sekund, zeby worker nie musial pytac co sekunde.
    """
    _service_db(db)
    deadline = time.monotonic() + max(0, min(wait, MAX_WAIT_S))
    while True:
        db.execute(delete(GarminLinkRequest).where(GarminLinkRequest.created_at < now() - LINK_TTL))
        req = db.execute(
            select(GarminLinkRequest)
            .where((GarminLinkRequest.state == "pending")
                   | ((GarminLinkRequest.state == "mfa") & GarminLinkRequest.mfa_code_enc.is_not(None)))
            .order_by(GarminLinkRequest.created_at).limit(1).with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if req:
            out = {"id": str(req.id), "user_id": str(req.user_id), "mode": req.mode}
            if req.state == "pending":
                creds = json.loads(decrypt(req.creds_enc, aad=_link_aad(req.id)))
                out.update(kind="personal" if req.mode == "personal" else "login", **creds)
            else:
                out.update(kind="mfa", code=decrypt(req.mfa_code_enc, aad=_link_aad(req.id)))
            # dane logowania znikaja z bazy w chwili odbioru
            req.creds_enc, req.mfa_code_enc = None, None
            req.state, req.updated_at = "working", now()
            db.commit()
            return out
        db.commit()
        if time.monotonic() >= deadline:
            return {"id": None}
        time.sleep(1)


class LinkResultIn(BaseModel):
    state: str = Field(pattern=r"^(mfa|linked|failed)$")
    message: str | None = Field(default=None, max_length=300)
    tokens: str | None = Field(default=None, max_length=20000)


@router.post("/internal/garmin/link/{req_id}", dependencies=[Depends(require_service)])
def link_result(req_id: uuid.UUID, payload: LinkResultIn, db: Session = Depends(get_db)):
    _service_db(db)
    req = db.get(GarminLinkRequest, req_id)
    if not req:
        raise HTTPException(404, "Zgłoszenie wygasło")
    req.state, req.message, req.updated_at = payload.state, payload.message, now()
    if payload.state == "linked":
        if not payload.tokens:
            raise HTTPException(422, "Brak tokenów")
        _save_credentials(db, req.user_id, "garmin", payload.tokens, req.mode)
        days = req.sync_days
        db.commit()
        # pierwsza synchronizacja: tyle dni wstecz, ile wybrano przy podpinaniu
        set_context(db, user_id=req.user_id, scope="")
        state = db.execute(select(SyncState)).scalar_one_or_none() or SyncState(user_id=req.user_id)
        state.requested_at = now()
        state.requested_from = (now() - timedelta(days=days - 1)).date()
        state.requested_to = now().date()
        db.add(state)
    db.commit()
    return {"ok": True}


def _save_credentials(db: Session, user_id, provider: str, credentials: str, mode: str) -> None:
    conn = db.get(ProviderConnection, (user_id, provider))
    if conn is None:
        conn = ProviderConnection(user_id=user_id, provider=provider)
        db.add(conn)
    conn.mode = mode
    conn.credentials_enc = encrypt(credentials, aad=credentials_aad(provider, user_id))
    conn.status, conn.last_error, conn.updated_at = "linked", None, now()


@router.get("/internal/connections", dependencies=[Depends(require_service)])
def connections(provider: Provider, db: Session = Depends(get_db)):
    """Podpieci dostawcy z danymi dostepowymi - worker synchronizuje ich po kolei."""
    _service_db(db)
    rows = db.execute(select(ProviderConnection, User.username, User.role)
                      .join(User, User.id == ProviderConnection.user_id)
                      .where(ProviderConnection.provider == provider,
                             User.email_verified_at.is_not(None))).all()
    return [{"user_id": str(c.user_id), "username": username, "role": role, "status": c.status,
             "provider": c.provider, "mode": c.mode,
             "credentials": (decrypt(c.credentials_enc, aad=credentials_aad(provider, c.user_id))
                             if c.credentials_enc else None)}
            for c, username, role in rows]


@router.get("/internal/garmin/accounts", dependencies=[Depends(require_service)])
def garmin_accounts(db: Session = Depends(get_db)):
    """Dawna sciezka workera (do usuniecia razem z garmin_accounts) - tokeny pod `tokens`."""
    return [{**c, "tokens": c["credentials"]} for c in connections("garmin", db)]


class ConnectionUpdateIn(BaseModel):
    credentials: str | None = Field(default=None, max_length=20000)
    status: str = Field(default="linked", pattern=r"^(linked|error)$")
    error: str | None = Field(default=None, max_length=300)


@router.put("/internal/connections/{provider}/{user_id}", dependencies=[Depends(require_service)])
def connection_update(provider: Provider, user_id: uuid.UUID, payload: ConnectionUpdateIn,
                      db: Session = Depends(get_db)):
    """Odswiezone dane dostepowe po przebiegu albo blad (np. dostawca uniewaznil sesje)."""
    _service_db(db)
    conn = db.get(ProviderConnection, (user_id, provider))
    if not conn:
        raise HTTPException(404, "Dostawca nie jest podpięty")
    if payload.credentials:
        conn.credentials_enc = encrypt(payload.credentials, aad=credentials_aad(provider, user_id))
    conn.status, conn.last_error, conn.updated_at = payload.status, payload.error, now()
    db.commit()
    return {"ok": True}


class TokensIn(BaseModel):
    tokens: str | None = Field(default=None, max_length=20000)
    status: str = Field(default="linked", pattern=r"^(linked|error)$")
    error: str | None = Field(default=None, max_length=300)


@router.put("/internal/garmin/accounts/{user_id}", dependencies=[Depends(require_service)])
def garmin_account_update(user_id: uuid.UUID, payload: TokensIn, db: Session = Depends(get_db)):
    """Dawna sciezka workera (do usuniecia razem z garmin_accounts)."""
    return connection_update("garmin", user_id, ConnectionUpdateIn(
        credentials=payload.tokens, status=payload.status, error=payload.error), db)


class ImportIn(BaseModel):
    tokens: str = Field(min_length=10, max_length=20000)


@router.post("/internal/garmin/import-owner", dependencies=[Depends(require_service)])
def import_owner(payload: ImportIn, db: Session = Depends(get_db)):
    """
    Jednorazowo: tokeny Garmina z dysku workera (sprzed kont) dla konta
    wlasciciela. 409, dopoki dane sprzed kont nie sa przepiete (adopt-legacy).
    """
    owner = db.execute(select(User).where(User.role == "owner")).scalars().first()
    if not owner:
        raise HTTPException(409, "Brak właściciela - najpierw python -m app.cli adopt-legacy")
    _service_db(db)
    if db.get(ProviderConnection, (owner.id, "garmin")):
        return {"imported": False}
    _save_credentials(db, owner.id, "garmin", payload.tokens, "full")
    db.commit()
    return {"imported": True}


# ---------- trasy aktywnosci (worker w imieniu konta) ----------

@router.get("/workouts/route-ids", dependencies=[Depends(require_service)])
def route_ids(source: Provider = "garmin", db: Session = Depends(get_user_db)):
    """Id u dostawcy aktywnosci, ktore maja juz trase - worker nie pobiera ich drugi raz."""
    rows = db.execute(select(Workout.external_id)
                      .join(ActivityRoute, ActivityRoute.workout_id == Workout.id)
                      .where(Workout.source == source)).scalars().all()
    return [r for r in rows if r]


class RouteIn(BaseModel):
    points: list[list[float]] = Field(min_length=2, max_length=2000)


@router.put("/workouts/by-garmin/{garmin_activity_id}/route", dependencies=[Depends(require_service)])
def put_route_garmin(garmin_activity_id: str, payload: RouteIn, db: Session = Depends(get_user_db)):
    """Dawna sciezka workera."""
    return put_route("garmin", garmin_activity_id, payload, db)


@router.put("/workouts/by-source/{source}/{external_id}/route", dependencies=[Depends(require_service)])
def put_route(source: Provider, external_id: str, payload: RouteIn, db: Session = Depends(get_user_db)):
    w = db.execute(select(Workout).where(Workout.source == source,
                                         Workout.external_id == external_id)).scalar_one_or_none()
    if not w:
        raise HTTPException(404, "Nie ma takiej aktywności")
    pts = [[round(p[0], 6), round(p[1], 6)] for p in payload.points
           if len(p) >= 2 and -90 <= p[0] <= 90 and -180 <= p[1] <= 180]
    route = db.get(ActivityRoute, w.id) or ActivityRoute(workout_id=w.id, user_id=w.user_id, points=[])
    route.points = pts
    db.add(route)
    db.commit()
    return {"ok": True, "points": len(pts)}
