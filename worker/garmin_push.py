"""
Arete - wypychanie zaplanowanych treningow do Garmin Connect.

Tworzy w Garmin Connect strukturalne treningi (workouts) i przypisuje je do
konkretnych dni w kalendarzu. Zegarek pobiera je przy synchronizacji i prowadzi
przez trening krok po kroku: rozgrzewka, czesc glowna, schladzanie, z celami
tetna i dystansu.

Uzycie:
  python garmin_push.py --dry-run          # pokaz co zostanie wyslane, nic nie wysylaj
  python garmin_push.py --days 14          # wyslij plan na najblizsze 14 dni
  python garmin_push.py --days 14 --force  # nadpisz treningi juz wyslane

WAZNE - ograniczenia, o ktorych warto wiedziec zanim uruchomisz:

  1. To jest nieoficjalne API. Tworzenie treningow jest slabiej udokumentowane
     niz odczyt danych i struktura moze sie zmienic. Dlatego domyslnie
     uruchamiamy z --dry-run i wysylamy pojedynczy trening na probe, zanim
     wypchniemy caly plan.

  2. Animacji cwiczen silowych nie da sie wgrac wlasnych. Zegarek pokazuje
     animacje z wbudowanego katalogu Garmina, dopasowane po identyfikatorze
     cwiczenia (np. BENCH_PRESS). Jesli cwiczenia nie ma w katalogu, zostanie
     krok bez animacji, z sama nazwa i liczba powtorzen.

  3. Kroki silowe w Garminie licza powtorzenia albo czas, ale nie przechowuja
     ciezaru w kilogramach w sposob, ktory zegarek pokaze w trakcie serii.
     Ciezar dopisujemy do nazwy kroku.
"""
import argparse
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

from garmin_api import describe  # warstwa zgodnosci, uzywana przez inne skrypty

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

API_URL = os.getenv("ARETE_API_URL", "http://localhost:8000")
TOKEN_DIR = os.path.expanduser("~/.garth")

# Strefy robocze planu Feniks (Karvonen: HRmax 196, HRrest 47).
# Z2 136-151 - gorna granica jako limit biegu spokojnego.
EASY_HR_MAX = 151
MP_HR = (151, 166)      # Z3 - tempo

WARMUP_NOTE = (
    "Wymachy noga przod-tyl 10x, wymachy bok 10x, high knees 20 m, "
    "butt kicks 20 m, A-skip 20 m, knee-to-wall 10x, 2-3 przyspieszenia 50 m."
)

