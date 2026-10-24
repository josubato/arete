from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401 - rejestracja modeli
from .db import Base, engine
from .routers.core import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # MVP: create_all na starcie. Przejscie na Alembic w tygodniu 2,
    # zanim pojawia sie realne dane, ktorych nie chcemy tracic.
    Base.metadata.create_all(bind=engine)

    # create_all nie dodaje kolumn do tabel, ktore juz istnieja - dokladamy je
    # recznie. Postgres wspiera ADD COLUMN IF NOT EXISTS, wiec jest idempotentne.
    from sqlalchemy import text
    new_columns = [
        ("workouts", "cadence_spm", "NUMERIC(5,1)"),
        ("workouts", "ground_contact_ms", "NUMERIC(5,1)"),
        ("workouts", "vertical_oscillation_cm", "NUMERIC(4,2)"),
        ("workouts", "vertical_ratio_pct", "NUMERIC(4,2)"),
        ("workouts", "stride_length_m", "NUMERIC(4,2)"),
        ("workouts", "elevation_gain_m", "INTEGER"),
        ("workouts", "aerobic_te", "NUMERIC(3,1)"),
        ("workouts", "anaerobic_te", "NUMERIC(3,1)"),
        ("daily_metrics", "race_pred_5k_s", "INTEGER"),
        ("daily_metrics", "race_pred_10k_s", "INTEGER"),
        ("daily_metrics", "race_pred_half_s", "INTEGER"),
        ("daily_metrics", "race_pred_marathon_s", "INTEGER"),
        ("body_measurements", "neck_cm", "NUMERIC(5,1)"),
        ("body_measurements", "belly_cm", "NUMERIC(5,1)"),
        ("body_measurements", "calf_cm", "NUMERIC(5,1)"),
        ("body_measurements", "notes", "TEXT"),
        ("sync_state", "requested_from", "DATE"),
        ("sync_state", "requested_to", "DATE"),
        ("sync_state", "requested_only_missing", "BOOLEAN DEFAULT FALSE"),
        ("sync_state", "requested_skip_partial", "BOOLEAN DEFAULT FALSE"),
        ("sync_state", "run_from", "DATE"),
        ("sync_state", "run_to", "DATE"),
        ("sync_state", "last_log", "TEXT"),
        ("sync_state", "push_requested_at", "TIMESTAMPTZ"),
        ("sync_state", "push_days", "INTEGER"),
        ("sync_state", "last_push_at", "TIMESTAMPTZ"),
        ("sync_state", "last_push_status", "VARCHAR(16)"),
        ("sync_state", "last_push_message", "TEXT"),
        ("workouts", "pushed_workout_id", "VARCHAR(64)"),
        ("workouts", "pushed_signature", "VARCHAR(64)"),
        ("workouts", "pushed_at", "TIMESTAMPTZ"),
        ("workouts", "garmin_workout_id", "VARCHAR(64)"),
        ("workouts", "matched_activity_id", "VARCHAR(64)"),
        ("workouts", "done_kind", "VARCHAR(16)"),
        ("daily_metrics", "fetched_at", "TIMESTAMPTZ"),
    ]
    with engine.begin() as conn:
        for table, col, coltype in new_columns:
            conn.execute(text(
                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {coltype}"
            ))
    _grafana_readonly_role()
    yield


def _grafana_readonly_role() -> None:
    """
    Rola tylko do odczytu dla Grafany (dashboard zdrowia czyta Postgresa wprost).
    Tworzona, gdy jest GRAFANA_DB_PASSWORD. Idempotentne - przy kazdym starcie
    tylko odswieza haslo i uprawnienia, takze do tabel dodanych pozniej.
    """
    import os

    from sqlalchemy import text

    password = os.getenv("GRAFANA_DB_PASSWORD")
    if not password:
        return
    # ALTER ROLE ... PASSWORD nie przyjmuje parametrow - literal escapujemy sami
    literal = "'" + password.replace("'", "''") + "'"
    with engine.begin() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'grafana_ro'")).scalar()
        if not exists:
            conn.execute(text("CREATE ROLE grafana_ro LOGIN"))
        conn.execute(text(f"ALTER ROLE grafana_ro PASSWORD {literal}"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO grafana_ro"))
        conn.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO grafana_ro"))


app = FastAPI(title="Arete API", version="0.1.0", lifespan=lifespan)

# Dopuszczamy localhost oraz adresy z sieci lokalnej (RFC 1918), zeby dalo sie
# wejsc z telefonu w tej samej sieci WiFi. Zakresy publiczne nie sa wpuszczane -
# gdyby apka miala kiedys stac w internecie, trzeba tu dopisac konkretna domene
# i dolozyc uwierzytelnianie, ktorego na razie nie ma.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=(
        r"^https?://("
        r"localhost|127\.0\.0\.1|"
        r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"192\.168\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
        r")(:\d+)?$"
    ),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")

# GET /metrics - ruch HTTP i stan synchronizacji dla Prometheusa
from .observability import setup as setup_metrics  # noqa: E402

setup_metrics(app)
