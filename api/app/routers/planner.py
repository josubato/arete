"""
Ankieta treningowa, planer dnia (wlasne bloki w kalendarzu) i link do
subskrypcji kalendarza (.ics) dla iPhone'a / Google / Outlooka.

Link .ics nie ma ciasteczka sesji - aplikacja Kalendarz pobiera go sama co
jakis czas. Dlatego w adresie jest dlugi losowy token (w bazie tylko jego
SHA-256), a nowy link uniewaznia poprzedni.
"""
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import new_token, token_hash
from ..db import get_db, set_context
from ..deps import Principal, current_principal, get_user_db
from ..models import CalendarFeed, CustomWorkout, DayBlock, TrainingSurvey, Workout
from ..security import limit_or_429
from ..services.survey_plan import AVOID
from ..timeutil import local_today, utcnow

router = APIRouter(tags=["planner"])

TZ = ZoneInfo("Europe/Warsaw")
COLORS = {"accent", "go", "sky", "ink", "halt", "muted"}
MAX_RANGE_DAYS = 62
MAX_CLONES = 120


# ---------- ankieta ----------

class SurveyIn(BaseModel):
    weight_kg: float | None = Field(default=None, ge=30, le=300)
    height_cm: int | None = Field(default=None, ge=120, le=230)
    birth_year: int | None = Field(default=None, ge=1930, le=2015)
    sex: str | None = Field(default=None, pattern=r"^(m|k)$")
    goal: str = Field(pattern=r"^(gym|run|both)$")
    gym_goal: str | None = Field(default=None, pattern=r"^(strength|muscle|fitness)$")
    run_goal: str | None = Field(default=None, pattern=r"^(general|5k|10k|half|marathon)$")
    race_date: date | None = None
    body_goal: str = Field(default="keep", pattern=r"^(lose|keep|gain)$")
    target_weight_kg: float | None = Field(default=None, ge=30, le=300)
    level: str = Field(pattern=r"^(beginner|intermediate|advanced)$")
    sessions_per_week: int = Field(ge=1, le=7)
    days: list[int] = Field(default_factory=list, max_length=7)
    session_minutes: int = Field(default=60, ge=15, le=180)
    equipment: str = Field(default="gym", pattern=r"^(gym|home|none)$")
    avoid: list[str] = Field(default_factory=list, max_length=len(AVOID))
    avoid_note: str | None = Field(default=None, max_length=300)
    injuries: str | None = Field(default=None, max_length=300)

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        if any(d not in range(7) for d in v):
            raise ValueError("dni tygodnia 0-6")
        return sorted(set(v))

    @field_validator("avoid")
    @classmethod
    def _avoid(cls, v):
        return sorted(set(v) & AVOID.keys())

    @field_validator("avoid_note", "injuries")
    @classmethod
    def _strip(cls, v):
        return (v or "").strip() or None


def _survey_out(r: TrainingSurvey) -> dict:
    out = {c: getattr(r, c) for c in SurveyIn.model_fields}
    for k in ("weight_kg", "target_weight_kg"):
        out[k] = float(out[k]) if out[k] is not None else None
    out["race_date"] = r.race_date.isoformat() if r.race_date else None
    out["updated_at"] = r.updated_at.isoformat() if r.updated_at else None
    return out


@router.get("/survey", dependencies=[Depends(current_principal)])
def survey_get(db: Session = Depends(get_user_db)):
    r = db.execute(select(TrainingSurvey)).scalar_one_or_none()
    return {"survey": _survey_out(r) if r else None,
            "avoid_options": [{"id": k, "label": v} for k, v in AVOID.items()]}


@router.put("/survey")
def survey_put(payload: SurveyIn, p: Principal = Depends(current_principal),
               db: Session = Depends(get_user_db)):
    r = db.execute(select(TrainingSurvey)).scalar_one_or_none()
    if r is None:
        r = TrainingSurvey(user_id=p.user_id)
        db.add(r)
    for k, v in payload.model_dump().items():
        setattr(r, k, v)
    if payload.goal == "gym":
        r.run_goal = r.race_date = None
    if payload.goal == "run":
        r.gym_goal = None
    r.updated_at = utcnow()
    db.commit()
    db.refresh(r)
    return {"survey": _survey_out(r)}


# ---------- bloki planera ----------

class BlockIn(BaseModel):
    date: date
    start_min: int = Field(ge=0, le=1439)
    end_min: int = Field(ge=1, le=1440)
    title: str = Field(min_length=1, max_length=60)
    color: str = "accent"

    @model_validator(mode="after")
    def _check(self):
        if self.end_min <= self.start_min:
            raise ValueError("Koniec musi być po początku")
        if self.color not in COLORS:
            self.color = "accent"
        self.title = self.title.strip()
        return self


