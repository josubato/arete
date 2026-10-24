"""publiczne profile, ranking, onboarding (zegarek), tryb Garmina

Nowy model widocznosci:
  - kazdy zalogowany widzi innych i ich aktywnosci w skrocie (sport, data,
    czas, dystans, kalorie) - chyba ze ktos wylaczy users.public_profile,
  - reszta (mapa, tetno, tytul, komentarze, metryki) tylko dla
    zaakceptowanych obserwujacych, wg users.share_metrics.
Polityka RLS przepuszcza wiersz aktywnosci dla obu przypadkow; ktore pola
pokazac, decyduje API (routers/social.py).

Ranking liczy funkcja arete_leaderboard (SECURITY DEFINER) - oddaje tylko
tygodniowe sumy osob z publicznym profilem, nie surowe wiersze.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# aktywnosci "na nogach" do rankingu dystansu (typeKey z Garmina)
FOOT = ["running", "trail_running", "treadmill_running", "track_running", "indoor_running",
        "street_running", "ultra_run", "virtual_run", "obstacle_run", "walking",
        "casual_walking", "speed_walking", "indoor_walking", "hiking", "mountaineering"]


def upgrade() -> None:
    op.add_column("users", sa.Column("public_profile", sa.Boolean(), nullable=False,
                                     server_default="true"))
    op.add_column("users", sa.Column("watch", sa.String(20)))
    op.add_column("users", sa.Column("onboarded_at", sa.DateTime(timezone=True)))
    # konta sprzed tej migracji (Kuba) - onboarding juz za nimi
    op.execute("UPDATE users SET onboarded_at = now(), watch = 'garmin' WHERE role IN ('owner', 'legacy')")

    op.add_column("garmin_accounts", sa.Column("mode", sa.String(12), nullable=False,
                                               server_default="full"))
    op.add_column("garmin_link_requests", sa.Column("mode", sa.String(12), nullable=False,
                                                    server_default="full"))
    op.add_column("garmin_link_requests", sa.Column("sync_days", sa.Integer(), nullable=False,
                                                    server_default="30"))

    op.execute("""
        CREATE FUNCTION arete_is_public(owner uuid) RETURNS boolean
        LANGUAGE sql STABLE AS $$
          SELECT EXISTS (SELECT 1 FROM users u WHERE u.id = owner AND u.public_profile
                         AND u.email_verified_at IS NOT NULL AND u.role <> 'legacy')
        $$
    """)
    op.execute("DROP POLICY workouts_social ON workouts")
    op.execute("""
        CREATE POLICY workouts_social ON workouts FOR SELECT
        USING (arete_scope() = 'social' AND NOT planned AND visibility = 'followers'
               AND (arete_can_view(user_id, 'activities') OR arete_is_public(user_id)))
    """)

    foot = ", ".join(f"'{t}'" for t in FOOT)
    op.execute(f"""
        CREATE FUNCTION arete_leaderboard(d_from date, d_to date)
        RETURNS TABLE (user_id uuid, username text, display_name text,
                       steps bigint, active_kcal bigint, foot_km numeric, foot_count bigint)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
          SELECT u.id, u.username::text, COALESCE(u.display_name, u.username)::text,
                 COALESCE(m.steps, 0), COALESCE(m.kcal, 0),
                 COALESCE(w.km, 0), COALESCE(w.n, 0)
          FROM users u
          LEFT JOIN (SELECT user_id, SUM(steps)::bigint AS steps,
                            SUM(calories_burned_active)::bigint AS kcal
                     FROM daily_metrics WHERE date BETWEEN d_from AND d_to
                     GROUP BY user_id) m ON m.user_id = u.id
          LEFT JOIN (SELECT user_id, SUM(distance_km) AS km, COUNT(*) AS n
                     FROM workouts
                     WHERE date BETWEEN d_from AND d_to AND NOT planned
                       AND visibility = 'followers' AND distance_km IS NOT NULL
                       AND (activity_type IN ({foot}) OR (activity_type IS NULL AND type = 'run'))
                     GROUP BY user_id) w ON w.user_id = u.id
          WHERE u.public_profile AND u.email_verified_at IS NOT NULL AND u.role <> 'legacy'
        $$
    """)


def downgrade() -> None:
    raise NotImplementedError("migracja w jedna strone - przywracaj z kopii bazy")
