"""
Konta: rejestracja (potwierdzenie maila linkiem albo 6-cyfrowym kodem),
logowanie, sesje, nowe haslo, ustawienia udostepniania, usuniecie konta.

Odpowiedzi nie zdradzaja, czy dany mail ma konto (rejestracja, przypomnienie
hasla, ponowny link) - inaczej formularz sluzylby do sprawdzania adresow.
"""
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from .. import mailer
from ..config import settings
from ..crypto import decrypt, email_index, encrypt, new_token, normalize_email, token_hash
from ..db import get_db
from ..deps import COOKIE, Principal, check_origin, current_principal
from ..models import AuthSession, AuthToken, ProviderConnection, TrainingSurvey, User, Workout
from ..services.user_messages import garmin_error
from ..timeutil import local_today
from ..security import (
    RESERVED, USERNAME_RE, client_ip, clear, failures, hash_password, hit, limit_or_429,
    needs_rehash, password_problems, pwned_count, verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

VERIFY_TTL = timedelta(hours=24)
RESET_TTL = timedelta(hours=1)
FAIL_WINDOW = timedelta(minutes=15)
MAX_SESSIONS = 10
SHAREABLE = {"activities", "hrv", "sleep", "rhr", "weight", "body_battery", "steps", "vo2max"}
# zegarki, z ktorych Arete faktycznie pobiera dane - reszta w onboardingu jako "wkrotce"
WATCHES = {"garmin"}
CODE_TRIES = 5          # tyle prob na jeden kod z maila, potem trzeba poprosic o nowy


def now() -> datetime:
    return datetime.now(timezone.utc)


def _email_of(user: User) -> str:
    return decrypt(user.email_enc, aad=f"email:{user.id}")


def _link(path: str, token: str) -> str:
    # token we fragmencie (#) - nie trafia do logow serwera ani naglowka Referer
    return f"{settings.public_url.rstrip('/')}{path}#t={token}"


def _new_auth_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id,
                                       AuthToken.purpose == purpose))
    token = new_token()
    db.add(AuthToken(id_hash=token_hash(token), user_id=user.id, purpose=purpose,
                     expires_at=now() + ttl))
    return token


def _new_code(db: Session, user: User) -> str:
    """6 cyfr do wpisania na stronie - alternatywa dla klikania w link."""
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == "vcode"))
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(AuthToken(id_hash=token_hash(f"{user.id}:{code}"), user_id=user.id, purpose="vcode",
                     expires_at=now() + VERIFY_TTL))
    clear(db, f"vcode:{user.id}")
    return code


def _send_verification(db: Session, tasks: BackgroundTasks, user: User, email: str) -> None:
    token = _new_auth_token(db, user, "verify", VERIFY_TTL)
    code = _new_code(db, user)
    db.commit()
    tasks.add_task(mailer.verify_email, email, user.username, _link("/potwierdz", token), code)


def _take_auth_token(db: Session, token: str, purpose: str) -> User:
    row = db.execute(
        select(AuthToken).where(AuthToken.id_hash == token_hash(token),
                                AuthToken.purpose == purpose).with_for_update()
    ).scalar_one_or_none()
    if not row or row.used_at or row.expires_at <= now():
        raise HTTPException(400, "Link wygasł albo był już użyty. Poproś o nowy.")
    row.used_at = now()
    return db.get(User, row.user_id)


def _start_session(db: Session, user: User, request: Request, response: Response) -> None:
    token = new_token()
    days = settings.session_days
    db.add(AuthSession(id_hash=token_hash(token), user_id=user.id, expires_at=now() + timedelta(days=days),
                       ip=client_ip(request)[:64],
                       user_agent=(request.headers.get("user-agent") or "")[:200]))
    user.last_login_at = now()
    db.flush()
    # najwyzej MAX_SESSIONS urzadzen - najstarsze wypadaja
    keep = select(AuthSession.id_hash).where(AuthSession.user_id == user.id) \
        .order_by(AuthSession.last_seen_at.desc()).limit(MAX_SESSIONS)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id,
                                         AuthSession.id_hash.not_in(keep)))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")