class CloneIn(BaseModel):
    dates: list[date] = Field(min_length=1, max_length=MAX_CLONES)


def _block_out(b: DayBlock) -> dict:
    return {"id": str(b.id), "date": b.date.isoformat(), "start_min": b.start_min,
            "end_min": b.end_min, "title": b.title, "color": b.color,
            "series_id": str(b.series_id) if b.series_id else None}


def _range(date_from: date, date_to: date) -> None:
    if date_to < date_from or (date_to - date_from).days > MAX_RANGE_DAYS:
        raise HTTPException(422, f"Zakres do {MAX_RANGE_DAYS} dni")


def _own_block(db: Session, p: Principal, block_id: uuid.UUID) -> DayBlock:
    # wlasciciel w zapytaniu, a RLS pilnuje drugi raz; brak = 404, bez zdradzania, ze istnieje
    b = db.execute(select(DayBlock).where(DayBlock.id == block_id,
                                          DayBlock.user_id == p.user_id)).scalar_one_or_none()
    if b is None:
        raise HTTPException(404, "Nie ma takiego bloku")
    return b


@router.get("/blocks", dependencies=[Depends(current_principal)])
def blocks_list(date_from: date, date_to: date, db: Session = Depends(get_user_db)):
    _range(date_from, date_to)
    rows = db.execute(select(DayBlock).where(DayBlock.date >= date_from, DayBlock.date <= date_to)
                      .order_by(DayBlock.date, DayBlock.start_min)).scalars().all()
    return [_block_out(b) for b in rows]


@router.post("/blocks")
def block_create(payload: BlockIn, p: Principal = Depends(current_principal),
                 db: Session = Depends(get_user_db)):
    limit_or_429(db, f"blocks:{p.user_id}", 600, timedelta(hours=1))
    b = DayBlock(id=uuid.uuid4(), user_id=p.user_id, **payload.model_dump())
    db.add(b)
    db.commit()
    return _block_out(b)


@router.patch("/blocks/{block_id}")
def block_update(block_id: uuid.UUID, payload: BlockIn, p: Principal = Depends(current_principal),
                 db: Session = Depends(get_user_db)):
    b = _own_block(db, p, block_id)
    for k, v in payload.model_dump().items():
        setattr(b, k, v)
    db.commit()
    return _block_out(b)


@router.delete("/blocks/{block_id}")
def block_delete(block_id: uuid.UUID, series: bool = False, p: Principal = Depends(current_principal),
                 db: Session = Depends(get_user_db)):
    """`series=true`: ten blok i wszystkie jego klony od tego dnia w przod."""
    b = _own_block(db, p, block_id)
    if series and b.series_id:
        n = db.execute(delete(DayBlock).where(DayBlock.user_id == p.user_id,
                                              DayBlock.series_id == b.series_id,
                                              DayBlock.date >= b.date)).rowcount
    else:
        db.delete(b)
        n = 1
    db.commit()
    return {"deleted": n}


@router.post("/blocks/{block_id}/clone")
def block_clone(block_id: uuid.UUID, payload: CloneIn, p: Principal = Depends(current_principal),
                db: Session = Depends(get_user_db)):
    """Kopie bloku na wybrane dni (te same godziny, nazwa, kolor) - jedna seria."""
    limit_or_429(db, f"blocks:{p.user_id}", 600, timedelta(hours=1))
    b = _own_block(db, p, block_id)
    if b.series_id is None:
        b.series_id = uuid.uuid4()
    new = [DayBlock(id=uuid.uuid4(), user_id=p.user_id, date=d, start_min=b.start_min,
                    end_min=b.end_min, title=b.title, color=b.color, series_id=b.series_id)
           for d in sorted(set(payload.dates)) if d != b.date]
    db.add_all(new)
    db.commit()
    return {"created": len(new), "series_id": str(b.series_id)}


# ---------- link do kalendarza (.ics) ----------

def _feed_url(token: str) -> str:
    return f"{settings.public_url.rstrip('/')}/api/calendar/feed/{token}.ics"


@router.get("/calendar/feed", dependencies=[Depends(current_principal)])
def feed_status(db: Session = Depends(get_user_db)):
    f = db.execute(select(CalendarFeed)).scalar_one_or_none()
    return {"active": f is not None,
            "created_at": f.created_at.isoformat() if f else None,
            "last_fetch_at": f.last_fetch_at.isoformat() if f and f.last_fetch_at else None}


