"""
Biblioteka treningow w Garmin Connect: co jest na koncie, co pochodzi z Arete
i co mozna posprzatac.

Kazda wysylka z Arete zostawia w Garminie trening w bibliotece. Po treningu
zostaje tam na zawsze, wiec po kilku tygodniach lista na zegarku i w Connect
to glownie stare sesje. Worker odczytuje liste, API decyduje, co usunac:
  - zaznaczone przez uzytkownika,
  - przy wlaczonym sprzataniu: treningi Arete z data starsza niz KEEP_DAYS.

Trening Arete rozpoznajemy po id zapisanym przy wysylce (sesje planu
i Kreatora) albo po nazwie z data na poczatku ("24.10 Silownia A") -
tak nazywamy wszystko, co wysylamy na konkretny dzien, takze sesje
z poprzednich wersji planu, o ktorych baza juz nie pamieta.
"""
import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CustomWorkout, Workout

KEEP_DAYS = 7
MAX_DELETE = 60       # na jeden przebieg workera; reszta w nastepnym
STAMP = re.compile(r"^(\d{2})\.(\d{2}) ")


def _created(item: dict) -> date | None:
    try:
        return datetime.fromisoformat(str(item.get("created"))[:19]).date()
    except ValueError:
        return None


def stamp_date(name: str | None, created: date | None) -> date | None:
    """
    Data z poczatku nazwy ("24.10 ..."). Rok bierzemy najblizszy dacie
    utworzenia treningu - wysylamy najwyzej kilkanascie dni naprzod, wiec
    30.12 utworzone 20.12 to ten sam rok, a 03.01 utworzone 28.12 - nastepny.
    """
    m = STAMP.match(name or "")
    if not m or created is None:
        return None
    day, month = int(m[1]), int(m[2])
    options = []
    for y in (created.year - 1, created.year, created.year + 1):
        try:
            options.append(date(y, month, day))
        except ValueError:
            pass
    return min(options, key=lambda d: abs((d - created).days)) if options else None


def known_ids(db: Session) -> dict[str, tuple[str, date | None]]:
    """id treningu w Garminie -> (skad, dzien) dla wszystkiego, co wyslalo Arete."""
    out: dict[str, tuple[str, date | None]] = {}
    for wid, day in db.execute(select(Workout.pushed_workout_id, Workout.date)
                               .where(Workout.pushed_workout_id.is_not(None))):
        out[wid] = ("plan", day)
    for wid, day in db.execute(select(CustomWorkout.garmin_workout_id, CustomWorkout.scheduled_for)
                               .where(CustomWorkout.garmin_workout_id.is_not(None))):
        out[wid] = ("kreator", day)
    return out


def describe(items: list[dict], known: dict[str, tuple[str, date | None]],
             today: date, delete_ids: list[str]) -> list[dict]:
    """Lista do strony: skad trening, na kiedy, czy jest stary, czy czeka na usuniecie."""
    pending = set(delete_ids)
    cutoff = today - timedelta(days=KEEP_DAYS)
    out = []
    for i in items:
        wid = str(i.get("id"))
        origin, day = known.get(wid, (None, None))
        stamped = stamp_date(i.get("name"), _created(i))
        if origin is None and stamped is not None:
            origin = "arete"            # z data w nazwie, baza juz o nim nie wie
        day = day or stamped
        out.append({
            **i, "id": wid, "origin": origin, "date": day.isoformat() if day else None,
            "old": origin is not None and day is not None and day < cutoff,
            "pending_delete": wid in pending,
        })
    out.sort(key=lambda x: (x["date"] or "9999", x["name"] or ""))
    return out


def to_delete(described: list[dict], auto_clean: bool) -> list[str]:
    """Zaznaczone przez uzytkownika + (przy sprzataniu) stare treningi Arete."""
    ids = [i["id"] for i in described if i["pending_delete"]]
    if auto_clean:
        ids += [i["id"] for i in described if i["old"] and not i["pending_delete"]]
    return ids[:MAX_DELETE]
