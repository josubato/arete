#!/usr/bin/env python3
"""
Arete - demon synchronizacji z Garmin Connect.

Dziala w tle na tej maszynie, na ktorej sa dane logowania do Garmina.
Robi dwie rzeczy:

  1. Synchronizuje dane wedlug harmonogramu (domyslnie o 7:30 i 21:00)
     i wysyla na zegarek treningi ulozone w Kreatorze.
  2. Sprawdza co minute, czy ktos nie wcisnal przycisku w przegladarce -
     jesli tak, rusza od razu.

Dane logowania zostaja tutaj. API ich nie zna i nigdy nie wykonuje zapytan
do Garmina - dostaje tylko gotowe wyniki. Dzieki temu kontener z aplikacja
mozna kiedys wystawic dalej bez wynoszenia hasel.

Uruchomienie recznie:
    python sync_daemon.py                  # praca ciagla
    python sync_daemon.py --once           # jeden przebieg i koniec
    python sync_daemon.py --hours 7 21     # wlasny harmonogram

Jako usluga systemd: patrz arete-sync.service obok tego pliku.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta

import requests
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(dotenv_path=os.path.join(HERE, "..", ".env"))

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")
PYTHON = sys.executable                 # ten sam interpreter, czyli venv
CHECK_EVERY_S = 60                      # jak czesto sprawdzac zgloszenia z UI


def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def report(**kwargs) -> None:
    """Zglasza stan do API. Blad zgloszenia nie moze przerwac synchronizacji."""
    try:
        requests.post(f"{API_URL}/api/sync/report", params=kwargs, timeout=10)
    except Exception as e:
        log(f"nie udalo sie zglosic stanu: {str(e)[:80]}")


def run_script(name: str, args: list[str]) -> tuple[bool, str, str]:
    """Uruchamia skrypt synchronizacji i zwraca (sukces, ostatnia linia, caly stdout)."""
    cmd = [PYTHON, os.path.join(HERE, name)] + args
    try:
        p = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                           timeout=45 * 60)
    except subprocess.TimeoutExpired:
        return False, f"{name}: przekroczony limit czasu", ""

    stdout = (p.stdout or "").strip()
    out = stdout.splitlines()
    tail = out[-1] if out else ""
    if p.returncode != 0:
        err = (p.stderr or "").strip().splitlines()
        return False, f"{name}: {(err[-1] if err else tail)[:200]}", stdout
    return True, tail, stdout


def saved_activities(stdout: str) -> int | None:
    """garmin_activities.py konczy sie linia 'Zapisano N aktywnosci.'"""
    m = re.search(r"Zapisano (\d+) aktywnosci", stdout)
    return int(m.group(1)) if m else None


def sync_once(days_back: int = 3) -> None:
    """
    Jeden przebieg. Domyslnie ostatnie trzy dni - z zapasem, bo Garmin
    czasem uzupelnia dane z opoznieniem, a zapis jest idempotentny.
    """
    log("start synchronizacji")
    report(status="running", running="true")

    start = (date.today() - timedelta(days=days_back - 1)).isoformat()
    problems = []

    ok_m, msg_m, _ = run_script("garmin_sync.py", ["--from", start])
    log(f"metryki: {'ok' if ok_m else 'blad'} - {msg_m}")
    if not ok_m:
        problems.append(msg_m)

    time.sleep(3)

    ok_a, msg_a, out_a = run_script("garmin_activities.py", ["--from", start])
    log(f"aktywnosci: {'ok' if ok_a else 'blad'} - {msg_a}")
    if not ok_a:
        problems.append(msg_a)

    time.sleep(3)

    # treningi ulozone w aplikacji (Kreator) - bez tego czekaly na reczne
    # uruchomienie garmin_push.py --custom
    ok_p, msg_p, _ = run_script("garmin_push.py", ["--custom"])
    log(f"wysylka z Kreatora: {'ok' if ok_p else 'blad'} - {msg_p}")
    if not ok_p:
        problems.append(msg_p)

    # dopasowanie wykonanych treningow do planu
    try:
        requests.post(f"{API_URL}/api/plan/sync", timeout=30)
    except Exception as e:
        log(f"dopasowanie planu nieudane: {str(e)[:80]}")

    status = "ok" if not problems else ("partial" if (ok_m or ok_a) else "failed")
    report(status=status, message=" | ".join(problems)[:400] or msg_m,
           metrics_days=days_back, activities=saved_activities(out_a))
    log(f"koniec, status: {status}")


def next_scheduled(hours: list[int]) -> datetime:
    now = datetime.now()
    today = [now.replace(hour=h, minute=30, second=0, microsecond=0) for h in hours]
    future = [t for t in today if t > now]
    if future:
        return min(future)
    return min(today) + timedelta(days=1)


def ui_requested() -> bool:
    try:
        r = requests.get(f"{API_URL}/api/sync/status", timeout=10)
        return bool(r.json().get("requested"))
    except Exception:
        return False


def wait_for_api(max_wait_s: int = 300) -> bool:
    """Po restarcie maszyny demon moze wstac przed kontenerami."""
    waited = 0
    while waited < max_wait_s:
        try:
            requests.get(f"{API_URL}/api/health", timeout=5)
            return True
        except Exception:
            time.sleep(10)
            waited += 10
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="jeden przebieg i koniec")
    ap.add_argument("--hours", nargs="*", type=int, default=[7, 21],
                    help="godziny harmonogramu, domyslnie 7 i 21")
    ap.add_argument("--days", type=int, default=3,
                    help="ile dni wstecz synchronizowac przy kazdym przebiegu")
    args = ap.parse_args()

    if not wait_for_api():
        log("API nie odpowiada - koncze")
        sys.exit(1)

    if args.once:
        sync_once(args.days)
        return

    log(f"demon wystartowal, harmonogram: {args.hours}, "
        f"zgloszenia z przegladarki sprawdzane co {CHECK_EVERY_S} s")

    nxt = next_scheduled(args.hours)
    log(f"najblizsza planowana synchronizacja: {nxt:%Y-%m-%d %H:%M}")

    while True:
        try:
            if ui_requested():
                log("zgloszenie z przegladarki")
                sync_once(args.days)
            elif datetime.now() >= nxt:
                log("synchronizacja z harmonogramu")
                sync_once(args.days)
                nxt = next_scheduled(args.hours)
                log(f"nastepna: {nxt:%Y-%m-%d %H:%M}")
        except Exception as e:
            log(f"blad petli: {str(e)[:150]}")
            report(status="failed", message=str(e)[:300])

        time.sleep(CHECK_EVERY_S)


if __name__ == "__main__":
    main()
