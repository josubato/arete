"""Koszyk i kalorie z ankiety, plik .ics - bez bazy."""
import base64
import os
import uuid
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

os.environ.setdefault("DATA_KEY", base64.b64encode(b"k" * 32).decode())

from app.models import WorkoutType  # noqa: E402
from app.routers.planner import build_ics  # noqa: E402
from app.services.survey_plan import Survey, daily_targets, rest_day_note, week_basket  # noqa: E402


@pytest.mark.parametrize("goal, n", [("gym", 3), ("run", 5), ("both", 4), ("both", 7), ("run", 1)])
def test_basket_has_exactly_n_sessions(goal, n):
    b = week_basket(Survey(goal=goal, level="intermediate", sessions_per_week=n))
    assert sum(b.values()) == n


def test_gym_only_has_no_runs():
    b = week_basket(Survey(goal="gym", level="advanced", sessions_per_week=5))
    assert b["strength"] == 4 and b["easy_run"] == b["long_run"] == b["intensity"] == 0


def test_beginner_and_avoid_skip_intervals():
    assert week_basket(Survey(goal="run", level="beginner", sessions_per_week=4))["intensity"] == 0
    b = week_basket(Survey(goal="run", level="advanced", sessions_per_week=5, avoid=("intervals", "long_runs")))
    assert b["intensity"] == 0 and b["long_run"] == 0 and b["easy_run"] == 4


def test_runner_gets_strength_from_four_sessions():
    assert week_basket(Survey(goal="run", level="intermediate", sessions_per_week=3))["strength"] == 0
    assert week_basket(Survey(goal="run", level="intermediate", sessions_per_week=4))["strength"] == 1


def test_rest_day_outside_chosen_days():
    s = Survey(goal="gym", level="beginner", sessions_per_week=3, days=(0, 2, 4))
    assert rest_day_note(s, date(2026, 10, 26)) is None            # poniedzialek
    assert "pn, śr, pt" in rest_day_note(s, date(2026, 10, 27))     # wtorek


def test_targets_need_body_data_and_follow_goal():
    base = dict(goal="both", level="intermediate", sessions_per_week=4, weight_kg=80, height_cm=180,
                birth_year=1996, sex="m")
    today = date(2026, 10, 26)
    keep = daily_targets(Survey(**base), "training", today)
    lose = daily_targets(Survey(**base, body_goal="lose"), "training", today)
    gain = daily_targets(Survey(**base, body_goal="gain"), "training", today)
    assert lose["kcal"] < keep["kcal"] < gain["kcal"]
    assert 2600 < keep["kcal"] < 3000                     # Mifflin 1780 x 1,55 ~ 2760
    assert lose["protein_g"] == 160 and keep["protein_g"] == 144
    assert daily_targets(Survey(goal="gym", level="beginner", sessions_per_week=3), "rest", today) is None


def test_ics_blocks_in_utc_and_all_day_workouts():
    block = SimpleNamespace(id=uuid.uuid4(), date=date(2026, 10, 27), start_min=16 * 60, end_min=18 * 60,
                            title="Nauka; sieci, VLAN")
    plan = SimpleNamespace(id=uuid.uuid4(), date=date(2026, 10, 28), title=None, type=WorkoutType.run)
    custom = SimpleNamespace(id=uuid.uuid4(), name="Siłownia A", scheduled_for=date(2026, 10, 29))
    ics = build_ics([block], [plan], [custom], datetime(2026, 10, 26, tzinfo=timezone.utc))
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "DTSTART:20261027T150000Z" in ics            # 16:00 w Warszawie (CET) = 15:00 UTC
    assert "SUMMARY:Nauka\\; sieci\\, VLAN" in ics
    assert "DTSTART;VALUE=DATE:20261028" in ics and "SUMMARY:Bieg" in ics
    assert "SUMMARY:Siłownia A" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
