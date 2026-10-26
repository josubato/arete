"""
Migracje przy starcie API (jako wlasciciel schematu) i role bazy.

Baza sprzed Alembica (lokalna i Cloud SQL z pierwszego wdrozenia) najpierw
dogania schemat bazowy kolumnami dokladanymi kiedys recznie, dostaje znacznik
0001 i dopiero wtedy idzie dalej. Blokada doradcza Postgresa pilnuje, zeby
dwie instancje API nie migrowaly naraz.
"""
import logging
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from .config import settings
from .db import admin_engine

log = logging.getLogger("arete.migrate")
LOCK_ID = 727001

# kolumny dodawane kiedys przy starcie przez ALTER ... ADD COLUMN IF NOT EXISTS
LEGACY_COLUMNS = [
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

# co czyta Grafana (dashboard zdrowia) - nic poza tym, zadnych kont ani sesji
GRAFANA_TABLES = ["daily_metrics", "workouts"]
# funkcje SECURITY DEFINER bez PUBLIC - tylko dla arete_app (0004 admin, 0005 kalendarz)
APP_FUNCTIONS = ["arete_admin_overview()", "arete_admin_log(uuid)",
                   "arete_feed_user(text)"]   # link kalendarza (0005)


def _literal(value: str) -> str:
    # ALTER ROLE ... PASSWORD nie przyjmuje parametrow - literal escapujemy sami
    return "'" + value.replace("'", "''") + "'"


def _alembic(conn) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "migrations"))
    cfg.attributes["connection"] = conn
    return cfg


def _roles(conn) -> None:
    if settings.app_db_password:
        exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'arete_app'")).scalar()
        if not exists:
            conn.execute(text("CREATE ROLE arete_app LOGIN"))
        conn.execute(text(f"ALTER ROLE arete_app LOGIN PASSWORD {_literal(settings.app_db_password)}"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO arete_app"))
        conn.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO arete_app"))
        conn.execute(text("REVOKE ALL ON alembic_version FROM arete_app"))
        # numer startowy konta (nextval przy potwierdzeniu maila)
        conn.execute(text("GRANT USAGE ON SEQUENCE users_member_no_seq TO arete_app"))
        for fn in APP_FUNCTIONS:
            conn.execute(text(f"GRANT EXECUTE ON FUNCTION {fn} TO arete_app"))

    grafana = os.getenv("GRAFANA_DB_PASSWORD")
    if grafana:
        exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'grafana_ro'")).scalar()
        if not exists:
            conn.execute(text("CREATE ROLE grafana_ro LOGIN"))
        conn.execute(text(f"ALTER ROLE grafana_ro LOGIN PASSWORD {_literal(grafana)}"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO grafana_ro"))
        conn.execute(text("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM grafana_ro"))
        for t in GRAFANA_TABLES:
            conn.execute(text(f"GRANT SELECT ON {t} TO grafana_ro"))


def run() -> None:
    with admin_engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": LOCK_ID})
        conn.commit()
        try:
            cfg = _alembic(conn)
            versioned = conn.execute(text("SELECT to_regclass('alembic_version')")).scalar()
            legacy = conn.execute(text("SELECT to_regclass('daily_metrics')")).scalar()
            if legacy and not versioned:
                log.warning("baza sprzed migracji - doganiam schemat bazowy i oznaczam 0001")
                for table, col, coltype in LEGACY_COLUMNS:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {coltype}"))
                conn.commit()
                command.stamp(cfg, "0001")
                conn.commit()
            command.upgrade(cfg, "head")
            conn.commit()
            _roles(conn)
            conn.commit()
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            conn.commit()