def _confirm_email(db: Session, user: User) -> None:
    """Potwierdzony mail = konto liczy sie naprawde i dostaje numer startowy.
    nextval() jest atomowe, wiec rownolegle rejestracje nie dostana tego samego."""
    user.email_verified_at = user.email_verified_at or now()
    if user.member_no is None and user.role != "legacy":
        user.member_no = db.execute(text("SELECT nextval('users_member_no_seq')")).scalar()


def _welcome(user: User) -> dict:
    return {"ok": True, "username": user.username, "member_no": user.member_no}


def _check_password(password: str, username: str, email: str) -> None:
    problems = password_problems(password, username, email)
    if problems:
        raise HTTPException(422, {"code": "weak_password", "problems": problems})
    leaks = pwned_count(password)
    if leaks:
        raise HTTPException(422, {"code": "pwned_password", "problems": [
            f"to hasło pojawiło się w wyciekach danych ({leaks:,} razy) - wybierz inne".replace(",", " ")
        ]})


# ---------- rejestracja ----------

class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=24)
    email: EmailStr
    password: str = Field(max_length=128)
    # pulapka na boty: pole ukryte przed ludzmi, wypelniaja je tylko skrypty
    website: str = Field(default="", max_length=200)


@router.post("/register", status_code=202)
def register(payload: RegisterIn, request: Request, tasks: BackgroundTasks,
             db: Session = Depends(get_db)):
    check_origin(request)
    ip = client_ip(request)
    limit_or_429(db, f"register:ip:{ip}", 10, timedelta(hours=1))
    if payload.website:
        return {"ok": True}          # bot - udajemy, ze sie udalo

    username = payload.username.strip().lower()
    if not USERNAME_RE.match(username) or username in RESERVED:
        raise HTTPException(422, {"code": "bad_username", "message":
                                  "Nazwa: 3-24 znaki, małe litery, cyfry, kropka lub podkreślenie."})
    email = normalize_email(payload.email)
    _check_password(payload.password, username, email)

    if db.execute(select(User.id).where(User.username == username)).first():
        raise HTTPException(409, {"code": "username_taken", "message": "Ta nazwa jest już zajęta."})

    existing = db.execute(select(User).where(User.email_hash == email_index(email))).scalar_one_or_none()
    if existing:
        # ta sama odpowiedz co przy nowym koncie; wlasciciel adresu dostaje informacje mailem
        if existing.email_verified_at:
            token = _new_auth_token(db, existing, "reset", RESET_TTL)
            db.commit()
            tasks.add_task(mailer.already_registered, email, _link("/nowe-haslo", token))
        else:
            _send_verification(db, tasks, existing, email)
        return {"ok": True}

    user = User(id=uuid.uuid4(), username=username, email_hash=email_index(email),
                password_hash=hash_password(payload.password), share_metrics=["activities"])
    user.email_enc = encrypt(email, aad=f"email:{user.id}")
    db.add(user)
    db.flush()
    _send_verification(db, tasks, user, email)
    return {"ok": True}


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class CodeIn(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/verify-code")
def verify_code(payload: CodeIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Potwierdzenie 6-cyfrowym kodem z maila. 5 prob na kod - zgadywanie nie ma sensu."""
    check_origin(request)
    limit_or_429(db, f"vcode:ip:{client_ip(request)}", 30, timedelta(hours=1))
    bad = HTTPException(400, {"code": "bad_code", "message": "Zły albo nieaktualny kod."})
    user = db.execute(select(User).where(User.email_hash == email_index(payload.email))).scalar_one_or_none()
    if not user:
        raise bad
    if not hit(db, f"vcode:{user.id}", CODE_TRIES, VERIFY_TTL):
        raise HTTPException(429, {"code": "code_locked",
                                  "message": "Za dużo prób. Wyślij nowy kod i spróbuj jeszcze raz."})
    row = db.execute(select(AuthToken).where(AuthToken.id_hash == token_hash(f"{user.id}:{payload.code}"),
                                             AuthToken.purpose == "vcode")).scalar_one_or_none()
    if not row or row.used_at or row.expires_at <= now():
        raise bad
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id,
                                       AuthToken.purpose.in_(("vcode", "verify"))))
    _confirm_email(db, user)
    _start_session(db, user, request, response)
    return _welcome(user)


@router.post("/verify")
def verify(payload: TokenIn, request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    limit_or_429(db, f"verify:ip:{client_ip(request)}", 30, timedelta(hours=1))
    user = _take_auth_token(db, payload.token, "verify")
    _confirm_email(db, user)
    _start_session(db, user, request, response)
    return _welcome(user)


class EmailIn(BaseModel):
    email: EmailStr


@router.post("/resend", status_code=202)
def resend(payload: EmailIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    check_origin(request)
    email = normalize_email(payload.email)
    limit_or_429(db, f"resend:ip:{client_ip(request)}", 10, timedelta(hours=1))
    if not hit(db, f"resend:email:{email_index(email)}", 3, timedelta(hours=1)):
        return {"ok": True}
    user = db.execute(select(User).where(User.email_hash == email_index(email))).scalar_one_or_none()
    if user and not user.email_verified_at:
        _send_verification(db, tasks, user, email)
    return {"ok": True}


# ---------- logowanie ----------

class LoginIn(BaseModel):
    login: str = Field(min_length=3, max_length=254)   # nazwa albo e-mail
    password: str = Field(max_length=128)


@router.post("/login")
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    ip = client_ip(request)
    limit_or_429(db, f"login:ip:{ip}", 30, timedelta(minutes=15))

    ident = payload.login.strip()
    if "@" in ident:
        q = select(User).where(User.email_hash == email_index(ident))
    else:
        q = select(User).where(User.username == ident.lower())
    user = db.execute(q).scalar_one_or_none()

    # limit nieudanych prob na konto (zgadywanie hasla z wielu adresow naraz);
    # po 10 pomylkach nawet dobre haslo czeka do konca okna
    fails_key = f"login:fail:{user.id if user else ident.lower()}"
    if failures(db, fails_key, FAIL_WINDOW) >= 10:
        raise HTTPException(429, "Za dużo nieudanych prób. Konto odpocznie 15 minut.")
    ok = verify_password(user.password_hash if user else None, payload.password)
    if not ok or user is None or user.role == "legacy":
        hit(db, fails_key, 10, FAIL_WINDOW)
        raise HTTPException(401, "Zła nazwa użytkownika, e-mail albo hasło.")
    if not user.email_verified_at:
        raise HTTPException(403, {"code": "unverified",
                                  "message": "Najpierw potwierdź adres e-mail - link jest w skrzynce."})

    clear(db, fails_key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    _start_session(db, user, request, response)
    # numer dopiero po poprawnym hasle - samo wpisanie nazwy niczego nie zdradza
    return _welcome(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.id_hash == token_hash(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/", secure=settings.cookie_secure, samesite="lax")
    return {"ok": True}


# ---------- nowe haslo ----------

@router.post("/forgot", status_code=202)
def forgot(payload: EmailIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    check_origin(request)
    email = normalize_email(payload.email)
    limit_or_429(db, f"forgot:ip:{client_ip(request)}", 10, timedelta(hours=1))
    if not hit(db, f"forgot:email:{email_index(email)}", 3, timedelta(hours=1)):
        return {"ok": True}
    user = db.execute(select(User).where(User.email_hash == email_index(email))).scalar_one_or_none()
    if user and user.email_verified_at:
        token = _new_auth_token(db, user, "reset", RESET_TTL)
        db.commit()
        tasks.add_task(mailer.reset_password, email, user.username, _link("/nowe-haslo", token))
    return {"ok": True}


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(max_length=128)


@router.post("/reset")
def reset(payload: ResetIn, request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    limit_or_429(db, f"reset:ip:{client_ip(request)}", 20, timedelta(hours=1))
    user = _take_auth_token(db, payload.token, "reset")
    _check_password(payload.password, user.username, _email_of(user))
    user.password_hash = hash_password(payload.password)
    _confirm_email(db, user)   # link z maila potwierdza adres
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    clear(db, f"login:fail:{user.id}")
    _start_session(db, user, request, response)
    return {"ok": True}


# ---------- moje konto ----------

def _me(db: Session, user: User) -> dict:
    conns = db.execute(
        select(ProviderConnection.provider, ProviderConnection.status, ProviderConnection.linked_at,
               ProviderConnection.last_error, ProviderConnection.mode)
        .where(ProviderConnection.user_id == user.id)
    ).all()
    garmin = next((c for c in conns if c.provider == "garmin"), None)
    return {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "email": _email_of(user),
        "role": user.role,
        "share_metrics": user.share_metrics or [],
        "hide_route_ends": user.hide_route_ends,
        "public_profile": user.public_profile,
        "watch": user.watch,
        "onboarded": user.onboarded_at is not None,
        "member_no": user.member_no,
        # ankieta zbedna, gdy konto ma juz wlasny plan (np. Feniks) - okienko nie wraca
        "survey_done": db.execute(select(TrainingSurvey.user_id)
                                  .where(TrainingSurvey.user_id == user.id)).first() is not None
                       or db.execute(select(Workout.id).where(Workout.user_id == user.id,
                                                              Workout.planned.is_(True),
                                                              Workout.date >= local_today())
                                     .limit(1)).first() is not None,
        "created_at": user.created_at.isoformat(),
        "garmin": ({"status": garmin.status, "linked_at": garmin.linked_at.isoformat(),
                    "error": garmin_error(garmin.last_error, user.role), "mode": garmin.mode}
                   if garmin else None),
        "providers": [{"provider": c.provider, "status": c.status, "mode": c.mode,
                       "linked_at": c.linked_at.isoformat()} for c in conns],
    }


def _user_db(p: Principal, db: Session) -> User:
    from ..db import set_context
    set_context(db, user_id=p.user_id)
    return db.get(User, p.user_id)


@router.get("/me")
def me(p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return _me(db, _user_db(p, db))


class MeIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=60)
    share_metrics: list[str] | None = None
    hide_route_ends: bool | None = None
    public_profile: bool | None = None
    watch: str | None = Field(default=None, max_length=20)
    onboarded: bool | None = None


@router.patch("/me")
def update_me(payload: MeIn, p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    user = _user_db(p, db)
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip() or None
    if payload.share_metrics is not None:
        user.share_metrics = sorted(set(payload.share_metrics) & SHAREABLE)
    if payload.hide_route_ends is not None:
        user.hide_route_ends = payload.hide_route_ends
    if payload.public_profile is not None:
        user.public_profile = payload.public_profile
    if payload.watch is not None:
        if payload.watch not in WATCHES:
            raise HTTPException(422, "Nieznany zegarek")
        user.watch = payload.watch
    if payload.onboarded:
        user.onboarded_at = user.onboarded_at or now()
    db.commit()
    return _me(db, user)


class PasswordIn(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(max_length=128)


@router.post("/password")
def change_password(payload: PasswordIn, request: Request, response: Response,
                    p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    limit_or_429(db, f"password:{p.user_id}", 10, timedelta(hours=1))
    user = _user_db(p, db)
    if not verify_password(user.password_hash, payload.current):
        raise HTTPException(400, "Obecne hasło się nie zgadza.")
    _check_password(payload.new, user.username, _email_of(user))
    user.password_hash = hash_password(payload.new)
    # wylogowanie wszedzie; ta przegladarka dostaje nowa sesje
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    _start_session(db, user, request, response)
    return {"ok": True}


@router.get("/sessions")
def sessions(p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    rows = db.execute(select(AuthSession).where(AuthSession.user_id == p.user_id)
                      .order_by(AuthSession.last_seen_at.desc())).scalars().all()
    return [{"id": s.id_hash[:16], "current": s.id_hash == p.session_hash,
             "created_at": s.created_at.isoformat(), "last_seen_at": s.last_seen_at.isoformat(),
             "user_agent": s.user_agent, "ip": s.ip} for s in rows]


@router.post("/logout-others")
def logout_others(p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    db.execute(delete(AuthSession).where(AuthSession.user_id == p.user_id,
                                         AuthSession.id_hash != (p.session_hash or "")))
    db.commit()
    return {"ok": True}


class DeleteIn(BaseModel):
    password: str = Field(max_length=128)


@router.post("/delete-account")
def delete_account(payload: DeleteIn, response: Response,
                   p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Usuwa konto i wszystkie dane (kaskada w bazie) - prawo do bycia zapomnianym."""
    limit_or_429(db, f"delete:{p.user_id}", 5, timedelta(hours=1))
    user = _user_db(p, db)
    if not verify_password(user.password_hash, payload.password):
        raise HTTPException(400, "Hasło się nie zgadza.")
    if user.role == "owner":
        raise HTTPException(400, "Konta właściciela nie usuwamy z aplikacji.")
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, path="/", secure=settings.cookie_secure, samesite="lax")
    return {"ok": True}
