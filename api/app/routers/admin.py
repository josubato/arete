"""
Panel administratora: stan synchronizacji i surowe bledy wszystkich kont.

Tylko role = 'owner'. Endpoint sprawdza role, a funkcje w bazie
(arete_admin_overview / arete_admin_log, migracja 0004) sprawdzaja ja drugi
raz - zwykle konto nie dostanie cudzych danych nawet przy bledzie tutaj.
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..deps import get_user_db, require_owner

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_owner)])


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


@router.get("/overview")
def overview(db: Session = Depends(get_user_db)):
    rows = db.execute(text("SELECT * FROM arete_admin_overview()")).mappings().all()
    users = [{k: _iso(v) if k != "user_id" else str(v) for k, v in r.items()} for r in rows]
    watches: dict[str, int] = {}
    for u in users:
        watches[u["watch"] or "brak"] = watches.get(u["watch"] or "brak", 0) + 1
    return {
        "users": users,
        "summary": {
            "accounts": len(users),
            "verified": sum(u["verified"] for u in users),
            "garmin": sum(u["garmin_mode"] is not None for u in users),
            "failing": sum(u["last_status"] == "failed" or u["garmin_status"] == "error" for u in users),
            "watches": watches,
        },
    }


@router.get("/log/{user_id}")
def user_log(user_id: uuid.UUID, db: Session = Depends(get_user_db)):
    log = db.execute(text("SELECT arete_admin_log(:u)"), {"u": user_id}).scalar()
    return {"log": log or ""}
