#!/usr/bin/env python3
"""
Arete - demon synchronizacji z Garmin Connect.

Jedyny proces, ktory rozmawia z Garminem (kontener `worker`). Obsluguje
wszystkie konta z podpietym Garminem, po kolei:

  1. Synchronizuje dane wedlug harmonogramu (domyslnie o 7:30 i 21:30)
     i wysyla na zegarek treningi ulozone w Kreatorze.
  2. Sprawdza co minute, czy ktos nie wcisnal przycisku w przegladarce -
     jesli tak, rusza od razu, z zakresem dni wybranym na stronie.
  3. W osobnym watku podpina nowe konta Garmina (login z ustawien konta,
     ewentualnie kod MFA) - garmin_link.py.

Tokeny Garmina leza w bazie zaszyfrowane; demon pobiera je z API na czas
przebiegu do prywatnego katalogu tymczasowego (GARMINTOKENS), a odswiezone
odsyla z powrotem. Hasel do Garmina nie ma nigdzie.

Logi:
  - na standardowe wyjscie (docker compose logs -f worker / journalctl),
  - do pliku logs/sync-RRRR-MM.log,
  - na biezaco do API, skad czyta je strona glowna ("Pokaz log").

Logi kazdego konta trafiaja do jego wlasnego podgladu na stronie.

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
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta

import garmin_link
from api_client import for_user
from dotenv import load_dotenv
from garminconnect.client import Client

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

# sesja HTTP w imieniu biezacego konta (user_id przestawiany w petli po kontach)
api = for_user(None)
SCRIPT_ENV: dict[str, str] = {}
TOKENS_EXPIRED = "Tokeny Garmina wygasly"     # komunikat z garmin_auth.get_client
BROKEN: list[str] = []
TMP_ROOT = os.getenv("ARETE_TOKENS_TMP") or ("/dev/shm" if os.path.isdir("/dev/shm") else None)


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
    if not api.user_id:
        _pending_log.clear()    # linie demona (poza kontem) zostaja w pliku i na stdout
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
    env = {**os.environ, **SCRIPT_ENV, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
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
    if any(TOKENS_EXPIRED in ln for ln in lines):
        BROKEN.append(TOKENS_EXPIRED)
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


def sync_personal(start: date, end: date) -> None:
    """Tryb oficjalnego Personal API: jeden skrypt na metryki i aktywnosci, bez wysylki na zegarek."""
    report(status="running", running="true", date_from=start.isoformat(), date_to=end.isoformat())
    log(f"start synchronizacji (Personal API): {start} -> {end}")
    ok, msg, out = run_script("garmin_personal_sync.py", ["--from", start.isoformat(), "--to", end.isoformat()])
    try:
        api.post(f"{API_URL}/api/plan/sync", timeout=30)
    except Exception as e:
        log(f"dopasowanie planu nieudane: {str(e)[:80]}")
    status = "ok" if ok else "failed"
    log(f"koniec, status: {status}")
    push_log(force=True)
    report(status=status, message=msg[:400], metrics_days=(end - start).days + 1,
           activities=saved_activities(out))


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


def library_once() -> None:
    """
    Porzadki w bibliotece treningow Garmin Connect: swieza lista do API,
    usuniecie zaznaczonych i (przy wlaczonym sprzataniu) treningow Arete
    starszych niz tydzien. Wynik widac na stronie Plan, nie w stanie synchronizacji.
    """
    ok, tail, _ = run_script("garmin_library.py", [])
    log(f"treningi w Garmin Connect: {'ok' if ok else 'BLAD'} - {tail}")
    push_log(force=True)


def ui_status() -> dict:
    """Stan z API: zgloszenia z przegladarki (synchronizacja, wysylka planu)."""
    try:
        return api.get(f"{API_URL}/api/sync/status", timeout=10).json()
    except Exception:
        return {}


# ---------- konta ----------

def accounts() -> list[dict]:
    r = for_user(None).get(f"{API_URL}/api/internal/connections", params={"provider": "garmin"},
                           timeout=20)
    r.raise_for_status()
    return [a for a in r.json() if a.get("status") == "linked"]


class AccountRun:
    """
    Kontekst przebiegu dla jednego konta: naglowek X-Arete-User, prywatny
    katalog z tokenami (tmpfs, 0700) i odeslanie odswiezonych tokenow.
    """

    def __init__(self, acc: dict):
        self.acc = acc

    def __enter__(self):
        push_log(force=True)
        self.dir = tempfile.mkdtemp(prefix="garmin-", dir=TMP_ROOT)
        api.user_id = self.acc["user_id"]
        SCRIPT_ENV.update(GARMINTOKENS=self.dir, ARETE_USER_ID=self.acc["user_id"])
        if self.personal:
            # klucz Personal API zamiast tokenow sesji; token okaziciela w self.dir
            SCRIPT_ENV["GARMIN_PERSONAL_API_KEY"] = self.acc["credentials"]
        else:
            c = Client()
            c.loads(self.acc["credentials"])
            c.dump(self.dir)
        return self

    @property
    def personal(self) -> bool:
        return self.acc.get("mode") == "personal"

    def __exit__(self, *exc):
        push_log(force=True)
        try:
            if self.personal:
                return False
            c = Client()
            c.load(self.dir)
            fresh = c.dumps()
            if fresh != self.acc["credentials"]:
                for_user(None).put(f"{API_URL}/api/internal/connections/garmin/{self.acc['user_id']}",
                                   json={"credentials": fresh, "status": "linked"}, timeout=20)
                self.acc["credentials"] = fresh
        except Exception as e:
            print(f"nie udalo sie odeslac tokenow ({self.acc['username']}): {str(e)[:80]}", flush=True)
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)
            api.user_id = None
            SCRIPT_ENV.clear()
        return False


def mark_broken(acc: dict, message: str) -> None:
    """Garmin odrzucil tokeny - konto musi podpiac Garmina ponownie."""
    try:
        for_user(None).put(f"{API_URL}/api/internal/connections/garmin/{acc['user_id']}",
                           json={"status": "error", "error": message[:300]}, timeout=20)
    except Exception:
        pass


def import_legacy_tokens() -> None:
    """
    Jednorazowo: tokeny z dysku workera (sprzed kont) trafiaja do konta
    wlasciciela, zeby Kuba nie musial podpinac Garmina od nowa. Do skutku -
    API odmawia, dopoki dane sprzed kont nie sa przepiete na prawdziwe konto.
    """
    marker = os.path.join(garmin_link.LEGACY_TOKEN_DIR, ".imported")
    if os.path.exists(marker) or not os.path.isdir(garmin_link.LEGACY_TOKEN_DIR):
        return
    try:
        c = Client()
        c.load(garmin_link.LEGACY_TOKEN_DIR)
        tokens = c.dumps()
    except Exception:
        return
    try:
        r = for_user(None).post(f"{API_URL}/api/internal/garmin/import-owner",
                                json={"tokens": tokens}, timeout=20)
    except Exception:
        return
    if r.status_code == 200:
        open(marker, "w").close()
        log("tokeny Garmina z dysku przypisane do konta wlasciciela")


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


def handle(acc: dict, args, scheduled: bool) -> None:
    """Zgloszenia z przegladarki tego konta albo przebieg z harmonogramu."""
    with AccountRun(acc) as run:
        st = ui_status()
        sync = (lambda a, b, *_: sync_personal(a, b)) if run.personal else sync_once
        if st.get("requested"):
            log(f"[{acc['username']}] zgloszenie z przegladarki")
            if st.get("requested_from"):
                start = date.fromisoformat(st["requested_from"])
                end = date.fromisoformat(st.get("requested_to") or date.today().isoformat())
            else:
                start, end = default_range(args.days)
            sync(start, end, bool(st.get("requested_only_missing")),
                 bool(st.get("requested_skip_partial")))
        elif st.get("push_requested"):
            if run.personal:
                log(f"[{acc['username']}] Personal API jest tylko do odczytu - wysylka na zegarek niedostepna")
                report(job="push", status="failed",
                       message="Wysyłka na zegarek wymaga trybu pełnego (login do Garmin Connect)")
            else:
                log(f"[{acc['username']}] zgloszenie wysylki planu z przegladarki")
                push_once(int(st.get("push_days") or 7))
        elif st.get("library_requested") and not run.personal:
            log(f"[{acc['username']}] zgloszenie z przegladarki: treningi w Garmin Connect")
            library_once()
        elif scheduled:
            log(f"[{acc['username']}] synchronizacja z harmonogramu")
            sync(*default_range(args.days))
            if not run.personal:
                library_once()      # sprzatanie starych treningow Arete


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="jeden przebieg dla kazdego konta i koniec")
    ap.add_argument("--hours", nargs="*", type=int, default=[7, 21],
                    help="godziny harmonogramu, domyslnie 7 i 21")
    ap.add_argument("--days", type=int, default=3,
                    help="ile dni wstecz synchronizowac przy kazdym przebiegu")
    args = ap.parse_args()

    if not wait_for_api():
        log("API nie odpowiada - koncze")
        sys.exit(1)

    if args.once:
        for acc in accounts():
            with AccountRun(acc) as run:
                (sync_personal if run.personal else sync_once)(*default_range(args.days))
        return

    threading.Thread(target=garmin_link.serve, args=(API_URL, log), daemon=True,
                     name="garmin-link").start()
    log(f"demon wystartowal, API {API_URL}, harmonogram: {args.hours}, "
        f"zgloszenia z przegladarki sprawdzane co {CHECK_EVERY_S} s")

    nxt = next_scheduled(args.hours)
    log(f"najblizsza planowana synchronizacja: {nxt:%Y-%m-%d %H:%M}")

    while True:
        scheduled = datetime.now() >= nxt
        try:
            import_legacy_tokens()
            for acc in accounts():
                BROKEN.clear()
                try:
                    handle(acc, args, scheduled)
                except Exception as e:
                    log(f"[{acc['username']}] blad: {str(e)[:150]}")
                if BROKEN:
                    mark_broken(acc, "Garmin wylogowal Arete - podepnij Garmina ponownie w ustawieniach")
        except Exception as e:
            log(f"blad petli: {str(e)[:150]}")
        if scheduled:
            nxt = next_scheduled(args.hours)
            log(f"nastepna planowana synchronizacja: {nxt:%Y-%m-%d %H:%M}")
        time.sleep(CHECK_EVERY_S)


if __name__ == "__main__":
    main()
