from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import by_date
from ..deps import Principal, current_principal, get_user_db, require_owner, require_service
from ..models import (BodyMeasurement, CustomWorkout, DailyMetrics, GarminLibrary, ProviderConnection,
                      ShiftSchedule, ShiftType, SyncState, TrainingPlan, TrainingSurvey, UserProfile, Workout,
                      WorkoutType)
from ..schemas import (CustomWorkoutIn, CustomWorkoutOut, MeasurementIn,
                       MeasurementOut, MetricsIngest, MetricsOut, ProfileIn, ProfileOut,
                       RecommendationOut, ShiftIn, WorkoutIngest, WorkoutOut)
from ..services import decision_engine as engine
from ..services import ingest
from ..services import user_messages as msg
from ..timeutil import local_today, utcnow

# kazdy endpoint tutaj wymaga zalogowania (albo workera w czyims imieniu);
# dane i tak filtruje Postgres po koncie z get_user_db
router = APIRouter(dependencies=[Depends(current_principal)])


# ---------- profil ----------

@router.get("/profile", response_model=ProfileOut | None)
def get_profile(db: Session = Depends(get_user_db)):
    return db.execute(select(UserProfile)).scalars().first()


@router.post("/profile", response_model=ProfileOut)
def upsert_profile(payload: ProfileIn, db: Session = Depends(get_user_db)):
    profile = db.execute(select(UserProfile)).scalars().first()
    if profile is None:
        profile = UserProfile()
        db.add(profile)
    for k, v in payload.model_dump().items():
        setattr(profile, k, v)
    db.commit()
    db.refresh(profile)
    return profile


# ---------- metryki dzienne ----------

@router.post("/metrics", response_model=MetricsOut, dependencies=[Depends(require_service)])
def upsert_metrics(payload: MetricsIngest, db: Session = Depends(get_user_db)):
    """
    Dzien od dostawcy - tylko worker (przegladarka nie wpisze sobie krokow do
    rankingu). Kazdy zapis to swieze pobranie dnia (fetched_at).
    """
    values = payload.model_dump(exclude={"date", "source", "raw"})
    row = ingest.save_daily(db, payload.source, payload.date, values)
    if payload.raw is not None:
        ingest.save_raw(db, payload.source, "daily", payload.date.isoformat(), payload.raw)
    db.commit()
    db.refresh(row)
    return row


@router.get("/metrics/{day}", response_model=MetricsOut)
def get_metrics(day: date, db: Session = Depends(get_user_db)):
    row = by_date(db, DailyMetrics, day)
    if row is None:
        raise HTTPException(404, "Brak metryk dla tego dnia")
    return row


@router.get("/metrics", response_model=list[MetricsOut])
def list_metrics(limit: int = 30, db: Session = Depends(get_user_db)):
    rows = db.execute(
        select(DailyMetrics).order_by(DailyMetrics.date.desc()).limit(limit)
    ).scalars().all()
    return list(reversed(rows))


# ---------- pomiary ciala ----------

def _measurement_out(row: BodyMeasurement, height_cm: float | None) -> MeasurementOut:
    from ..services.measurements import derive
    data = {f: (float(v) if isinstance(v, Decimal) else v)
            for f in MeasurementIn.model_fields
            for v in [getattr(row, f)]}
    return MeasurementOut(**data, **derive(data, height_cm))


def _height(db: Session) -> float | None:
    profile = db.execute(select(UserProfile)).scalars().first()
    return float(profile.height_cm) if profile and profile.height_cm else None


@router.get("/measurements", response_model=list[MeasurementOut])
def list_measurements(db: Session = Depends(get_user_db)):
    rows = db.execute(select(BodyMeasurement).order_by(BodyMeasurement.date)).scalars().all()
    height = _height(db)
    return [_measurement_out(r, height) for r in rows]


