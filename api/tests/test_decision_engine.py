"""Testy silnika decyzyjnego - czysta logika, bez bazy danych."""
from datetime import date

import pytest

from app.services.decision_engine import (DecisionInput, check_red_flags,
                                          decide, training_status_key)

FULL_WEEK = ["long_run", "intensity", "easy_run", "strength", "strength", "mobility"]


def make_input(**overrides) -> DecisionInput:
    """Dobry dzien: wszystkie metryki w normie, pelny koszyk tygodnia."""
    base = dict(
        today=date(2026, 10, 15),
        hrv_today=65.0, hrv_avg_7d=64.0,
        rhr_today=50, rhr_avg_7d=50.0,
        sleep_score=82, sleep_hours=7.6,
        body_battery=80, body_battery_trusted=True,
        training_status="PRODUCTIVE_1",
        yesterday_was_night_shift=False,
        remaining_this_week=list(FULL_WEEK),
    )
    base.update(overrides)
    return DecisionInput(**base)


# ---------- Training Status ----------

@pytest.mark.parametrize("raw, key", [
    ("OVERREACHING_1", "overreaching"),
    ("UNPRODUCTIVE_3", "unproductive"),
    ("strained", "strained"),
    (" PRODUCTIVE_2 ", "productive"),
])
def test_training_status_key_strips_variant_suffix(raw, key):
    assert training_status_key(raw) == key


@pytest.mark.parametrize("status", ["OVERREACHING_1", "UNPRODUCTIVE_2", "STRAINED_1"])
def test_bad_training_status_raises_red_flag(status):
    flags = check_red_flags(make_input(training_status=status))
    assert any("Training Status" in f for f in flags)


@pytest.mark.parametrize("status", ["PRODUCTIVE_1", "MAINTAINING_2", "PEAKING_1", None])
def test_good_training_status_has_no_flag(status):
    assert check_red_flags(make_input(training_status=status)) == []


# ---------- red flags => regeneracja ----------

def test_good_day_picks_top_priority_workout():
    d = decide(make_input())
    assert not d.rest_day
    assert d.workout_key == "long_run"
    assert d.red_flags == []


def test_overreaching_forces_rest_day():
    d = decide(make_input(training_status="OVERREACHING_1"))
    assert d.rest_day
    assert d.workout_key == "mobility"


def test_night_shift_yesterday_forces_rest_day():
    d = decide(make_input(yesterday_was_night_shift=True))
    assert d.rest_day
    assert any("nocka" in f for f in d.red_flags)


def test_hrv_drop_over_25_percent_is_red_flag():
    d = decide(make_input(hrv_today=45.0, hrv_avg_7d=64.0))
    assert d.rest_day
    assert any("HRV" in f for f in d.red_flags)


def test_short_sleep_is_red_flag():
    assert decide(make_input(sleep_hours=4.5)).rest_day


def test_low_untrusted_body_battery_is_ignored():
    d = decide(make_input(body_battery=5, body_battery_trusted=False))
    assert not d.rest_day


# ---------- koszyk tygodnia i degradacja ----------

def test_empty_basket_means_week_done():
    d = decide(make_input(remaining_this_week=[]))
    assert d.rest_day
    assert "Tydzien zrealizowany" in d.workout_label


def test_skips_workout_whose_requirements_are_not_met():
    # 6.5 h snu: za malo na interwaly (min 7 h), wystarczy na silownie
    d = decide(make_input(sleep_hours=6.5,
                          remaining_this_week=["intensity", "strength"]))
    assert d.workout_key == "strength"
    assert d.degraded_from is None


def test_degrades_when_nothing_in_basket_fits():
    # HRV 85% sredniej: za malo na interwaly (95%), wystarczy na bieg luzny (85%)
    d = decide(make_input(hrv_today=54.4, hrv_avg_7d=64.0,
                          remaining_this_week=["intensity"]))
    assert d.workout_key == "easy_run"
    assert d.degraded_from == "intensity"
    assert not d.rest_day
