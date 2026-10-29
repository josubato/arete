"""
Arete - synchronizacja przez oficjalne Garmin Personal API (tryb "personal").

Klucz konta w GARMIN_PERSONAL_API_KEY (demon podaje go osobno dla kazdej
osoby), konto Arete w ARETE_USER_ID. Tylko odczyt. W porownaniu z trybem
pelnym brakuje statusu treningowego, VO2max, gotowosci i prognoz startowych
oraz wysylki treningow na zegarek.

Pobiera:
  - dzienne podsumowania (kroki, kalorie, tetno spoczynkowe, stres, Body Battery),
  - sen i HRV (po jednym zapytaniu na dzien),
  - wage (jesli jest w Garmin Connect),
  - aktywnosci; dla tych z GPS trase z pliku FIT (raz na aktywnosc).

Uzycie:
  python garmin_personal_sync.py --from 2026-09-01 --to 2026-10-24
"""
import argparse
import io
import os
import sys
import time
import zipfile
from datetime import date, timedelta

import fitdecode
from api_client import api
from garmin_activities import MAX_ROUTES_PER_RUN, has_gps, parse_activity, simplify
from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")
CACHE = os.path.join(os.getenv("GARMINTOKENS", "/tmp"), "personal-bearer.json")
SEMICIRCLE = 180 / 2 ** 31


def safe(fn, *args, default=None, **kw):
    try:
        return fn(*args, **kw)
    except Exception as e:  # noqa: BLE001 - pojedynczy endpoint nie wywraca calego syncu
        print(f"  [warn] {getattr(fn, '__name__', 'zapytanie')}: {str(e)[:100]}")
        return default


def daily_payloads(c: GarminPersonalApiClient, start: date, end: date) -> dict[str, dict]:
    out: dict[str, dict] = {}
    summaries = safe(c.get_daily_summaries, start, end, default={}) or {}
    for s in summaries.get("data") or []:
        d = s.get("calendarDate")
        if not d:
            continue
        p = out.setdefault(d, {"date": d, "source": "garmin"})
        p.setdefault("raw", {})["summary"] = s
        steps = ((s.get("movement") or {}).get("steps") or {}).get("value")
        kcal = s.get("calories") or {}
        hr = s.get("heartRate") or {}
        bb = s.get("bodyBattery") or {}
        stress = s.get("stress") or {}
        for key, val in [("steps", steps), ("calories_burned_total", kcal.get("burnedTotal")),
                         ("calories_burned_active", kcal.get("burnedActive")),
                         ("rhr", hr.get("restingValue")), ("stress_avg", stress.get("avgLevel")),
                         ("body_battery_morning", bb.get("maxValue")),
                         ("body_battery_evening", bb.get("latestValue"))]:
            if val is not None:
                p[key] = int(val)

    weights = safe(c.get_weight_measurements, start, end, default={}) or {}
    for w in weights.get("dailyWeightSummaries") or []:
        d = w.get("summaryDate") or w.get("calendarDate")
        grams = ((w.get("latestWeight") or {}).get("weight")) or w.get("weight")
        if d and grams:
            p = out.setdefault(d, {"date": d, "source": "garmin"})
            p["weight_kg"] = round(grams / 1000, 2)
            p.setdefault("raw", {})["weight"] = w

    d = start
    while d <= end:
        iso = d.isoformat()
        p = out.setdefault(iso, {"date": iso, "source": "garmin"})
        sleep = safe(c.get_daily_sleep, d, default={}) or {}
        if sleep.get("sleepTimeSeconds"):
            p["sleep_hours"] = round(sleep["sleepTimeSeconds"] / 3600, 2)
        if sleep.get("deepSleepSeconds"):
            p["sleep_deep_min"] = int(sleep["deepSleepSeconds"] / 60)
        overall = ((sleep.get("sleepScores") or {}).get("overall") or {}).get("value")
        if overall:
            p["sleep_score"] = int(overall)
        hrv = safe(c.get_daily_hrv, d, default={}) or {}
        if sleep or hrv:
            p.setdefault("raw", {}).update(sleep=sleep, hrv=hrv)
        last = (hrv.get("hrvSummary") or {}).get("lastNightAvg")
        if last:
            p["hrv_overnight_ms"] = last
        d += timedelta(days=1)
        time.sleep(0.3)
    return out


def route_from_fit(c: GarminPersonalApiClient, activity_id) -> list | None:
    """Plik FIT (zip) -> punkty GPS -> uproszczona trasa."""
    raw = safe(c.download_activity, activity_id)
    if not raw:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".fit"))
            data = z.read(name)
    except (zipfile.BadZipFile, StopIteration):
        data = raw
    pts = []
    with fitdecode.FitReader(io.BytesIO(data)) as fit:
        for frame in fit:
            if isinstance(frame, fitdecode.FitDataMessage) and frame.name == "record":
                lat = frame.get_value("position_lat", fallback=None)
                lon = frame.get_value("position_long", fallback=None)
                if lat is not None and lon is not None:
                    pts.append([lat * SEMICIRCLE, lon * SEMICIRCLE])
    return simplify(pts) if len(pts) >= 2 else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", required=True)
    ap.add_argument("--to", dest="end", default=date.today().isoformat())
    args = ap.parse_args()
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)

    key = os.getenv("GARMIN_PERSONAL_API_KEY", "").strip()
    if not key:
        sys.exit("Brak klucza Personal API")
    try:
        with PersonalApiAuthenticator(bearer_token_cache_file=CACHE) as auth:
            token = auth.obtain_token(key)
    except Exception as e:  # noqa: BLE001
        # ten sam komunikat co w garmin_auth - demon oznaczy konto do ponownego podpiecia
        sys.exit(f"Tokeny Garmina wygasly - klucz Personal API odrzucony ({str(e)[:80]})")

    print(f"Personal API: {start} -> {end}")
    with GarminPersonalApiClient(token.access_token) as c:
        days = daily_payloads(c, start, end)
        saved = 0
        for iso in sorted(days):
            p = days[iso]
            if any(k not in ("date", "source", "raw") for k in p):
                r = api.post(f"{API_URL}/api/metrics", json=p, timeout=20)
                if r.ok:
                    saved += 1
        print(f"Metryki: zapisano {saved} dni")

        try:
            have_route = set(api.get(f"{API_URL}/api/workouts/route-ids", params={"source": "garmin"},
                                     timeout=20).json())
        except Exception:  # noqa: BLE001
            have_route = set()
        routes_left = MAX_ROUTES_PER_RUN
        acts, offset = [], 0
        while True:
            page = safe(c.search_activities, start=offset, limit=50,
                        start_date=start, end_date=end, default=[]) or []
            acts += page
            if len(page) < 50:
                break
            offset += 50

        n = 0
        for a in acts:
            payload = parse_activity(a)
            if not payload:
                continue
            r = api.post(f"{API_URL}/api/workouts", json={**payload, "raw": a}, timeout=20)
            if not r.ok:
                continue
            n += 1
            gid = payload["external_id"]
            if has_gps(a) and gid not in have_route and routes_left > 0:
                routes_left -= 1
                pts = route_from_fit(c, gid)
                if pts:
                    api.put(f"{API_URL}/api/workouts/by-source/garmin/{gid}/route",
                            json={"points": pts}, timeout=20)
                time.sleep(1.0)
        print(f"Zapisano {n} aktywnosci.")


if __name__ == "__main__":
    main()