@router.post("/measurements", response_model=MeasurementOut)
def upsert_measurement(payload: MeasurementIn, db: Session = Depends(get_user_db)):
    """
    Jeden wpis na dzien - zapis z ta sama data zastepuje poprzedni w calosci
    (formularz wysyla wszystkie pola, wiec puste pole oznacza "nie mierzylem").
    Waga trafia tez do metryk dziennych, z ktorych silnik liczy bialko.
    """
    row = db.execute(
        select(BodyMeasurement).where(BodyMeasurement.date == payload.date)
    ).scalars().first()
    if row is None:
        row = BodyMeasurement(date=payload.date)
        db.add(row)
    for k, v in payload.model_dump(exclude={"date"}).items():
        setattr(row, k, v)

    if payload.weight_kg is not None:
        metrics = by_date(db, DailyMetrics, payload.date)
        if metrics is None:
            metrics = DailyMetrics(date=payload.date)
            db.add(metrics)
        metrics.weight_kg = payload.weight_kg

    db.commit()
    db.refresh(row)
    return _measurement_out(row, _height(db))


@router.delete("/measurements/{day}")
def delete_measurement(day: date, db: Session = Depends(get_user_db)):
    row = db.execute(
        select(BodyMeasurement).where(BodyMeasurement.date == day)
    ).scalars().first()
    if row is None:
        raise HTTPException(404, "Brak pomiaru z tego dnia")
    db.delete(row)
    db.commit()
    return {"deleted": str(day)}


# ---------- grafik zmian ----------

@router.post("/shifts")
def upsert_shift(payload: ShiftIn, db: Session = Depends(get_user_db)):
    row = by_date(db, ShiftSchedule, payload.date)
    if row is None:
        row = ShiftSchedule(date=payload.date, shift_type=ShiftType(payload.shift_type))
        db.add(row)
    else:
        row.shift_type = ShiftType(payload.shift_type)
    row.custom_note = payload.custom_note
    db.commit()
    return {"ok": True, "date": str(payload.date), "shift_type": payload.shift_type}


# ---------- rekomendacja dnia ----------

