"""
Arete - pobieranie aktywnosci (treningow) z Garmin Connect.

W odroznieniu od garmin_sync.py (metryki dzienne: sen, HRV, RHR), ten skrypt
ciagnie pojedyncze aktywnosci: dystans, tempo, tetno, strefy, kalorie.
Te dane sa podstawa do liczenia TRIMP, Efficiency Factor, decouplingu i CTL/ATL.

Uzycie:
  python garmin_activities.py --days 120     # ostatnie 120 dni
  python garmin_activities.py --from 2026-05-01 --to 2026-08-31
  python garmin_activities.py --days 30 --with-zones   # + strefy tetna (wolniejsze)

Zapis idempotentny po garmin_activity_id - ponowne uruchomienie nie duplikuje.
"""
import os
import sys
import time
from datetime import date, timedelta

from api_client import api   # requests + token IAP w chmurze
from dotenv import load_dotenv

try:
    from garminconnect import Garmin
except ImportError:
    sys.exit("Brak biblioteki: pip install garminconnect")

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")
TOKEN_DIR = os.path.expanduser("~/.garth")

# mapowanie typow Garmina na nasze kategorie
TYPE_MAP = {
    "running": "run",
    "trail_running": "run",
    "treadmill_running": "run",
    "track_running": "run",
    "indoor_running": "run",
    "strength_training": "strength",
    "indoor_cardio": "other",
    "cycling": "other",
    "indoor_cycling": "other",
    "walking": "other",
    "hiking": "other",
    "yoga": "mobility",
    "pilates": "mobility",
    "stretching": "mobility",
}


def get_client() -> Garmin:
    email = os.getenv("GARMIN_EMAIL")
    password = os.getenv("GARMIN_PASSWORD")
    client = Garmin(email, password)
    try:
        client.login(TOKEN_DIR)
        print("Zalogowano z cache tokenow")
    except Exception:
        print("Cache tokenow nieaktualny - logowanie haslem...")
        client.login()
        client.garth.dump(TOKEN_DIR)
        print(f"Tokeny zapisane w {TOKEN_DIR}")
    return client


def map_type(garmin_type: str) -> str:
    key = (garmin_type or "").lower()
    return TYPE_MAP.get(key, "other")


def parse_activity(a: dict) -> dict | None:
    """Garmin zwraca duzo pol o zmiennych nazwach - bierzemy tylko to co pewne."""
    start = a.get("startTimeLocal") or a.get("startTimeGMT")
    if not start:
        return None
    day = start.split(" ")[0]

    type_key = ((a.get("activityType") or {}).get("typeKey")) or ""
    duration_s = a.get("duration") or a.get("elapsedDuration") or 0
    distance_m = a.get("distance") or 0

    payload = {
        "date": day,
        "type": map_type(type_key),
        "garmin_activity_id": str(a.get("activityId")),
        "title": (a.get("activityName") or type_key or "Aktywnosc")[:200],
        "completed": True,
    }

    if duration_s:
        payload["duration_min"] = int(round(duration_s / 60))
    if distance_m:
        km = distance_m / 1000
        payload["distance_km"] = round(km, 2)
        if duration_s and km > 0.1:
            payload["avg_pace_min_per_km"] = round((duration_s / 60) / km, 2)
    if a.get("averageHR"):
        payload["avg_hr"] = int(a["averageHR"])
    if a.get("maxHR"):
        payload["max_hr"] = int(a["maxHR"])
    if a.get("calories"):
        payload["calories"] = int(a["calories"])

    # trening realizowany z zegarka (np. wyslana sesja planu) - po tym API
    # rozpoznaje, czy zrobiona byla Silownia A czy B
    if a.get("workoutId"):
        payload["garmin_workout_id"] = str(a["workoutId"])
    # cwiczenia wykryte przez zegarek: kategoria, serie, powtorzenia, max ciezar
    sets = a.get("summarizedExerciseSets") or []
    if sets:
        payload["exercises"] = [{"garmin_sets": [
            {"category": s.get("category"), "sub": s.get("subCategory"),
             "sets": s.get("sets"), "reps": s.get("reps"),
             "max_kg": round((s.get("maxWeight") or 0) / 1000, 1)}
            for s in sets if s.get("category") not in (None, "UNKNOWN")]}]

    # forma biegowa - klucze wg nazewnictwa Garmin Connect
    for src, dst, cast in [
        ("averageRunningCadenceInStepsPerMinute", "cadence_spm", float),
        ("avgGroundContactTime", "ground_contact_ms", float),
        ("avgVerticalOscillation", "vertical_oscillation_cm", float),
        ("avgVerticalRatio", "vertical_ratio_pct", float),
        ("avgStrideLength", "stride_length_m", float),
        ("elevationGain", "elevation_gain_m", int),
        ("aerobicTrainingEffect", "aerobic_te", float),
        ("anaerobicTrainingEffect", "anaerobic_te", float),
    ]:
        v = a.get(src)
        if v is not None:
            try:
                val = cast(v)
            except (TypeError, ValueError):
                continue
            # Garmin podaje oscylacje w mm, dlugosc kroku w cm - normalizujemy
            if dst == "vertical_oscillation_cm" and val > 30:
                val = val / 10
            if dst == "stride_length_m" and val > 10:
                val = val / 100
            payload[dst] = round(val, 2)

    return payload


