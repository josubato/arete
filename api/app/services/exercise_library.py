"""
Biblioteka cwiczen silowych z mapowaniem na partie miesniowe.

Kazde cwiczenie ma:
  - nazwe po polsku (wyswietlana)
  - pare (category, exerciseName) z katalogu Garmina - do wysylki na zegarek
  - miesnie glowne i pomocnicze - do podswietlenia na sylwetce
  - domyslne serie i powtorzenia
  - tryb: powtorzenia albo czas

Pary Garmina oznaczone [ok] pochodza z prawdziwych treningow zsynchronizowanych
z konta i sa potwierdzone. Pozostale to dopasowanie po nazwie - jesli ktores nie
istnieje w katalogu, krok na zegarku powstanie, ale bez animacji.

Nazewnictwo miesni odpowiada warstwom w sylwetce SVG (web/components/Anatomy.tsx).
"""

# identyfikatory partii miesniowych uzywane w sylwetce
MUSCLES = {
    "chest": "Klatka piersiowa",
    "front_delts": "Barki przednie",
    "side_delts": "Barki boczne",
    "rear_delts": "Barki tylne",
    "biceps": "Biceps",
    "triceps": "Triceps",
    "forearms": "Przedramiona",
    "abs": "Brzuch",
    "obliques": "Skosne brzucha",
    "lats": "Najszerszy grzbietu",
    "traps": "Czworoboczny",
    "lower_back": "Prostownik grzbietu",
    "glutes": "Posladki",
    "quads": "Czworoglowy uda",
    "hamstrings": "Dwuglowy uda",
    "calves": "Lydki",
    "hip_flexors": "Zginacze bioder",
    "adductors": "Przywodziciele",
}

# grupy do filtrowania w interfejsie
GROUPS = ["Klatka", "Plecy", "Barki", "Ramiona", "Nogi", "Posladki", "Brzuch", "Prewencja"]


def ex(name, group, cat, garmin, primary, secondary=None, sets=3, reps=10,
       mode="reps", rest=90, note=None, verified=False):
    return {
        "name": name,
        "group": group,
        "category": cat,
        "garmin_name": garmin,
        "primary": primary,
        "secondary": secondary or [],
        "default_sets": sets,
        "default_reps": reps,
        "mode": mode,
        "default_rest": rest,
        "note": note,
        "garmin_verified": verified,
    }