@router.get("/recommendation/today", response_model=RecommendationOut)
def recommendation_today(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    """
    Trening i kalorie na dzis. Koszyk tygodnia: zaimportowany plan (Kuba),
    inaczej ankieta, inaczej domyslny szablon silnika. Kalorie: plan Feniks
    tylko dla wlasciciela, reszta z ankiety.
    """
    from ..services import survey_plan
    from ..services.plan_service import remaining_from_plan
    today = local_today()

    row = db.execute(select(TrainingSurvey)).scalar_one_or_none()
    survey = survey_plan.from_row(row) if row else None
    from_plan = remaining_from_plan(db, today)
    remaining = from_plan or engine.remaining_basket(
        db, today, survey_plan.week_basket(survey) if survey else None)
    decision = engine.decide(engine.build_input(db, today, remaining))
    if survey and not from_plan and not decision.red_flags:
        note = survey_plan.rest_day_note(survey, today)
        if note:
            decision = engine.Decision(rest_day=True, workout_key="mobility", workout_label=note,
                                       facts=decision.facts)

    profile = db.execute(select(UserProfile)).scalars().first()
    latest_weight = None
    weights = db.execute(
        select(DailyMetrics).where(DailyMetrics.weight_kg.is_not(None))
        .order_by(DailyMetrics.date.desc()).limit(1)
    ).scalars().first()
    if weights:
        latest_weight = float(weights.weight_kg)
    day_kind = engine.day_kind_for(decision)
    if p.role == "owner":
        targets = engine.daily_targets(latest_weight or 93.0, day_kind)
    else:
        targets = survey_plan.daily_targets(survey, day_kind, today, latest_weight) if survey else None

    return RecommendationOut(
        date=today,
        rest_day=decision.rest_day,
        workout_label=decision.workout_label,
        red_flags=decision.red_flags,
        degraded_from=decision.degraded_from,
        targets=targets,
        facts=decision.facts,
        needs_survey=survey is None and p.role != "owner",
    )


# ---------- treningi / aktywnosci ----------

@router.post("/workouts", response_model=WorkoutOut, dependencies=[Depends(require_service)])
def upsert_workout(payload: WorkoutIngest, db: Session = Depends(get_user_db)):
    """Aktywnosc od dostawcy (tylko worker). Idempotentne po (source, external_id)."""
    values = payload.model_dump(exclude={"source", "external_id", "garmin_activity_id", "raw"})
    row = ingest.save_workout(db, payload.source, payload.external_id, values)
    if payload.raw is not None:
        ingest.save_raw(db, payload.source, "activity", payload.external_id, payload.raw)
    db.commit()
    db.refresh(row)
    return row


@router.get("/workouts", response_model=list[WorkoutOut])
def list_workouts(limit: int = 200, type: str | None = None, db: Session = Depends(get_user_db)):
    q = select(Workout).order_by(Workout.date.desc()).limit(limit)
    if type:
        q = select(Workout).where(Workout.type == WorkoutType(type)).order_by(
            Workout.date.desc()).limit(limit)
    rows = db.execute(q).scalars().all()
    return list(reversed(rows))


# ---------- analityka ----------

@router.get("/analytics")
def analytics(days: int = 120, pred_source: str = "runs", db: Session = Depends(get_user_db)):
    """
    Pelny raport metryk. pred_source: "runs" (tylko biegi) albo "all"
    (wszystkie aktywnosci) - wplywa na korekte formy w historii prognoz.
    """
    from ..services.analytics import full_report
    return full_report(db, days=days, pred_source=pred_source)


@router.get("/calendar")
def calendar(days: int = 120, ahead: int = 0, db: Session = Depends(get_user_db)):
    """
    Dane dzien po dniu: metryki, aktywnosci, zmiana w pracy. `ahead` dokleja
    przyszle dni - zaplanowane treningi z planu i z Kreatora.
    """
    from datetime import timedelta
    # w przod do ~1,5 roku - cala droga do celu (np. bieg jesienia przyszlego roku)
    days, ahead = max(1, min(days, 730)), max(0, min(ahead, 550))
    end = local_today() + timedelta(days=ahead)
    start = local_today() - timedelta(days=days)

    metrics = {m.date: m for m in db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end)
    ).scalars().all()}
    shifts = {s.date: s for s in db.execute(
        select(ShiftSchedule).where(ShiftSchedule.date >= start, ShiftSchedule.date <= end)
    ).scalars().all()}

    # Rozdzielamy to, co faktycznie wykonane (z Garmina), od tego, co dopiero
    # zaplanowane przez plan treningowy. Wczesniej kalendarz mieszal jedno
    # z drugim i sesje z planu wygladaly jak odbyte treningi.
    acts: dict = {}
    plans: dict = {}
    for w in db.execute(
        select(Workout).where(Workout.date >= start, Workout.date <= end).order_by(Workout.date)
    ).scalars().all():
        entry = {
            "type": w.type.value if hasattr(w.type, "value") else str(w.type),
            "title": w.title,
            "distance_km": float(w.distance_km) if w.distance_km else None,
            "duration_min": w.duration_min,
            "avg_hr": w.avg_hr,
            "completed": bool(w.completed),
            "planned": bool(w.planned),
        }
        if w.planned:
            # podglad dnia w kalendarzu: opis sesji i cwiczenia silowe z planu
            meta = (w.exercises or [{}])[0] if isinstance(w.exercises, list) else {}
            entry["notes"] = w.notes
            entry["kind"] = meta.get("plan_kind") if isinstance(meta, dict) else None
            entry["items"] = meta.get("items") if isinstance(meta, dict) else None
            plans.setdefault(w.date, []).append(entry)
        else:
            acts.setdefault(w.date, []).append(entry)
    for c in db.execute(select(CustomWorkout).where(CustomWorkout.scheduled_for >= start,
                                                    CustomWorkout.scheduled_for <= end)).scalars().all():
        plans.setdefault(c.scheduled_for, []).append({
            "type": "strength", "title": c.name, "distance_km": None, "duration_min": None,
            "avg_hr": None, "completed": False, "planned": True, "custom": True,
            "on_watch": c.pushed_at is not None})

    out = []
    d = start
    while d <= end:
        m = metrics.get(d)
        s = shifts.get(d)
        out.append({
            "date": d.isoformat(),
            "sleep_hours": float(m.sleep_hours) if m and m.sleep_hours else None,
            "sleep_score": m.sleep_score if m else None,
            "hrv": float(m.hrv_overnight_ms) if m and m.hrv_overnight_ms else None,
            "rhr": m.rhr if m else None,
            "body_battery": m.body_battery_morning if m else None,
            "weight_kg": float(m.weight_kg) if m and m.weight_kg else None,
            "steps": m.steps if m else None,
            "shift": (s.shift_type.value if hasattr(s.shift_type, "value") else str(s.shift_type)) if s else None,
            "activities": acts.get(d, []),
            "planned": plans.get(d, []),
        })
        d += timedelta(days=1)
    return out


