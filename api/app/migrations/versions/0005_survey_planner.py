"""ankieta treningowa, planer dnia, kalendarz do subskrypcji (iOS)

training_survey: odpowiedzi z ankiety na start (waga, cele, dni, czego unikac) -
z nich powstaje koszyk tygodnia i kalorie dla kont bez wlasnego planu.

day_blocks: wlasne bloki w kalendarzu (nazwa, godziny, kolor). Klony jednego
bloku dziela series_id - mozna usunac wszystkie naraz.

calendar_feeds: link do subskrypcji kalendarza (.ics). W bazie tylko SHA-256
tokenu; arete_feed_user (SECURITY DEFINER) zamienia skrot na konto, bo
zapytanie z aplikacji Kalendarz nie ma ciasteczka sesji.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

OWNED = ["training_survey", "day_blocks", "calendar_feeds"]


def user_fk():
    return sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "training_survey",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("weight_kg", sa.Numeric(5, 1)),
        sa.Column("height_cm", sa.Integer()),
        sa.Column("birth_year", sa.Integer()),
        sa.Column("sex", sa.String(8)),                 # m | k | NULL (nie podano)
        sa.Column("goal", sa.String(8), nullable=False),           # gym | run | both
        sa.Column("gym_goal", sa.String(16)),           # strength | muscle | fitness
        sa.Column("run_goal", sa.String(16)),           # general | 5k | 10k | half | marathon
        sa.Column("race_date", sa.Date()),
        sa.Column("body_goal", sa.String(8), nullable=False, server_default="keep"),  # lose | keep | gain
        sa.Column("target_weight_kg", sa.Numeric(5, 1)),
        sa.Column("level", sa.String(12), nullable=False),         # beginner | intermediate | advanced
        sa.Column("sessions_per_week", sa.Integer(), nullable=False),
        sa.Column("days", postgresql.JSONB(), nullable=False, server_default="[]"),   # 0 = pon
        sa.Column("session_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("equipment", sa.String(12), nullable=False, server_default="gym"),  # gym | home | none
        sa.Column("avoid", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("avoid_note", sa.String(300)),
        sa.Column("injuries", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "day_blocks",
        sa.Column("id", sa.UUID(), primary_key=True),
        user_fk(),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_min", sa.Integer(), nullable=False),     # minuty od polnocy
        sa.Column("end_min", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("color", sa.String(12), nullable=False, server_default="accent"),
        sa.Column("series_id", sa.UUID()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("start_min >= 0 AND end_min <= 1440 AND start_min < end_min", name="day_blocks_time"),
    )
    op.create_index("day_blocks_user_date", "day_blocks", ["user_id", "date"])

    op.create_table(
        "calendar_feeds",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_fetch_at", sa.DateTime(timezone=True)),
    )

    for t in OWNED:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {t}_own ON {t}
            USING (user_id = arete_uid()) WITH CHECK (user_id = arete_uid())
        """)

    # token z linku -> konto (tylko gdy link nie zostal odwolany)
    op.execute("""
        CREATE FUNCTION arete_feed_user(h text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
          SELECT f.user_id FROM calendar_feeds f JOIN users u ON u.id = f.user_id
          WHERE f.token_hash = h AND u.role <> 'legacy'
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION arete_feed_user(text) FROM PUBLIC")


def downgrade() -> None:
    raise NotImplementedError("migracja w jedna strone - przywracaj z kopii bazy")
