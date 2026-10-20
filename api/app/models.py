"""Modele bazy danych Arete - odwzorowanie sekcji 3 dokumentu technicznego."""
import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


# ---------- enums ----------

class WorkoutType(str, enum.Enum):
    run = "run"
    strength = "strength"
    mobility = "mobility"
    other = "other"


class TrainingPhase(str, enum.Enum):
    base = "base"
    build = "build"
    peak = "peak"
    taper = "taper"
    recovery = "recovery"


class MealType(str, enum.Enum):
    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"
    snack = "snack"


class NutritionSource(str, enum.Enum):
    manual = "manual"
    fitatu = "fitatu"
    photo_claude = "photo_claude"
    barcode = "barcode"


class ShiftType(str, enum.Enum):
    morning = "morning"        # rannowka 6-14
    afternoon = "afternoon"    # popoludniowka 14-22
    night = "night"            # nocka 22-6
    day_off = "day_off"
    vacation = "vacation"


class SyncStatus(str, enum.Enum):
    ok = "ok"
    partial = "partial"
    failed = "failed"


# ---------- tabele ----------

class UserProfile(Base):
    __tablename__ = "user_profile"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    birth_date: Mapped[date | None]
    height_cm: Mapped[int | None]
    hr_max: Mapped[int] = mapped_column(Integer, default=196)
    hr_rest: Mapped[int] = mapped_column(Integer, default=50)
    goal_weight_kg: Mapped[float | None] = mapped_column(Numeric(5, 2))
    weekly_loss_target_kg: Mapped[float] = mapped_column(Numeric(4, 2), default=0.6)
    target_protein_g_per_kg: Mapped[float] = mapped_column(Numeric(3, 1), default=2.1)
    race_date: Mapped[date | None]
    race_distance_km: Mapped[float] = mapped_column(Numeric(5, 2), default=21.1)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Warsaw")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailyMetrics(Base):
    __tablename__ = "daily_metrics"

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    weight_kg: Mapped[float | None] = mapped_column(Numeric(5, 2))
    sleep_score: Mapped[int | None]
    sleep_hours: Mapped[float | None] = mapped_column(Numeric(4, 2))
    sleep_deep_min: Mapped[int | None]
    hrv_overnight_ms: Mapped[float | None] = mapped_column(Numeric(6, 2))
    body_battery_morning: Mapped[int | None]
    body_battery_evening: Mapped[int | None]
    rhr: Mapped[int | None]
    stress_avg: Mapped[int | None]
    calories_burned_active: Mapped[int | None]
    calories_burned_total: Mapped[int | None]
    steps: Mapped[int | None]
    vo2max_running: Mapped[float | None] = mapped_column(Numeric(4, 1))
    training_status: Mapped[str | None] = mapped_column(String(32))
    training_readiness: Mapped[int | None]
    acute_load: Mapped[float | None] = mapped_column(Numeric(6, 1))
    chronic_load: Mapped[float | None] = mapped_column(Numeric(6, 1))
    notes: Mapped[str | None] = mapped_column(Text)
    sync_status: Mapped[SyncStatus] = mapped_column(Enum(SyncStatus), default=SyncStatus.ok)
    # prognozy Garmina na dany dzien, w sekundach
    race_pred_5k_s: Mapped[int | None]
    race_pred_10k_s: Mapped[int | None]
    race_pred_half_s: Mapped[int | None]
    race_pred_marathon_s: Mapped[int | None]
    # kiedy demon ostatnio pobral ten dzien z Garmina - dzien pobrany przed
    # jego koncem (np. rano) ma niepelne kroki, kalorie i Body Battery
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Workout(Base):
    __tablename__ = "workouts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date: Mapped[date] = mapped_column(Date, index=True)
    type: Mapped[WorkoutType] = mapped_column(Enum(WorkoutType))
    planned: Mapped[bool] = mapped_column(Boolean, default=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str | None] = mapped_column(String(200))
    duration_min: Mapped[int | None]
    distance_km: Mapped[float | None] = mapped_column(Numeric(6, 2))
    avg_hr: Mapped[int | None]
    max_hr: Mapped[int | None]
    avg_pace_min_per_km: Mapped[float | None] = mapped_column(Numeric(4, 2))
    calories: Mapped[int | None]
    tss: Mapped[float | None] = mapped_column(Numeric(6, 1))
    zone_distribution: Mapped[dict | None] = mapped_column(JSONB)
    exercises: Mapped[list | None] = mapped_column(JSONB)
    rpe: Mapped[int | None]
    notes: Mapped[str | None] = mapped_column(Text)
    garmin_activity_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    # sesja planu wyslana na zegarek: id treningu w Garmin Connect i odcisk
    # wyslanej wersji - zmiana daty albo tresci (np. po zlej nocy) = aktualizacja
    pushed_workout_id: Mapped[str | None] = mapped_column(String(64))
    pushed_signature: Mapped[str | None] = mapped_column(String(64))
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # wykonany trening: ktory trening z zegarka byl realizowany (id z Garmin Connect)
    garmin_workout_id: Mapped[str | None] = mapped_column(String(64))
    # sesja planu: dopasowany wykonany trening i co faktycznie zrobiono
    # (strength_a / strength_b) - inne niz w planie = zamiana, sesja niezaliczona
    matched_activity_id: Mapped[str | None] = mapped_column(String(64))
    done_kind: Mapped[str | None] = mapped_column(String(16))
    # forma biegowa - z czujnika w zegarku
    cadence_spm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    ground_contact_ms: Mapped[float | None] = mapped_column(Numeric(5, 1))
    vertical_oscillation_cm: Mapped[float | None] = mapped_column(Numeric(4, 2))
    vertical_ratio_pct: Mapped[float | None] = mapped_column(Numeric(4, 2))
    stride_length_m: Mapped[float | None] = mapped_column(Numeric(4, 2))
    elevation_gain_m: Mapped[int | None]
    aerobic_te: Mapped[float | None] = mapped_column(Numeric(3, 1))
    anaerobic_te: Mapped[float | None] = mapped_column(Numeric(3, 1))


