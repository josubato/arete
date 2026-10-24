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
