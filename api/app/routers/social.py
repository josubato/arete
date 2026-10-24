"""
Spolecznosc: obserwowanie (zawsze za zgoda), feed aktywnosci, brawa,
komentarze, profile z udostepnionymi metrykami, ranking tygodnia.

Dwa poziomy widocznosci aktywnosci:
  - skrot (kazdy zalogowany, gdy wlasciciel ma publiczny profil): sport,
    data, czas, dystans, kalorie; mozna dac brawo,
  - pelna (wlasciciel albo zaakceptowany obserwujacy, gdy wlasciciel
    udostepnia aktywnosci): tytul, mapa, tetno, tempo, komentarze.
Cudze wiersze czytamy tylko w zakresie 'social' (set_context) - polityki
RLS przepuszczaja wtedy oba przypadki, a ktore pola wyjda, decyduje _serialize.

Trasy dla innych niz wlasciciel sa przycinane o poczatek i koniec (domyslnie
300 m) - po surowej trasie latwo trafic pod czyjs dom.
"""
import math
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, and_, cast, delete, func, or_, select, text, true
from sqlalchemy.orm import Session

from ..db import set_context
from ..deps import Principal, current_principal, get_user_db
from ..models import ActivityRoute, Comment, DailyMetrics, Follow, Kudos, User, Workout
from ..security import limit_or_429
from ..timeutil import local_today

router = APIRouter(tags=["social"], dependencies=[Depends(current_principal)])

TRIM_M = 300
FEED_POINTS = 160
METRIC_COLUMNS = {
    "hrv": ["hrv_overnight_ms"],
    "sleep": ["sleep_hours", "sleep_score"],
    "rhr": ["rhr"],
    "weight": ["weight_kg"],
    "body_battery": ["body_battery_morning"],
    "steps": ["steps"],
    "vo2max": ["vo2max_running"],
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def social(db: Session) -> Session:
    set_context(db, scope="social")
    return db


def _user_by_name(db: Session, username: str) -> User:
    user = db.execute(select(User).where(User.username == username.lower(),
                                         User.email_verified_at.is_not(None),
                                         User.role != "legacy")).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Nie ma takiej osoby")
    return user


def _public(u: User) -> dict:
    return {"username": u.username, "display_name": u.display_name or u.username}


def _relation(db: Session, me: uuid.UUID, other: uuid.UUID) -> dict:
    rows = {(f.follower_id, f.followee_id): f.status for f in db.execute(
        select(Follow).where(or_(and_(Follow.follower_id == me, Follow.followee_id == other),
                                 and_(Follow.follower_id == other, Follow.followee_id == me)))
    ).scalars()}
    return {"following": rows.get((me, other), "none"), "follows_you": rows.get((other, me), "none")}


# ---------- trasy ----------

def _dist_m(a, b) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def trim_route(points: list, trim_m: float = TRIM_M) -> list:
    """Ucina pierwsze i ostatnie trim_m metrow. Krotka trasa = brak trasy."""
    if len(points) < 3:
        return []
    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + _dist_m(a, b))
    total = cum[-1]
    if total < 3 * trim_m:
        return []
    return [p for p, d in zip(points, cum) if trim_m <= d <= total - trim_m]


def thin(points: list, n: int) -> list:
    if len(points) <= n:
        return points
    step = (len(points) - 1) / (n - 1)
    return [points[round(i * step)] for i in range(n)]


def _route_for(viewer: uuid.UUID, owner: User, points: list | None, n: int | None) -> list:
    if not points:
        return []
    pts = points if (owner.id == viewer or not owner.hide_route_ends) else trim_route(points)
    return thin(pts, n) if n else pts


# ---------- obserwowanie ----------

