"""
Silnik decyzyjny Arete - implementacja sekcji 4 dokumentu technicznego.

Deterministyczny: te same dane wejsciowe = ta sama decyzja.
Claude API sluzy wylacznie do tekstowego uzasadnienia (osobny modul), nie do decyzji.
"""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import by_date
from ..models import DailyMetrics, ShiftSchedule, ShiftType, Workout, WorkoutType


# ---------- typy treningow i ich wymagania (Krok 3 z dokumentu) ----------

@dataclass(frozen=True)
class WorkoutRequirement:
    label: str
    min_hrv_pct_of_avg: float   # np. 0.95 = HRV >= 95% sredniej 7d
    min_body_battery: int
    min_sleep_hours: float
    min_sleep_score: int
    priority: int               # nizszy = wazniejszy w koszyku tygodnia


REQUIREMENTS: dict[str, WorkoutRequirement] = {
    "long_run":  WorkoutRequirement("Długi bieg Z2",        0.90, 50, 6.0, 60, priority=1),
    "intensity": WorkoutRequirement("Interwały / tempo",    0.95, 60, 7.0, 70, priority=2),
    "strength":  WorkoutRequirement("Siłownia",             0.90, 50, 6.0, 0,  priority=3),
    "easy_run":  WorkoutRequirement("Bieg luzny Z2",        0.85, 35, 5.0, 0,  priority=4),
    "mobility":  WorkoutRequirement("Mobility / regeneracja", 0.0,  0, 0.0, 0, priority=5),
}

# Degradacja: jak trening nie spelnia minimow, schodzimy nizej
DEGRADE_CHAIN = {
    "intensity": "easy_run",
    "long_run": "easy_run",
    "strength": "mobility",
    "easy_run": "mobility",
    "mobility": "mobility",
}


@dataclass
class DecisionInput:
    today: date
    hrv_today: float | None
    hrv_avg_7d: float | None
    rhr_today: int | None
    rhr_avg_7d: float | None
    sleep_score: int | None
    sleep_hours: float | None
    body_battery: int | None
    training_status: str | None
    yesterday_was_night_shift: bool
    remaining_this_week: list[str]  # klucze z REQUIREMENTS
    body_battery_trusted: bool = False  # patrz check_red_flags


@dataclass
class Decision:
    rest_day: bool
    workout_key: str | None
    workout_label: str
    red_flags: list[str] = field(default_factory=list)
    degraded_from: str | None = None
    facts: dict = field(default_factory=dict)


# ---------- Krok 1: RED FLAGS ----------

def check_red_flags(d: DecisionInput) -> list[str]:
    flags = []
    if d.hrv_today is not None and d.hrv_avg_7d:
        if d.hrv_today < d.hrv_avg_7d * 0.75:
            flags.append(f"HRV {d.hrv_today:.0f} ms to spadek >25% wzgledem sredniej 7d ({d.hrv_avg_7d:.0f} ms)")
    if d.rhr_today is not None and d.rhr_avg_7d:
        if d.rhr_today > d.rhr_avg_7d + 7:
            flags.append(f"RHR {d.rhr_today} bpm, o >7 wyzsze niz srednia 7d ({d.rhr_avg_7d:.0f})")
    if d.sleep_score is not None and d.sleep_score < 50:
        flags.append(f"Sleep Score {d.sleep_score} < 50")
    if d.sleep_hours is not None and d.sleep_hours < 5.0:
        flags.append(f"Sen {d.sleep_hours:.1f} h < 5 h")
    # Body Battery tymczasowo wylaczona z regul: worker pobieral wieczorny
    # odczyt zamiast porannego (wartosci ~5 przez cala historie), wiec ta
    # regula odpalalaby sie codziennie. Wlaczyc po ponownym syncu i weryfikacji,
    # ze wartosci poranne mieszcza sie w sensownym zakresie (typowo 40-95).
    if d.body_battery is not None and d.body_battery < 25 and d.body_battery_trusted:
        flags.append(f"Body Battery {d.body_battery} < 25")
    if d.yesterday_was_night_shift:
        flags.append("Wczoraj nocka - dzien regeneracyjny wg zasady 24 h po nocce")
    if d.training_status and training_status_key(d.training_status) in BAD_TRAINING_STATUSES:
        flags.append(f"Garmin Training Status: {d.training_status}")
    return flags


BAD_TRAINING_STATUSES = ("unproductive", "overreaching", "strained")


def training_status_key(raw: str) -> str:
    """
    Garmin zwraca fraze z numerem wariantu, np. "OVERREACHING_1", "PRODUCTIVE_3".
    Porownanie calego napisu z "overreaching" nigdy nie trafialo, wiec red flag
    z Training Status sie nie wlaczal. Obcinamy sufiks i normalizujemy wielkosc.
    """
    return re.sub(r"_\d+$", "", raw.strip().lower())


# ---------- Krok 3: czy stan pozwala na trening ----------

def meets_requirements(d: DecisionInput, key: str) -> bool:
    req = REQUIREMENTS[key]
    if d.hrv_today is not None and d.hrv_avg_7d:
        if d.hrv_today < d.hrv_avg_7d * req.min_hrv_pct_of_avg:
            return False
    if d.body_battery_trusted and d.body_battery is not None \
            and d.body_battery < req.min_body_battery:
        return False
    if d.sleep_hours is not None and d.sleep_hours < req.min_sleep_hours:
        return False
    if req.min_sleep_score and d.sleep_score is not None and d.sleep_score < req.min_sleep_score:
        return False
    return True


# ---------- glowna decyzja ----------

