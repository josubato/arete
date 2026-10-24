#!/usr/bin/env python3
"""
Arete - demon synchronizacji z Garmin Connect.

Dziala w tle tam, gdzie sa dane logowania do Garmina (kontener `worker`
w docker compose albo usluga systemd). Robi dwie rzeczy:

  1. Synchronizuje dane wedlug harmonogramu (domyslnie o 7:30 i 21:00)
     i wysyla na zegarek treningi ulozone w Kreatorze.
  2. Sprawdza co minute, czy ktos nie wcisnal przycisku w przegladarce -
     jesli tak, rusza od razu, z zakresem dni wybranym na stronie.

Dane logowania zostaja tutaj. API ich nie zna i nigdy nie wykonuje zapytan
do Garmina - dostaje tylko gotowe wyniki. Dzieki temu kontener z aplikacja
mozna kiedys wystawic dalej bez wynoszenia hasel.

Logi:
  - na standardowe wyjscie (docker compose logs -f worker / journalctl),
  - do pliku logs/sync-RRRR-MM.log,
  - na biezaco do API, skad czyta je strona glowna ("Pokaz log").

Wysylka planu na zegarek dziala tylko na zadanie (przycisk na stronie Plan):
najblizsze 7 dni, wyslane zostaje tylko to, czego brakuje albo co sie zmienilo.

Uruchomienie recznie:
    python sync_daemon.py                  # praca ciagla
    python sync_daemon.py --once           # jeden przebieg i koniec
    python sync_daemon.py --hours 7 21     # wlasny harmonogram
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta

from api_client import api   # requests + token IAP w chmurze
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(dotenv_path=os.path.join(HERE, "..", ".env"))

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")
LOG_DIR = os.getenv("ARETE_LOG_DIR", os.path.join(HERE, "logs"))
PYTHON = sys.executable                 # ten sam interpreter, czyli venv
CHECK_EVERY_S = 60                      # jak czesto sprawdzac zgloszenia z UI
SCRIPT_TIMEOUT_S = 45 * 60
LOG_PUSH_EVERY_S = 3                    # jak czesto dosylac log do API

_pending_log: list[str] = []
_last_push = 0.0


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, f"sync-{datetime.now():%Y-%m}.log"),
                  "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    _pending_log.append(line + "\n")
    push_log()


def push_log(force: bool = False) -> None:
    """Dosyla zebrane linie do API co kilka sekund, zeby strona miala log na zywo."""
    global _last_push
    if not _pending_log or (not force and time.time() - _last_push < LOG_PUSH_EVERY_S):
        return
    chunk = "".join(_pending_log)
    _pending_log.clear()
    _last_push = time.time()
    try:
        api.post(f"{API_URL}/api/sync/log", json={"lines": chunk}, timeout=10)
    except Exception:
        pass   # log w pliku i na stdout zostaje, strona po prostu go nie zobaczy


def report(**kwargs) -> None:
    """Zglasza stan do API. Blad zgloszenia nie moze przerwac synchronizacji."""
    try:
        api.post(f"{API_URL}/api/sync/report", params=kwargs, timeout=10)
    except Exception as e:
        print(f"nie udalo sie zglosic stanu: {str(e)[:80]}", flush=True)


def run_script(name: str, args: list[str]) -> tuple[bool, str, str]:
    """
    Uruchamia skrypt synchronizacji, przekazujac kazda linie wyjscia do logu
    na biezaco. Zwraca (sukces, ostatnia linia, caly stdout).
    """
    cmd = [PYTHON, "-u", os.path.join(HERE, name)] + args
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    log(f"$ {name} {' '.join(args)}")

    p = subprocess.Popen(cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                         errors="replace", env=env)
    started = time.time()
    lines: list[str] = []
    for raw in p.stdout:
        line = raw.rstrip()
        if line:
            lines.append(line)
            log(f"  {line}")
        if time.time() - started > SCRIPT_TIMEOUT_S:
            p.kill()
            return False, f"{name}: przekroczony limit czasu", "\n".join(lines)
    p.wait()

    tail = lines[-1] if lines else ""
    if p.returncode != 0:
        return False, f"{name}: {tail[:200]}", "\n".join(lines)
    return True, tail, "\n".join(lines)


def saved_activities(stdout: str) -> int | None:
    """garmin_activities.py konczy sie linia 'Zapisano N aktywnosci.'"""
    m = re.search(r"Zapisano (\d+) aktywnosci", stdout)
    return int(m.group(1)) if m else None


def missing_days(start: date, end: date, include_partial: bool = True) -> list[date]:
    """
    Dni bez pelnych metryk wedlug API (albo, bez `include_partial`, tylko dni
    bez zadnych metryk). Zawsze tez dni pobrane przed swoim koncem ("stale" -
    np. rano, z niepelnymi krokami i kaloriami) i dzisiejszy, bo dopiero sie zapelnia.
    """
    r = api.get(f"{API_URL}/api/sync/coverage",
                     params={"date_from": start.isoformat(), "date_to": end.isoformat()},
                     timeout=20)
    r.raise_for_status()
    skip = ("full",) if include_partial else ("full", "partial")
    days = [date.fromisoformat(d["date"]) for d in r.json()["days"] if d["metrics"] not in skip]
    today = date.today()
    if start <= today <= end and today not in days:
        days.append(today)
    return sorted(days)


def sync_once(start: date, end: date, only_missing: bool = False,
              skip_partial: bool = False) -> None:
    """
    Jeden przebieg dla zakresu dni. Zapis w API jest idempotentny, wiec
    powtorne pobranie dnia niczego nie dubluje - `only_missing` oszczedza
    tylko czas i zapytania do Garmina. `skip_partial` (przycisk "Uzupelnij
    luki") pomija tez dni niepelne - tylko te, ktorych w bazie nie ma wcale.
    """
    report(status="running", running="true",
           date_from=start.isoformat(), date_to=end.isoformat())
    mode = " (tylko luki)" if skip_partial else " (tylko brakujace dni)" if only_missing else ""
    log(f"start synchronizacji: {start} -> {end}{mode}")
    problems = []

    metric_args = ["--from", start.isoformat(), "--to", end.isoformat(), "--yes"]
    act_start = start
    if only_missing:
        try:
            todo = missing_days(start, end, include_partial=not skip_partial)
            label = "dni bez danych" if skip_partial else "brakujace lub niepelne dni"
            log(f"{label}: {len(todo)} z {(end - start).days + 1}")
            metric_args = (["--dates", ",".join(d.isoformat() for d in todo), "--yes"]
                           if todo else [])
            # aktywnosci tylko od pierwszej luki - przy zakresie od poczatku
            # historii nie ma sensu pobierac calego roku
            if todo:
                act_start = todo[0]
        except Exception as e:
            log(f"nie udalo sie sprawdzic pokrycia, pobieram caly zakres: {str(e)[:80]}")

    ok_m, msg_m = True, "metryki: nic do pobrania"
    if metric_args:
        ok_m, msg_m, _ = run_script("garmin_sync.py", metric_args)
    log(f"metryki: {'ok' if ok_m else 'BLAD'} - {msg_m}")
    if not ok_m:
        problems.append(msg_m)

    time.sleep(3)

    # lista aktywnosci to jedno zapytanie na caly zakres - zawsze calosc
    ok_a, msg_a, out_a = run_script("garmin_activities.py",
                                    ["--from", act_start.isoformat(), "--to", end.isoformat()])
    log(f"aktywnosci: {'ok' if ok_a else 'BLAD'} - {msg_a}")
    if not ok_a:
        problems.append(msg_a)

    time.sleep(3)

    # treningi ulozone w aplikacji (Kreator)
    ok_p, msg_p, _ = run_script("garmin_push.py", ["--custom"])
    log(f"wysylka z Kreatora: {'ok' if ok_p else 'BLAD'} - {msg_p}")
    if not ok_p:
        problems.append(msg_p)

    # dopasowanie wykonanych treningow do planu
    try:
        api.post(f"{API_URL}/api/plan/sync", timeout=30)
    except Exception as e:
        log(f"dopasowanie planu nieudane: {str(e)[:80]}")

    status = "ok" if not problems else ("partial" if (ok_m or ok_a) else "failed")
    log(f"koniec, status: {status}")
    push_log(force=True)
    report(status=status, message=" | ".join(problems)[:400] or msg_m,
           metrics_days=(end - start).days + 1, activities=saved_activities(out_a))


def default_range(days_back: int) -> tuple[date, date]:
    """Domyslnie ostatnie dni - z zapasem, bo Garmin uzupelnia dane z opoznieniem."""
    today = date.today()
    return today - timedelta(days=days_back - 1), today


def next_scheduled(hours: list[int]) -> datetime:
    now = datetime.now()
    today = [now.replace(hour=h, minute=30, second=0, microsecond=0) for h in hours]
    future = [t for t in today if t > now]
    if future:
        return min(future)
    return min(today) + timedelta(days=1)


def push_once(days: int) -> None:
    """
    Wysylka planu na zegarek: najblizsze `days` dni, tylko brakujace sesje
    i te, ktore sie zmienily (w tym dzisiejsza zlagodzona po slabej nocy).
    """
    report(status="running", running="true", job="push")
    log(f"wysylka planu na zegarek: najblizsze {days} dni")
    ok, tail, _ = run_script("garmin_push.py", ["--window", str(days)])
    log(f"wysylka: {'ok' if ok else 'BLAD'} - {tail}")
    push_log(force=True)
    report(job="push", status="ok" if ok else "failed", message=tail[:400])


def ui_status() -> dict:
    """Stan z API: zgloszenia z przegladarki (synchronizacja, wysylka planu)."""
    try:
        return api.get(f"{API_URL}/api/sync/status", timeout=10).json()
    except Exception:
        return {}


def wait_for_api(max_wait_s: int = 300) -> bool:
    """Po restarcie maszyny demon moze wstac przed kontenerami."""
    waited = 0
    while waited < max_wait_s:
        try:
            api.get(f"{API_URL}/api/health", timeout=5)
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
        sync_once(*default_range(args.days))
        return

    log(f"demon wystartowal, API {API_URL}, harmonogram: {args.hours}, "
        f"zgloszenia z przegladarki sprawdzane co {CHECK_EVERY_S} s")

    nxt = next_scheduled(args.hours)
    log(f"najblizsza planowana synchronizacja: {nxt:%Y-%m-%d %H:%M}")

    while True:
        try:
            st = ui_status()
            req = st if st.get("requested") else None
            if req:
                log("zgloszenie z przegladarki")
                if req.get("requested_from"):
                    start = date.fromisoformat(req["requested_from"])
                    end = date.fromisoformat(req.get("requested_to") or date.today().isoformat())
                else:
                    start, end = default_range(args.days)
                sync_once(start, end, bool(req.get("requested_only_missing")),
                          bool(req.get("requested_skip_partial")))
            elif st.get("push_requested"):
                log("zgloszenie wysylki planu z przegladarki")
                push_once(int(st.get("push_days") or 7))
            elif datetime.now() >= nxt:
                log("synchronizacja z harmonogramu")
                sync_once(*default_range(args.days))
                nxt = next_scheduled(args.hours)
                log(f"nastepna: {nxt:%Y-%m-%d %H:%M}")
        except Exception as e:
            log(f"blad petli: {str(e)[:150]}")
            push_log(force=True)
            report(status="failed", message=str(e)[:300])

        time.sleep(CHECK_EVERY_S)


if __name__ == "__main__":
    main()
