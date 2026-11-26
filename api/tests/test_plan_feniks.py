"""Testy planu Feniks i kalorii dnia - spojnosc tabeli tygodni z zasadami planu."""
from collections import defaultdict
from datetime import date, timedelta

import pytest

from app.services import plan_feniks as P
from app.services.decision_engine import Decision, daily_targets, day_kind_for
from app.services.plan_service import KIND_TO_TYPE, RUN_KINDS, _session

SESSIONS = [_session(s) for s in P.SESSIONS]


def weekly_km() -> dict[date, float]:
    out: dict[date, float] = defaultdict(float)
    for d, kind, _t, km, *_ in SESSIONS:
        if kind in RUN_KINDS:
            day = date.fromisoformat(d)
            out[day - timedelta(days=day.weekday())] += km or 0
    return out


def test_plan_spans_agreed_dates():
    dates = [date.fromisoformat(s[0]) for s in SESSIONS]
    assert min(dates) == date(2026, 10, 16)
    assert max(dates) <= date(2027, 4, 23)          # 24-25.04 wesele - zero treningow
    assert date(2027, 4, 21) in dates               # test 10 km


def test_every_kind_is_known():
    assert {s[1] for s in SESSIONS} <= set(KIND_TO_TYPE)


def test_at_most_two_sessions_per_day():
    per_day = defaultdict(int)
    for s in SESSIONS:
        per_day[s[0]] += 1
    assert max(per_day.values()) <= 2


def test_full_weeks_grow_at_most_10_percent():
    """Pelny tydzien (nie lzejszy) rosnie o <=10% wzgledem poprzedniego pelnego (+3 km luzu)."""
    light = {date.fromisoformat(w[1]) for w in P.WEEK_SPEC if w[4]}
    full = [(m, km) for m, km in sorted(weekly_km().items())
            if m in {date.fromisoformat(w[1]) for w in P.WEEK_SPEC} and m not in light]
    for (_, prev), (monday, km) in zip(full, full[1:]):
        if monday == P.VOLUME_JUMP:      # swiadomy, jednorazowy skok po restarcie
            assert km <= prev * 1.35, f"{monday}: {prev} -> {km} km"
            continue
        assert km <= max(prev * 1.10, prev + 3), f"{monday}: {prev} -> {km} km"


def test_light_weeks_every_3_to_4_weeks():
    numbers = [w[0] for w in P.WEEK_SPEC if w[4]]
    gaps = [b - a for a, b in zip(numbers, numbers[1:])]
    assert all(2 <= g <= 4 for g in gaps), gaps


def test_no_spine_unfriendly_exercises():
    banned = ("russian twist", "sit-up", "brzuszki", "w opadzie", "hanging leg")
    for s in SESSIONS:
        for item in s[6] or []:
            assert not any(b in item[0].lower() for b in banned), item[0]


def test_deadlift_progression_stages():
    stage = lambda w: P.strength_a(w)[0][0].lower()  # noqa: E731
    assert "zawias" in stage(1)
    assert "rdl" in stage(4)
    assert "wysokie uchwyty" in stage(10)
    assert "z podlogi" in stage(14)
    assert "klasyczny" in stage(20)


def test_one_session_per_day_in_new_layout():
    """Od 26.10 jedna sesja dziennie (praca + nauka LFCS)."""
    per_day = defaultdict(int)
    for s in SESSIONS:
        if s[0] >= "2026-10-26":
            per_day[s[0]] += 1
    assert max(per_day.values()) == 1


def test_three_gyms_and_three_runs_in_full_week():
    week = [s for s in SESSIONS if "2026-11-16" <= s[0] <= "2026-11-22"]
    kinds = [s[1] for s in week]
    assert sorted(k for k in kinds if k.startswith("strength")) == \
        ["strength_a", "strength_b", "strength_c"]
    assert sum(1 for k in kinds if k in RUN_KINDS) == 3


def test_light_week_drops_gym_c():
    week = [s[1] for s in SESSIONS if "2026-11-09" <= s[0] <= "2026-11-15"]
    assert "strength_c" not in week and "strength_a" in week and "strength_b" in week


def test_every_gym_item_has_rest_and_rir_note():
    for w in (2, 10, 20):
        for item in P.strength_a(w) + P.strength_b(w) + P.strength_c(w):
            assert len(item) == 6 and item[4] >= 30 and item[5], item


def test_bench_first_with_long_rest_and_pullups_after():
    b = P.strength_b(5)
    assert "wyciskanie" in b[0][0].lower() and b[0][4] >= 180
    pull = next(i for i, e in enumerate(b) if "podciaganie" in e[0].lower())
    assert b[pull][4] >= 150
    assert all("wyciskanie" in e[0].lower() for e in b[:pull])   # cale wyciskanie przed drazkiem


def test_deadlift_never_close_to_failure():
    for w in range(3, 27):
        assert "RIR 3" in P.strength_a(w)[0][5]


def test_tuesday_accent_rotation_from_december():
    """Od 1.12: akcent we wtorek, rotacja 4x4 <-> prog/tempo, max jeden akcent w tygodniu."""
    tempo = [s for s in SESSIONS if s[1] == "tempo" and s[0] >= "2026-11-30"]
    assert tempo and all(date.fromisoformat(s[0]).weekday() == 1 for s in tempo)
    per_week = defaultdict(int)
    for s in tempo:
        d = date.fromisoformat(s[0])
        per_week[d - timedelta(days=d.weekday())] += 1
    assert max(per_week.values()) == 1
    titles = [s[2] for s in sorted(tempo)]
    assert titles[0] == "Interwały 3×4 min"
    assert not any(a.startswith("Interwały") and b.startswith("Interwały")
                   for a, b in zip(titles, titles[1:]))       # nigdy dwa 4x4 pod rzad


def test_day_kind_and_targets():
    rest = Decision(rest_day=True, workout_key="mobility", workout_label="")
    long = Decision(rest_day=False, workout_key="long_run", workout_label="")
    gym = Decision(rest_day=False, workout_key="strength", workout_label="")
    degraded = Decision(rest_day=False, workout_key="mobility", workout_label="")
    assert day_kind_for(rest) == "rest"
    assert day_kind_for(degraded) == "rest"
    assert day_kind_for(long) == "long"
    assert day_kind_for(gym) == "training"

    t = daily_targets(90.5, "training")
    assert t["kcal"] == 2500 and t["protein_g"] == 186
    assert t["protein_g"] * 4 + t["fat_g"] * 9 + t["carbs_g"] * 4 == pytest.approx(2500, abs=4)
    assert daily_targets(90.5, "rest")["kcal"] < t["kcal"] < daily_targets(90.5, "long")["kcal"]

