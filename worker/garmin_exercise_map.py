"""
Cwiczenia silowe -> pary (kategoria, nazwa) z katalogu Garmina.

Zegarek pokazuje animacje i liczy serie tylko dla cwiczen z wbudowanego
katalogu. Katalog to publiczny plik Garmin Connect
(https://connect.garmin.com/web-data/exercises/Exercises.json), skrocony do
garmin_catalog.json: {kategoria: [nazwy]}. Test api/tests/test_garmin_exercises.py
pilnuje, zeby kazde cwiczenie z planu i z Kreatora trafialo w istniejaca pozycje.

Bez zaleznosci - importuja go garmin_push.py i testy.
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "garmin_catalog.json"), encoding="utf-8") as f:
    CATALOG: dict[str, list[str]] = json.load(f)
VALID = {(c, e) for c, names in CATALOG.items() for e in names}

# Klucz = fragment polskiej nazwy (male litery). Wygrywa najdluzszy pasujacy,
# wiec szczegolowe ("wyciskanie hantli na skosie") stoja obok ogolnych ("wyciskanie").
EXERCISE_MAP: dict[str, tuple[str, str]] = {
    # klatka, barki, ramiona
    "wyciskanie hantli na skosie": ("BENCH_PRESS", "INCLINE_DUMBBELL_BENCH_PRESS"),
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
    "bird dog": ("WARM_UP", "OPPOSITE_ARM_AND_LEG_BALANCE"),
    "pallof": ("CHOP", "HALF_KNEELING_STABILITY_CHOP"),
}

_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")


def resolve(name: str, hint: tuple[str, str] | None = None) -> tuple[str, str] | None:
    """Para z katalogu dla cwiczenia (hint z biblioteki Kreatora ma pierwszenstwo)."""
    if hint and tuple(hint) in VALID:
        return tuple(hint)
    low = name.lower().translate(_PL)
    matches = [k for k in EXERCISE_MAP if k in low]
    if not matches:
        return None
    return EXERCISE_MAP[max(matches, key=len)]