# Identyfikatory cwiczen z katalogu Garmina - dzieki nim zegarek pokaze animacje.
# Nazwy zweryfikowane pobieznie; jesli ktores nie zadziala, krok i tak powstanie,
# tylko bez animacji.
def load_catalog() -> dict | None:
    """Katalog cwiczen pobrany przez garmin_exercises.py, jesli istnieje."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exercises.json")
    if os.path.exists(path):
        import json
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            return None
    return None


CATALOG = load_catalog()


def find_in_catalog(name: str) -> tuple[str, str] | None:
    """Szuka cwiczenia w pobranym katalogu po slowach z nazwy."""
    if not CATALOG:
        return None
    words = [w for w in name.lower().replace("-", " ").split() if len(w) > 3]
    best = None
    for cat, items in CATALOG.items():
        for ex in items:
            low = ex.lower()
            score = sum(1 for w in words if w in low)
            if score and (best is None or score > best[0]):
                best = (score, cat, ex)
    return (best[1], best[2]) if best else None


# Pary (category, exerciseName) z katalogu Garmina.
# Oznaczone [ok] pochodza z prawdziwych treningow na tym koncie i sa pewne.
# Pozostale to najlepsze dopasowanie po nazwie - jesli ktores nie zadziala,
# zegarek pokaze krok bez animacji, ale trening zadziala.
EXERCISE_MAP = {
    "wyciskanie":     ("BENCH_PRESS", "BARBELL_BENCH_PRESS"),        # [ok]
    "dipy":           ("TRICEPS_EXTENSION", "BODY_WEIGHT_DIP"),      # [ok]
    "podciaganie":    ("PULL_UP", "PULL_UP"),
    "lat":            ("PULL_UP", "KNEELING_LAT_PULLDOWN"),          # [ok]
    "ohp":            ("SHOULDER_PRESS", "BARBELL_OVERHEAD_PRESS"),
    "biceps":         ("CURL", "BARBELL_BICEPS_CURL"),
    "triceps":        ("TRICEPS_EXTENSION", "CABLE_KICKBACK"),       # [ok]
    "plank":          ("PLANK", "PLANK"),
    "wioslowanie":    ("ROW", "BARBELL_ROW"),
    "face pull":      ("ROW", "FACE_PULL"),
    "wznosy bokiem":  ("LATERAL_RAISE", "LATERAL_RAISE"),
    "glute bridge":   ("HIP_RAISE", "GLUTE_BRIDGE"),
    "bss":            ("LUNGE", "BULGARIAN_SPLIT_SQUAT"),
    "przysiad bulgarski": ("LUNGE", "BULGARIAN_SPLIT_SQUAT"),
    "nordic":         ("CURL", "NORDIC_HAMSTRING_CURL"),
    "wspiecia":       ("CALF_RAISE", "STANDING_CALF_RAISE"),
    "clamshell":      ("HIP_RAISE", "CLAM"),
    # core
    "hanging leg":    ("HIP_RAISE", "HANGING_KNEE_RAISE"),
    "hanging knee":   ("HIP_RAISE", "HANGING_KNEE_RAISE"),
    "russian twist":  ("CORE", "RUSSIAN_TWIST"),
    "mountain climb": ("CORE", "MOUNTAIN_CLIMBER"),
    "hollow hold":    ("CORE", "HOLLOW_HOLD"),
    "plank boczny":   ("PLANK", "SIDE_PLANK"),
    "dead bug":       ("CORE", "DEAD_BUG"),
    "bird dog":       ("CORE", "BIRD_DOG"),
    "single-leg balance": ("BALANCE", "SINGLE_LEG_BALANCE"),
}


def get_client() -> Garmin:
    client = Garmin(os.getenv("GARMIN_EMAIL"), os.getenv("GARMIN_PASSWORD"))
    try:
        client.login(TOKEN_DIR)
    except Exception:
        client.login()
        if hasattr(client, "garth"):
            client.garth.dump(TOKEN_DIR)
    return client


# ---------- budowanie struktury treningu ----------

# Garmin wymaga w wielu polach zarowno klucza tekstowego, jak i identyfikatora
# liczbowego. Sam klucz konczy sie bledem 400. Ponizsze wartosci sa stalymi
# uzywanymi przez Connect - jesli ktoras nie pasuje, dump_workout.py pokaze
# poprawna na przykladzie istniejacego treningu.
KILOGRAM = {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0}

STEP_TYPE_IDS = {
    "warmup": 1, "cooldown": 2, "interval": 3,
    "recovery": 4, "rest": 5, "repeat": 6,
}

END_CONDITION_IDS = {
    "lap.button": 1, "time": 2, "distance": 3,
    "calories": 4, "heart.rate": 6, "power": 7,
    "reps": 10, "iterations": 7,
}

TARGET_TYPE_IDS = {
    "no.target": 1, "power.zone": 2, "cadence.zone": 3,
    "heart.rate.zone": 4, "speed.zone": 5, "pace.zone": 6,
}


def step(order: int, step_type: str, name: str, *,
         end_condition: str = "lap.button", end_value: float | None = None,
         hr_low: int | None = None, hr_high: int | None = None) -> dict:
    """
    Pojedynczy krok treningu.

    end_condition: "lap.button" (recznie), "distance" (metry),
                   "time" (sekundy), "reps" (powtorzenia)
    step_type:     "warmup", "interval", "recovery", "cooldown", "rest"
    """
    s: dict = {
        "type": "ExecutableStepDTO",
        "stepId": None,
        "stepOrder": order,
        "stepType": {
            "stepTypeId": STEP_TYPE_IDS.get(step_type, 3),
            "stepTypeKey": step_type,
            "displayOrder": STEP_TYPE_IDS.get(step_type, 3),
        },
        "childStepId": None,
        "description": name,
        "endCondition": {
            "conditionTypeId": END_CONDITION_IDS.get(end_condition, 1),
            "conditionTypeKey": end_condition,
            "displayOrder": END_CONDITION_IDS.get(end_condition, 1),
            "displayable": True,
        },
        "endConditionValue": end_value,
        "preferredEndConditionUnit": None,
        "endConditionCompare": None,
        "endConditionZone": None,
    }

    if hr_low is not None and hr_high is not None:
        s["targetType"] = {
            "workoutTargetTypeId": TARGET_TYPE_IDS["heart.rate.zone"],
            "workoutTargetTypeKey": "heart.rate.zone",
            "displayOrder": TARGET_TYPE_IDS["heart.rate.zone"],
        }
        s["targetValueOne"] = hr_low
        s["targetValueTwo"] = hr_high
    else:
        s["targetType"] = {
            "workoutTargetTypeId": TARGET_TYPE_IDS["no.target"],
            "workoutTargetTypeKey": "no.target",
            "displayOrder": TARGET_TYPE_IDS["no.target"],
        }
        s["targetValueOne"] = None
        s["targetValueTwo"] = None

    # pola obecne w kazdym kroku prawdziwego treningu - strokeType
    # i equipmentType musza byc obiektami, nie None
    s.update({
        "targetValueUnit": None,
        "zoneNumber": None,
        "secondaryTargetType": None,
        "secondaryTargetValueOne": None,
        "secondaryTargetValueTwo": None,
        "secondaryTargetValueUnit": None,
        "secondaryZoneNumber": None,
        "endConditionZone": None,
        "strokeType": {"strokeTypeId": 0, "strokeTypeKey": None, "displayOrder": 0},
        "equipmentType": {"equipmentTypeId": 0, "equipmentTypeKey": None, "displayOrder": 0},
        "category": None,
        "exerciseName": None,
        "workoutProvider": None,
        "providerExerciseSourceId": None,
        "weightValue": -1.0,
        "weightUnit": KILOGRAM,
    })
    return s


# Wartosci odczytane z prawdziwych treningow w bibliotece Garmina.
# UWAGA: dla silowni sportTypeId to 5, a nie 13 - zla wartosc powodowala,
# ze zegarek oznaczal trening jako niekompatybilny.
SPORT_TYPES = {
    "running":           {"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1},
    "strength_training": {"sportTypeId": 5, "sportTypeKey": "strength_training",
                          "displayOrder": 4},
}


def envelope(title: str, sport_key: str, steps: list) -> dict:
    """
    Koperta treningu odwzorowana z istniejacych treningow pobranych z konta,
    zeby format zgadzal sie z tym, czego oczekuje Connect i zegarek.
    """
    sport = SPORT_TYPES[sport_key]
    def total_time(sts) -> int:
        t = 0
        for st in sts:
            if st.get("type") == "RepeatGroupDTO":
                t += int(st.get("numberOfIterations") or 1) * total_time(
                    st.get("workoutSteps") or [])
            elif (st.get("endCondition") or {}).get("conditionTypeKey") == "time":
                t += int(st.get("endConditionValue") or 0)
        return t

    duration = total_time(steps)
    return {
        "workoutId": None,
        "ownerId": None,
        "workoutName": title[:80],
        "description": "Arete",
        "updatedDate": None,
        "createdDate": None,
        "sportType": sport,
        "subSportType": None,
        "trainingPlanId": None,
        "author": None,
        "sharedWithUsers": None,
        "estimatedDurationInSecs": duration or 0,
        "estimatedDistanceInMeters": None,
        "poolLength": None,
        "poolLengthUnit": None,
        "locale": None,
        "workoutProvider": None,
        "workoutSourceId": None,
        "avgTrainingSpeed": 0.0,
        "estimateType": None,
        "estimatedDistanceUnit": {"unitId": None, "unitKey": None, "factor": None},
        "shared": False,
        "workoutSegments": [{
            "segmentOrder": 1,
            "sportType": sport,
            "poolLengthUnit": None,
            "poolLength": None,
            "avgTrainingSpeed": None,
            "estimatedDurationInSecs": None,
            "estimatedDistanceInMeters": None,
            "estimatedDistanceUnit": None,
            "estimateType": None,
            "description": None,
            "workoutSteps": steps,
        }],
    }


def build_run(title: str, distance_km: float | None, minutes: int | None,
              kind: str, note: str | None = None) -> dict:
    """Trening biegowy: rozgrzewka marszowa, czesc glowna z celem tetna, schladzanie."""
    steps = [
        step(1, "warmup", f"Rozgrzewka 8 min. {WARMUP_NOTE}",
             end_condition="time", end_value=8 * 60),
    ]

    if kind in ("tempo", "test"):
        # akcent / test: opis sesji w nazwie kroku, czesc glowna na przycisk
        # okrazenia - odcinki i przerwy odliczasz sam, zegarek mierzy tetno
        steps.append(step(2, "interval", (note or title)[:100],
                          end_condition="lap.button"))
        steps.append(step(3, "cooldown", "Schladzanie 5 min marsz",
                          end_condition="time", end_value=5 * 60))
        return envelope(title, "running", steps)

    if kind == "mp":
        # bieg z blokiem w tempie maratonskim
        steps.append(step(2, "interval", "Rozbieg spokojnie",
                          end_condition="distance", end_value=5000,
                          hr_low=120, hr_high=EASY_HR_MAX))
        steps.append(step(3, "interval", "Blok w tempie maratonskim 5 km",
                          end_condition="distance", end_value=5000,
                          hr_low=MP_HR[0], hr_high=MP_HR[1]))
        rest_km = max(1.0, (distance_km or 17) - 10)
        steps.append(step(4, "interval", "Wybieg spokojnie",
                          end_condition="distance", end_value=int(rest_km * 1000),
                          hr_low=120, hr_high=EASY_HR_MAX))
        steps.append(step(5, "cooldown", "Schladzanie 5 min marsz",
                          end_condition="time", end_value=5 * 60))
    else:
        if distance_km:
            steps.append(step(2, "interval", f"Bieg spokojny, tetno ponizej {EASY_HR_MAX}",
                              end_condition="distance", end_value=int(distance_km * 1000),
                              hr_low=110, hr_high=EASY_HR_MAX))
        else:
            steps.append(step(2, "interval", f"Bieg spokojny, tetno ponizej {EASY_HR_MAX}",
                              end_condition="time", end_value=(minutes or 30) * 60,
                              hr_low=110, hr_high=EASY_HR_MAX))
        steps.append(step(3, "cooldown", "Schladzanie 5 min marsz",
                          end_condition="time", end_value=5 * 60))

    return envelope(title, "running", steps)


def repeat_group(order: int, child_id: int, iterations: int, inner: list) -> dict:
    """
    Grupa powtorzen - tak Garmin zapisuje serie cwiczenia. W srodku siedzi
    krok cwiczenia i krok przerwy, powtarzane `iterations` razy.
    Plaska lista osobnych serii wygladala inaczej niz treningi tworzone
    w aplikacji, wiec odwzorowujemy ich strukture.
    """
    return {
        "type": "RepeatGroupDTO",
        "stepId": None,
        "stepOrder": order,
        "stepType": {"stepTypeId": 6, "stepTypeKey": "repeat", "displayOrder": 6},
        "childStepId": child_id,
        "numberOfIterations": iterations,
        "smartRepeat": False,
        "endCondition": {
            "conditionTypeId": 7, "conditionTypeKey": "iterations",
            "displayOrder": 7, "displayable": False,
        },
        "endConditionValue": float(iterations),
        "preferredEndConditionUnit": None,
        "endConditionCompare": None,
        "endConditionZone": None,
        "skipLastRestStep": None,
        "workoutSteps": inner,
    }


def build_strength(title: str, exercises: list[tuple],
                   weights: dict[str, float] | None = None) -> dict:
    """
    Trening silowy w strukturze grup powtorzen.

    exercises: lista krotek
        (nazwa, serie, powtorzenia)                  - cwiczenie na powtorzenia
        (nazwa, serie, sekundy, "time")              - cwiczenie na czas
        (nazwa, serie, powtorzenia, "reps", przerwa) - wlasna dlugosc przerwy
    weights:   opcjonalnie nazwa cwiczenia -> ciezar w kg
    """
    weights = weights or {}

    warm = step(1, "warmup", "Rozgrzewka: krazenia, mobilnosc, lekkie serie",
                end_condition="time", end_value=8 * 60)
    warm["category"] = "CARDIO"
    warm["exerciseName"] = ""
    steps = [warm]

    order = 2
    child = 1
    for item in exercises:
        name, sets, amount = item[0], item[1], item[2]
        mode = item[3] if len(item) > 3 else "reps"
        rest_s = float(item[4]) if len(item) > 4 else 90.0
        # zakres powtorzen i RIR z planu - zegarek dostaje jedna liczbe, reszta w opisie
        note = item[5] if len(item) > 5 and item[5] else None

        hit = find_in_catalog(name)
        if hit:
            cat, ex = hit
        else:
            # najdluzszy pasujacy klucz - inaczej "OHP - wyciskanie nad glowe"
            # trafiloby w "wyciskanie" i wyszloby wyciskanie na lawce
            low = name.lower()
            matches = [k for k in EXERCISE_MAP if k in low]
            key = max(matches, key=len) if matches else None
            cat, ex = EXERCISE_MAP.get(key, (None, None))

        group_order = order
        order += 1

        work = step(order, "interval", f"{name} · {note}"[:100] if note else name,
                    end_condition="time" if mode == "time" else "reps",
                    end_value=float(amount))
        work["childStepId"] = child
        if cat:
            work["category"] = cat
            work["exerciseName"] = ex
        else:
            work["category"] = "CARDIO"
            work["exerciseName"] = ""
        kg = weights.get(name)
        if kg:
            work["weightValue"] = float(kg)
        order += 1

        rest_label = f"{rest_s / 60:g} min" if rest_s >= 120 else f"{int(rest_s)} s"
        rest = step(order, "rest", f"Przerwa {rest_label}",
                    end_condition="time", end_value=rest_s)
        rest["childStepId"] = child
        order += 1

        steps.append(repeat_group(group_order, child, sets, [work, rest]))
        child += 1

    cool = step(order, "cooldown", "Rozciaganie 10 min",
                end_condition="time", end_value=10 * 60)
    cool["category"] = "CARDIO"
    cool["exerciseName"] = ""
    steps.append(cool)

    return envelope(title, "strength_training", steps)


# --- Sesje silowe z planu ---
#
# Format: (nazwa, serie, powtorzenia)                      cwiczenie na powtorzenia
#         (nazwa, serie, sekundy, "time")                  cwiczenie na czas
#         (nazwa, serie, ilosc, tryb, przerwa_w_sekundach) wlasna przerwa
#
# Zakresy powtorzen z planu (np. 8-10) zapisujemy jako srodek zakresu -
# zegarek potrzebuje jednej liczby. Podciaganie i dipy sa "na maksa",
# wiec podana liczba jest orientacyjna.

SESSION_A = [
    # czesc glowna - gora, RPE 7
    ("Wyciskanie sztangi na lawce", 3, 9),
    ("Wioslowanie sztanga w opadzie", 3, 10),
    ("OHP nad glowe", 3, 9),
    ("Podciaganie (lub lat pulldown 3x10)", 3, 8),
    ("Dipy lub pompki", 3, 10),
    ("Face pulls", 3, 15),
    ("Wznosy bokiem hantli", 3, 13),
    ("Biceps - uginanie", 3, 10),
    ("Triceps - wyciag", 3, 12, "reps", 60),
    # core B
    ("Hanging leg raises", 3, 10, "reps", 60),
    ("Russian twists", 3, 20, "reps", 60),
    ("Mountain climbers", 3, 30, "time", 45),
    ("Hollow hold", 3, 30, "time", 45),
]

SESSION_B = [
    # prewencja - bez ciezkich nog
    ("Glute bridge", 3, 15),
    ("BSS - przysiad bulgarski", 2, 10),
    ("Nordic curl - negatywy", 3, 7),
    ("Wspiecia na palce jednonoz", 3, 15),
    ("Clamshells z tasma", 3, 15, "reps", 60),
    ("Single-leg balance oczy zamkniete", 3, 30, "time", 30),
    # core A
    ("Plank", 3, 60, "time", 45),
    ("Plank boczny", 3, 40, "time", 45),
    ("Dead bug", 3, 10, "reps", 45),
    ("Bird dog", 3, 10, "reps", 45),
]


ACTION_PL = {"send": "wysylam", "update": "aktualizuje", "remove": "usuwam",
             "ok": "na zegarku", "rest": "regeneracja"}


def build_from_spec(spec: dict) -> dict:
    """Trening Garmina z wersji sesji wyliczonej przez API (manifest)."""
    d = date.fromisoformat(spec["date"])
    stamped = f"{d.strftime('%d.%m')} {spec['title']}"
    kind = spec["kind"]
    if kind in ("strength_a", "strength_b", "strength_c"):
        items = spec.get("items")
        exercises = [tuple(i) for i in items] if items else \
            (SESSION_A if kind == "strength_a" else SESSION_B)
        return build_strength(stamped, exercises)
    return build_run(stamped, spec.get("distance_km"), spec.get("duration_min"), kind,
                     spec.get("notes"))


def push_window(days: int, dry_run: bool) -> int:
    """
    Okno kroczace: najblizsze `days` dni planu na zegarku. Wysyla tylko to,
    czego brakuje; podmienia sesje przesuniete, zmienione w planie albo
    zlagodzone dzis po slabej nocy. Zwraca liczbe bledow.
    """
    r = api.get(f"{API_URL}/api/plan/push-manifest", params={"days": days}, timeout=20)
    r.raise_for_status()
    m = r.json()
    c = m["counts"]
    print(f"Okno {m['from']} -> {m['to']}: do wyslania {c['send']}, do aktualizacji {c['update']}, "
          f"do usuniecia {c['remove']}, juz na zegarku {c['ok']}")
    if not m["today_data"]:
        print("Brak dzisiejszych danych o snie - dzisiejsza sesja bez oceny regeneracji "
              "(zsynchronizuj dane, zeby ja uwzglednic).")

    todo = [i for i in m["items"] if i["action"] in ("send", "update", "remove")]
    for i in m["items"]:
        if i["action"] in ("ok", "rest"):
            extra = f" - {i['reason']}" if i["reason"] else ""
            print(f"  {ACTION_PL[i['action']]:12} {i['date']}  {i['planned_title']}{extra}")
    if not todo:
        print("\nNa zegarku wszystko aktualne.")
        return 0

    client = None if dry_run else get_client()
    errors = 0
    for i in todo:
        spec = i["spec"]
        title = spec["title"] if spec else i["planned_title"]
        reason = f"  ({i['reason']})" if i["reason"] else ""
        print(f"  {ACTION_PL[i['action']]:12} {i['date']}  {title}{reason}")
        if dry_run:
            continue
        try:
            if i["action"] in ("update", "remove") and i["garmin_workout_id"]:
                try:
                    client.delete_workout(i["garmin_workout_id"])
                except Exception as e:
                    # usuniety recznie w Garmin Connect - nic straconego
                    print(f"               [uwaga] stary trening nie usuniety: {str(e)[:80]}")
            if i["action"] == "remove":
                api.post(f"{API_URL}/api/plan/pushed",
                              params={"session_id": i["session_id"]}, timeout=15)
                continue

            created = client.upload_workout(build_from_spec(spec))
            wid = (created or {}).get("workoutId")
            if not wid:
                raise RuntimeError("Garmin nie zwrocil id treningu")
            client.schedule_workout(wid, spec["date"])
            api.post(f"{API_URL}/api/plan/pushed",
                          params={"session_id": i["session_id"], "garmin_id": str(wid),
                                  "signature": i["signature"]}, timeout=15)
            print(f"               id {wid}, w kalendarzu na {spec['date']}")
            time.sleep(1.0)
        except Exception as e:
            errors += 1
            print(f"               BLAD: {str(e)[:150]}")

    done = len(todo) - errors
    print(f"\nGotowe: {done}/{len(todo)}" + (" (podglad, nic nie wyslano)" if dry_run else ""))
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=int, metavar="DNI",
                    help="okno kroczace: najblizsze DNI planu na zegarku, tylko brakujace i zmienione")
    ap.add_argument("--days", type=int, default=14, help="ile dni planu wyslac")
    ap.add_argument("--dry-run", action="store_true", help="pokaz, nie wysylaj")
    ap.add_argument("--force", action="store_true", help="wyslij mimo duplikatow")
    ap.add_argument("--limit", type=int, default=None, help="maksymalna liczba treningow")
    ap.add_argument("--only", help="wyslij tylko sesje z tego dnia, np. 2026-09-01")
    ap.add_argument("--custom", action="store_true",
                    help="wyslij treningi ulozone w aplikacji (zakladka Kreator)")
    args = ap.parse_args()

    if args.window:
        sys.exit(1 if push_window(args.window, args.dry_run) else 0)

    # --- treningi ulozone w aplikacji ---
    if args.custom:
        r = api.get(f"{API_URL}/api/custom-workouts/pending", timeout=15)
        r.raise_for_status()
        pending = r.json()
        if not pending:
            print("Brak treningow czekajacych na wyslanie.")
            return

        print(f"Do wyslania: {len(pending)} treningow z aplikacji\n")
        client = None if args.dry_run else get_client()
        ok = 0

        for cw in pending:
            exercises = [
                (e["name"], int(e.get("sets") or 3), int(e.get("reps") or 10),
                 "reps", int(e.get("rest") or 90))
                for e in cw.get("exercises", [])
            ]
            weights = {e["name"]: e["weight_kg"] for e in cw.get("exercises", [])
                       if e.get("weight_kg")}
            when = cw.get("scheduled_for")
            label = f"{date.fromisoformat(when).strftime('%d.%m')} {cw['name']}" if when else cw["name"]
            payload = build_strength(label, exercises, weights)
            n = len(payload["workoutSegments"][0]["workoutSteps"])

            if args.dry_run:
                print(f"  [dry-run] {label}  ({len(exercises)} cwiczen, {n} krokow)")
                for name_, sets_, amt, mode_, rest_ in exercises:
                    print(f"              {sets_}x {name_} po {amt}, przerwa {rest_}s")
                ok += 1
                continue

            try:
                created = client.upload_workout(payload)
                wid = (created or {}).get("workoutId")
                print(f"  wyslano: {label}  (id {wid})")
                if wid and when:
                    try:
                        client.schedule_workout(wid, when)
                        print(f"           przypisano do {when}")
                    except Exception as e:
                        print(f"           [uwaga] nie przypisano daty: {str(e)[:80]}")
                api.post(
                    f"{API_URL}/api/custom-workouts/{cw['id']}/pushed",
                    params={"garmin_id": str(wid) if wid else ""}, timeout=15)
                ok += 1
            except Exception as e:
                print(f"  BLAD {label}: {str(e)[:150]}")

        print(f"\nGotowe: {ok}/{len(pending)}")
        if args.dry_run:
            print("To byl podglad. Uruchom bez --dry-run, zeby wyslac.")
        return

    # plan z Arete
    r = api.get(f"{API_URL}/api/plan", timeout=15)
    r.raise_for_status()
    plan = r.json()
    if not plan.get("imported"):
        sys.exit("Plan nie jest zaimportowany. Wejdz na /plan i kliknij 'Wgraj plan'.")

    today = date.today()
    horizon = today + timedelta(days=args.days)

    # Sesje bierzemy z /api/plan - zwraca biezacy tydzien z pelnym opisem.
    # Zakres dluzszy niz tydzien wymaga rozszerzenia tego endpointu; na razie
    # wysylamy to, co plan podaje dla aktualnego tygodnia.
    week = plan.get("week_sessions") or []
    todo = [s for s in week
            if today <= date.fromisoformat(s["date"]) <= horizon
            and not s["completed"]]

    if args.only:
        todo = [s for s in todo if s["date"] == args.only]
    if args.limit:
        todo = todo[:args.limit]

    if not todo:
        print("Brak sesji do wyslania w tym zakresie.")
        return

    print(f"Do wyslania: {len(todo)} sesji ({today} - {horizon})\n")

    client = None
    existing: set[str] = set()
    if not args.dry_run:
        client = get_client()
        # nazwy treningow juz obecnych w bibliotece Garmina - zeby nie duplikowac
        try:
            for w in client.get_workouts(0, 100):
                nm = w.get("workoutName")
                if nm:
                    existing.add(nm)
            print(f"W bibliotece Garmina: {len(existing)} treningow\n")
        except Exception as e:
            print(f"[uwaga] nie udalo sie pobrac listy treningow: {str(e)[:80]}\n")
    sent = 0

    for s in todo:
        kind = s["kind"]
        title = s["title"]
        d = date.fromisoformat(s["date"])
        # data w nazwie ulatwia odnalezienie treningu w bibliotece Garmina
        # i pozwala wykryc, ze zostal juz wyslany
        stamped = f"{d.strftime('%d.%m')} {title}"

        if kind in ("easy", "long", "mp", "race", "tempo", "test"):
            payload = build_run(stamped, s.get("distance_km"), s.get("duration_min"), kind,
                                s.get("notes"))
        elif kind in ("strength_a", "strength_b", "strength_c") and s.get("items"):
            # cwiczenia przypisane do sesji w planie (Feniks: zaleza od tygodnia)
            payload = build_strength(stamped, [tuple(i) for i in s["items"]])
        elif kind == "strength_a":
            payload = build_strength(stamped, SESSION_A)
        elif kind == "strength_b":
            payload = build_strength(stamped, SESSION_B)
        else:
            print(f"  pomijam {s['date']} {kind} ({title})")
            continue

        n_steps = len(payload["workoutSegments"][0]["workoutSteps"])

        full_name = payload["workoutName"]
        if full_name in existing and not args.force:
            print(f"  pomijam {s['date']}  {title} - juz jest w bibliotece "
                  f"(--force zeby wyslac mimo to)")
            continue

        if args.dry_run:
            print(f"  [dry-run] {s['date']}  {title}")
            print(f"            {n_steps} krokow, sport: {payload['sportType']['sportTypeKey']}")
            for st in payload["workoutSegments"][0]["workoutSteps"][:4]:
                cond = st["endCondition"]["conditionTypeKey"]
                val = st.get("endConditionValue", "")
                hr = ""
                if st.get("targetValueOne"):
                    hr = f", tetno {st['targetValueOne']}-{st['targetValueTwo']}"
                print(f"              - {st['description'][:60]} ({cond} {val}{hr})")
            if n_steps > 4:
                print(f"              ... i {n_steps - 4} kolejnych krokow")
            print()
            sent += 1
            continue

        try:
            # Biblioteka ma dedykowane metody - uzywamy ich zamiast surowych
            # zapytan, bo maja przetestowana obsluge bledow i formatu.
            created = client.upload_workout(payload)
            wid = (created or {}).get("workoutId")
            print(f"  wyslano: {s['date']}  {title}  (id {wid}, {n_steps} krokow)")

            if wid:
                try:
                    client.schedule_workout(wid, s["date"])
                    print(f"            przypisano do {s['date']}")
                except Exception as e:
                    print(f"            [uwaga] nie przypisano daty: {str(e)[:90]}")
                    print(f"            trening jest w bibliotece, mozna dodac recznie")
            sent += 1
        except Exception as e:
            print(f"  BLAD {s['date']} {title}: {str(e)[:180]}")

    print(f"\nGotowe: {sent}/{len(todo)}")
    if args.dry_run:
        print("To byl podglad. Uruchom bez --dry-run, zeby wyslac.")
        print("Zacznij od jednego treningu: python garmin_push.py --limit 1")


if __name__ == "__main__":
    main()