def fetch_zones(client: Garmin, activity_id: str) -> dict | None:
    """Rozklad czasu w strefach tetna. Osobne zapytanie na aktywnosc - wolne."""
    try:
        zones = client.get_activity_hr_in_timezones(activity_id)
    except Exception as e:
        print(f"    [warn] strefy {activity_id}: {str(e)[:80]}")
        return None
    if not zones:
        return None
    out = {}
    for z in zones:
        num = z.get("zoneNumber")
        secs = z.get("secsInZone")
        if num is not None and secs:
            out[f"z{num}"] = round(secs / 60, 1)
    return out or None


def main():
    args = sys.argv[1:]
    today = date.today()
    with_zones = "--with-zones" in args

    if "--days" in args:
        n = int(args[args.index("--days") + 1])
        start, end = today - timedelta(days=n - 1), today
    elif "--from" in args:
        start = date.fromisoformat(args[args.index("--from") + 1])
        end = date.fromisoformat(args[args.index("--to") + 1]) if "--to" in args else today
    else:
        start, end = today - timedelta(days=6), today

    print(f"Zakres: {start} -> {end}" + (" (ze strefami tetna)" if with_zones else ""))

    client = get_client()

    print("Pobieram liste aktywnosci...")
    try:
        activities = client.get_activities_by_date(start.isoformat(), end.isoformat())
    except Exception as e:
        sys.exit(f"Nie udalo sie pobrac listy aktywnosci: {e}")

    print(f"Znaleziono {len(activities)} aktywnosci.\n")

    saved, skipped, failed = 0, 0, []
    by_type: dict[str, int] = {}

    for i, a in enumerate(activities, 1):
        payload = parse_activity(a)
        if payload is None:
            skipped += 1
            continue

        if with_zones and payload["type"] == "run":
            z = fetch_zones(client, payload["garmin_activity_id"])
            if z:
                payload["zone_distribution"] = z
            time.sleep(1.0)

        try:
            r = api.post(f"{API_URL}/api/workouts", json=payload, timeout=20)
            r.raise_for_status()
            saved += 1
            by_type[payload["type"]] = by_type.get(payload["type"], 0) + 1
            dist = f"{payload.get('distance_km', 0):.1f} km" if payload.get("distance_km") else "-"
            hr = f"{payload.get('avg_hr')} bpm" if payload.get("avg_hr") else "-"
            print(f"[{i}/{len(activities)}] {payload['date']} {payload['type']:9} {dist:>9} {hr:>8}  {payload['title'][:40]}")
        except Exception as e:
            failed.append(payload.get("garmin_activity_id"))
            print(f"[{i}/{len(activities)}] BLAD {payload['date']}: {str(e)[:100]}")

    print(f"\nZapisano {saved} aktywnosci.")
    if by_type:
        print("Podzial: " + ", ".join(f"{k}={v}" for k, v in sorted(by_type.items())))
    if skipped:
        print(f"Pominieto {skipped} (brak daty startu).")
    if failed:
        print(f"Nieudanych: {len(failed)}")


if __name__ == "__main__":
    main()
