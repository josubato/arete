"""Modele bazy danych Arete - odwzorowanie sekcji 3 dokumentu technicznego."""
import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text,
    UniqueConstraint, func,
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

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True)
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


class MetricValues:
    """
    Wartosci dzienne - wspolne dla wiersza rozstrzygnietego (DailyMetrics)
    i wierszy od poszczegolnych dostawcow (DailyMetricsBySource).
    """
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
    # prognozy Garmina na dany dzien, w sekundach
    race_pred_5k_s: Mapped[int | None]
    race_pred_10k_s: Mapped[int | None]
    race_pred_half_s: Mapped[int | None]
    race_pred_marathon_s: Mapped[int | None]
    # kiedy demon ostatnio pobral ten dzien od dostawcy - dzien pobrany przed
    # jego koncem (np. rano) ma niepelne kroki, kalorie i Body Battery
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# pola z wartosciami (bez klucza i znacznika pobrania) - kopiowane miedzy tabelami
METRIC_FIELDS = tuple(k for k in MetricValues.__annotations__ if k != "fetched_at")


class DailyMetrics(MetricValues, Base):
    """
    Dzien uzytkownika, z ktorego licza analityka i silnik decyzji. Trafiaja tu
    tylko dane z glownego zrodla konta (services/ingest.py) - miary roznych
    dostawcow nie sa porownywalne (HRV: Garmin RMSSD, Apple SDNN), wiec ich
    nie mieszamy. Wszystko od wszystkich dostawcow lezy w DailyMetricsBySource.
    """
    __tablename__ = "daily_metrics"

    # wlasciciel wiersza (razem z data tworzy klucz). Izolacji miedzy kontami
    # pilnuje tez sam Postgres - row level security z migracji 0002.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    sync_status: Mapped[SyncStatus] = mapped_column(Enum(SyncStatus), default=SyncStatus.ok)
    # dostawca, z ktorego pochodza wartosci (NULL = tylko wpisy reczne, np. waga)
    source: Mapped[str | None] = mapped_column(String(16))


class DailyMetricsBySource(MetricValues, Base):
    """Dzien tak, jak podal go jeden dostawca. Zrodlo prawdy przy zmianie glownego zrodla."""
    __tablename__ = "daily_metrics_by_source"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    source: Mapped[str] = mapped_column(String(16), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)


class Workout(Base):
    __tablename__ = "workouts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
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
    # skad aktywnosc: dostawca (garmin, apple) albo arete (sesje planu) i jej
    # id u dostawcy - para (source, external_id) jest unikalna w obrebie konta
    source: Mapped[str] = mapped_column(String(16), default="arete", server_default="arete")
    external_id: Mapped[str | None] = mapped_column(String(128))
    # dawny klucz aktywnosci z Garmina; zapisywany razem z external_id, dopoki
    # migracja porzadkujaca go nie usunie (stare instancje API szukaja po nim)
    garmin_activity_id: Mapped[str | None] = mapped_column(String(64))
    # sesja planu wyslana na zegarek: id treningu w Garmin Connect i odcisk
    # wyslanej wersji - zmiana daty albo tresci (np. po zlej nocy) = aktualizacja
    pushed_workout_id: Mapped[str | None] = mapped_column(String(64))
    pushed_signature: Mapped[str | None] = mapped_column(String(64))
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # wykonany trening: ktory trening z zegarka byl realizowany (id z Garmin Connect)
    garmin_workout_id: Mapped[str | None] = mapped_column(String(64))
    # sesja planu: dopasowany wykonany trening i co faktycznie zrobiono
    # (strength_a / strength_b) - inne niz w planie = zamiana, sesja niezaliczona
    matched_activity_id: Mapped[str | None] = mapped_column(String(128))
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
    # do feedu: kiedy dokladnie, jaki sport wg Garmina (running, cycling,
    # walking...) i kto widzi aktywnosc (followers = obserwujacy, private = nikt)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activity_type: Mapped[str | None] = mapped_column(String(40))
    visibility: Mapped[str] = mapped_column(String(12), default="followers",
                                            server_default="followers")

    __table_args__ = (UniqueConstraint("user_id", "garmin_activity_id"),
                      UniqueConstraint("user_id", "source", "external_id"))