EXERCISES = [
    # --- Klatka ---
    ex("Wyciskanie sztangi na ławce", "Klatka", "BENCH_PRESS", "BARBELL_BENCH_PRESS",
       ["chest"], ["front_delts", "triceps"], 3, 9, verified=True),
    ex("Wyciskanie hantli na ławce", "Klatka", "BENCH_PRESS", "DUMBBELL_BENCH_PRESS",
       ["chest"], ["front_delts", "triceps"], 3, 10),
    ex("Wyciskanie skos górny", "Klatka", "BENCH_PRESS", "INCLINE_DUMBBELL_BENCH_PRESS",
       ["chest", "front_delts"], ["triceps"], 3, 10),
    ex("Pompki", "Klatka", "PUSH_UP", "PUSH_UP",
       ["chest"], ["triceps", "front_delts", "abs"], 3, 15),
    ex("Rozpiętki", "Klatka", "FLYE", "DUMBBELL_FLYE",
       ["chest"], ["front_delts"], 3, 12, rest=60),
    ex("Wyciskanie sztangi na skosie", "Klatka", "BENCH_PRESS", "INCLINE_BARBELL_BENCH_PRESS",
       ["chest", "front_delts"], ["triceps"], 3, 8, rest=150),
    ex("Rozpiętki na skosie", "Klatka", "FLYE", "INCLINE_DUMBBELL_FLYE",
       ["chest"], ["front_delts"], 3, 12, rest=60),
    ex("Krzyżowanie linek (brama)", "Klatka", "FLYE", "CABLE_CROSSOVER",
       ["chest"], ["front_delts"], 3, 12, rest=60),

    # --- Plecy ---
    ex("Wiosłowanie sztangą w opadzie", "Plecy", "ROW", "BARBELL_ROW",
       ["lats", "traps"], ["biceps", "rear_delts", "lower_back"], 3, 10),
    ex("Wiosłowanie hantlem jednorącz", "Plecy", "ROW", "DUMBBELL_ROW",
       ["lats"], ["biceps", "rear_delts"], 3, 10),
    ex("Podciąganie", "Plecy", "PULL_UP", "PULL_UP",
       ["lats"], ["biceps", "forearms"], 3, 8),
    ex("Ściąganie drążka (lat pulldown)", "Plecy", "PULL_UP", "KNEELING_LAT_PULLDOWN",
       ["lats"], ["biceps"], 3, 10, verified=True),
    ex("Face pulls", "Plecy", "ROW", "FACE_PULL",
       ["rear_delts", "traps"], [], 3, 15, rest=60,
       note="Świetne dla postawy przy pracy siedzącej."),
    ex("Martwy ciąg", "Plecy", "DEADLIFT", "BARBELL_DEADLIFT",
       ["lower_back", "glutes", "hamstrings"], ["traps", "forearms", "quads"], 3, 6, rest=180),

    # --- Barki ---
    ex("OHP nad głowę", "Barki", "SHOULDER_PRESS", "OVERHEAD_BARBELL_PRESS",
       ["front_delts", "side_delts"], ["triceps", "traps"], 3, 9),
    ex("Arnold press", "Barki", "SHOULDER_PRESS", "ARNOLD_PRESS",
       ["front_delts", "side_delts"], ["triceps"], 3, 12, verified=True),
    ex("Wznosy bokiem hantli", "Barki", "LATERAL_RAISE", "DUMBBELL_LATERAL_RAISE",
       ["side_delts"], [], 3, 13, rest=60),
    ex("Wznosy w opadzie", "Barki", "LATERAL_RAISE", "BENT_OVER_LATERAL_RAISE",
       ["rear_delts"], ["traps"], 3, 15, rest=60),

    # --- Ramiona ---
    ex("Uginanie ramion ze sztangą", "Ramiona", "CURL", "BARBELL_BICEPS_CURL",
       ["biceps"], ["forearms"], 3, 10, rest=60),
    ex("Uginanie hantli młotkowe", "Ramiona", "CURL", "DUMBBELL_HAMMER_CURL",
       ["biceps", "forearms"], [], 3, 12, rest=60),
    ex("Dipy", "Ramiona", "TRICEPS_EXTENSION", "BODY_WEIGHT_DIP",
       ["triceps", "chest"], ["front_delts"], 3, 10, verified=True),
    ex("Triceps na wyciągu", "Ramiona", "TRICEPS_EXTENSION", "CABLE_KICKBACK",
       ["triceps"], [], 3, 12, rest=60, verified=True),
    ex("Wyciskanie francuskie", "Ramiona", "TRICEPS_EXTENSION", "LYING_EZ_BAR_TRICEPS_EXTENSION",
       ["triceps"], [], 3, 10, rest=60),

    # --- Nogi ---
    ex("Przysiad ze sztangą", "Nogi", "SQUAT", "BARBELL_BACK_SQUAT",
       ["quads", "glutes"], ["hamstrings", "lower_back", "abs"], 3, 8, rest=180),
    ex("Goblet squat", "Nogi", "SQUAT", "GOBLET_SQUAT",
       ["quads", "glutes"], ["abs"], 3, 12),
    ex("Przysiad bułgarski (BSS)", "Nogi", "LUNGE", "DUMBBELL_BULGARIAN_SPLIT_SQUAT",
       ["quads", "glutes"], ["hamstrings", "adductors"], 3, 10,
       note="Jednostronność jest kluczowa dla biegacza."),
    ex("Wykroki chodzone", "Nogi", "LUNGE", "WALKING_LUNGE",
       ["quads", "glutes"], ["hamstrings", "calves"], 3, 12),
    ex("RDL - martwy ciąg rumuński", "Nogi", "DEADLIFT", "ROMANIAN_DEADLIFT",
       ["hamstrings", "glutes"], ["lower_back"], 3, 10, rest=120,
       note="Najważniejsze ćwiczenie biegacza na tylne uda."),
    ex("Nordic curl - negatywy", "Nogi", "LEG_CURL", "LEG_CURL",
       ["hamstrings"], ["glutes", "calves"], 3, 7, rest=120),
    ex("Wspięcia na palce jednonóż", "Nogi", "CALF_RAISE", "STANDING_CALF_RAISE",
       ["calves"], [], 3, 15, rest=60),
    ex("Step-upy", "Nogi", "SQUAT", "DUMBBELL_STEP_UP",
       ["quads", "glutes"], ["calves"], 3, 12),

    # --- Pośladki i prewencja ---
    ex("Hip thrust", "Pośladki", "HIP_RAISE", "BARBELL_HIP_THRUST_WITH_BENCH",
       ["glutes"], ["hamstrings"], 3, 12, rest=120),
    ex("Glute bridge", "Pośladki", "HIP_RAISE", "HIP_RAISE",
       ["glutes"], ["hamstrings", "abs"], 3, 15, rest=60),
    ex("Clamshells z taśmą", "Prewencja", "BANDED_EXERCISES", "CLAM_SHELLS",
       ["glutes"], [], 3, 15, rest=60,
       note="Pośladek średni - stabilizacja biodra w fazie podporu."),
    ex("Band walks", "Prewencja", "HIP_STABILITY", "LATERAL_WALKS_WITH_BAND_AT_ANKLES",
       ["glutes"], ["quads"], 3, 15, rest=60),
    ex("Single-leg balance", "Prewencja", "HIP_STABILITY", "HIP_STABILITY",
       ["calves", "glutes"], ["quads"], 3, 30, mode="time", rest=30,
       note="Oczy zamknięte zwiększają trudność."),

    # --- Brzuch ---
    ex("Plank", "Brzuch", "PLANK", "PLANK",
       ["abs"], ["obliques", "lower_back"], 3, 60, mode="time", rest=45),
    ex("Plank boczny", "Brzuch", "PLANK", "SIDE_PLANK",
       ["obliques"], ["abs"], 3, 40, mode="time", rest=45),
    ex("Hanging leg raises", "Brzuch", "LEG_RAISE", "HANGING_LEG_RAISE",
       ["abs", "hip_flexors"], ["forearms"], 3, 10, rest=60),
    ex("Russian twists", "Brzuch", "CORE", "RUSSIAN_TWIST",
       ["obliques"], ["abs"], 3, 20, rest=60),
    ex("Mountain climbers", "Brzuch", "PLANK", "MOUNTAIN_CLIMBER",
       ["abs", "hip_flexors"], ["front_delts"], 3, 30, mode="time", rest=45),
    ex("Hollow hold", "Brzuch", "CRUNCH", "HOLLOW_ROCK",
       ["abs"], ["hip_flexors"], 3, 30, mode="time", rest=45),
    ex("Dead bug", "Brzuch", "HIP_STABILITY", "DEAD_BUG",
       ["abs"], ["hip_flexors"], 3, 10, rest=45),
    ex("Bird dog", "Brzuch", "PLANK", "WIDE_STANCE_PLANK_WITH_OPPOSITE_ARM_AND_LEG_LIFT",
       ["lower_back", "glutes"], ["abs"], 3, 10, rest=45),
    ex("Pallof press", "Brzuch", "CHOP", "HALF_KNEELING_STABILITY_CHOP",
       ["obliques"], ["abs"], 3, 12, rest=45,
       note="Antyrotacja - core uczy się opierać skręcaniu."),
]