@router.post("/calendar/feed")
def feed_create(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    """Nowy link (poprzedni przestaje dzialac). Pelny adres widac tylko teraz."""
    limit_or_429(db, f"feed:{p.user_id}", 10, timedelta(hours=1))
    token = new_token()
    db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == p.user_id))
    db.add(CalendarFeed(user_id=p.user_id, token_hash=token_hash(token)))
    db.commit()
    url = _feed_url(token)
    return {"url": url, "webcal": "webcal://" + url.split("://", 1)[1]}


@router.delete("/calendar/feed")
def feed_delete(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == p.user_id))
    db.commit()
    return {"ok": True}


def _ics_text(v: str) -> str:
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> list[str]:
    # RFC 5545: linia najwyzej 75 bajtow, kontynuacja zaczyna sie spacja
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 74:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    return out + [cur]


def _utc(d: date, minutes: int) -> str:
    local = datetime.combine(d, time()) + timedelta(minutes=minutes)
    return local.replace(tzinfo=TZ).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


WORKOUT_PL = {"run": "Bieg", "strength": "Siłownia", "mobility": "Mobility", "other": "Trening"}


def build_ics(blocks: list, planned: list, custom: list, stamp: datetime) -> str:
    """Bloki z godzinami + treningi z planu i z Kreatora jako wydarzenia calodniowe."""
    host = settings.public_url.split("://", 1)[-1].split("/")[0]
    dtstamp = stamp.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Arete//Kalendarz//PL", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:Arete", "X-WR-TIMEZONE:Europe/Warsaw",
             "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]

    def event(uid: str, summary: str, start: str, end: str, all_day: bool, desc: str | None = None):
        lines.extend(["BEGIN:VEVENT", f"UID:{uid}@{host}", f"DTSTAMP:{dtstamp}"])
        if all_day:
            lines.extend([f"DTSTART;VALUE=DATE:{start}", f"DTEND;VALUE=DATE:{end}", "TRANSP:TRANSPARENT"])
        else:
            lines.extend([f"DTSTART:{start}", f"DTEND:{end}"])
        lines.append(f"SUMMARY:{_ics_text(summary)}")
        if desc:
            lines.append(f"DESCRIPTION:{_ics_text(desc)}")
        lines.append("END:VEVENT")

    for b in blocks:
        event(f"block-{b.id}", b.title, _utc(b.date, b.start_min), _utc(b.date, b.end_min), False)
    for w in planned:
        title = w.title or WORKOUT_PL.get(getattr(w.type, "value", str(w.type)), "Trening")
        event(f"plan-{w.id}", title, w.date.strftime("%Y%m%d"), (w.date + timedelta(days=1)).strftime("%Y%m%d"), True,
              "Trening z planu Arete")
    for c in custom:
        event(f"custom-{c.id}", c.name, c.scheduled_for.strftime("%Y%m%d"),
              (c.scheduled_for + timedelta(days=1)).strftime("%Y%m%d"), True, "Trening z Kreatora Arete")
    lines.append("END:VCALENDAR")
    return "\r\n".join(part for line in lines for part in _fold(line)) + "\r\n"


@router.get("/calendar/feed/{token}.ics")
def feed_ics(token: str, db: Session = Depends(get_db)):
    if len(token) > 100:
        raise HTTPException(404)
    h = token_hash(token)
    limit_or_429(db, f"feed:get:{h[:16]}", 120, timedelta(hours=1))
    user_id = db.execute(text("SELECT arete_feed_user(:h)"), {"h": h}).scalar()
    if user_id is None:
        raise HTTPException(404, "Link wygasł albo został wyłączony")
    set_context(db, user_id=user_id, scope="")

    today = local_today()
    start, end = today - timedelta(days=60), today + timedelta(days=180)
    blocks = db.execute(select(DayBlock).where(DayBlock.date >= start, DayBlock.date <= end)).scalars().all()
    planned = db.execute(select(Workout).where(Workout.planned.is_(True), Workout.date >= start,
                                               Workout.date <= end)).scalars().all()
    custom = db.execute(select(CustomWorkout).where(CustomWorkout.scheduled_for >= start,
                                                    CustomWorkout.scheduled_for <= end)).scalars().all()
    feed = db.execute(select(CalendarFeed).where(CalendarFeed.user_id == user_id)).scalar_one()
    feed.last_fetch_at = utcnow()
    db.commit()
    return Response(build_ics(blocks, planned, custom, utcnow()), media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": "private, max-age=900"})
