"""
Wysylka planu na zegarek - okno kroczace najblizszych dni.

API wylicza "manifest": dla kazdej sesji z okna jaka wersja powinna byc na
zegarku i co z tym zrobic. Demon (worker) tylko go wykonuje, bo tylko on zna
haslo do Garmina:

  send    - sesji jeszcze nie ma na zegarku,
  update  - jest, ale inna wersja (przesunieta data, zmiana w planie albo
            dzisiejsza sesja zlagodzona po slabej nocy) - usun stara, wyslij nowa,
  remove  - jest na zegarku, a dzis ma byc regeneracja - usun,
  ok      - na zegarku jest aktualna wersja, nic nie robimy,
  rest    - dzis regeneracja i nic nie bylo wyslane.

Zlagodzenie dotyczy tylko dzisiejszej sesji - o jutrzejszej nocy nic jeszcze
nie wiadomo. Reguly te same co w werdykcie dnia (decision_engine).
"""
import hashlib
import json
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import by_date
from ..models import DailyMetrics, Workout
from ..timeutil import utcnow
from . import decision_engine as engine

RUN_KINDS = ("easy", "long", "tempo", "test", "mp")
STRENGTH_KINDS = ("strength_a", "strength_b", "strength_c")
KIND_TO_KEY = {"long": "long_run", "tempo": "intensity", "test": "intensity", "mp": "intensity",
               "easy": "easy_run", "strength_a": "strength", "strength_b": "strength",
               "strength_c": "strength"}


def kind_of(w: Workout) -> str:
    if w.exercises and isinstance(w.exercises, list) and w.exercises:
        return w.exercises[0].get("plan_kind", "easy")
    return "easy"


def _items(w: Workout) -> list | None:
    if w.exercises and isinstance(w.exercises, list) and w.exercises:
        return w.exercises[0].get("items")
    return None


def base_spec(w: Workout) -> dict:
    return {
        "date": w.date.isoformat(), "kind": kind_of(w), "title": w.title,
        "distance_km": float(w.distance_km) if w.distance_km else None,
        "duration_min": w.duration_min, "notes": w.notes, "items": _items(w),
    }


# podbij, gdy zmienia sie sposob budowania treningu w workerze (np. mapa cwiczen
# Garmina) - sesje juz wyslane dostana akcje "update" i pojda na zegarek na nowo
PUSH_FORMAT = 2


def signature(spec: dict) -> str:
    raw = json.dumps({**spec, "_format": PUSH_FORMAT}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def adapt(spec: dict, d: engine.DecisionInput) -> tuple[dict | None, str | None]:
    """
    Dzisiejsza sesja po ocenie regeneracji. Zwraca (nowa wersja albo None,
    powod). None = regeneracja, na zegarku nie ma byc treningu.
    """
    flags = engine.check_red_flags(d)
    if flags:
        return None, f"Regeneracja: {flags[0]}"

    key = KIND_TO_KEY.get(spec["kind"])
    if key is None or engine.meets_requirements(d, key):
        return spec, None

    easy_ok = engine.meets_requirements(d, "easy_run")
    why = "Słabsza regeneracja (sen / HRV poniżej wymagań)"
    if spec["kind"] in ("long", "tempo", "test", "mp") and easy_ok:
        km = round(min((spec["distance_km"] or 8) * 0.6, 8), 1)
        return {**spec, "kind": "easy", "title": f"Bieg Z2 {km:g} km (zamiast: {spec['title']})",
                "distance_km": km, "duration_min": round(km * 7.75), "items": None,
                "notes": "Po słabszej nocy: luźno, tętno do 145. Akcent / długi wraca w planie."}, \
            f"{why} — {spec['title']} zamieniony na bieg Z2 {km:g} km"
    if spec["kind"] in STRENGTH_KINDS and easy_ok and spec["items"]:
        light = [[it[0], min(int(it[1]), 2), *it[2:]] for it in spec["items"]]
        return {**spec, "title": f"{spec['title']} (lżej)", "items": light,
                "notes": "Po słabszej nocy: 2 serie, RPE 6, bez ciężkich serii martwego ciągu."}, \
            f"{why} — siłownia w lżejszej wersji (2 serie)"
    return None, f"{why} — zamiast treningu mobility i spacer"


def manifest(db: Session, today: date, days: int = 7) -> dict:
    end = today + timedelta(days=days - 1)
    sessions = db.execute(
        select(Workout).where(Workout.planned.is_(True), Workout.completed.is_(False),
                              Workout.date >= today, Workout.date <= end)
        .order_by(Workout.date)
    ).scalars().all()

    has_today_data = by_date(db, DailyMetrics, today) is not None
    readiness = engine.build_input(db, today, []) if has_today_data else None

    items = []
    for w in sessions:
        kind = kind_of(w)
        if kind not in RUN_KINDS + STRENGTH_KINDS:
            continue   # mobility, spacer, start - nie wysylamy na zegarek
        spec, reason = base_spec(w), None
        if w.date == today and readiness is not None:
            spec, reason = adapt(spec, readiness)

        sig = signature(spec) if spec else None
        if spec is None:
            action = "remove" if w.pushed_workout_id else "rest"
        elif w.pushed_workout_id and w.pushed_signature == sig:
            action = "ok"
        elif w.pushed_workout_id:
            action = "update"
        else:
            action = "send"

        items.append({"session_id": str(w.id), "date": w.date.isoformat(), "planned_title": w.title,
                      "action": action, "reason": reason, "spec": spec, "signature": sig,
                      "garmin_workout_id": w.pushed_workout_id})

    counts = {a: sum(1 for i in items if i["action"] == a)
              for a in ("send", "update", "remove", "ok", "rest")}
    return {"from": today.isoformat(), "to": end.isoformat(), "days": days,
            "today_data": has_today_data, "items": items, "counts": counts}


def mark_pushed(db: Session, session_id: str, garmin_id: str | None,
                sig: str | None) -> Workout | None:
    w = db.get(Workout, session_id)
    if w is None:
        return None
    w.pushed_workout_id = garmin_id or None
    w.pushed_signature = sig if garmin_id else None
    w.pushed_at = utcnow() if garmin_id else None
    db.commit()
    return w
