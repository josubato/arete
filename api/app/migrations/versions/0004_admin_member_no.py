"""numer startowy konta, podglad administratora

users.member_no: kolejny numer konta ("#0007"), nadawany przy potwierdzeniu
maila z sekwencji. nextval() jest atomowe - dwie rejestracje w tej samej
chwili dostana rozne numery. Niepotwierdzone konta numeru nie zabieraja.

arete_admin_overview / arete_admin_log: stan synchronizacji i bledy
wszystkich kont, tylko dla wlasciciela (role = 'owner'). SECURITY DEFINER
omija RLS, wiec funkcja sama sprawdza, kto pyta, i oddaje wybrane kolumny
(bez tokenow Garmina i maili).

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("member_no", sa.Integer(), unique=True))
    op.execute("CREATE SEQUENCE users_member_no_seq OWNED BY users.member_no")
    # istniejace potwierdzone konta wg daty zalozenia (wlasciciel = #1)
    op.execute("""
        UPDATE users u SET member_no = n.no
        FROM (SELECT id, ROW_NUMBER() OVER (ORDER BY role <> 'owner', created_at) AS no
              FROM users WHERE email_verified_at IS NOT NULL AND role <> 'legacy') n
        WHERE u.id = n.id
    """)
    op.execute("SELECT setval('users_member_no_seq', COALESCE((SELECT MAX(member_no) FROM users), 0) + 1, false)")

    op.execute("""
        CREATE FUNCTION arete_is_admin() RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
          SELECT EXISTS (SELECT 1 FROM users WHERE id = arete_uid() AND role = 'owner')
        $$
    """)
    op.execute("""
        CREATE FUNCTION arete_admin_overview()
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
            LEFT JOIN garmin_accounts g ON g.user_id = u.id
            LEFT JOIN sync_state s ON s.user_id = u.id
            WHERE u.role <> 'legacy'
            ORDER BY u.member_no NULLS LAST, u.created_at;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION arete_admin_log(target uuid) RETURNS text
        LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public AS $$
        BEGIN
          IF NOT arete_is_admin() THEN
            RAISE EXCEPTION 'tylko dla administratora' USING ERRCODE = '42501';
          END IF;
          RETURN (SELECT last_log FROM sync_state WHERE user_id = target);
        END $$
    """)
    for fn in ("arete_admin_overview()", "arete_admin_log(uuid)"):
        # wykonac moze tylko arete_app (GRANT w migrate._roles) - i tak sprawdzi role
        op.execute(f"REVOKE EXECUTE ON FUNCTION {fn} FROM PUBLIC")


def downgrade() -> None:
    raise NotImplementedError("migracja w jedna strone - przywracaj z kopii bazy")
