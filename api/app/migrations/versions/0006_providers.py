"""wielu dostawcow danych (Garmin, Apple): polaczenia, zrodlo danych, surowe dane

provider_connections: podpiety dostawca (zastepuje garmin_accounts). Tokeny
Garmina przechodza bez przeszyfrowania - AAD zostaje "garmin-tokens:<konto>"
(crypto.credentials_aad). external_user_id (id konta u dostawcy) kieruje
webhooki do konta.

workouts.source / external_id: skad aktywnosc i jej id u dostawcy, unikalne
w obrebie konta. Aktywnosci z Garmina dostaja source='garmin' i dotychczasowe
garmin_activity_id, reszta (sesje planu) 'arete'.

daily_metrics_by_source: dzien tak, jak podal go kazdy dostawca. daily_metrics
zostaje dniem "rozstrzygnietym" - z glownego zrodla konta - i z niego licza
analityka i silnik decyzji. Miar roznych dostawcow nie mieszamy (HRV: Garmin
RMSSD, Apple SDNN). Dotychczasowe dni pochodza z Garmina.

raw_payloads: surowe, zaszyfrowane odpowiedzi dostawcow - przeliczenie danych
po poprawce w normalizacji bez ponownego pobierania.

Expand/contract: garmin_accounts i workouts.garmin_activity_id zostaja, bo
w czasie wymiany maszyn stare instancje API jeszcze ich uzywaja. Usunie je
nastepna migracja, po wdrozeniu tej wersji wszedzie.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# kolumny wartosci dziennych (models.MetricValues) - jawnie, migracja nie importuje modeli
METRIC_COLUMNS = [
    ("weight_kg", sa.Numeric(5, 2)),
    ("sleep_score", sa.Integer()),
    ("sleep_hours", sa.Numeric(4, 2)),
    ("sleep_deep_min", sa.Integer()),
    ("hrv_overnight_ms", sa.Numeric(6, 2)),
    ("body_battery_morning", sa.Integer()),
    ("body_battery_evening", sa.Integer()),
    ("rhr", sa.Integer()),
    ("stress_avg", sa.Integer()),
    ("calories_burned_active", sa.Integer()),
    ("calories_burned_total", sa.Integer()),
    ("steps", sa.Integer()),
    ("vo2max_running", sa.Numeric(4, 1)),
    ("training_status", sa.String(32)),
    ("training_readiness", sa.Integer()),
    ("acute_load", sa.Numeric(6, 1)),
    ("chronic_load", sa.Numeric(6, 1)),
    ("notes", sa.Text()),
    ("race_pred_5k_s", sa.Integer()),
    ("race_pred_10k_s", sa.Integer()),
    ("race_pred_half_s", sa.Integer()),
    ("race_pred_marathon_s", sa.Integer()),
]


def user_fk():
    return sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                     primary_key=True)


def ts(name, **kw):
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def own_policy(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY {table}_own ON {table}
        USING (user_id = arete_uid()) WITH CHECK (user_id = arete_uid())
    """)


