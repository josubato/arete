"""
Arete - synchronizacja danych z Garmin Connect.

Uzycie:
  1. Skopiuj .env.example -> .env w katalogu glownym repo, uzupelnij GARMIN_EMAIL/PASSWORD
  2. pip install -r requirements.txt
  3. python garmin_sync.py            # sync za wczoraj + dzis
     python garmin_sync.py 2026-05-20 # sync za konkretny dzien

Pierwsze uruchomienie loguje sie hasl em (mozliwe MFA - kod przyjdzie na maila),
tokeny sesji zapisuja sie w ~/.garth i kolejne uruchomienia ida bez hasla.

Dane trafiaja do API Arete (POST /api/metrics), wiec API musi dzialac
(docker compose up).
"""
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


def safe(fn, *args, default=None):
    """Garmin API bywa kaprysny - pojedynczy brakujacy endpoint nie wywala calego syncu."""
    try:
        return fn(*args)
    except Exception as e:
        print(f"  [warn] {fn.__name__}: {e}")
        return default


def sync_day(client: Garmin, day: date, prefix: str = "") -> None:
    iso = day.isoformat()
    print(f"{prefix}Sync {iso}...")

    payload: dict = {"date": iso, "source": "garmin"}
    # surowe odpowiedzi Garmina - API trzyma je zaszyfrowane (przeliczenie bez ponownego pobierania)
    raw: dict = {}

    sleep = raw["sleep"] = safe(client.get_sleep_data, iso, default={}) or {}
    daily_sleep = (sleep.get("dailySleepDTO") or {})
    if daily_sleep.get("sleepTimeSeconds"):
        payload["sleep_hours"] = round(daily_sleep["sleepTimeSeconds"] / 3600, 2)
    scores = daily_sleep.get("sleepScores") or {}
    overall = (scores.get("overall") or {}).get("value")
    if overall:
        payload["sleep_score"] = overall
    if daily_sleep.get("deepSleepSeconds"):
        payload["sleep_deep_min"] = int(daily_sleep["deepSleepSeconds"] / 60)

    hrv = raw["hrv"] = safe(client.get_hrv_data, iso, default={}) or {}
    hrv_summary = hrv.get("hrvSummary") or {}
    if hrv_summary.get("lastNightAvg"):
        payload["hrv_overnight_ms"] = hrv_summary["lastNightAvg"]

    stats = raw["stats"] = safe(client.get_stats, iso, default={}) or {}
    if stats.get("restingHeartRate"):
        payload["rhr"] = stats["restingHeartRate"]
    if stats.get("totalKilocalories"):
        payload["calories_burned_total"] = int(stats["totalKilocalories"])
    if stats.get("activeKilocalories"):
        payload["calories_burned_active"] = int(stats["activeKilocalories"])
    if stats.get("averageStressLevel") is not None and stats["averageStressLevel"] >= 0:
        payload["stress_avg"] = int(stats["averageStressLevel"])
    if stats.get("totalSteps"):
        payload["steps"] = stats["totalSteps"]
    # UWAGA: bodyBatteryMostRecentValue to OSTATNI odczyt dnia (wieczorny),
    # nie poranny. Bierzemy maksimum z przebiegu dobowego - po nocy regeneracji
    # szczyt wypada rano tuz po przebudzeniu.
    bb = raw["body_battery"] = safe(client.get_body_battery, iso, iso, default=None)
    bb_morning = None
    if bb and isinstance(bb, list) and bb:
        readings = (bb[0] or {}).get("bodyBatteryValuesArray") or []
        vals = [r[1] for r in readings if isinstance(r, (list, tuple)) and len(r) > 1
                and isinstance(r[1], (int, float))]
        if vals:
            bb_morning = int(max(vals))
    if bb_morning is None and stats.get("bodyBatteryHighestValue"):
        bb_morning = int(stats["bodyBatteryHighestValue"])
    if bb_morning is not None:
        payload["body_battery_morning"] = bb_morning
    if stats.get("bodyBatteryMostRecentValue"):
        payload["body_battery_evening"] = stats["bodyBatteryMostRecentValue"]

    # VO2max biegowy - Garmin aktualizuje go po biegach, nie codziennie
    vo2 = raw["max_metrics"] = safe(client.get_max_metrics, iso, default=None)
    if isinstance(vo2, list) and vo2:
        generic = (vo2[0] or {}).get("generic") or {}
        val = generic.get("vo2MaxPreciseValue") or generic.get("vo2MaxValue")
        if val:
            payload["vo2max_running"] = round(float(val), 1)

    status = raw["training_status"] = safe(client.get_training_status, iso, default={}) or {}
    latest = (status.get("mostRecentTrainingStatus") or {}).get("latestTrainingStatusData") or {}
    for _, v in latest.items():
        if v.get("trainingStatusFeedbackPhrase"):
            payload["training_status"] = v["trainingStatusFeedbackPhrase"]
            break

    # Prognozy wyscigowe Garmina.
    #
    # UWAGA: wywolane bez argumentow zwracaja BIEZACE prognozy, niezaleznie
    # od synchronizowanego dnia - wpisanie ich do kazdego dnia wstecz dawaloby
    # plaska linie z dzisiejsza wartoscia i falszywy obraz historii.
    # Dlatego probujemy najpierw wariantu z zakresem dat, a jesli biblioteka
    # go nie wspiera, zapisujemy prognoze wylacznie dla dnia dzisiejszego.
    preds = None
    try:
        hist = client.get_race_predictions(startdate=iso, enddate=iso, _type="daily")
        if isinstance(hist, list) and hist:
            preds = hist[0]
        elif isinstance(hist, dict):
            preds = hist
    except Exception:
        preds = None

    if preds is None and day == date.today():
        preds = safe(client.get_race_predictions, default=None)

    raw["race_predictions"] = preds
    if isinstance(preds, dict):
        for src, dst in [("time5K", "race_pred_5k_s"), ("time10K", "race_pred_10k_s"),
                         ("timeHalfMarathon", "race_pred_half_s"),
                         ("timeMarathon", "race_pred_marathon_s")]:
            v = preds.get(src)
            if v:
                payload[dst] = int(v)

    r = api.post(f"{API_URL}/api/metrics", json={**payload, "raw": raw}, timeout=15)
    r.raise_for_status()
    print(f"  zapisano: {sorted(k for k in payload if k not in ('date', 'source'))}")