def muscle_load(selected: list[dict]) -> dict[str, float]:
    """
    Liczy obciazenie kazdej partii miesniowej dla zestawu cwiczen.

    Miesien glowny liczy sie z waga 1.0, pomocniczy 0.4. Kazda seria dodaje
    swoj wklad, wiec 4 serie licza sie mocniej niz 2. Wynik jest normalizowany
    do zakresu 0-1 wzgledem najbardziej obciazonej partii w tym treningu.

    To jest wskaznik proporcji w obrebie jednego treningu, nie miara
    bezwzglednego obciazenia - nie uwzglednia ciezaru ani intensywnosci.
    """
    by_name = {e["name"]: e for e in EXERCISES}
    raw: dict[str, float] = {}

    for item in selected:
        e = by_name.get(item.get("name"))
        if not e:
            continue
        sets = float(item.get("sets") or e["default_sets"])
        for m in e["primary"]:
            raw[m] = raw.get(m, 0.0) + sets * 1.0
        for m in e["secondary"]:
            raw[m] = raw.get(m, 0.0) + sets * 0.4

    if not raw:
        return {}
    peak = max(raw.values())
    return {m: round(v / peak, 3) for m, v in raw.items()}


def catalog() -> dict:
    """Pelna biblioteka do wyswietlenia w interfejsie."""
    return {
        "exercises": EXERCISES,
        "muscles": MUSCLES,
        "groups": GROUPS,
    }


def garmin_pair(name: str) -> list[str] | None:
    """(kategoria, nazwa) z katalogu Garmina dla cwiczenia z biblioteki."""
    for e in EXERCISES:
        if e["name"] == name:
            return [e["category"], e["garmin_name"]]
    return None
