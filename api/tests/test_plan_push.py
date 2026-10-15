"""Testy dostosowania dzisiejszej sesji do regeneracji przed wysylka na zegarek."""
from datetime import date

from app.services.decision_engine import DecisionInput
from app.services.plan_push import adapt, signature


def readiness(**kw) -> DecisionInput:
    base = dict(today=date(2026, 11, 3), hrv_today=80.0, hrv_avg_7d=80.0,
                rhr_today=47, rhr_avg_7d=47.0, sleep_score=82, sleep_hours=7.5,
                body_battery=85, body_battery_trusted=True, training_status="PRODUCTIVE_1",
                yesterday_was_night_shift=False, remaining_this_week=[])
    base.update(kw)
    return DecisionInput(**base)


LONG = {"date": "2026-11-03", "kind": "long", "title": "Długi bieg 15 km", "distance_km": 15.0,
        "duration_min": 117, "notes": "Z2", "items": None}
TEMPO = {**LONG, "kind": "tempo", "title": "Tempo 3×8 min Z3", "distance_km": 8.0}
GYM = {"date": "2026-11-03", "kind": "strength_a", "title": "Siłownia A", "distance_km": None,
       "duration_min": 60, "notes": None,
       "items": [["Goblet squat", 3, 10], ["Plank boczny", 3, 30, "time", 30]]}


def test_good_night_keeps_session():
    spec, reason = adapt(LONG, readiness())
    assert spec == LONG and reason is None


def test_red_flag_removes_session():
    spec, reason = adapt(LONG, readiness(sleep_hours=4.2))
    assert spec is None
    assert reason.startswith("Regeneracja")


def test_night_shift_removes_session():
    spec, _ = adapt(GYM, readiness(yesterday_was_night_shift=True))
    assert spec is None


def test_short_sleep_turns_tempo_into_easy_run():
    # 6,5 h: za malo na akcent (7 h), wystarczy na bieg luzny (5 h)
    spec, reason = adapt(TEMPO, readiness(sleep_hours=6.5))
    assert spec["kind"] == "easy"
    assert spec["distance_km"] == 4.8
    assert "zamiast" in spec["title"] and reason


def test_long_run_shortened_to_max_8_km():
    spec, _ = adapt(LONG, readiness(hrv_today=70.0))      # 87,5% sredniej: < 90% na long
    assert spec["kind"] == "easy" and spec["distance_km"] == 8


def test_weak_recovery_makes_gym_lighter():
    spec, _ = adapt(GYM, readiness(hrv_today=70.0))       # < 90% na silownie, >= 85% na bieg
    assert spec["title"].endswith("(lżej)")
    assert all(it[1] <= 2 for it in spec["items"])


def test_very_low_hrv_without_red_flag_means_mobility():
    spec, reason = adapt(GYM, readiness(hrv_today=64.0))  # 80%: ponizej progu biegu luznego
    assert spec is None and "mobility" in reason


def test_signature_changes_with_date_and_content():
    moved = {**LONG, "date": "2026-11-04"}
    assert signature(LONG) != signature(moved)
    assert signature(LONG) == signature(dict(LONG))