@router.get("/users/search")
def search(q: str, p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    q = q.strip().lower().lstrip("@")
    if len(q) < 2:
        return []
    limit_or_429(db, f"search:{p.user_id}", 60, timedelta(minutes=1))
    users = db.execute(select(User).where(User.username.startswith(q, autoescape=True),
                                          User.id != p.user_id, User.role != "legacy",
                                          User.email_verified_at.is_not(None))
                       .order_by(User.username).limit(10)).scalars().all()
    return [{**_public(u), **_relation(db, p.user_id, u.id)} for u in users]


@router.get("/users")
def directory(page: int = 0, p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    """Ludzie w Arete z publicznym profilem, najnowsi najpierw."""
    size = 30
    users = db.execute(select(User).where(User.id != p.user_id, User.role != "legacy",
                                          User.public_profile.is_(True),
                                          User.email_verified_at.is_not(None))
                       .order_by(User.created_at.desc()).limit(size + 1).offset(max(page, 0) * size)
                       ).scalars().all()
    return {"items": [{**_public(u), **_relation(db, p.user_id, u.id)} for u in users[:size]],
            "more": len(users) > size}


@router.post("/follows/{username}")
def follow(username: str, p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    limit_or_429(db, f"follow:{p.user_id}", 60, timedelta(hours=1))
    other = _user_by_name(db, username)
    if other.id == p.user_id:
        raise HTTPException(400, "Siebie nie trzeba obserwować")
    f = db.get(Follow, (p.user_id, other.id))
    if f is None:
        db.add(Follow(follower_id=p.user_id, followee_id=other.id, status="pending"))
        db.commit()
    return _relation(db, p.user_id, other.id)


@router.delete("/follows/{username}")
def unfollow(username: str, p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    other = _user_by_name(db, username)
    db.execute(delete(Follow).where(Follow.follower_id == p.user_id, Follow.followee_id == other.id))
    db.commit()
    return _relation(db, p.user_id, other.id)


@router.get("/follows")
def follows(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    def people(join_col, where_col, status):
        rows = db.execute(select(User, Follow.created_at).join(Follow, join_col == User.id)
                          .where(where_col == p.user_id, Follow.status == status)
                          .order_by(Follow.created_at.desc())).all()
        return [{**_public(u), "since": at.isoformat()} for u, at in rows]
    return {
        "following": people(Follow.followee_id, Follow.follower_id, "accepted"),
        "followers": people(Follow.follower_id, Follow.followee_id, "accepted"),
        "requests": people(Follow.follower_id, Follow.followee_id, "pending"),
        "sent": people(Follow.followee_id, Follow.follower_id, "pending"),
    }


@router.post("/follows/requests/{username}/accept")
def accept(username: str, p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    other = _user_by_name(db, username)
    f = db.get(Follow, (other.id, p.user_id))
    if not f:
        raise HTTPException(404, "Nie ma takiej prośby")
    f.status, f.accepted_at = "accepted", now()
    db.commit()
    return {"ok": True}


@router.delete("/followers/{username}")
def remove_follower(username: str, p: Principal = Depends(current_principal),
                    db: Session = Depends(get_user_db)):
    """Odrzuca prosbe albo usuwa obserwujacego."""
    other = _user_by_name(db, username)
    db.execute(delete(Follow).where(Follow.follower_id == other.id, Follow.followee_id == p.user_id))
    db.commit()
    return {"ok": True}


# ---------- aktywnosci ----------

def _activity_rows(db: Session, viewer: uuid.UUID, where, limit: int, offset: int = 0):
    social(db)
    q = (select(Workout, User).join(User, User.id == Workout.user_id)
         .where(Workout.planned.is_(False), Workout.garmin_activity_id.is_not(None), where)
         .order_by(func.coalesce(Workout.start_time, cast(Workout.date, DateTime(timezone=True))).desc(),
                   Workout.id.desc())
         .limit(limit).offset(offset))
    return db.execute(q).all()


def full_access(db: Session, viewer: uuid.UUID, owners: list[User]) -> set:
    """Wlasciciele, ktorych aktywnosci viewer widzi w calosci (nie tylko skrot)."""
    ids = {u.id for u in owners if u.id != viewer and "activities" in (u.share_metrics or [])}
    followed = set(db.execute(select(Follow.followee_id).where(
        Follow.follower_id == viewer, Follow.status == "accepted", Follow.followee_id.in_(ids))
    ).scalars()) if ids else set()
    return followed | {viewer}


def _serialize(db: Session, viewer: uuid.UUID, rows, route_points: int | None) -> list[dict]:
    ids = [w.id for w, _ in rows]
    if not ids:
        return []
    full = full_access(db, viewer, [u for _, u in rows])
    kudos = dict(db.execute(select(Kudos.workout_id, func.count()).where(Kudos.workout_id.in_(ids))
                            .group_by(Kudos.workout_id)).all())
    mine = set(db.execute(select(Kudos.workout_id).where(Kudos.workout_id.in_(ids),
                                                         Kudos.user_id == viewer)).scalars())
    comments = dict(db.execute(select(Comment.workout_id, func.count()).where(Comment.workout_id.in_(ids))
                               .group_by(Comment.workout_id)).all())
    routes = {r.workout_id: r.points for r in db.execute(
        select(ActivityRoute).where(ActivityRoute.workout_id.in_(ids))).scalars()}
    out = []
    for w, u in rows:
        base = {
            "id": str(w.id),
            "user": _public(u),
            "mine": u.id == viewer,
            "limited": u.id not in full,
            "type": w.type.value,
            "activity_type": w.activity_type,
            "date": w.date.isoformat(),
            "start_time": w.start_time.isoformat() if w.start_time else None,
            "duration_min": w.duration_min,
            "distance_km": float(w.distance_km) if w.distance_km is not None else None,
            "calories": w.calories,
            "kudos": kudos.get(w.id, 0),
            "kudoed": w.id in mine,
        }
        if u.id not in full:
            # skrot dla wszystkich: bez tytulu (bywa w nim miejsce), mapy, tetna i komentarzy
            out.append({**base, "title": None, "avg_pace_min_per_km": None, "avg_hr": None,
                        "elevation_gain_m": None, "aerobic_te": None, "visibility": w.visibility,
                        "comments": 0, "route": []})
            continue
        out.append({
            **base,
            "id": str(w.id),
            "user": _public(u),
            "mine": u.id == viewer,
            "title": w.title,
            "type": w.type.value,
            "activity_type": w.activity_type,
            "date": w.date.isoformat(),
            "start_time": w.start_time.isoformat() if w.start_time else None,
            "duration_min": w.duration_min,
            "distance_km": float(w.distance_km) if w.distance_km is not None else None,
            "avg_pace_min_per_km": float(w.avg_pace_min_per_km) if w.avg_pace_min_per_km is not None else None,
            "avg_hr": w.avg_hr,
            "elevation_gain_m": w.elevation_gain_m,
            "calories": w.calories,
            "aerobic_te": float(w.aerobic_te) if w.aerobic_te is not None else None,
            "visibility": w.visibility,
            "kudos": kudos.get(w.id, 0),
            "kudoed": w.id in mine,
            "comments": comments.get(w.id, 0),
            "route": _route_for(viewer, u, routes.get(w.id), route_points),
        })
    return out


@router.get("/feed")
def feed(page: int = 0, scope: str = "following", p: Principal = Depends(current_principal),
         db: Session = Depends(get_user_db)):
    """
    following: moje i obserwowanych; all: wszyscy, ktorych widze (publiczne
    profile w skrocie, obserwowani w calosci) - zawezaja to polityki RLS.
    """
    size = 15
    where = true()
    if scope != "all":
        followees = select(Follow.followee_id).where(Follow.follower_id == p.user_id,
                                                     Follow.status == "accepted")
        where = or_(Workout.user_id == p.user_id, Workout.user_id.in_(followees))
    rows = _activity_rows(db, p.user_id, where, size + 1, max(page, 0) * size)
    return {"items": _serialize(db, p.user_id, rows[:size], FEED_POINTS), "more": len(rows) > size}


def _visible(db: Session, viewer: uuid.UUID, activity_id: uuid.UUID) -> tuple[Workout, User]:
    rows = _activity_rows(db, viewer, Workout.id == activity_id, 1)
    if not rows:
        raise HTTPException(404, "Nie ma takiej aktywności albo nie masz do niej dostępu")
    return rows[0]


@router.get("/activities/{activity_id}")
def activity(activity_id: uuid.UUID, p: Principal = Depends(current_principal),
             db: Session = Depends(get_user_db)):
    w, u = _visible(db, p.user_id, activity_id)
    item = _serialize(db, p.user_id, [(w, u)], None)[0]
    item["kudos_list"] = [_public(ku) for ku in db.execute(
        select(User).join(Kudos, Kudos.user_id == User.id).where(Kudos.workout_id == w.id)
        .order_by(Kudos.created_at.desc()).limit(50)).scalars()]
    if item["limited"]:
        item["comments_list"] = []
        return item
    item["comments_list"] = [
        {"id": str(c.id), "user": _public(cu), "body": c.body, "created_at": c.created_at.isoformat(),
         "can_delete": cu.id == p.user_id or u.id == p.user_id}
        for c, cu in db.execute(select(Comment, User).join(User, User.id == Comment.user_id)
                                .where(Comment.workout_id == w.id).order_by(Comment.created_at)).all()
    ]
    if u.id == p.user_id:
        item.update(max_hr=w.max_hr, cadence_spm=float(w.cadence_spm) if w.cadence_spm else None,
                    anaerobic_te=float(w.anaerobic_te) if w.anaerobic_te else None)
    return item


class VisibilityIn(BaseModel):
    visibility: str = Field(pattern=r"^(followers|private)$")


@router.patch("/activities/{activity_id}")
def set_visibility(activity_id: uuid.UUID, payload: VisibilityIn, db: Session = Depends(get_user_db)):
    w = db.get(Workout, activity_id)    # zwykly zakres - tylko wlasne
    if not w:
        raise HTTPException(404, "Nie ma takiej aktywności")
    w.visibility = payload.visibility
    db.commit()
    return {"ok": True, "visibility": w.visibility}


@router.post("/activities/{activity_id}/kudos")
def give_kudos(activity_id: uuid.UUID, p: Principal = Depends(current_principal),
               db: Session = Depends(get_user_db)):
    limit_or_429(db, f"kudos:{p.user_id}", 300, timedelta(hours=1))
    w, u = _visible(db, p.user_id, activity_id)
    if u.id == p.user_id:
        raise HTTPException(400, "Własnych aktywności się nie oklaskuje 🙂")
    if not db.get(Kudos, (w.id, p.user_id)):
        db.add(Kudos(workout_id=w.id, user_id=p.user_id))
        db.commit()
    return {"kudos": db.execute(select(func.count()).where(Kudos.workout_id == w.id)).scalar(), "kudoed": True}


@router.delete("/activities/{activity_id}/kudos")
def take_kudos(activity_id: uuid.UUID, p: Principal = Depends(current_principal),
               db: Session = Depends(get_user_db)):
    w, _ = _visible(db, p.user_id, activity_id)
    db.execute(delete(Kudos).where(Kudos.workout_id == w.id, Kudos.user_id == p.user_id))
    db.commit()
    return {"kudos": db.execute(select(func.count()).where(Kudos.workout_id == w.id)).scalar(), "kudoed": False}


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=500)


@router.post("/activities/{activity_id}/comments")
def add_comment(activity_id: uuid.UUID, payload: CommentIn, p: Principal = Depends(current_principal),
                db: Session = Depends(get_user_db)):
    limit_or_429(db, f"comment:{p.user_id}", 30, timedelta(minutes=10),
                 "Zwolnij trochę z komentarzami 🙂")
    w, u = _visible(db, p.user_id, activity_id)
    if u.id not in full_access(db, p.user_id, [u]):
        raise HTTPException(403, "Komentować mogą obserwujący - wyślij prośbę o obserwowanie.")
    body = payload.body.strip()
    if not body:
        raise HTTPException(422, "Pusty komentarz")
    c = Comment(workout_id=w.id, user_id=p.user_id, body=body)
    db.add(c)
    db.commit()
    return {"id": str(c.id)}


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: uuid.UUID, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_user_db)):
    c = db.get(Comment, comment_id)
    if not c:
        raise HTTPException(404, "Nie ma takiego komentarza")
    owner = db.execute(select(Workout.user_id).where(Workout.id == c.workout_id)).scalar()
    if p.user_id not in (c.user_id, owner):
        raise HTTPException(403, "To nie Twój komentarz")
    db.delete(c)
    db.commit()
    return {"ok": True}


# ---------- profil ----------

@router.get("/profiles/{username}")
def profile(username: str, p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    user = _user_by_name(db, username)
    rel = _relation(db, p.user_id, user.id)
    me = user.id == p.user_id
    visible = me or rel["following"] == "accepted"
    counts = {
        "followers_count": db.execute(select(func.count()).where(Follow.followee_id == user.id,
                                                                 Follow.status == "accepted")).scalar(),
        "following_count": db.execute(select(func.count()).where(Follow.follower_id == user.id,
                                                                 Follow.status == "accepted")).scalar(),
    }
    public = user.public_profile
    out = {**_public(user), **rel, **counts, "me": me, "visible": visible, "public": public,
           "shared": user.share_metrics or [], "metrics": {}, "activities": [], "totals": None}
    if not visible:
        if public:
            # skrot: ostatnie aktywnosci (czas, dystans, kalorie) i suma z 4 tygodni
            out["activities"] = _serialize(db, p.user_id,
                                           _activity_rows(db, p.user_id, Workout.user_id == user.id, 6), None)
            out["totals"] = _totals(db, user.id)
        return out

    shared = set(user.share_metrics or [])
    if shared - {"activities"}:
        social(db)
        since = (now() - timedelta(days=30)).date()
        rows = db.execute(select(DailyMetrics).where(DailyMetrics.user_id == user.id,
                                                     DailyMetrics.date >= since)
                          .order_by(DailyMetrics.date)).scalars().all()
        for key in sorted(shared - {"activities"}):
            for col in METRIC_COLUMNS.get(key, []):
                out["metrics"][col] = [
                    {"date": r.date.isoformat(), "value": float(getattr(r, col))}
                    for r in rows if getattr(r, col) is not None
                ]
    if "activities" in shared or me or public:
        acts = _activity_rows(db, p.user_id, Workout.user_id == user.id, 6)
        out["activities"] = _serialize(db, p.user_id, acts, FEED_POINTS)
        out["totals"] = _totals(db, user.id)
    return out


def _totals(db: Session, owner: uuid.UUID) -> dict:
    since = (now() - timedelta(days=28)).date()
    social(db)
    t = db.execute(select(func.count(), func.coalesce(func.sum(Workout.distance_km), 0),
                          func.coalesce(func.sum(Workout.duration_min), 0))
                   .where(Workout.user_id == owner, Workout.planned.is_(False),
                          Workout.garmin_activity_id.is_not(None), Workout.date >= since)).one()
    return {"days": 28, "count": t[0], "km": float(t[1]), "minutes": int(t[2])}


# ---------- ranking tygodnia ----------

METRICS = {"steps": "steps", "kcal": "active_kcal", "foot_km": "foot_km"}


@router.get("/leaderboard")
def leaderboard(metric: str = "steps", week: int = 0, p: Principal = Depends(current_principal),
                db: Session = Depends(get_user_db)):
    """
    Ranking tygodnia (pon-nd) wsrod publicznych profili: kroki, kalorie
    aktywne albo dystans na nogach (bieg, marsz, wedrowka - bez roweru).
    Baza oddaje tylko sumy (arete_leaderboard), nie cudze dzienne wiersze.
    """
    col = METRICS.get(metric)
    if not col:
        raise HTTPException(422, "metric: steps | kcal | foot_km")
    week = max(min(week, 0), -52)
    today = local_today()
    start = today - timedelta(days=today.weekday()) + timedelta(weeks=week)
    end = start + timedelta(days=6)
    rows = db.execute(text("SELECT * FROM arete_leaderboard(:a, :b)"), {"a": start, "b": end}).mappings().all()
    ranked = sorted((r for r in rows if r[col]), key=lambda r: r[col], reverse=True)
    items, me = [], None
    for i, r in enumerate(ranked, 1):
        row = {"rank": i, "user": {"username": r["username"], "display_name": r["display_name"]},
               "value": float(r[col]), "me": r["user_id"] == p.user_id}
        if i <= 50:
            items.append(row)
        if row["me"]:
            me = row
    return {"metric": metric, "from": start.isoformat(), "to": end.isoformat(),
            "items": items, "me": me, "participants": len(ranked)}


@router.get("/notifications")
def notifications(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    """Prosby o obserwowanie + brawa i komentarze pod moimi aktywnosciami z 14 dni."""
    since = now() - timedelta(days=14)
    requests = db.execute(select(func.count()).where(Follow.followee_id == p.user_id,
                                                     Follow.status == "pending")).scalar()
    mine = select(Workout.id).where(Workout.user_id == p.user_id).scalar_subquery()
    events = []
    for k, u, w in db.execute(select(Kudos, User, Workout).join(User, User.id == Kudos.user_id)
                              .join(Workout, Workout.id == Kudos.workout_id)
                              .where(Kudos.workout_id.in_(mine), Kudos.created_at >= since)
                              .order_by(Kudos.created_at.desc()).limit(30)).all():
        events.append({"kind": "kudos", "user": _public(u), "activity_id": str(w.id),
                       "title": w.title, "at": k.created_at.isoformat()})
    for c, u, w in db.execute(select(Comment, User, Workout).join(User, User.id == Comment.user_id)
                              .join(Workout, Workout.id == Comment.workout_id)
                              .where(Comment.workout_id.in_(mine), Comment.user_id != p.user_id,
                                     Comment.created_at >= since)
                              .order_by(Comment.created_at.desc()).limit(30)).all():
        events.append({"kind": "comment", "user": _public(u), "activity_id": str(w.id),
                       "title": w.title, "body": c.body[:120], "at": c.created_at.isoformat()})
    events.sort(key=lambda e: e["at"], reverse=True)
    return {"requests": requests, "events": events[:30]}