class TrainingPlan(Base):
    __tablename__ = "training_plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    week_start: Mapped[date] = mapped_column(Date, unique=True)
    week_end: Mapped[date]
    phase: Mapped[TrainingPhase] = mapped_column(Enum(TrainingPhase), default=TrainingPhase.base)
    target_long_run_km: Mapped[float | None] = mapped_column(Numeric(5, 2))
    target_total_km: Mapped[float | None] = mapped_column(Numeric(5, 2))
    target_strength_sessions: Mapped[int] = mapped_column(Integer, default=2)
    target_intensity_min: Mapped[int] = mapped_column(Integer, default=30)
    completion_pct: Mapped[float | None] = mapped_column(Numeric(5, 2))
    notes: Mapped[str | None] = mapped_column(Text)


class DailyRecommendation(Base):
    __tablename__ = "daily_recommendations"

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    recommended_workout_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workouts.id"))
    fallback_workout_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workouts.id"))
    rest_day: Mapped[bool] = mapped_column(Boolean, default=False)
    workout_label: Mapped[str | None] = mapped_column(String(200))
    reasoning: Mapped[str | None] = mapped_column(Text)
    red_flags: Mapped[list | None] = mapped_column(JSONB)
    target_calories: Mapped[int | None]
    target_protein_g: Mapped[int | None]
    target_carbs_g: Mapped[int | None]
    target_fat_g: Mapped[int | None]
    sleep_advice: Mapped[str | None] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    accepted_by_user: Mapped[bool | None]


class NutritionLog(Base):
    __tablename__ = "nutrition_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date: Mapped[date] = mapped_column(Date, index=True)
    meal_type: Mapped[MealType] = mapped_column(Enum(MealType))
    source: Mapped[NutritionSource] = mapped_column(Enum(NutritionSource), default=NutritionSource.manual)
    foods: Mapped[list | None] = mapped_column(JSONB)
    total_kcal: Mapped[int | None]
    total_protein_g: Mapped[float | None] = mapped_column(Numeric(6, 1))
    total_carbs_g: Mapped[float | None] = mapped_column(Numeric(6, 1))
    total_fat_g: Mapped[float | None] = mapped_column(Numeric(6, 1))
    photo_url: Mapped[str | None] = mapped_column(String(500))


