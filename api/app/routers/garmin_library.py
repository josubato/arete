"""
Treningi w bibliotece Garmin Connect - przeglad i sprzatanie.

Przegladarka tylko zostawia zgloszenia (odswiez liste, usun zaznaczone),
a worker przy najblizszym sprawdzeniu (w ciagu minuty) czyta liste z Garmina,
wysyla ja tutaj, dostaje z powrotem, co usunac, i melduje wynik.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..deps import current_principal, get_user_db, require_service
from ..models import GarminLibrary, ProviderConnection, Workout
from ..services import garmin_library as lib
from ..timeutil import local_today, utcnow

router = APIRouter(prefix="/garmin/library", tags=["garmin"],
                   dependencies=[Depends(current_principal)])


def _row(db: Session) -> GarminLibrary:
    row = db.execute(select(GarminLibrary)).scalar_one_or_none()
    if row is None:
        row = GarminLibrary(items=[], delete_ids=[], auto_clean=True)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _require_full_garmin(db: Session) -> None:
    mode = db.execute(select(ProviderConnection.mode)
                      .where(ProviderConnection.provider == "garmin")).scalar_one_or_none()
    if mode is None:
        raise HTTPException(409, "Najpierw podepnij Garmina w ustawieniach.")
    if mode == "personal":
        raise HTTPException(409, "Oficjalny klucz Garmina pozwala tylko czytać dane - "
                                 "do porządków w treningach potrzebny jest pełny login.")


def _view(db: Session, row: GarminLibrary) -> dict:
    items = lib.describe(row.items or [], lib.known_ids(db), local_today(), row.delete_ids or [])
    return {
        "items": items,
        "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
        "refresh_requested": row.refresh_requested_at is not None,
        "auto_clean": row.auto_clean,
        "keep_days": lib.KEEP_DAYS,
        "old_count": sum(1 for i in items if i["old"]),
        "last_cleaned_at": row.last_cleaned_at.isoformat() if row.last_cleaned_at else None,
        "last_deleted": row.last_deleted,
        "last_message": row.last_message,
    }


# ---------- przegladarka ----------

@router.get("")
def library(db: Session = Depends(get_user_db)):
    return _view(db, _row(db))


@router.post("/refresh")
def refresh(db: Session = Depends(get_user_db)):
    _require_full_garmin(db)
    row = _row(db)
    row.refresh_requested_at = utcnow()
    db.commit()
    return _view(db, row)


class DeleteIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)


@router.post("/delete")
def request_delete(body: DeleteIn, db: Session = Depends(get_user_db)):
    """Zaznacza treningi do usuniecia - tylko te, ktore sa na ostatniej liscie z Garmina."""
    _require_full_garmin(db)
    row = _row(db)
    present = {str(i.get("id")) for i in row.items or []}
    ids = [i for i in dict.fromkeys(body.ids) if i in present]
    if not ids:
        raise HTTPException(422, "Tych treningów nie ma już na liście - odśwież ją.")
    row.delete_ids = list(dict.fromkeys((row.delete_ids or []) + ids))
    row.refresh_requested_at = utcnow()
    db.commit()
    return _view(db, row)


@router.post("/undo")
def undo_delete(body: DeleteIn, db: Session = Depends(get_user_db)):
    row = _row(db)
    row.delete_ids = [i for i in row.delete_ids or [] if i not in set(body.ids)]
    db.commit()
    return _view(db, row)


class SettingsIn(BaseModel):
    auto_clean: bool


@router.put("/settings")
def settings(body: SettingsIn, db: Session = Depends(get_user_db)):
    row = _row(db)
    row.auto_clean = body.auto_clean
    db.commit()
    return _view(db, row)


# ---------- worker ----------

class ItemIn(BaseModel):
    id: str = Field(max_length=32)
    name: str | None = Field(default=None, max_length=200)
    sport: str | None = Field(default=None, max_length=40)
    created: str | None = Field(default=None, max_length=32)
    updated: str | None = Field(default=None, max_length=32)


class ItemsIn(BaseModel):
    items: list[ItemIn] = Field(max_length=2000)


@router.post("/items", dependencies=[Depends(require_service)])
def store_items(body: ItemsIn, db: Session = Depends(get_user_db)):
    """Swieza lista z Garmina; w odpowiedzi - co usunac w tym przebiegu."""
    row = _row(db)
    row.items = [i.model_dump() for i in body.items]
    row.fetched_at = utcnow()
    present = {i.id for i in body.items}
    # usuniete juz recznie w Garmin Connect - nie ma czego zglaszac
    row.delete_ids = [i for i in row.delete_ids or [] if i in present]
    db.commit()
    described = lib.describe(row.items, lib.known_ids(db), local_today(), row.delete_ids)
    return {"delete": lib.to_delete(described, row.auto_clean)}


class ReportIn(BaseModel):
    deleted: list[str] = Field(default_factory=list, max_length=500)
    errors: list[str] = Field(default_factory=list, max_length=500)
    message: str | None = Field(default=None, max_length=400)


@router.post("/report", dependencies=[Depends(require_service)])
def report(body: ReportIn, db: Session = Depends(get_user_db)):
    row = _row(db)
    gone = set(body.deleted)
    row.items = [i for i in row.items or [] if str(i.get("id")) not in gone]
    row.delete_ids = [i for i in row.delete_ids or [] if i not in gone]
    row.refresh_requested_at = None
    row.last_cleaned_at = utcnow()
    row.last_deleted = len(gone)
    row.last_message = body.message
    # dzisiejsza albo przyszla sesja planu usunieta z Garmina - przy nastepnej
    # wysylce pojdzie od nowa (plan w Arete jest zrodlem prawdy). Starszych nie
    # ruszamy: po id dopasowujemy do nich wykonane treningi.
    if gone:
        db.execute(update(Workout)
                   .where(Workout.pushed_workout_id.in_(gone), Workout.date >= local_today())
                   .values(pushed_workout_id=None, pushed_signature=None, pushed_at=None))
    db.commit()
    return {"ok": True, "deleted": len(gone)}