# ---------- plan treningowy ----------

@router.post("/plan/import", dependencies=[Depends(require_owner)])
def plan_import(replace: bool = True, db: Session = Depends(get_user_db)):
    """Wgrywa plan Silesia Marathon do bazy jako sesje zaplanowane."""
    from ..services.plan_service import import_plan, match_completed
    result = import_plan(db, replace=replace)
    result.update(match_completed(db))
    # sesje, ktorych nie ma juz w planie, a sa w Garminie - do kosza przy najblizszym
    # przebiegu workera (routers/garmin_library.py)
    orphans = [o["garmin_workout_id"] for o in result.get("orphaned_on_watch", []) if o["garmin_workout_id"]]
    if orphans:
        lib = db.execute(select(GarminLibrary)).scalar_one_or_none()
        if lib is None:
            lib = GarminLibrary(items=[], delete_ids=[], auto_clean=True)
            db.add(lib)
        lib.delete_ids = list(dict.fromkeys((lib.delete_ids or []) + orphans))
        lib.refresh_requested_at = utcnow()
        db.commit()
    return result


@router.post("/plan/sync")
def plan_sync(db: Session = Depends(get_user_db)):
    """Dopasowuje wykonane treningi z Garmina do zaplanowanych sesji."""
    from ..services.plan_service import match_completed
    return match_completed(db)


@router.post("/plan/realign")
def plan_realign(session_id: str, db: Session = Depends(get_user_db)):
    """
    Po zrobieniu innej silowni niz w planie (B zamiast A): zamienia te sesje
    z najblizsza sesja zrobionego rodzaju w tym samym tygodniu.
    """
    from ..services.plan_service import realign_swap
    result = realign_swap(db, session_id)
    if result is None:
        raise HTTPException(404, "To nie jest sesja planu z zamieniona silownia")
    return result


@router.get("/plan")
def plan_get(db: Session = Depends(get_user_db)):
    """Stan realizacji planu: biezacy tydzien, progresja longow, dni do startu."""
    from ..services.plan_service import plan_status
    return plan_status(db)


@router.get("/plan/weeks")
def plan_weeks(db: Session = Depends(get_user_db)):
    """Tygodnie planu (faza, opis, kilometry) i cel z profilu - do kalendarza miesiecy."""
    from ..services import plan_feniks as P
    # tylko tygodnie aktywnego planu - starsze (np. Silesia) zostaja historia i mylilyby numeracje
    weeks = db.execute(select(TrainingPlan).where(TrainingPlan.week_start >= P.PLAN_START)
                       .order_by(TrainingPlan.week_start)).scalars().all()
    prof = db.execute(select(UserProfile)).scalars().first()
    goal = None
    if prof and prof.race_date and prof.race_date >= local_today():
        goal = {"date": prof.race_date.isoformat(), "distance_km": float(prof.race_distance_km)}
    # krotki tydzien na start (np. pt-nd przed planem) to tydzien 0 - tak liczy strona Plan
    first = 0 if weeks and (weeks[0].week_end - weeks[0].week_start).days < 6 else 1
    return {
        "weeks": [{"n": i + first, "start": w.week_start.isoformat(), "end": w.week_end.isoformat(),
                   "phase": w.phase.value if hasattr(w.phase, "value") else str(w.phase),
                   "desc": w.notes, "total_km": float(w.target_total_km) if w.target_total_km else None,
                   "long_km": float(w.target_long_run_km) if w.target_long_run_km else None}
                  for i, w in enumerate(weeks)],
        "total": len(weeks) - 1 + first,
        "goal": goal,
    }


@router.get("/plan/push-manifest")
def plan_push_manifest(days: int = 7, db: Session = Depends(get_user_db)):
    """
    Co z najblizszych dni planu jest na zegarku, czego brakuje i co trzeba
    zaktualizowac. Dzisiejsza sesja oceniana pod katem regeneracji po nocy.
    """
    from ..services.plan_push import manifest
    return manifest(db, local_today(), max(1, min(days, 14)))


