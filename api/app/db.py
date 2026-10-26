"""
Polaczenie z baza.

Dwie role w Postgresie:
  - DATABASE_URL (arete) - wlasciciel schematu, tylko do migracji przy starcie,
  - arete_app (APP_DB_ROLE, haslo APP_DB_PASSWORD) - zwykla praca API. Nie jest
    wlascicielem tabel ani superuserem, wiec obowiazuje ja row level security.

Kazda transakcja ustawia arete.user_id (i arete.scope) z session.info, zanim
pojdzie pierwsze zapytanie. Polityki w bazie (migracja 0002) przepuszczaja
tylko wiersze tej osoby - bez ustawionego konta nie widac niczego.
"""
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


def _app_url():
    if not settings.app_db_password:
        # brak osobnej roli (np. szybki test) - dzialamy na wlascicielu, bez RLS
        return settings.database_url
    return make_url(settings.database_url).set(username=settings.app_db_role,
                                               password=settings.app_db_password)


admin_engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=1,
                             max_overflow=1)
engine = create_engine(_app_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


@event.listens_for(SessionLocal, "after_begin")
def _apply_context(session: Session, transaction, connection) -> None:
    uid = session.info.get("user_id")
    connection.execute(
        text("SELECT set_config('arete.user_id', :u, true), set_config('arete.scope', :s, true)"),
        {"u": str(uid) if uid else "", "s": session.info.get("scope", "")},
    )


@event.listens_for(SessionLocal, "before_flush")
def _fill_owner(session: Session, flush_context, instances) -> None:
    """Nowe wiersze dostaja wlasciciela z kontekstu - kod endpointow nie musi o nim pamietac."""
    uid = session.info.get("user_id")
    if not uid:
        return
    for obj in session.new:
        if hasattr(obj, "user_id") and getattr(obj, "user_id") is None:
            obj.user_id = uid


def set_context(db: Session, user_id=None, scope: str | None = None) -> None:
    """Zmienia konto / zakres w trakcie zadania (od razu, takze w biezacej transakcji)."""
    if user_id is not None:
        db.info["user_id"] = user_id
    if scope is not None:
        db.info["scope"] = scope
    if db.in_transaction():
        db.execute(
            text("SELECT set_config('arete.user_id', :u, true), set_config('arete.scope', :s, true)"),
            {"u": str(db.info.get("user_id") or ""), "s": db.info.get("scope", "")},
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def by_date(db: Session, model, day):
    """Wiersz z danego dnia - klucz to (konto, dzien), konto dopowiada RLS."""
    return db.execute(select(model).where(model.date == day)).scalar_one_or_none()