def decide(d: DecisionInput) -> Decision:
    facts = {
        "hrv_today": d.hrv_today, "hrv_avg_7d": d.hrv_avg_7d,
        "rhr_today": d.rhr_today, "sleep_score": d.sleep_score,
        "sleep_hours": d.sleep_hours, "body_battery": d.body_battery,
        "remaining": d.remaining_this_week,
    }

    # Krok 1: red flags => regen
    flags = check_red_flags(d)
    if flags:
        return Decision(rest_day=True, workout_key="mobility",
                        workout_label="Regeneracja: mobility 15 min + spacer",
                        red_flags=flags, facts=facts)

    # Krok 2: priorytetyzacja koszyka tygodnia
    remaining = sorted(
        [k for k in d.remaining_this_week if k in REQUIREMENTS],
        key=lambda k: REQUIREMENTS[k].priority,
    )
    if not remaining:
        return Decision(rest_day=True, workout_key="mobility",
                        workout_label="Tydzień zrealizowany - mobility albo pełny odpoczynek",
                        facts=facts)

    # Krok 3: pierwszy z priorytetu, ktory spelnia wymagania; inaczej degradacja
    for key in remaining:
        if meets_requirements(d, key):
            return Decision(rest_day=False, workout_key=key,
                            workout_label=REQUIREMENTS[key].label, facts=facts)

    top = remaining[0]
    degraded = DEGRADE_CHAIN[top]
    return Decision(rest_day=(degraded == "mobility"), workout_key=degraded,
                    workout_label=REQUIREMENTS[degraded].label,
                    degraded_from=top, facts=facts)


# ---------- budowanie DecisionInput z bazy ----------

def build_input(db: Session, today: date, remaining: list[str]) -> DecisionInput:
    week_ago = today - timedelta(days=7)

    metrics_today = by_date(db, DailyMetrics, today)
    history = db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= week_ago, DailyMetrics.date < today)
    ).scalars().all()

    hrvs = [float(m.hrv_overnight_ms) for m in history if m.hrv_overnight_ms]
    rhrs = [m.rhr for m in history if m.rhr]

    yesterday = today - timedelta(days=1)
    shift_yesterday = by_date(db, ShiftSchedule, yesterday)

    return DecisionInput(
        today=today,
        hrv_today=float(metrics_today.hrv_overnight_ms) if metrics_today and metrics_today.hrv_overnight_ms else None,
        hrv_avg_7d=mean(hrvs) if hrvs else None,
        rhr_today=metrics_today.rhr if metrics_today else None,
        rhr_avg_7d=mean(rhrs) if rhrs else None,
        sleep_score=metrics_today.sleep_score if metrics_today else None,
        sleep_hours=float(metrics_today.sleep_hours) if metrics_today and metrics_today.sleep_hours else None,
        body_battery=metrics_today.body_battery_morning if metrics_today else None,
        body_battery_trusted=bool(
            metrics_today and metrics_today.body_battery_morning
            and metrics_today.body_battery_morning >= 20
        ),
        training_status=metrics_today.training_status if metrics_today else None,
        yesterday_was_night_shift=bool(shift_yesterday and shift_yesterday.shift_type == ShiftType.night),
        remaining_this_week=remaining,
    )


DEFAULT_BASKET = {"long_run": 1, "intensity": 1, "easy_run": 1, "strength": 2, "mobility": 1}


def remaining_basket(db: Session, today: date, basket: dict[str, int] | None = None) -> list[str]:
    """Koszyk tygodnia minus to, co juz zrobione. Domyslny (faza BASE) albo z ankiety."""
    basket = dict(basket or DEFAULT_BASKET)

    week_start = today - timedelta(days=today.weekday())
    done = db.execute(
        select(Workout).where(Workout.date >= week_start, Workout.date <= today, Workout.completed)
    ).scalars().all()

    for w in done:
        if w.type == WorkoutType.strength and basket["strength"] > 0:
            basket["strength"] -= 1
        elif w.type == WorkoutType.mobility and basket["mobility"] > 0:
            basket["mobility"] -= 1
        elif w.type == WorkoutType.run:
            dist = float(w.distance_km or 0)
            avg = w.avg_hr or 0
            if dist >= 14 and basket["long_run"] > 0:
                basket["long_run"] -= 1
            elif avg >= 165 and basket["intensity"] > 0:
                basket["intensity"] -= 1
            elif basket["easy_run"] > 0:
                basket["easy_run"] -= 1

    return [k for k, v in basket.items() for _ in range(v)]


# ---------- kalorie / makro (sekcja 4.3 i 9.2) ----------

DAY_KCAL = {"rest": 2300, "training": 2500, "long": 2800}


def day_kind_for(decision: "Decision") -> str:
    """Rodzaj dnia do kalorii: wolny, treningowy, albo dlugi bieg / akcent."""
    # mobility po degradacji nie ma flagi rest_day, ale kalorycznie to dzien wolny
    if decision.rest_day or decision.workout_key == "mobility":
        return "rest"
    if decision.workout_key in ("long_run", "intensity"):
        return "long"
    return "training"


def daily_targets(weight_kg: float, day_kind: str = "training") -> dict:
    """
    Plan Feniks: utrzymanie ~3000 kcal (Garmin 2900-3500, Mifflin x1,55 ~3040),
    deficyt ~500 kcal srednio w tygodniu. Bialko ~2 g/kg codziennie, tluszcz
    wyzszy w dni wolne, wegle ida za treningiem.
    """
    protein = round(weight_kg * 2.05)
    kcal = DAY_KCAL.get(day_kind, DAY_KCAL["training"])
    fat = 75 if day_kind == "rest" else 70
    carbs = round((kcal - protein * 4 - fat * 9) / 4)
    return {"kcal": kcal, "protein_g": protein, "fat_g": fat, "carbs_g": carbs,
            "day_kind": day_kind}
