"""konta uzytkownikow, izolacja danych (row level security), znajomi, trasy

Kazda tabela z danymi dostaje user_id. Dane sprzed tej migracji trafiaja na
tymczasowe konto `_legacy` - po rejestracji Kuba przepina je na siebie:
    python -m app.cli adopt-legacy <username>

Izolacji pilnuje sam Postgres: aplikacja laczy sie jako arete_app (bez
BYPASSRLS), a kazda transakcja ustawia arete.user_id (app/db.py). Zapytanie,
ktore zapomni o filtrze, i tak zobaczy tylko wiersze zalogowanej osoby.
Bez ustawionego arete.user_id nie widac niczego.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

LEGACY_ID = "00000000-0000-4000-8000-000000000001"

# tabele z danymi jednej osoby
OWNED = ["user_profile", "daily_metrics", "workouts", "training_plans",
         "daily_recommendations", "nutrition_log", "shift_schedule",
         "body_measurements", "custom_workouts", "sync_state"]
# z nowych tabel
OWNED_NEW = ["activity_routes", "garmin_accounts", "garmin_link_requests"]


def ts(name, **kw):
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def uid_fk(name="user_id", **kw):
    return sa.Column(name, sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                     nullable=False, **kw)


def upgrade() -> None:
    # ---------- kontekst zapytania ----------
    op.execute("""
        CREATE FUNCTION arete_uid() RETURNS uuid LANGUAGE sql STABLE AS
        $$ SELECT NULLIF(current_setting('arete.user_id', true), '')::uuid $$
    """)
    op.execute("""
        CREATE FUNCTION arete_scope() RETURNS text LANGUAGE sql STABLE AS
        $$ SELECT COALESCE(current_setting('arete.scope', true), '') $$
    """)

    # ---------- konta ----------
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("username", sa.String(24), nullable=False, unique=True),
        sa.Column("display_name", sa.String(60)),
        sa.Column("email_enc", sa.Text(), nullable=False),
        sa.Column("email_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text()),
        sa.Column("role", sa.String(16), nullable=False, server_default="user"),
        ts("email_verified_at"),
        ts("created_at", nullable=False, server_default=sa.func.now()),
        ts("last_login_at"),
        sa.Column("share_metrics", postgresql.JSONB(), nullable=False,
                  server_default='["activities"]'),
        sa.Column("hide_route_ends", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.create_table(
        "sessions",
        sa.Column("id_hash", sa.String(64), primary_key=True),
        uid_fk(index=True),
        ts("created_at", nullable=False, server_default=sa.func.now()),
        ts("last_seen_at", nullable=False, server_default=sa.func.now()),
        ts("expires_at", nullable=False),
        sa.Column("ip", sa.String(64)),
        sa.Column("user_agent", sa.String(200)),
    )
    op.create_table(
        "auth_tokens",
        sa.Column("id_hash", sa.String(64), primary_key=True),
        uid_fk(index=True),
        sa.Column("purpose", sa.String(16), nullable=False),
        ts("created_at", nullable=False, server_default=sa.func.now()),
        ts("expires_at", nullable=False),
        ts("used_at"),
    )
    op.create_table(
        "invites",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("label", sa.String(60)),
        uid_fk("created_by"),
        ts("created_at", nullable=False, server_default=sa.func.now()),
        ts("expires_at", nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=False),
        sa.Column("uses", sa.Integer(), nullable=False),
    )
    op.create_table(
        "throttle",
        sa.Column("key", sa.String(200), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        ts("window_start", nullable=False),
    )
    op.create_table(
        "garmin_accounts",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("tokens_enc", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        ts("linked_at", nullable=False, server_default=sa.func.now()),
        ts("updated_at", nullable=False, server_default=sa.func.now()),
        sa.Column("last_error", sa.Text()),
    )
    op.create_table(
        "garmin_link_requests",
        sa.Column("id", sa.UUID(), primary_key=True),
        uid_fk(index=True),
        sa.Column("creds_enc", sa.Text()),
        sa.Column("mfa_code_enc", sa.Text()),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("message", sa.Text()),
        ts("created_at", nullable=False, server_default=sa.func.now()),
        ts("updated_at", nullable=False, server_default=sa.func.now()),
    )

    # konto-schowek na dane sprzed kont; bez hasla, wiec nie da sie na nie zalogowac
    op.execute(f"""
        INSERT INTO users (id, username, email_enc, email_hash, role)
        VALUES ('{LEGACY_ID}', '_legacy', '', 'legacy', 'legacy')
    """)

    # ---------- user_id w istniejacych tabelach ----------
    for t in OWNED:
        op.add_column(t, sa.Column("user_id", sa.UUID(), nullable=True))
        op.execute(f"UPDATE {t} SET user_id = '{LEGACY_ID}'")
        op.alter_column(t, "user_id", nullable=False)
        op.create_foreign_key(f"{t}_user_id_fkey", t, "users", ["user_id"], ["id"],
                              ondelete="CASCADE")

    # klucze: (konto, dzien) zamiast samego dnia
    for t in ["daily_metrics", "daily_recommendations", "shift_schedule"]:
        op.drop_constraint(f"{t}_pkey", t, type_="primary")
        op.create_primary_key(f"{t}_pkey", t, ["user_id", "date"])
    op.drop_constraint("sync_state_pkey", "sync_state", type_="primary")
    op.drop_column("sync_state", "id")
    op.create_primary_key("sync_state_pkey", "sync_state", ["user_id"])

    op.create_unique_constraint("user_profile_user_id_key", "user_profile", ["user_id"])
    op.drop_constraint("training_plans_week_start_key", "training_plans", type_="unique")
    op.create_unique_constraint("training_plans_user_id_week_start_key", "training_plans",
                                ["user_id", "week_start"])
    op.drop_constraint("workouts_garmin_activity_id_key", "workouts", type_="unique")
    op.create_unique_constraint("workouts_user_id_garmin_activity_id_key", "workouts",
                                ["user_id", "garmin_activity_id"])
    for t in ["workouts", "training_plans", "nutrition_log", "body_measurements",
              "custom_workouts"]:
        op.create_index(f"ix_{t}_user_id", t, ["user_id"])

    op.add_column("workouts", ts("start_time"))
    op.add_column("workouts", sa.Column("activity_type", sa.String(40)))
    op.add_column("workouts", sa.Column("visibility", sa.String(12), nullable=False,
                                        server_default="followers"))

    # ---------- spolecznosc ----------
    op.create_table(
        "follows",
        sa.Column("follower_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("followee_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True, index=True),
        sa.Column("status", sa.String(12), nullable=False),
        ts("created_at", nullable=False, server_default=sa.func.now()),
        ts("accepted_at"),
    )
    op.create_table(
        "kudos",
        sa.Column("workout_id", sa.UUID(), sa.ForeignKey("workouts.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        ts("created_at", nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "comments",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("workout_id", sa.UUID(), sa.ForeignKey("workouts.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        uid_fk(),
        sa.Column("body", sa.String(500), nullable=False),
        ts("created_at", nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "activity_routes",
        sa.Column("workout_id", sa.UUID(), sa.ForeignKey("workouts.id", ondelete="CASCADE"),
                  primary_key=True),
        uid_fk(index=True),
        sa.Column("points", postgresql.JSONB(), nullable=False),
        ts("created_at", nullable=False, server_default=sa.func.now()),
    )

    # ---------- row level security ----------
    # czy zalogowana osoba moze ogladac dane wlasciciela `owner`
    # (what = co konkretnie, wg users.share_metrics; NULL = cokolwiek)
    op.execute("""
        CREATE FUNCTION arete_can_view(owner uuid, what text) RETURNS boolean
        LANGUAGE sql STABLE AS $$
          SELECT owner = arete_uid() OR (
            EXISTS (SELECT 1 FROM follows f
                    WHERE f.follower_id = arete_uid() AND f.followee_id = owner
                      AND f.status = 'accepted')
            AND (what IS NULL OR EXISTS (SELECT 1 FROM users u
                                         WHERE u.id = owner AND u.share_metrics ? what)))
        $$
    """)
    # dashboard zdrowia w Grafanie pokazuje dane Kuby (wlasciciela)
    op.execute("""
        CREATE FUNCTION arete_owner_id() RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
          SELECT id FROM users WHERE role IN ('owner', 'legacy')
          ORDER BY role = 'owner' DESC, created_at LIMIT 1
        $$
    """)

    for t in OWNED + OWNED_NEW:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {t}_own ON {t}
            USING (user_id = arete_uid()) WITH CHECK (user_id = arete_uid())
        """)

    # worker: lista podpietych Garminow i zgloszen - tylko w zakresie 'service'
    for t in ["garmin_accounts", "garmin_link_requests"]:
        op.execute(f"""
            CREATE POLICY {t}_service ON {t}
            USING (arete_scope() = 'service') WITH CHECK (arete_scope() = 'service')
        """)

    # feed i profile znajomych - odczyt tylko w zakresie 'social', ktory
    # wlaczaja wylacznie endpointy spolecznosci (zwykle widoki zostaja prywatne)
    op.execute("""
        CREATE POLICY workouts_social ON workouts FOR SELECT
        USING (arete_scope() = 'social' AND NOT planned AND visibility = 'followers'
               AND arete_can_view(user_id, 'activities'))
    """)
    op.execute("""
        CREATE POLICY activity_routes_social ON activity_routes FOR SELECT
        USING (arete_scope() = 'social' AND arete_can_view(user_id, 'activities')
               AND EXISTS (SELECT 1 FROM workouts w WHERE w.id = workout_id))
    """)
    op.execute("""
        CREATE POLICY daily_metrics_social ON daily_metrics FOR SELECT
        USING (arete_scope() = 'social' AND arete_can_view(user_id, NULL))
    """)

    # rola Grafany (haslo i LOGIN ustawia API przy starcie) widzi tylko wlasciciela
    op.execute("""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_ro') THEN
            CREATE ROLE grafana_ro NOLOGIN;
          END IF;
        END $$
    """)
    for t in ["daily_metrics", "workouts"]:
        op.execute(f"""
            CREATE POLICY {t}_grafana ON {t} FOR SELECT TO grafana_ro
            USING (user_id = arete_owner_id())
        """)


def downgrade() -> None:
    raise NotImplementedError("migracja w jedna strone - przywracaj z kopii bazy")