@router.post("/plan/push-request")
def plan_push_request(days: int = 7, db: Session = Depends(get_user_db)):
    """Zgloszenie wysylki planu na zegarek - podejmuje je demon (worker)."""
    if _garmin_mode(db) != "full":
        raise HTTPException(409, "Wysyłka na zegarek wymaga podpięcia Garmina loginem (tryb pełny).")
    r = _sync_row(db)
    r.push_requested_at = utcnow()
    r.push_days = max(1, min(days, 14))
    db.commit()
    return {"ok": True, "days": r.push_days}


@router.post("/plan/pushed")
def plan_pushed(session_id: str, garmin_id: str | None = None,
                signature: str | None = None, db: Session = Depends(get_user_db)):
    """Demon zglasza wyslanie (albo usuniecie - bez garmin_id) sesji na zegarku."""
    from ..services.plan_push import mark_pushed
    w = mark_pushed(db, session_id, garmin_id, signature)
    if w is None:
        raise HTTPException(404, "Nie znaleziono sesji planu")
    return {"ok": True, "date": w.date.isoformat(), "garmin_workout_id": w.pushed_workout_id}


@router.post("/metrics/clear-predictions")
def clear_predictions(keep_today: bool = True, db: Session = Depends(get_user_db)):
    """
    Czysci prognozy Garmina zapisane wstecz. Przydatne po pierwszym syncu,
    ktory wpisal biezaca prognoze do kazdego dnia historii.
    """
    rows = db.execute(select(DailyMetrics)).scalars().all()
    cleared = 0
    for r in rows:
        if keep_today and r.date == local_today():
            continue
        if any([r.race_pred_5k_s, r.race_pred_10k_s,
                r.race_pred_half_s, r.race_pred_marathon_s]):
            r.race_pred_5k_s = None
            r.race_pred_10k_s = None
            r.race_pred_half_s = None
            r.race_pred_marathon_s = None
            cleared += 1
    db.commit()
    return {"cleared": cleared}


@router.post("/plan/move")
def plan_move(from_date: date, to_date: date, title: str | None = None,
              db: Session = Depends(get_user_db)):
    """
    Przenosi zaplanowana sesje na inny dzien. Bez `title` przenosi wszystkie
    sesje z danego dnia. Przydatne przy zmianach w grafiku pracy.
    """
    q = select(Workout).where(Workout.date == from_date, Workout.planned.is_(True))
    if title:
        q = q.where(Workout.title == title)
    rows = db.execute(q).scalars().all()
    if not rows:
        raise HTTPException(404, f"Brak zaplanowanych sesji na {from_date}")
    for w in rows:
        w.date = to_date
    db.commit()
    return {"moved": len(rows), "from": str(from_date), "to": str(to_date),
            "titles": [w.title for w in rows]}


@router.post("/plan/swap")
def plan_swap(date_a: date, date_b: date, db: Session = Depends(get_user_db)):
    """Zamienia miejscami wszystkie zaplanowane sesje z dwoch dni."""
    a = db.execute(select(Workout).where(Workout.date == date_a,
                                         Workout.planned.is_(True))).scalars().all()
    b = db.execute(select(Workout).where(Workout.date == date_b,
                                         Workout.planned.is_(True))).scalars().all()
    if not a and not b:
        raise HTTPException(404, "Brak zaplanowanych sesji w obu dniach")
    for w in a:
        w.date = date_b
    for w in b:
        w.date = date_a
    db.commit()
    return {
        "swapped": True,
        str(date_a): [w.title for w in b],
        str(date_b): [w.title for w in a],
    }


# ---------- biblioteka cwiczen i wlasne treningi ----------

@router.get("/exercises")
def exercises():
    """Katalog cwiczen z mapowaniem na partie miesniowe."""
    from ..services.exercise_library import catalog
    return catalog()


@router.post("/exercises/load")
def exercises_load(selected: list[dict]):
    """
    Liczy rozklad obciazenia na partie miesniowe dla zestawu cwiczen.
    Wejscie: [{"name": "...", "sets": 3}, ...]
    """
    from ..services.exercise_library import muscle_load
    return {"load": muscle_load(selected)}


