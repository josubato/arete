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

from ..crypto import decrypt, encrypt
from ..db import get_db, set_context
from ..deps import Principal, current_principal, get_user_db, require_service
from ..models import ActivityRoute, GarminAccount, GarminLinkRequest, SyncState, User, Workout
from ..security import limit_or_429

router = APIRouter(tags=["garmin"])

LINK_TTL = timedelta(minutes=15)
MAX_WAIT_S = 25          # load balancer ma limit 60 s na odpowiedz


def now() -> datetime:
    return datetime.now(timezone.utc)


def _tokens_aad(user_id) -> str:
    return f"garmin-tokens:{user_id}"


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
    db.execute(delete(GarminAccount).where(GarminAccount.user_id == p.user_id))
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
        _save_tokens(db, req.user_id, payload.tokens, "linked", None, req.mode)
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


def _save_tokens(db: Session, user_id, tokens: str, status: str, error: str | None,
                 mode: str = "full") -> None:
    acc = db.get(GarminAccount, user_id)
    if acc is None:
        acc = GarminAccount(user_id=user_id, tokens_enc="", status=status)
        db.add(acc)
    acc.mode = mode
    acc.tokens_enc = encrypt(tokens, aad=_tokens_aad(user_id))
    acc.status, acc.last_error, acc.updated_at = status, error, now()


@router.get("/internal/garmin/accounts", dependencies=[Depends(require_service)])
def accounts(db: Session = Depends(get_db)):
    """Podpiete Garminy z tokenami - worker synchronizuje je po kolei."""
    _service_db(db)
    rows = db.execute(select(GarminAccount, User.username, User.role)
                      .join(User, User.id == GarminAccount.user_id)
                      .where(User.email_verified_at.is_not(None))).all()
    return [{"user_id": str(a.user_id), "username": username, "role": role, "status": a.status,
             "mode": a.mode, "tokens": decrypt(a.tokens_enc, aad=_tokens_aad(a.user_id))}
            for a, username, role in rows]


class TokensIn(BaseModel):
    tokens: str | None = Field(default=None, max_length=20000)
    status: str = Field(default="linked", pattern=r"^(linked|error)$")
    error: str | None = Field(default=None, max_length=300)


@router.put("/internal/garmin/accounts/{user_id}", dependencies=[Depends(require_service)])
def account_update(user_id: uuid.UUID, payload: TokensIn, db: Session = Depends(get_db)):
    """Odswiezone tokeny po przebiegu albo blad (np. Garmin uniewaznil sesje)."""
    _service_db(db)
    acc = db.get(GarminAccount, user_id)
    if not acc:
        raise HTTPException(404, "Garmin nie jest podpięty")
    if payload.tokens:
        acc.tokens_enc = encrypt(payload.tokens, aad=_tokens_aad(user_id))
    acc.status, acc.last_error, acc.updated_at = payload.status, payload.error, now()
    db.commit()
    return {"ok": True}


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
    if db.get(GarminAccount, owner.id):
        return {"imported": False}
    _save_tokens(db, owner.id, payload.tokens, "linked", None)
    db.commit()
    return {"imported": True}


# ---------- trasy aktywnosci (worker w imieniu konta) ----------

@router.get("/workouts/route-ids")
def route_ids(db: Session = Depends(get_user_db)):
    """garmin_activity_id aktywnosci, ktore maja juz trase - worker nie pobiera ich drugi raz."""
    rows = db.execute(select(Workout.garmin_activity_id)
                      .join(ActivityRoute, ActivityRoute.workout_id == Workout.id)).scalars().all()
    return [r for r in rows if r]


class RouteIn(BaseModel):
    points: list[list[float]] = Field(min_length=2, max_length=2000)


@router.put("/workouts/by-garmin/{garmin_activity_id}/route")
def put_route(garmin_activity_id: str, payload: RouteIn, db: Session = Depends(get_user_db)):
    w = db.execute(select(Workout).where(Workout.garmin_activity_id == garmin_activity_id)).scalar_one_or_none()
    if not w:
        raise HTTPException(404, "Nie ma takiej aktywności")
    pts = [[round(p[0], 6), round(p[1], 6)] for p in payload.points
           if len(p) >= 2 and -90 <= p[0] <= 90 and -180 <= p[1] <= 180]
    route = db.get(ActivityRoute, w.id) or ActivityRoute(workout_id=w.id, user_id=w.user_id, points=[])
    route.points = pts
    db.add(route)
    db.commit()
    return {"ok": True, "points": len(pts)}
