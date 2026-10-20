"""Testy stanu dnia w bazie (co pobrac ponownie) i rozpoznawania silowni A/B."""
from datetime import date, datetime
from types import SimpleNamespace

from app.services.coverage import day_state
from app.services.plan_service import classify_strength, strength_kind_from_sets
from app.timeutil import LOCAL_TZ

DAY = date(2026, 10, 19)


def metrics(fetched_at, **kw):
    base = dict(sleep_hours=7.1, hrv_overnight_ms=69, rhr=51, steps=3370, fetched_at=fetched_at)
    base.update(kw)
    return SimpleNamespace(**base)


def at(y, m, d, h, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=LOCAL_TZ)


def test_day_fetched_in_the_evening_is_stale():
    # 19.10 pobrany o 21:30 tego samego dnia - koncowka krokow przepadla
    assert day_state(DAY, metrics(at(2026, 10, 19, 21, 30))) == "stale"


def test_day_fetched_right_after_midnight_is_still_stale():
    assert day_state(DAY, metrics(at(2026, 10, 20, 0, 30))) == "stale"


def test_day_fetched_next_morning_is_full():
    assert day_state(DAY, metrics(at(2026, 10, 20, 7, 30))) == "full"


def test_final_day_without_sleep_is_partial():
    assert day_state(DAY, metrics(at(2026, 10, 21, 7, 30), sleep_hours=None)) == "partial"


def test_legacy_rows_without_timestamp_count_as_final():
    assert day_state(DAY, metrics(None)) == "full"


def test_missing_row_is_none():
    assert day_state(DAY, None) == "none"


# serie z zegarka z 20.10 (gora z 16.10 zamiast nog)
UPPER_DAY = [
    {"category": "CORE", "sets": 3}, {"category": "PLANK", "sets": 6},
    {"category": "PULL_UP", "sets": 3}, {"category": "ROW", "sets": 3},
    {"category": "BENCH_PRESS", "sets": 3}, {"category": "TRICEPS_EXTENSION", "sets": 2},
    {"category": "HIP_RAISE", "sets": 3}, {"category": "SHOULDER_PRESS", "sets": 3},
    {"category": "CURL", "sets": 2}, {"category": "ROW", "sets": 3},
]
LOWER_DAY = [
    {"category": "DEADLIFT", "sets": 3}, {"category": "SQUAT", "sets": 3},
    {"category": "LUNGE", "sets": 3}, {"category": "HIP_RAISE", "sets": 3},
    {"category": "CALF_RAISE", "sets": 3}, {"category": "PLANK", "sets": 3},
]


def test_upper_body_sets_mean_strength_b():
    assert strength_kind_from_sets(UPPER_DAY) == "strength_b"


def test_lower_body_sets_mean_strength_a():
    assert strength_kind_from_sets(LOWER_DAY) == "strength_a"


def test_full_body_is_undecided():
    mixed = [{"category": "SQUAT", "sets": 3}, {"category": "BENCH_PRESS", "sets": 3}]
    assert strength_kind_from_sets(mixed) is None


def activity(**kw):
    base = dict(garmin_workout_id=None, exercises=None, title="Siła")
    base.update(kw)
    return SimpleNamespace(**base)


def test_watch_workout_id_wins_over_title():
    # trening z 16.10 (B) uruchomiony z zegarka w dniu A
    a = activity(garmin_workout_id="1731428830", title="Siłownia A?")
    assert classify_strength(a, {"1731428830": "strength_b"}) == "strength_b"


def test_exercise_sets_used_without_watch_workout():
    a = activity(exercises=[{"garmin_sets": LOWER_DAY}])
    assert classify_strength(a, {}) == "strength_a"


def test_title_is_last_resort():
    assert classify_strength(activity(title="Siłownia B: góra"), {}) == "strength_b"
    assert classify_strength(activity(title="Siła"), {}) is None