@router.get("/custom-workouts", response_model=list[CustomWorkoutOut])
def custom_list(db: Session = Depends(get_user_db)):
    rows = db.execute(
        select(CustomWorkout).order_by(CustomWorkout.created_at.desc())
    ).scalars().all()
    return [
        CustomWorkoutOut(
            id=str(r.id), name=r.name, sex=r.sex,
            exercises=r.exercises or [], notes=r.notes,
            scheduled_for=r.scheduled_for,
            pushed_at=r.pushed_at.isoformat() if r.pushed_at else None,
            garmin_workout_id=r.garmin_workout_id,
        ) for r in rows
    ]


@router.post("/custom-workouts", response_model=CustomWorkoutOut)
def custom_create(payload: CustomWorkoutIn, db: Session = Depends(get_user_db)):
    row = CustomWorkout(
        name=payload.name,
        sex=payload.sex,
        exercises=[e.model_dump() for e in payload.exercises],
        notes=payload.notes,
        scheduled_for=payload.scheduled_for,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return CustomWorkoutOut(
        id=str(row.id), name=row.name, sex=row.sex,
        exercises=row.exercises, notes=row.notes,
        scheduled_for=row.scheduled_for, pushed_at=None, garmin_workout_id=None,
    )


@router.delete("/custom-workouts/{workout_id}")
def custom_delete(workout_id: str, db: Session = Depends(get_user_db)):
    row = db.get(CustomWorkout, workout_id)
    if row is None:
        raise HTTPException(404, "Nie znaleziono treningu")
    db.delete(row)
    db.commit()
    return {"deleted": workout_id}


@router.get("/custom-workouts/pending")
def custom_pending(db: Session = Depends(get_user_db)):
    """
    Treningi zapisane w aplikacji, ktore nie zostaly jeszcze wyslane na zegarek.
    Odpytywane przez worker (garmin_push.py --custom) - dzieki temu dane
    logowania do Garmina zostaja poza kontenerem API.
    """
    rows = db.execute(
        select(CustomWorkout).where(CustomWorkout.pushed_at.is_(None))
        .order_by(CustomWorkout.created_at)
    ).scalars().all()
    from ..services.exercise_library import garmin_pair
    # para z katalogu Garmina z biblioteki - zegarek pokaze animacje cwiczenia
    return [{
        "id": str(r.id), "name": r.name,
        "exercises": [{**e, "garmin": garmin_pair(e.get("name", ""))} for e in (r.exercises or [])],
        "scheduled_for": r.scheduled_for.isoformat() if r.scheduled_for else None,
    } for r in rows]


@router.post("/custom-workouts/{workout_id}/pushed")
def custom_mark_pushed(workout_id: str, garmin_id: str | None = None,
                       db: Session = Depends(get_user_db)):
    """Worker zglasza, ze trening trafil na zegarek."""
    row = db.get(CustomWorkout, workout_id)
    if row is None:
        raise HTTPException(404, "Nie znaleziono treningu")
    row.pushed_at = utcnow()
    row.garmin_workout_id = garmin_id
    db.commit()
    return {"ok": True, "id": workout_id, "garmin_workout_id": garmin_id}



# ---------- status synchronizacji ----------

def _sync_row(db: Session) -> SyncState:
    row = db.execute(select(SyncState)).scalar_one_or_none()
    if row is None:
        row = SyncState()
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _garmin_mode(db: Session) -> str | None:
    return db.execute(select(ProviderConnection.mode)
                      .where(ProviderConnection.provider == "garmin")).scalar_one_or_none()


@router.get("/sync/status")
def sync_status(p: Principal = Depends(current_principal), db: Session = Depends(get_user_db)):
    """
    Kiedy ostatnio pobrano dane i czy synchronizacja wlasnie trwa. Surowe
    bledy workera tylko dla administratora - reszta dostaje zdanie po ludzku.
    """
    r = _sync_row(db)
    garmin = _garmin_mode(db)
    now = utcnow()

    def iso(v):
        return v.isoformat() if v else None

    age_min = None
    if r.last_ok_at:
        age_min = int((now - r.last_ok_at).total_seconds() // 60)

    # jesli demon zawiesil sie w trakcie, po godzinie przestajemy pokazywac "trwa"
    running = False
    if r.running_since:
        running = (now - r.running_since).total_seconds() < 3600

    return {
        "last_run_at": iso(r.last_run_at),
        "last_ok_at": iso(r.last_ok_at),
        "last_status": r.last_status,
        "last_message": msg.sync_message(r.last_message, r.last_status, p.role),
        "metrics_days": r.metrics_days,
        "activities_count": r.activities_count,
        "age_minutes": age_min,
        "requested": r.requested_at is not None,
        "requested_at": iso(r.requested_at),
        "requested_from": iso(r.requested_from),
        "requested_to": iso(r.requested_to),
        "requested_only_missing": bool(r.requested_only_missing),
        "requested_skip_partial": bool(r.requested_skip_partial),
        "running": running,
        "run_from": iso(r.run_from),
        "run_to": iso(r.run_to),
        "push_requested": r.push_requested_at is not None,
        "push_requested_at": iso(r.push_requested_at),
        "push_days": r.push_days,
        "last_push_at": iso(r.last_push_at),
        "last_push_status": r.last_push_status,
        "last_push_message": msg.push_message(r.last_push_message, r.last_push_status, p.role),
        "garmin_linked": garmin is not None,
        "garmin_mode": garmin,
        # porzadki w treningach w Garmin Connect (routers/garmin_library.py)
        "library_requested": db.execute(select(GarminLibrary.refresh_requested_at))
                               .scalar_one_or_none() is not None,
    }


@router.post("/sync/request")
def sync_request(date_from: date | None = None, date_to: date | None = None,
                 only_missing: bool = False, skip_partial: bool = False,
                 db: Session = Depends(get_user_db)):
    """
    Zglasza chec synchronizacji. Nie pobiera danych sam - tylko zostawia
    znacznik, ktory demon podejmuje przy najblizszym sprawdzeniu (w ciagu
    minuty). Bez zakresu demon bierze ostatnie dni; z `only_missing` pobiera
    metryki tylko dla dni, ktorych w bazie brakuje albo sa niepelne,
    a z `skip_partial` dodatkowo pomija niepelne (tylko prawdziwe luki).
    """
    today = local_today()
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Data poczatkowa jest pozniejsza niz koncowa")
    if (date_from and date_from > today) or (date_to and date_to > today):
        raise HTTPException(422, "Nie da sie pobrac danych z przyszlosci")
    # synchronizacje na zadanie robi worker, a ten pobiera dane z Garmina
    # (Apple wysyla je sam z telefonu)
    if _garmin_mode(db) is None:
        raise HTTPException(409, "Najpierw podepnij Garmina w ustawieniach.")

    r = _sync_row(db)
    r.requested_at = utcnow()
    r.requested_from = date_from
    r.requested_to = (date_to or today) if date_from else None
    r.requested_only_missing = only_missing
    r.requested_skip_partial = skip_partial
    db.commit()
    return {"ok": True, "requested_at": r.requested_at.isoformat()}


@router.get("/sync/coverage")
def sync_coverage(days: int = 120, date_from: date | None = None,
                  date_to: date | None = None, db: Session = Depends(get_user_db)):
    """
    Ktore dni maja juz dane w bazie - zeby nie pobierac drugi raz tego samego.
    Metryki: "full", "partial", "stale" (pobrany przed koncem dnia), "none" -
    opis w services/coverage.py. Aktywnosci: liczba wykonanych treningow.
    """
    from datetime import timedelta
    from ..services.coverage import day_state
    end = date_to or local_today()
    start = date_from or end - timedelta(days=days - 1)

    metrics = {m.date: m for m in db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end)
    ).scalars().all()}
    acts: dict = {}
    for w in db.execute(
        select(Workout.date).where(Workout.date >= start, Workout.date <= end,
                                   Workout.planned.is_(False))
    ).scalars().all():
        acts[w] = acts.get(w, 0) + 1

    out = []
    d = start
    while d <= end:
        out.append({"date": d.isoformat(), "metrics": day_state(d, metrics.get(d)),
                    "activities": acts.get(d, 0)})
        d += timedelta(days=1)

    counts = {k: sum(1 for x in out if x["metrics"] == k)
              for k in ("full", "partial", "stale", "none")}
    return {"from": start.isoformat(), "to": end.isoformat(), "days": out, "summary": counts}


