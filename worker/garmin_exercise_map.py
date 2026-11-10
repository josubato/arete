"""
Cwiczenia silowe -> pary (kategoria, nazwa) z katalogu Garmina.

Zegarek pokazuje animacje i liczy serie tylko dla cwiczen z wbudowanego
katalogu. Katalog to publiczny plik Garmin Connect
(https://connect.garmin.com/web-data/exercises/Exercises.json), skrocony do
garmin_catalog.json: {kategoria: {nazwa: [miesnie glowne]}}. Test
api/tests/test_garmin_exercises.py pilnuje, zeby kazde cwiczenie z planu i z Kreatora
trafialo w istniejaca pozycje, ktora pracuje ta sama partia miesni.

Gdy cwiczenia nie ma w katalogu, nie wysylamy kroku bez nazwy (zegarek
pokazalby cokolwiek), tylko najblizszy odpowiednik na te sama partie:
brzuch dalej jest brzuchem, a nie posladkami.

Bez zaleznosci - importuja go garmin_push.py i testy.
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "garmin_catalog.json"), encoding="utf-8") as f:
    CATALOG: dict[str, dict[str, list[str]]] = json.load(f)
VALID = {(c, e) for c, names in CATALOG.items() for e in names}


def muscles(pair: tuple[str, str]) -> list[str]:
    """Miesnie glowne cwiczenia wg Garmina (CHEST, ABS, GLUTES...)."""
    return CATALOG.get(pair[0], {}).get(pair[1], [])

# Klucz = fragment polskiej nazwy (male litery). Wygrywa najdluzszy pasujacy,
# wiec szczegolowe ("wyciskanie hantli na skosie") stoja obok ogolnych ("wyciskanie").
EXERCISE_MAP: dict[str, tuple[str, str]] = {
    # klatka, barki, ramiona
    "wyciskanie hantli na skosie": ("BENCH_PRESS", "INCLINE_DUMBBELL_BENCH_PRESS"),
    "wyciskanie sztangi na skosie": ("BENCH_PRESS", "INCLINE_BARBELL_BENCH_PRESS"),
    "rozpietki na skosie": ("FLYE", "INCLINE_DUMBBELL_FLYE"),
    "rozpietki": ("FLYE", "DUMBBELL_FLYE"),
    "krzyzowanie linek": ("FLYE", "CABLE_CROSSOVER"),
    "brama": ("FLYE", "CABLE_CROSSOVER"),
    "wyciskanie hantli": ("BENCH_PRESS", "DUMBBELL_BENCH_PRESS"),
    "wyciskanie francuskie": ("TRICEPS_EXTENSION", "LYING_EZ_BAR_TRICEPS_EXTENSION"),
    "wyciskanie": ("BENCH_PRESS", "BARBELL_BENCH_PRESS"),
    "dipy": ("TRICEPS_EXTENSION", "BODY_WEIGHT_DIP"),
    "pompki": ("PUSH_UP", "PUSH_UP"),
    "ohp hantlami": ("SHOULDER_PRESS", "SEATED_DUMBBELL_SHOULDER_PRESS"),
    "ohp": ("SHOULDER_PRESS", "OVERHEAD_BARBELL_PRESS"),
    "wznosy bokiem": ("LATERAL_RAISE", "DUMBBELL_LATERAL_RAISE"),
    "face pull": ("ROW", "FACE_PULL"),
    "mlotkowe": ("CURL", "DUMBBELL_HAMMER_CURL"),
    "uginanie hantli": ("CURL", "DUMBBELL_BICEPS_CURL"),
    "biceps": ("CURL", "BARBELL_BICEPS_CURL"),
    "triceps": ("TRICEPS_EXTENSION", "TRICEPS_PRESSDOWN"),
    # plecy
    "podciaganie": ("PULL_UP", "PULL_UP"),
    "lat pulldown": ("PULL_UP", "LAT_PULLDOWN"),
    "wioslowanie na wyciagu": ("ROW", "SEATED_CABLE_ROW"),
    "wioslowanie hantlem": ("ROW", "DUMBBELL_ROW"),
    "wioslowanie sztanga": ("ROW", "BENT_OVER_ROW_WITH_BARBELL"),
    "wioslowanie": ("ROW", "BENT_OVER_ROW_WITH_BARBELL"),
    # nogi i posladki
    "martwy ciag trap bar": ("DEADLIFT", "TRAP_BAR_DEADLIFT"),
    "martwy ciag": ("DEADLIFT", "BARBELL_DEADLIFT"),
    "single-leg rdl": ("DEADLIFT", "SINGLE_LEG_ROMANIAN_DEADLIFT_WITH_DUMBBELL"),
    "rdl": ("DEADLIFT", "ROMANIAN_DEADLIFT"),
    "hip hinge": ("LEG_CURL", "GOOD_MORNING"),
    "front squat": ("SQUAT", "BARBELL_FRONT_SQUAT"),
    "goblet": ("SQUAT", "GOBLET_SQUAT"),
    "przysiad bulgarski": ("LUNGE", "DUMBBELL_BULGARIAN_SPLIT_SQUAT"),
    "bss": ("LUNGE", "DUMBBELL_BULGARIAN_SPLIT_SQUAT"),
    "split squat": ("LUNGE", "DUMBBELL_LUNGE"),
    "step-up": ("SQUAT", "DUMBBELL_STEP_UP"),
    "hip thrust": ("HIP_RAISE", "BARBELL_HIP_THRUST_WITH_BENCH"),
    "glute bridge": ("HIP_RAISE", "HIP_RAISE"),
    "nordic": ("LEG_CURL", "LEG_CURL"),
    "wspiecia na palce siedzac": ("CALF_RAISE", "SEATED_CALF_RAISE"),
    "wspiecia na palce jednonoz": ("CALF_RAISE", "SINGLE_LEG_STANDING_CALF_RAISE"),
    "wspiecia": ("CALF_RAISE", "STANDING_CALF_RAISE"),
    "tibialis": ("CALF_RAISE", "SEATED_DUMBBELL_TOE_RAISE"),
    "clamshell": ("BANDED_EXERCISES", "CLAM_SHELLS"),
    "band walk": ("HIP_STABILITY", "LATERAL_WALKS_WITH_BAND_AT_ANKLES"),
    "single-leg balance": ("HIP_STABILITY", "HIP_STABILITY"),
    # brzuch i stabilizacja
    "plank boczny": ("PLANK", "SIDE_PLANK"),
    "plank": ("PLANK", "PLANK"),
    "hanging leg": ("LEG_RAISE", "HANGING_LEG_RAISE"),
    "hanging knee": ("LEG_RAISE", "HANGING_KNEE_RAISE"),
    "russian twist": ("CORE", "RUSSIAN_TWIST"),
    "mountain climb": ("PLANK", "MOUNTAIN_CLIMBER"),
    "hollow": ("CRUNCH", "HOLLOW_ROCK"),
    "dead bug": ("HIP_STABILITY", "DEAD_BUG"),
    # WARM_UP nie ma w katalogu zadnych miesni - bierzemy wariant z praca brzucha i posladkow
    "bird dog": ("PLANK", "WIDE_STANCE_PLANK_WITH_OPPOSITE_ARM_AND_LEG_LIFT"),
    "curl-up": ("CRUNCH", "MCGILL_CURL_UP"),
    "pallof": ("CHOP", "HALF_KNEELING_STABILITY_CHOP"),
}

_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")

# Partia miesni z nazwy (male litery, bez polskich znakow) - dla cwiczen spoza
# EXERCISE_MAP. Wygrywa najdluzszy pasujacy fragment ("plank boczny" przed "plank").
MUSCLE_HINTS: dict[str, str] = {
    "brzuch": "ABS", "core": "ABS", "plank": "ABS", "deska": "ABS", "spiecia": "ABS",
    "dead bug": "ABS", "hollow": "ABS", "kolana do klatki": "ABS", "unoszenie nog": "ABS",
    "skosn": "OBLIQUES", "plank boczny": "OBLIQUES", "deska bokiem": "OBLIQUES",
    "klat": "CHEST", "rozpietki": "CHEST", "pompki": "CHEST", "wyciskanie": "CHEST",
    "bark": "SHOULDERS", "ohp": "SHOULDERS", "wznosy": "SHOULDERS",
    "plec": "LATS", "grzbiet": "LATS", "wioslowanie": "LATS", "podciaganie": "LATS", "sciaganie": "LATS",
    "prostownik": "LOWER_BACK", "wyprost": "LOWER_BACK",
    "posladk": "GLUTES", "glute": "GLUTES", "hip thrust": "GLUTES",
    "czworoglow": "QUADS", "przysiad": "QUADS", "wykrok": "QUADS", "prostowanie nog": "QUADS",
    "dwuglow": "HAMSTRINGS", "uginanie nog": "HAMSTRINGS", "rdl": "HAMSTRINGS",
    "lydk": "CALVES", "wspiecia": "CALVES",
    "biceps": "BICEPS", "triceps": "TRICEPS", "przedrami": "FOREARM",
    "przywodzi": "ADDUCTORS", "odwodzi": "ABDUCTORS", "biodr": "HIPS", "zawias biodrowy": "HAMSTRINGS",
}

# Zamiennik dla partii: proste, znane cwiczenie z katalogu.
BY_MUSCLE: dict[str, tuple[str, str]] = {
    "ABS": ("CRUNCH", "CRUNCH"),
    "OBLIQUES": ("PLANK", "SIDE_PLANK"),
    "CHEST": ("BENCH_PRESS", "DUMBBELL_BENCH_PRESS"),
    "SHOULDERS": ("SHOULDER_PRESS", "SEATED_DUMBBELL_SHOULDER_PRESS"),
    "LATS": ("ROW", "DUMBBELL_ROW"),
    "TRAPS": ("SHRUG", "DUMBBELL_SHRUG"),
    "LOWER_BACK": ("HYPEREXTENSION", "HYPEREXTENSION"),
    "GLUTES": ("HIP_RAISE", "HIP_RAISE"),
    "QUADS": ("SQUAT", "GOBLET_SQUAT"),
    "HAMSTRINGS": ("DEADLIFT", "ROMANIAN_DEADLIFT"),
    "CALVES": ("CALF_RAISE", "STANDING_CALF_RAISE"),
    "BICEPS": ("CURL", "DUMBBELL_BICEPS_CURL"),
    "TRICEPS": ("TRICEPS_EXTENSION", "TRICEPS_PRESSDOWN"),
    "FOREARM": ("CURL", "DUMBBELL_WRIST_CURL"),
    "ADDUCTORS": ("HIP_STABILITY", "HIP_STABILITY"),
    "ABDUCTORS": ("BANDED_EXERCISES", "CLAM_SHELLS"),
    "HIPS": ("HIP_STABILITY", "HIP_STABILITY"),
}


def _fold(name: str) -> str:
    return name.lower().translate(_PL)


def target_muscle(name: str) -> str | None:
    """Partia, ktora cwiczenie ma trenowac, z jego polskiej nazwy."""
    low = _fold(name)
    hits = [k for k in MUSCLE_HINTS if k in low]
    return MUSCLE_HINTS[max(hits, key=len)] if hits else None


def resolve(name: str, hint: tuple[str, str] | None = None,
            muscle: str | None = None) -> tuple[str, str] | None:
    """
    Para z katalogu dla cwiczenia. Kolejnosc: para z biblioteki Kreatora,
    dopasowanie po nazwie, zamiennik na te sama partie miesni (podana
    albo odczytana z nazwy). None tylko, gdy nie wiadomo nawet, co cwiczenie trenuje.
    """
    if hint and tuple(hint) in VALID:
        return tuple(hint)
    low = _fold(name)
    matches = [k for k in EXERCISE_MAP if k in low]
    if matches:
        return EXERCISE_MAP[max(matches, key=len)]
    return BY_MUSCLE.get(muscle or target_muscle(name) or "")