class TrainingPlan(Base):
    __tablename__ = "training_plans"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    week_start: Mapped[date] = mapped_column(Date)
    week_end: Mapped[date]
    phase: Mapped[TrainingPhase] = mapped_column(Enum(TrainingPhase), default=TrainingPhase.base)
    target_long_run_km: Mapped[float | None] = mapped_column(Numeric(5, 2))
    target_total_km: Mapped[float | None] = mapped_column(Numeric(5, 2))
    target_strength_sessions: Mapped[int] = mapped_column(Integer, default=2)
    target_intensity_min: Mapped[int] = mapped_column(Integer, default=30)
    completion_pct: Mapped[float | None] = mapped_column(Numeric(5, 2))
    notes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (UniqueConstraint("user_id", "week_start"),)


class DailyRecommendation(Base):
    __tablename__ = "daily_recommendations"

    # wlasciciel wiersza (razem z data tworzy klucz). Izolacji miedzy kontami
    # pilnuje tez sam Postgres - row level security z migracji 0002.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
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

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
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

    # wlasciciel wiersza (razem z data tworzy klucz). Izolacji miedzy kontami
    # pilnuje tez sam Postgres - row level security z migracji 0002.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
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

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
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

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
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
    Stan synchronizacji z Garminem. Jeden wiersz na konto.

    Demon dzialajacy na hoście zapisuje tu wynik kazdego przebiegu, a interfejs
    czyta, kiedy ostatnio cos sie pobralo. Pole `requested_at` sluzy do
    wymuszenia synchronizacji z przegladarki: strona je ustawia, demon
    zauwaza przy najblizszym sprawdzeniu i rusza od razu, nie czekajac na
    swoj harmonogram.

    API nigdy nie laczy sie z Garminem - robi to tylko demon (worker).
    """
    __tablename__ = "sync_state"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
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


class GarminLibrary(Base):
    """
    Treningi w bibliotece Garmin Connect - lista ostatnio odczytana przez
    workera i zgloszenia z przegladarki (odswiez, usun zaznaczone). Co
    synchronizacje worker sprzata tez treningi Arete starsze niz tydzien
    (auto_clean). Jeden wiersz na konto.
    """
    __tablename__ = "garmin_library"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    items: Mapped[list] = mapped_column(JSONB, default=list)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delete_ids: Mapped[list] = mapped_column(JSONB, default=list)
    auto_clean: Mapped[bool] = mapped_column(Boolean, default=True)
    last_cleaned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_deleted: Mapped[int | None]
    last_message: Mapped[str | None] = mapped_column(Text)


# ---------- konta ----------

class User(Base):
    """
    Konto. Mail jest zaszyfrowany (AES-256-GCM, app/crypto.py); do wyszukiwania
    i pilnowania unikalnosci sluzy jego HMAC (email_hash), wiec zrzut bazy nie
    zdradza adresow. Z hasla zostaje tylko skrot Argon2id.

    role: owner (Kuba - plan), user, legacy (tymczasowy wlasciciel
    danych sprzed kont, przepinany na prawdziwe konto przez `python -m app.cli`).
    """
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(24), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(60))
    email_enc: Mapped[str] = mapped_column(Text)
    email_hash: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16), default="user", server_default="user")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # co widza obserwujacy: activities, hrv, sleep, rhr, weight, body_battery, steps, vo2max
    share_metrics: Mapped[list] = mapped_column(JSONB, default=lambda: ["activities"],
                                                server_default='["activities"]')
    # na trasach pokazywanych innym ucinamy poczatek i koniec (adres domu)
    hide_route_ends: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # widoczny dla wszystkich: aktywnosci w skrocie (sport, czas, dystans,
    # kalorie) i miejsce w rankingu; szczegoly tylko dla obserwujacych
    public_profile: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    watch: Mapped[str | None] = mapped_column(String(20))     # garmin, apple, polar...
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # numer startowy ("#0007") - kolejnosc potwierdzenia maila, z sekwencji (migracja 0004)
    member_no: Mapped[int | None] = mapped_column(Integer, unique=True)


class AuthSession(Base):
    """Sesja logowania. W ciasteczku jest losowy token, w bazie tylko jego SHA-256."""
    __tablename__ = "sessions"

    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(200))


class AuthToken(Base):
    """Jednorazowy link z maila: potwierdzenie adresu (verify) albo nowe haslo (reset)."""
    __tablename__ = "auth_tokens"

    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Invite(Base):
    """Kody zaproszen (nieuzywane od otwarcia rejestracji, tabela zostaje w schemacie)."""
    __tablename__ = "invites"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str | None] = mapped_column(String(60))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    uses: Mapped[int] = mapped_column(Integer, default=0)


class Throttle(Base):
    """Licznik prob (logowanie, rejestracja, maile) w oknie czasowym."""
    __tablename__ = "throttle"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProviderConnection(Base):
    """
    Podpiety dostawca danych (garmin, apple). Dane dostepowe (tokeny, klucz
    API) zaszyfrowane kluczem aplikacji i zwiazane z kontem i dostawca
    (AAD - crypto.credentials_aad). Hasel do kont dostawcow nie trzymamy.

    mode - sposob polaczenia, zalezny od dostawcy:
      garmin: full (tokeny sesji Garmin Connect, wysylka na zegarek),
              personal (klucz Personal API, tylko odczyt)
      apple:  device (aplikacja iOS wysyla dane z HealthKit; bez danych dostepowych)
    external_user_id - id konta u dostawcy; po nim webhooki trafiaja do konta.
    """
    __tablename__ = "provider_connections"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(16), primary_key=True)
    mode: Mapped[str] = mapped_column(String(12))
    external_user_id: Mapped[str | None] = mapped_column(String(128))
    credentials_enc: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="linked")   # linked | error
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_error: Mapped[str | None] = mapped_column(Text)


class RawPayload(Base):
    """
    Surowa odpowiedz dostawcy (aktywnosc, dzien), zaszyfrowana. Pozwala
    przeliczyc dane po poprawce w normalizacji bez ponownego pobierania.
    Jedna, najnowsza wersja na obiekt; digest (HMAC) pomija zapis bez zmian.
    """
    __tablename__ = "raw_payloads"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    source: Mapped[str] = mapped_column(String(16), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)      # activity | daily
    external_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload_enc: Mapped[str] = mapped_column(Text)
    digest: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GarminLinkRequest(Base):
    """
    Podpinanie Garmina w toku. Login i haslo leza tu zaszyfrowane tylko do
    chwili, gdy worker je odbierze (kasuje je od razu), a zgloszenie wygasa
    po 15 minutach. Kod MFA z maila od Garmina idzie ta sama droga.
    state: pending -> working -> (mfa -> working) -> linked | failed
    """
    __tablename__ = "garmin_link_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    creds_enc: Mapped[str | None] = mapped_column(Text)
    mfa_code_enc: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16), default="pending")
    mode: Mapped[str] = mapped_column(String(12), default="full", server_default="full")
    sync_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- spolecznosc ----------

class Follow(Base):
    """Obserwowanie. To dane zdrowotne, wiec kazda prosba wymaga akceptacji."""
    __tablename__ = "follows"

    follower_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    followee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending")   # pending | accepted
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Kudos(Base):
    __tablename__ = "kudos"

    workout_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workout_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActivityRoute(Base):
    """Trasa z GPS uproszczona do kilkuset punktow: [[lat, lon], ...]."""
    __tablename__ = "activity_routes"

    workout_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workouts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    points: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingSurvey(Base):
    """Ankieta na start: z niej koszyk tygodnia i kalorie dla kont bez wlasnego planu."""
    __tablename__ = "training_survey"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    weight_kg: Mapped[float | None] = mapped_column(Numeric(5, 1))
    height_cm: Mapped[int | None]
    birth_year: Mapped[int | None]
    sex: Mapped[str | None] = mapped_column(String(8))
    goal: Mapped[str] = mapped_column(String(8))
    gym_goal: Mapped[str | None] = mapped_column(String(16))
    run_goal: Mapped[str | None] = mapped_column(String(16))
    race_date: Mapped[date | None]
    body_goal: Mapped[str] = mapped_column(String(8), default="keep")
    target_weight_kg: Mapped[float | None] = mapped_column(Numeric(5, 1))
    level: Mapped[str] = mapped_column(String(12))
    sessions_per_week: Mapped[int]
    days: Mapped[list] = mapped_column(JSONB, default=list)
    session_minutes: Mapped[int] = mapped_column(Integer, default=60)
    equipment: Mapped[str] = mapped_column(String(12), default="gym")
    avoid: Mapped[list] = mapped_column(JSONB, default=list)
    avoid_note: Mapped[str | None] = mapped_column(String(300))
    injuries: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DayBlock(Base):
    """Wlasny blok w planerze dnia ("Nauka 16:00-18:00"). Klony dziela series_id."""
    __tablename__ = "day_blocks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    start_min: Mapped[int]
    end_min: Mapped[int]
    title: Mapped[str] = mapped_column(String(60))
    color: Mapped[str] = mapped_column(String(12), default="accent")
    series_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarFeed(Base):
    """Link do subskrypcji kalendarza (.ics) - w bazie tylko SHA-256 tokenu."""
    __tablename__ = "calendar_feeds"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_fetch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