@router.get("/sync/gaps")
def sync_gaps(db: Session = Depends(get_user_db)):
    """
    Dni do uzupelnienia od pierwszego dnia w bazie do wczoraj - do przycisku
    "Uzupelnij luki": bez metryk albo pobrane przed koncem dnia. Dni niepelne
    (np. noc bez zegarka) nie sa luka: ponowne pobranie niczego nie doda.
    Dzisiaj sie nie liczy - jest zawsze w toku i pobiera go kazdy przebieg.
    """
    from datetime import timedelta
    from ..services.coverage import day_state
    today = local_today()
    first = db.execute(select(func.min(DailyMetrics.date))).scalar()
    if first is None:
        return {"from": None, "to": today.isoformat(), "days": [], "count": 0}

    have = {m.date: m for m in db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= first)
    ).scalars().all()}
    days = []
    d = first
    while d < today:
        if day_state(d, have.get(d)) in ("none", "stale"):
            days.append(d.isoformat())
        d += timedelta(days=1)
    return {"from": first.isoformat(), "to": today.isoformat(),
            "days": days, "count": len(days)}


@router.get("/sync/log", dependencies=[Depends(require_owner)])
def sync_log(db: Session = Depends(get_user_db)):
    """Log biezacego albo ostatniego przebiegu synchronizacji (tylko administrator)."""
    r = _sync_row(db)
    return {"log": r.last_log or "", "running": r.running_since is not None,
            "run_from": r.run_from.isoformat() if r.run_from else None,
            "run_to": r.run_to.isoformat() if r.run_to else None}


