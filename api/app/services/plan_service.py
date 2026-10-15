"""
Import planu treningowego do bazy i sledzenie realizacji.

Sesje planu zapisywane sa jako Workout z planned=True. Wykonane treningi
(z Garmina) dopasowywane sa do zaplanowanych po dacie i typie, dzieki czemu
widac realizacje planu, a nie tylko intencje.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import TrainingPhase, TrainingPlan, Workout, WorkoutType
from ..timeutil import local_today
# aktywny plan - poprzedni (plan_silesia) zostaje w repo jako historia
from . import plan_feniks as P

# kategoria sesji planu -> typ treningu w bazie
KIND_TO_TYPE = {
    "long": WorkoutType.run,
    "easy": WorkoutType.run,
    "mp": WorkoutType.run,
    "tempo": WorkoutType.run,
    "test": WorkoutType.run,
    "race": WorkoutType.run,
    "strength_a": WorkoutType.strength,
    "strength_b": WorkoutType.strength,
    "mobility": WorkoutType.mobility,
    "walk": WorkoutType.other,
    "off": WorkoutType.other,
}

PHASE_MAP = {
    "reintrodukcja": TrainingPhase.base,
    "budowa": TrainingPhase.build,
    "szczyt": TrainingPhase.peak,
    "cofniecie": TrainingPhase.recovery,
    "taper": TrainingPhase.taper,
    "start": TrainingPhase.taper,
    "przed planem": TrainingPhase.recovery,
    "restart": TrainingPhase.base,
    "baza": TrainingPhase.base,
    "sprawdzian": TrainingPhase.peak,
    "testy": TrainingPhase.taper,
}

RUN_KINDS = ("easy", "long", "mp", "tempo", "test", "race")


def _session(row: tuple) -> tuple:
    """(data, kind, tytul, km, minuty, notatka[, cwiczenia]) -> zawsze 7 pol."""
    return tuple(row) + (None,) * (7 - len(row))


def import_plan(db: Session, replace: bool = True) -> dict:
    """
    Wgrywa plan do bazy. replace=True usuwa wczesniej zaimportowane sesje
    planu (tylko planned=True i niewykonane), zeby ponowny import nie
    duplikowal wpisow. Wykonane treningi nigdy nie sa ruszane.
    """
    removed = 0
    # co juz jest na zegarku - przenosimy na nowe wiersze tej samej sesji
    # (data + tytul), zeby ponowny import nie dublowal treningow w Garminie
    pushed: dict = {}
    if replace:
        # tylko od poczatku aktywnego planu - sesje poprzednich planow zostaja
        # jako historia (wykonane i tak nigdy nie sa ruszane)
        old = db.execute(
            select(Workout).where(Workout.planned.is_(True), Workout.completed.is_(False),
                                  Workout.date >= P.PLAN_START)
        ).scalars().all()
        for w in old:
            if w.pushed_workout_id:
                pushed[(w.date, w.title)] = (w.pushed_workout_id, w.pushed_signature, w.pushed_at)
            db.delete(w)
            removed += 1
        db.flush()

    created, skipped = 0, 0
    for iso, kind, title, km, minutes, note, items in map(_session, P.SESSIONS):
        d = date.fromisoformat(iso)
        if kind == "off":
            skipped += 1
            continue

        exists = db.execute(
            select(Workout).where(Workout.date == d, Workout.planned.is_(True),
                                  Workout.title == title)
        ).scalars().first()
        if exists:
            skipped += 1
            continue

        prev = pushed.pop((d, title), (None, None, None))
        db.add(Workout(
            pushed_workout_id=prev[0], pushed_signature=prev[1], pushed_at=prev[2],
            date=d,
            type=KIND_TO_TYPE[kind],
            planned=True,
            completed=False,
            title=title,
            distance_km=km,
            duration_min=minutes,
            notes=note,
            # znacznik kategorii planu + lista cwiczen silowych (dla zegarka)
            exercises=[{"plan_kind": kind,
                        "items": [list(i) for i in items] if items else None}],
        ))
        created += 1

    # tygodnie planu
    weeks = 0
    for start_iso, end_iso, phase, desc in P.WEEKS:
        ws, we = date.fromisoformat(start_iso), date.fromisoformat(end_iso)
        row = db.execute(select(TrainingPlan).where(TrainingPlan.week_start == ws)).scalars().first()
        if row is None:
            row = TrainingPlan(week_start=ws)
            db.add(row)
        row.week_end = we
        row.phase = PHASE_MAP.get(phase, TrainingPhase.base)
        row.notes = desc

        week_sessions = [s for s in P.SESSIONS
                         if ws <= date.fromisoformat(s[0]) <= we]
        row.target_total_km = sum(s[3] or 0 for s in week_sessions if s[1] in RUN_KINDS)
        longs = [s[3] or 0 for s in week_sessions if s[1] in ("long", "mp")]
        row.target_long_run_km = max(longs) if longs else None
        row.target_strength_sessions = sum(1 for s in week_sessions
                                           if s[1] in ("strength_a", "strength_b"))
        weeks += 1

    db.commit()
    # sesje, ktorych juz nie ma w planie, a sa na zegarku - do recznego usuniecia
    orphaned = [{"date": d.isoformat(), "title": t, "garmin_workout_id": v[0]}
                for (d, t), v in pushed.items()]
    return {"created": created, "skipped": skipped, "removed": removed,
            "orphaned_on_watch": orphaned,
            "weeks": weeks, "plan": P.PLAN_NAME}


def match_completed(db: Session, tolerance_days: int = 1) -> dict:
    """
    Dopasowuje wykonane treningi z Garmina do zaplanowanych sesji.
    Zaplanowany bieg zostaje oznaczony jako wykonany, jesli tego samego dnia
    (lub w ramach tolerancji) jest trening tego samego typu.
    """
    planned = db.execute(
        select(Workout).where(Workout.planned.is_(True), Workout.completed.is_(False))
        .order_by(Workout.date)
    ).scalars().all()

    done = db.execute(
        select(Workout).where(Workout.planned.is_(False), Workout.completed.is_(True))
    ).scalars().all()

    used: set = set()
    matched = 0
    for p in planned:
        if p.date > local_today():
            continue
        for a in done:
            if a.id in used or a.type != p.type:
                continue
            if abs((a.date - p.date).days) <= tolerance_days:
                p.completed = True
                used.add(a.id)
                matched += 1
                break
    db.commit()
    return {"matched": matched}


def plan_status(db: Session) -> dict:
    """Stan realizacji planu: biezacy tydzien, postep, dni do startu."""
    today = local_today()

    sessions = db.execute(
        select(Workout).where(Workout.planned.is_(True), Workout.date >= P.PLAN_START)
        .order_by(Workout.date)
    ).scalars().all()
    if not sessions:
        return {"imported": False, "name": P.PLAN_NAME}

    def kind_of(w: Workout) -> str:
        if w.exercises and isinstance(w.exercises, list) and w.exercises:
            return w.exercises[0].get("plan_kind", "easy")
        return "easy"

    def items_of(w: Workout) -> list | None:
        if w.exercises and isinstance(w.exercises, list) and w.exercises:
            return w.exercises[0].get("items")
        return None

    # biezacy tydzien planu; przed startem pokazujemy pierwszy
    current_week = None
    for n, (start_iso, end_iso, phase, desc) in enumerate(P.WEEKS):
        ws, we = date.fromisoformat(start_iso), date.fromisoformat(end_iso)
        if ws <= today <= we or (n == 0 and today < ws):
            current_week = {"start": start_iso, "end": end_iso, "phase": phase, "desc": desc,
                            "number": n, "total": len(P.WEEKS) - 1}
            break

    week_sessions = []
    if current_week:
        ws = date.fromisoformat(current_week["start"])
        we = date.fromisoformat(current_week["end"])
        for w in sessions:
            if ws <= w.date <= we:
                week_sessions.append({
                    "date": w.date.isoformat(),
                    "kind": kind_of(w),
                    "title": w.title,
                    "distance_km": float(w.distance_km) if w.distance_km else None,
                    "duration_min": w.duration_min,
                    "notes": w.notes,
                    "items": items_of(w),
                    "completed": w.completed,
                    "is_today": w.date == today,
                    "is_past": w.date < today,
                })

    # progresja dlugich biegow
    longs = [{"date": w.date.isoformat(),
              "km": float(w.distance_km) if w.distance_km else None,
              "title": w.title, "completed": w.completed}
             for w in sessions if kind_of(w) in ("long", "mp") and w.distance_km]

    past = [w for w in sessions if w.date < today]
    done = [w for w in past if w.completed]

    return {
        "imported": True,
        "name": P.PLAN_NAME,
        "race_date": P.RACE_DATE.isoformat(),
        "days_to_race": (P.RACE_DATE - today).days,
        "goal_time": P.GOAL_TIME,
        "target_label": getattr(P, "TARGET_LABEL", "Dni do startu"),
        "zone_cards": getattr(P, "ZONES", None),
        "current_week": current_week,
        "week_sessions": week_sessions,
        "long_runs": longs,
        "compliance": {
            "planned_so_far": len(past),
            "completed": len(done),
            "pct": round(len(done) / len(past) * 100) if past else None,
        },
        "zones": {
            "easy_hr_cap": P.EASY_HR_CAP,
            "mp_hr": list(P.MP_HR_RANGE),
            "mp_pace": P.MP_PACE,
            "easy_pace": P.EASY_PACE,
        },
        "rules": P.RULES,
    }


def remaining_from_plan(db: Session, today: date) -> list[str]:
    """
    Koszyk na dany tydzien czytany z planu zamiast ze sztywnego szablonu.
    Zwraca klucze zgodne z silnikiem decyzyjnym.
    """
    kind_to_key = {
        "long": "long_run", "mp": "intensity", "easy": "easy_run",
        "tempo": "intensity", "test": "intensity",
        "strength_a": "strength", "strength_b": "strength",
        "mobility": "mobility", "walk": "mobility",
        # start ma sztywna date - nie trafia do koszyka, z ktorego silnik wybiera
        # dowolny dzien tygodnia (inaczej w czwartek proponowalby "dlugi bieg")
    }

    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    planned = db.execute(
        select(Workout).where(Workout.planned.is_(True), Workout.completed.is_(False),
                              Workout.date >= week_start, Workout.date <= week_end)
        .order_by(Workout.date)
    ).scalars().all()

    out = []
    for w in planned:
        kind = "easy"
        if w.exercises and isinstance(w.exercises, list) and w.exercises:
            kind = w.exercises[0].get("plan_kind", "easy")
        key = kind_to_key.get(kind)
        if key:
            out.append(key)
    return out
