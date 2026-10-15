"""Testy wskaznikow liczonych z pomiarow ciala."""
from app.services.measurements import derive, navy_body_fat_pct


def test_navy_formula_known_value():
    # 186 cm, szyja 40, brzuch 100 -> ok. 24% (wyliczone recznie ze wzoru)
    assert navy_body_fat_pct(100, 40, 186) == 24.2


def test_navy_less_belly_means_less_fat():
    assert navy_body_fat_pct(90, 40, 186) < navy_body_fat_pct(100, 40, 186)


def test_navy_rejects_impossible_input():
    assert navy_body_fat_pct(38, 40, 186) is None
    assert navy_body_fat_pct(100, 40, 0) is None


def test_derive_splits_weight_into_fat_and_lean():
    out = derive({"weight_kg": 90.0, "belly_cm": 100, "neck_cm": 40}, 186)
    assert out["est_body_fat_pct"] == 24.2
    assert out["fat_mass_kg"] == 21.8
    assert out["lean_mass_kg"] == 68.2


def test_derive_prefers_scale_body_fat_when_given():
    out = derive({"weight_kg": 90.0, "belly_cm": 100, "neck_cm": 40,
                  "body_fat_pct": 20.0}, 186)
    assert out["fat_mass_kg"] == 18.0
    assert out["est_body_fat_pct"] == 24.2   # szacunek nadal widoczny obok


def test_derive_without_height_or_circumferences():
    out = derive({"weight_kg": 90.0}, None)
    assert out == {"est_body_fat_pct": None, "fat_mass_kg": None,
                   "lean_mass_kg": None, "waist_to_height": None}


def test_waist_to_height_falls_back_to_belly():
    assert derive({"belly_cm": 93}, 186)["waist_to_height"] == 0.5