class ShiftSchedule(Base):
    __tablename__ = "shift_schedule"

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    shift_type: Mapped[ShiftType] = mapped_column(Enum(ShiftType))
    custom_note: Mapped[str | None] = mapped_column(String(300))


class BodyMeasurement(Base):
    """
    Pomiary ciala wpisywane recznie (strona /pomiary). Jeden wpis na dzien -
    API nadpisuje wpis z ta sama data. Obwody w cm, mierzone zawsze po tej
    samej (prawej) stronie.
    """
    __tablename__ = "body_measurements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    date: Mapped[date] = mapped_column(Date, index=True)
    weight_kg: Mapped[float | None] = mapped_column(Numeric(5, 2))
    neck_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    chest_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    arm_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    waist_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))    # talia, najwezsze miejsce
    belly_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))    # brzuch na wysokosci pepka
    hip_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    thigh_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    calf_cm: Mapped[float | None] = mapped_column(Numeric(5, 1))
    body_fat_pct: Mapped[float | None] = mapped_column(Numeric(4, 1))   # z wagi, jesli mierzy
    notes: Mapped[str | None] = mapped_column(Text)
    photo_front_url: Mapped[str | None] = mapped_column(String(500))
    photo_side_url: Mapped[str | None] = mapped_column(String(500))
    photo_back_url: Mapped[str | None] = mapped_column(String(500))



class CustomWorkout(Base):
    """
    Trening ulozony w aplikacji. Trzymany osobno od Workout, bo to szablon
    do wyslania na zegarek, a nie zapis wykonanej ani zaplanowanej sesji.
    """
    __tablename__ = "custom_workouts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    sex: Mapped[str] = mapped_column(String(8), default="male")   # do podgladu sylwetki
    exercises: Mapped[list] = mapped_column(JSONB)                # [{name, sets, reps, rest, weight}]
    notes: Mapped[str | None] = mapped_column(Text)
    scheduled_for: Mapped[date | None]
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    garmin_workout_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())



class SyncState(Base):
    """
    Stan synchronizacji z Garminem. Jeden wiersz o staly identyfikatorze.

    Demon dzialajacy na hoście zapisuje tu wynik kazdego przebiegu, a interfejs
    czyta, kiedy ostatnio cos sie pobralo. Pole `requested_at` sluzy do
    wymuszenia synchronizacji z przegladarki: strona je ustawia, demon
    zauwaza przy najblizszym sprawdzeniu i rusza od razu, nie czekajac na
    swoj harmonogram.

    Dane logowania do Garmina zostaja po stronie demona - API ich nie zna.
    """
    __tablename__ = "sync_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(String(16))     # ok | partial | failed
    last_message: Mapped[str | None] = mapped_column(Text)
    metrics_days: Mapped[int | None]
    activities_count: Mapped[int | None]
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    running_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # zakres wybrany w przegladarce; puste = domyslne ostatnie dni
    requested_from: Mapped[date | None] = mapped_column(Date)
    requested_to: Mapped[date | None] = mapped_column(Date)
    requested_only_missing: Mapped[bool] = mapped_column(Boolean, default=False)
    requested_skip_partial: Mapped[bool] = mapped_column(Boolean, default=False)
    # zakres biezacego / ostatniego przebiegu i jego log (ogon, do podgladu w UI)
    run_from: Mapped[date | None] = mapped_column(Date)
    run_to: Mapped[date | None] = mapped_column(Date)
    last_log: Mapped[str | None] = mapped_column(Text)
    # wysylka planu na zegarek (osobne zgloszenie od synchronizacji danych)
    push_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    push_days: Mapped[int | None]
    last_push_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_push_status: Mapped[str | None] = mapped_column(String(16))
    last_push_message: Mapped[str | None] = mapped_column(Text)
