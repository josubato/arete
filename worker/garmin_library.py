"""
Arete - porzadki w bibliotece treningow Garmin Connect.

Kazda wysylka planu zostawia w Garminie trening, ktory po wykonaniu zostaje
w bibliotece na zawsze. Ten skrypt:
  1. czyta liste treningow z konta Garmin,
  2. wysyla ja do API, a API odpowiada, co usunac (zaznaczone na stronie
     Plan oraz - przy wlaczonym sprzataniu - treningi Arete starsze niz tydzien),
  3. usuwa je i melduje wynik.

Uzycie:
  python garmin_library.py            # jak wyzej
  python garmin_library.py --dry-run  # tylko lista i co by poszlo do kosza
"""
import argparse
import os
import sys
import time

from api_client import api   # requests + token IAP w chmurze
from dotenv import load_dotenv
from garmin_api import raw_get
from garmin_auth import get_client   # tokeny konta z GARMINTOKENS

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")
PAGE = 100
MAX_ITEMS = 2000


def list_workouts(client) -> list[dict]:
    """Wszystkie treningi z biblioteki, stronami - tylko pola potrzebne na liste."""
    out: list[dict] = []
    start = 0
    while start < MAX_ITEMS:
        page = raw_get(client, f"/workout-service/workouts?start={start}&limit={PAGE}") or []
        for w in page:
            out.append({
                "id": str(w.get("workoutId")),
                "name": (w.get("workoutName") or "")[:200],
                "sport": ((w.get("sportType") or {}).get("sportTypeKey") or "")[:40] or None,
                "created": (w.get("createdDate") or "")[:32] or None,
                "updated": (w.get("updatedDate") or "")[:32] or None,
            })
        if len(page) < PAGE:
            break
        start += PAGE
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="pokaz, nie usuwaj")
    args = ap.parse_args()

    client = get_client(verbose=False)
    items = list_workouts(client)
    print(f"W bibliotece Garmin Connect: {len(items)} treningow")

    r = api.post(f"{API_URL}/api/garmin/library/items", json={"items": items}, timeout=30)
    r.raise_for_status()
    todo = r.json()["delete"]
    names = {i["id"]: i["name"] for i in items}
    if not todo:
        print("Nic do usuniecia.")
        if not args.dry_run:
            api.post(f"{API_URL}/api/garmin/library/report",
                     json={"message": f"{len(items)} treningów, nic do usunięcia"}, timeout=15)
        return

    deleted, errors = [], []
    for wid in todo:
        print(f"  usuwam {wid}  {names.get(wid, '')}")
        if args.dry_run:
            continue
        try:
            client.delete_workout(wid)
            deleted.append(wid)
            time.sleep(0.5)
        except Exception as e:
            # usuniety w miedzyczasie recznie - na liscie tez go juz nie ma
            if "404" in str(e):
                deleted.append(wid)
            else:
                errors.append(wid)
                print(f"    BLAD: {str(e)[:150]}")

    if args.dry_run:
        print(f"\nPodglad: {len(todo)} do usuniecia, nic nie usunieto")
        return
    msg = f"usunięto {len(deleted)} z {len(todo)}" + (f", błędy: {len(errors)}" if errors else "")
    api.post(f"{API_URL}/api/garmin/library/report",
             json={"deleted": deleted, "errors": errors, "message": msg}, timeout=15)
    print(f"Gotowe: {msg}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
