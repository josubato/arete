"""
Arete - pobieranie aktywnosci (treningow) z Garmin Connect.

W odroznieniu od garmin_sync.py (metryki dzienne: sen, HRV, RHR), ten skrypt
ciagnie pojedyncze aktywnosci: dystans, tempo, tetno, strefy, kalorie.
Te dane sa podstawa do liczenia TRIMP, Efficiency Factor, decouplingu i CTL/ATL.

Uzycie:
  python garmin_activities.py --days 120     # ostatnie 120 dni
  python garmin_activities.py --from 2026-05-01 --to 2026-08-31
  python garmin_activities.py --days 30 --with-zones   # + strefy tetna (wolniejsze)

Zapis idempotentny po (source, external_id) - ponowne uruchomienie nie duplikuje.
Surowa odpowiedz Garmina idzie razem z aktywnoscia (API trzyma ja zaszyfrowana).
Aktywnosci z GPS dostaja trase (do feedu i mapy) - raz, przy pierwszym pobraniu.
"""
import math
import os
import sys
import time
from datetime import date, timedelta

from api_client import api   # requests + token IAP w chmurze
from dotenv import load_dotenv
from garmin_auth import get_client   # tokeny konta z GARMINTOKENS

try:
    from garminconnect import Garmin
except ImportError:
    sys.exit("Brak biblioteki: pip install garminconnect")

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")

# tras pobieramy najwyzej tyle na przebieg - starsze dociagna kolejne
MAX_ROUTES_PER_RUN = 40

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
        "activity_type": type_key[:40] or None,
        "source": "garmin",
        "external_id": str(a.get("activityId")),
        # dla instancji API sprzed migracji 0006 (wymiana maszyn) - do usuniecia
        "garmin_activity_id": str(a.get("activityId")),
        "title": (a.get("activityName") or type_key or "Aktywnosc")[:200],
        "completed": True,
    }
    gmt = a.get("startTimeGMT")
    if gmt:
        payload["start_time"] = gmt.replace(" ", "T") + "Z"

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


def has_gps(a: dict) -> bool:
    return bool(a.get("hasPolyline") or a.get("startLatitude"))


def _perp_m(p, a, b) -> float:
    """Odleglosc punktu p od odcinka a-b w metrach (lokalnie plasko - wystarczy)."""
    k = 111_320.0
    cos = math.cos(math.radians(a[0]))
    ax, ay = a[1] * k * cos, a[0] * k
    bx, by = b[1] * k * cos, b[0] * k
    px, py = p[1] * k * cos, p[0] * k
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(points: list, eps_m: float = 4.0, max_points: int = 600) -> list:
    """Douglas-Peucker: kilka tysiecy punktow z zegarka -> kilkaset, ksztalt zostaje."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        best, idx = 0.0, None
        for k in range(i + 1, j):
            d = _perp_m(points[k], points[i], points[j])
            if d > best:
                best, idx = d, k
        if idx is not None and best > eps_m:
            keep[idx] = True
            stack += [(i, idx), (idx, j)]
    out = [p for p, kept in zip(points, keep) if kept]
    if len(out) > max_points:
        return simplify(points, eps_m * 2, max_points)
    return out


def fetch_route(client: Garmin, activity_id: str) -> list | None:
    """Trasa GPS aktywnosci jako [[lat, lon], ...] (uproszczona)."""
    try:
        details = client.get_activity_details(activity_id, maxchart=10, maxpoly=4000)
    except Exception as e:
        print(f"    [warn] trasa {activity_id}: {str(e)[:80]}")
        return None
    poly = ((details or {}).get("geoPolylineDTO") or {}).get("polyline") or []
    pts = [[p["lat"], p["lon"]] for p in poly
           if isinstance(p, dict) and p.get("lat") is not None and p.get("lon") is not None]
    return simplify(pts) if len(pts) >= 2 else None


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
    try:
        have_route = set(api.get(f"{API_URL}/api/workouts/route-ids", params={"source": "garmin"},
                                 timeout=20).json())
    except Exception:
        have_route = set()
    routes_left = MAX_ROUTES_PER_RUN

    for i, a in enumerate(activities, 1):
        payload = parse_activity(a)
        if payload is None:
            skipped += 1
            continue

        if with_zones and payload["type"] == "run":
            z = fetch_zones(client, payload["external_id"])
            if z:
                payload["zone_distribution"] = z
            time.sleep(1.0)

        try:
            r = api.post(f"{API_URL}/api/workouts", json={**payload, "raw": a}, timeout=20)
            r.raise_for_status()
            saved += 1
            by_type[payload["type"]] = by_type.get(payload["type"], 0) + 1
            dist = f"{payload.get('distance_km', 0):.1f} km" if payload.get("distance_km") else "-"
            hr = f"{payload.get('avg_hr')} bpm" if payload.get("avg_hr") else "-"
            print(f"[{i}/{len(activities)}] {payload['date']} {payload['type']:9} {dist:>9} {hr:>8}  {payload['title'][:40]}")
        except Exception as e:
            failed.append(payload.get("external_id"))
            print(f"[{i}/{len(activities)}] BLAD {payload['date']}: {str(e)[:100]}")
            continue

        # trasa do feedu i mapy - jedno dodatkowe zapytanie, tylko gdy jej jeszcze nie mamy
        gid = payload["external_id"]
        if has_gps(a) and gid not in have_route and routes_left > 0:
            routes_left -= 1
            pts = fetch_route(client, gid)
            if pts:
                try:
                    api.put(f"{API_URL}/api/workouts/by-source/garmin/{gid}/route",
                            json={"points": pts}, timeout=20).raise_for_status()
                    print(f"    trasa: {len(pts)} punktow")
                except Exception as e:
                    print(f"    [warn] zapis trasy: {str(e)[:80]}")
            time.sleep(1.0)

    print(f"\nZapisano {saved} aktywnosci.")
    if by_type:
        print("Podzial: " + ", ".join(f"{k}={v}" for k, v in sorted(by_type.items())))
    if skipped:
        print(f"Pominieto {skipped} (brak daty startu).")
    if failed:
        print(f"Nieudanych: {len(failed)}")


if __name__ == "__main__":
    main()