def build_day_list() -> list[date]:
    """
    bez argumentow                    -> wczoraj + dzis
    garmin_sync.py 2026-08-20         -> ten jeden dzien
    garmin_sync.py --days 120         -> ostatnie 120 dni (od najstarszego)
    garmin_sync.py --from 2026-05-01 --to 2026-05-31
    garmin_sync.py --dates 2026-09-02,2026-09-05   -> konkretne dni (demon: tylko brakujace)
    garmin_sync.py --missing          -> dni bez metryk od poczatku historii w bazie
    """
    args = sys.argv[1:]
    today = date.today()

    if "--missing" in args:
        r = api.get(f"{API_URL}/api/sync/gaps", timeout=20)
        r.raise_for_status()
        gaps = r.json()
        print(f"Luki w bazie ({gaps['from']} -> {gaps['to']}): {gaps['count']} dni")
        return [date.fromisoformat(d) for d in gaps["days"]]

    if "--dates" in args:
        raw = args[args.index("--dates") + 1]
        return sorted(date.fromisoformat(d) for d in raw.split(",") if d.strip())

    if "--days" in args:
        n = int(args[args.index("--days") + 1])
        return [today - timedelta(days=i) for i in range(n - 1, -1, -1)]

    if "--from" in args:
        start = date.fromisoformat(args[args.index("--from") + 1])
        end = date.fromisoformat(args[args.index("--to") + 1]) if "--to" in args else today
        span = (end - start).days
        return [start + timedelta(days=i) for i in range(span + 1)]

    if args and not args[0].startswith("--"):
        return [date.fromisoformat(args[0])]

    return [today - timedelta(days=1), today]


def main():
    days = build_day_list()
    if not days:
        print("Nic do pobrania - w bazie nie ma luk.")
        return
    delay = float(os.getenv("ARETE_SYNC_DELAY", "2.5"))

    # pytanie tylko przy recznym uruchomieniu w terminalu - demon nie ma
    # klawiatury i input() konczylby sie bledem
    ask = sys.stdin.isatty() and "--yes" not in sys.argv
    if len(days) > 10:
        est = len(days) * (delay + 1.5) / 60
        print(f"Do pobrania: {len(days)} dni ({days[0]} -> {days[-1]}).")
        print(f"Pauza {delay}s miedzy dniami, szacowany czas ~{est:.0f} min.")
        if ask and input("Kontynuowac? [t/N] ").strip().lower() not in ("t", "y", "tak"):
            sys.exit("Przerwano.")

    client = get_client()
    ok, failed = 0, []

    for i, d in enumerate(days, 1):
        try:
            sync_day(client, d, prefix=f"[{i}/{len(days)}] ")
            ok += 1
        except Exception as e:
            msg = str(e)
            failed.append(d)
            print(f"  [blad] {d}: {msg[:120]}")
            if "429" in msg or "Too Many" in msg:
                print("  Rate limit - pauza 60 s i probuje dalej...")
                time.sleep(60)
        if i < len(days):
            time.sleep(delay)

    print(f"\nGotowe: {ok}/{len(days)} dni zapisanych.")
    if failed:
        print("Nieudane dni (mozesz powtorzyc pojedynczo):")
        for d in failed:
            print(f"  python garmin_sync.py {d}")


if __name__ == "__main__":
    main()