def upgrade() -> None:
    # ---------- polaczenia z dostawcami ----------
    op.create_table(
        "provider_connections",
        user_fk(),
        sa.Column("provider", sa.String(16), primary_key=True),
        sa.Column("mode", sa.String(12), nullable=False),
        sa.Column("external_user_id", sa.String(128)),
        sa.Column("credentials_enc", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False, server_default="linked"),
        ts("linked_at", nullable=False, server_default=sa.func.now()),
        ts("updated_at", nullable=False, server_default=sa.func.now()),
        sa.Column("last_error", sa.Text()),
        sa.CheckConstraint("provider ~ '^[a-z][a-z0-9_]{1,15}$'", name="provider_connections_provider"),
    )
    # jedno konto u dostawcy = jedno konto Arete (inaczej webhook trafilby do dwoch osob)
    op.create_index("provider_connections_external", "provider_connections",
                    ["provider", "external_user_id"], unique=True,
                    postgresql_where=sa.text("external_user_id IS NOT NULL"))
    op.execute("""
        INSERT INTO provider_connections
            (user_id, provider, mode, credentials_enc, status, linked_at, updated_at, last_error)
        SELECT user_id, 'garmin', mode, tokens_enc, status, linked_at, updated_at, last_error
        FROM garmin_accounts
    """)
    own_policy("provider_connections")
    # worker: lista polaczen z danymi dostepowymi - tylko w zakresie 'service'
    op.execute("""
        CREATE POLICY provider_connections_service ON provider_connections
        USING (arete_scope() = 'service') WITH CHECK (arete_scope() = 'service')
    """)

    # ---------- zrodlo aktywnosci ----------
    op.add_column("workouts", sa.Column("source", sa.String(16), nullable=False,
                                        server_default="arete"))
    op.add_column("workouts", sa.Column("external_id", sa.String(128)))
    op.execute("""
        UPDATE workouts SET source = 'garmin', external_id = garmin_activity_id
        WHERE garmin_activity_id IS NOT NULL
    """)
    op.create_unique_constraint("workouts_user_id_source_external_id_key", "workouts",
                                ["user_id", "source", "external_id"])
    # dopasowanie sesji planu trzyma id aktywnosci u dostawcy (Apple: UUID)
    op.alter_column("workouts", "matched_activity_id", type_=sa.String(128))

    # ---------- dzien wg dostawcy ----------
    op.add_column("daily_metrics", sa.Column("source", sa.String(16)))
    op.execute("UPDATE daily_metrics SET source = 'garmin'")

    op.create_table(
        "daily_metrics_by_source",
        user_fk(),
        sa.Column("source", sa.String(16), primary_key=True),
        sa.Column("date", sa.Date(), primary_key=True),
        *[sa.Column(name, type_) for name, type_ in METRIC_COLUMNS],
        ts("fetched_at"),
    )
    cols = ", ".join(name for name, _ in METRIC_COLUMNS)
    op.execute(f"""
        INSERT INTO daily_metrics_by_source (user_id, source, date, {cols}, fetched_at)
        SELECT user_id, 'garmin', date, {cols}, fetched_at FROM daily_metrics
    """)
    own_policy("daily_metrics_by_source")

    # ---------- surowe dane ----------
    op.create_table(
        "raw_payloads",
        user_fk(),
        sa.Column("source", sa.String(16), primary_key=True),
        sa.Column("kind", sa.String(16), primary_key=True),
        sa.Column("external_id", sa.String(128), primary_key=True),
        sa.Column("payload_enc", sa.Text(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        ts("received_at", nullable=False, server_default=sa.func.now()),
    )
    own_policy("raw_payloads")

    # ---------- podglad administratora: Garmin z nowej tabeli ----------
    # ta sama sygnatura co w 0004, wiec uprawnienia (tylko arete_app) zostaja
    op.execute("""
        CREATE OR REPLACE FUNCTION arete_admin_overview()
        RETURNS TABLE (user_id uuid, member_no int, username text, role text, watch text,
                       created_at timestamptz, last_login_at timestamptz, verified boolean,
                       onboarded boolean, garmin_mode text, garmin_status text, garmin_error text,
                       last_run_at timestamptz, last_status text, last_message text,
                       running_since timestamptz, requested_at timestamptz,
                       last_push_at timestamptz, last_push_status text, last_push_message text)
        LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public AS $$
        BEGIN
          IF NOT arete_is_admin() THEN
            RAISE EXCEPTION 'tylko dla administratora' USING ERRCODE = '42501';
          END IF;
          RETURN QUERY
            SELECT u.id, u.member_no, u.username::text, u.role::text, u.watch::text,
                   u.created_at, u.last_login_at, u.email_verified_at IS NOT NULL,
                   u.onboarded_at IS NOT NULL, g.mode::text, g.status::text, g.last_error,
                   s.last_run_at, s.last_status::text, s.last_message,
                   s.running_since, s.requested_at,
                   s.last_push_at, s.last_push_status::text, s.last_push_message
            FROM users u
            LEFT JOIN provider_connections g ON g.user_id = u.id AND g.provider = 'garmin'
            LEFT JOIN sync_state s ON s.user_id = u.id
            WHERE u.role <> 'legacy'
            ORDER BY u.member_no NULLS LAST, u.created_at;
        END $$
    """)


def downgrade() -> None:
    raise NotImplementedError("migracja w jedna strone - przywracaj z kopii bazy")