SYNC_LOG_MAX = 60_000   # znakow; trzymamy ogon, pelna historia jest w plikach demona


@router.post("/sync/log")
def sync_log_append(lines: str = Body(..., embed=True), db: Session = Depends(get_user_db)):
    """Demon dosyla tu kolejne linie logu w trakcie przebiegu."""
    r = _sync_row(db)
    r.last_log = ((r.last_log or "") + lines)[-SYNC_LOG_MAX:]
    db.commit()
    return {"ok": True}


@router.post("/sync/report")
def sync_report(status: str, message: str | None = None,
                metrics_days: int | None = None, activities: int | None = None,
                running: bool = False, date_from: date | None = None,
                date_to: date | None = None, job: str = "sync",
                db: Session = Depends(get_user_db)):
    """
    Demon zglasza tu przebieg synchronizacji (job=sync) albo wysylki planu
    na zegarek (job=push). Oba dziela "trwa" i log, ale maja osobne wyniki.
    """
    r = _sync_row(db)
    now = utcnow()

    if running:
        r.running_since = now
        r.run_from, r.run_to = date_from, date_to
        r.last_log = ""
        db.commit()
        return {"ok": True, "running": True}

    if job == "push":
        started = r.running_since
        if r.push_requested_at and (started is None or r.push_requested_at <= started):
            r.push_requested_at = None
        r.running_since = None
        r.last_push_at = now
        r.last_push_status = status
        r.last_push_message = message
        db.commit()
        return {"ok": True}

    # Zgloszenie z przegladarki uznajemy za obsluzone po kazdym zakonczonym
    # przebiegu, takze nieudanym. Wczesniej kasowalo sie tylko przy "ok", wiec
    # gdy Garmin odrzucal logowanie, demon powtarzal sync co minute bez konca.
    # Zgloszenie zlozone juz w trakcie przebiegu zostaje - to nowa prosba.
    started = r.running_since
    if r.requested_at and (started is None or r.requested_at <= started):
        r.requested_at = None
        r.requested_from = r.requested_to = None
        r.requested_only_missing = r.requested_skip_partial = False

    r.running_since = None
    r.last_run_at = now
    r.last_status = status
    r.last_message = message
    if metrics_days is not None:
        r.metrics_days = metrics_days
    if activities is not None:
        r.activities_count = activities
    if status == "ok":
        r.last_ok_at = now
    db.commit()
    return {"ok": True}
