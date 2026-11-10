"""biblioteka treningow w Garmin Connect

garmin_library: ostatnia lista treningow z konta Garmin (odczyt workera),
zgloszenia z przegladarki (odswiez, usun zaznaczone) i ustawienie
automatycznego sprzatania treningow Arete starszych niz tydzien.
API nigdy nie laczy sie z Garminem - liste pobiera i usuwa worker.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "garmin_library",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        # [{id, name, sport, created, updated}] - tylko to, co potrzebne do listy
        sa.Column("items", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("fetched_at", sa.DateTime(timezone=True)),
        sa.Column("refresh_requested_at", sa.DateTime(timezone=True)),
        # id treningow zaznaczonych do usuniecia, czekaja na workera
        sa.Column("delete_ids", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("auto_clean", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_cleaned_at", sa.DateTime(timezone=True)),
        sa.Column("last_deleted", sa.Integer()),
        sa.Column("last_message", sa.Text()),
    )
    op.execute("ALTER TABLE garmin_library ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY garmin_library_own ON garmin_library
        USING (user_id = arete_uid()) WITH CHECK (user_id = arete_uid())
    """)


def downgrade() -> None:
    raise NotImplementedError("migracja w jedna strone - przywracaj z kopii bazy")
