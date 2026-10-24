"""
Rozpoznanie oficjalnego Garmin Personal API: co zwraca dla tego konta.

Niczego nie zapisuje do bazy. Wypisuje dla kazdego endpointu: OK/blad,
nazwy pol i krotka probke - na tej podstawie decydujemy, co przenosimy
z nieoficjalnej biblioteki garminconnect.

Klucz z .env (GARMIN_PERSONAL_API_KEY). Uruchomienie:
    docker compose exec worker python probe_personal_api.py
"""
import json
import os
from datetime import date, timedelta

from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator


def short(v, n: int = 240) -> str:
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s[:n] + ("…" if len(s) > n else "")


def fields(v) -> list[str]:
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return list(v[0].keys())
    if isinstance(v, dict):
        return list(v.keys())
    return []


def main() -> None:
    key = os.environ["GARMIN_PERSONAL_API_KEY"].strip()
    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(key)
    print(f"token OK, wygasa (epoch): {token.expires_at}")

    d = date.today() - timedelta(days=1)
    week = d - timedelta(days=6)
    with GarminPersonalApiClient(token.access_token) as c:
        calls = {
            "daily_summaries": lambda: c.get_daily_summaries(week, d),
            "sleep": lambda: c.get_daily_sleep(d),
            "hrv": lambda: c.get_daily_hrv(d),
            "body_battery": lambda: c.get_daily_body_battery(week, d),
            "heart_rate_day": lambda: c.get_daily_heart_rate(d),
            "stress": lambda: c.get_daily_stress(week, d),
            "steps": lambda: c.get_daily_steps(week, d),
            "weight": lambda: c.get_weight_measurements(d - timedelta(days=60), d),
            "spo2": lambda: c.get_daily_spo2(d),
            "fitness_age": lambda: c.get_fitness_age(d),
            "hr_zones": lambda: c.get_heart_rate_zones(),
            "food_logs": lambda: c.get_daily_food_logs(d),
            "activities": lambda: c.search_activities(limit=5),
        }
        acts = None
        for name, fn in calls.items():
            try:
                v = fn()
            except Exception as e:  # noqa: BLE001 - rozpoznanie, chcemy zobaczyc kazdy blad
                print(f"\n== {name}: BLAD {getattr(e, 'status_code', '')} {str(e)[:150]}")
                continue
            if name == "activities":
                acts = v
            size = f", {len(v)} el." if isinstance(v, list) else ""
            print(f"\n== {name}: OK ({type(v).__name__}{size})")
            if fields(v):
                print("   pola:", ", ".join(fields(v)[:45]))
            print("  ", short(v))

        # tego nie ma w wrapperach - dane, z ktorych korzysta silnik decyzji
        for path in (f"/metrics-service/metrics/trainingstatus/aggregated/{d}",
                     f"/metrics-service/metrics/maxmet/daily/{d}/{d}",
                     f"/metrics-service/metrics/trainingreadiness/{d}",
                     "/metrics-service/metrics/racepredictions/latest"):
            try:
                print(f"\n== raw {path}: OK", short(c.get(path)))
            except Exception as e:  # noqa: BLE001
                print(f"\n== raw {path}: BLAD {getattr(e, 'status_code', '')}")

        if acts:
            a = acts[0] if isinstance(acts, list) else acts
            aid = a.get("activityId")
            print(f"\n== szczegoly aktywnosci {aid} {a.get('activityName')}")
            try:
                det = c.get_activity(aid)
                print("   pola:", ", ".join(fields(det)[:45]))
                print("   summaryDTO:", ", ".join(sorted((det.get("summaryDTO") or {}).keys())))
            except Exception as e:  # noqa: BLE001
                print("   BLAD", str(e)[:120])
            try:
                print("   plik FIT (zip):", len(c.download_activity(aid)), "bajtow")
            except Exception as e:  # noqa: BLE001
                print("   FIT BLAD", str(e)[:120])


if __name__ == "__main__":
    main()
