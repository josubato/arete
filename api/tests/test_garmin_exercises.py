"""
Kazde cwiczenie z planu (silownia A/B/C, wszystkie tygodnie) i z biblioteki
Kreatora musi trafiac w istniejaca pozycje katalogu Garmina - inaczej Garmin
odrzuca albo psuje trening wysylany na zegarek.
"""
import importlib.util
import os

import pytest

from app.services import exercise_library as L
from app.services import plan_feniks as P

WORKER = os.path.join(os.path.dirname(__file__), "..", "..", "worker", "garmin_exercise_map.py")
spec = importlib.util.spec_from_file_location("garmin_exercise_map", WORKER)
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


def plan_exercises() -> set[str]:
    names = set()
    for week in range(1, 27):
        for light in (False, True):
            names |= {i[0] for i in P.strength_a(week, light)}
            names |= {i[0] for i in P.strength_b(week, light)}
        names |= {i[0] for i in P.strength_c(week)}
    return names


def test_map_points_at_real_catalog_entries():
    bad = {k: v for k, v in M.EXERCISE_MAP.items() if v not in M.VALID}
    assert not bad


@pytest.mark.parametrize("name", sorted(plan_exercises()))
def test_every_plan_exercise_resolves(name):
    pair = M.resolve(name)
    assert pair is not None, f"brak mapowania: {name}"
    assert pair in M.VALID


@pytest.mark.parametrize("e", L.EXERCISES, ids=lambda e: e["name"])
def test_library_pairs_are_valid(e):
    assert (e["category"], e["garmin_name"]) in M.VALID


def test_specific_beats_general():
    assert M.resolve("Wyciskanie hantli na skosie") == ("BENCH_PRESS", "INCLINE_DUMBBELL_BENCH_PRESS")
    assert M.resolve("Martwy ciag trap bar z podlogi") == ("DEADLIFT", "TRAP_BAR_DEADLIFT")
    assert M.resolve("Single-leg RDL z hantlem")[1] == "SINGLE_LEG_ROMANIAN_DEADLIFT_WITH_DUMBBELL"


# ---------- ta sama partia miesni na zegarku co w planie ----------

# partie z sylwetki Kreatora -> nazwy miesni w katalogu Garmina
LIB_TO_GARMIN = {
    "chest": "CHEST", "front_delts": "SHOULDERS", "side_delts": "SHOULDERS", "rear_delts": "SHOULDERS",
    "biceps": "BICEPS", "triceps": "TRICEPS", "forearms": "FOREARM", "abs": "ABS", "obliques": "OBLIQUES",
    "lats": "LATS", "traps": "TRAPS", "lower_back": "LOWER_BACK", "glutes": "GLUTES", "quads": "QUADS",
    "hamstrings": "HAMSTRINGS", "calves": "CALVES", "hip_flexors": "HIPS", "adductors": "ADDUCTORS",
}
# Garmin dzieli drobniej niz my: posladek sredni to u niego odwodziciele / biodra,
# skosne to tez brzuch
SAME = [{"GLUTES", "ABDUCTORS", "HIPS"}, {"ABS", "OBLIQUES"}, {"HIPS", "ADDUCTORS", "ABDUCTORS"}]


def compatible(want: set[str], got: set[str]) -> bool:
    if want & got:
        return True
    return any(want & group and got & group for group in SAME)


def test_muscle_fallbacks_hit_their_muscle():
    for muscle, pair in M.BY_MUSCLE.items():
        assert pair in M.VALID, pair
        assert compatible({muscle}, set(M.muscles(pair))), (muscle, pair)


@pytest.mark.parametrize("name", sorted(plan_exercises()))
def test_plan_exercise_trains_what_its_name_says(name):
    want = M.target_muscle(name)
    if want is None:      # np. martwy ciag - wiele partii, sprawdza go test mapowania
        return
    assert compatible({want}, set(M.muscles(M.resolve(name)))), (name, want, M.resolve(name))


@pytest.mark.parametrize("e", L.EXERCISES, ids=lambda e: e["name"])
def test_library_pair_trains_its_primary_muscles(e):
    want = {LIB_TO_GARMIN[m] for m in e["primary"]}
    got = set(M.muscles((e["category"], e["garmin_name"])))
    assert compatible(want, got), (e["name"], want, got)


def test_unknown_exercise_gets_same_muscle_not_random():
    # brzuch zostaje brzuchem, klatka klatka - zamiast kroku bez nazwy
    assert "ABS" in M.muscles(M.resolve("Spięcia brzucha na piłce"))
    assert "CHEST" in M.muscles(M.resolve("Wyciskanie na maszynie Hammer"))
    assert "GLUTES" in M.muscles(M.resolve("Odwodzenie na pośladki"))
    assert M.resolve("Cos zupelnie innego") is None
    assert M.resolve("Rozpiętki na skosie") == ("FLYE", "INCLINE_DUMBBELL_FLYE")
