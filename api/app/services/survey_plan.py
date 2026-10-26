"""
Plan z ankiety - dla kont bez wlasnego, zaimportowanego planu.

Dwie rzeczy:
  1. koszyk tygodnia (klucze silnika decyzyjnego) z celu, poziomu, liczby
     treningow i tego, czego ktos nie chce robic,
  2. kalorie i makro z wagi, wzrostu, wieku i celu sylwetkowego.

Zasady sa celowo proste i jawne (wersja 1). Ogolne zalecenia, z ktorych
wychodza: Mifflin-St Jeor do spoczynkowej przemiany materii, wspolczynnik
aktywnosci wg liczby treningow, deficyt ok. 15-20% przy redukcji, bialko
1,6-2,2 g/kg masy ciala, w biegu wiekszosc objetosci spokojnie, a akcent
dopiero po okresie bazy (nie u poczatkujacych).
"""
from dataclasses import dataclass
from datetime import date

DAY_NAMES = ["pn", "wt", "śr", "cz", "pt", "so", "nd"]

# czego mozna nie chciec robic - te, ktore zmieniaja koszyk, plus cwiczenia
# pomijane przy ukladaniu treningow silowych
AVOID = {
    "intervals": "Interwały i szybkie biegi",
    "long_runs": "Długie biegi",
    "deadlift": "Martwy ciąg",
    "barbell_squat": "Przysiad ze sztangą",
    "jumps": "Skoki i plyometria",
    "machines": "Maszyny na siłowni",
    "burpees": "Burpees",
}


@dataclass
class Survey:
    goal: str                       # gym | run | both
    level: str                      # beginner | intermediate | advanced
    sessions_per_week: int
    body_goal: str = "keep"         # lose | keep | gain
    run_goal: str | None = None
    gym_goal: str | None = None
    weight_kg: float | None = None
    height_cm: int | None = None
    birth_year: int | None = None
    sex: str | None = None          # m | k | None
    days: tuple[int, ...] = ()
    avoid: tuple[str, ...] = ()


def from_row(row) -> Survey:
    return Survey(goal=row.goal, level=row.level, sessions_per_week=row.sessions_per_week,
                  body_goal=row.body_goal, run_goal=row.run_goal, gym_goal=row.gym_goal,
                  weight_kg=float(row.weight_kg) if row.weight_kg else None,
                  height_cm=row.height_cm, birth_year=row.birth_year, sex=row.sex,
                  days=tuple(row.days or ()), avoid=tuple(row.avoid or ()))


def week_basket(s: Survey) -> dict[str, int]:
    """Ile treningow kazdego rodzaju w tygodniu."""
    n = max(1, min(s.sessions_per_week, 7))
    if s.goal == "gym":
        strength = min(n, 4)
        runs = 0
    elif s.goal == "run":
        # jedna sila w tygodniu przy 4+ treningach - mniej kontuzji w bieganiu
        strength = 1 if n >= 4 else 0
        runs = n - strength
    else:
        strength = min(3, (n + 1) // 2)
        runs = n - strength

    basket = {"strength": strength, "long_run": 0, "intensity": 0, "easy_run": 0, "mobility": 0}
    if runs:
        long_ok = runs >= 2 and "long_runs" not in s.avoid
        hard_ok = runs >= 3 and s.level != "beginner" and "intervals" not in s.avoid
        basket["long_run"] = 1 if long_ok else 0
        basket["intensity"] = 1 if hard_ok else 0
        basket["easy_run"] = runs - basket["long_run"] - basket["intensity"]
    # siłownia ponad 4 razy nie ma sensu na start - reszta to regeneracja
    basket["mobility"] = n - sum(basket.values())
    return basket


def rest_day_note(s: Survey, today: date) -> str | None:
    """Dzien spoza wybranych w ankiecie = wolne. Bez wybranych dni - kazdy dzien moze byc treningowy."""
    if not s.days or today.weekday() in s.days:
        return None
    return "Dzień wolny - trenujesz w: " + ", ".join(DAY_NAMES[d] for d in sorted(s.days))


def daily_targets(s: Survey, day_kind: str, today: date, weight_kg: float | None = None) -> dict | None:
    """Kalorie i makro na dzien. Bez wagi, wzrostu i wieku nie zgadujemy - None."""
    weight = weight_kg or s.weight_kg
    if not (weight and s.height_cm and s.birth_year):
        return None
    age = today.year - s.birth_year
    sex_const = {"m": 5, "k": -161}.get(s.sex or "", -78)     # bez podanej plci - srodek
    bmr = 10 * weight + 6.25 * s.height_cm - 5 * age + sex_const
    n = s.sessions_per_week
    factor = 1.375 if n <= 2 else 1.55 if n <= 4 else 1.725
    tdee = bmr * factor
    goal_kcal = {"lose": tdee - min(500, tdee * 0.18), "gain": tdee + min(300, tdee * 0.1)}.get(s.body_goal, tdee)
    # srednia tygodnia zostaje ta sama, dni treningowe dostaja wiecej niz wolne
    day_delta = {"rest": -150, "training": 50, "long": 250}.get(day_kind, 0)
    kcal = round((goal_kcal + day_delta) / 10) * 10

    protein = round(weight * (2.0 if s.body_goal == "lose" else 1.8))
    fat = round(weight * 0.9)
    carbs = max(0, round((kcal - protein * 4 - fat * 9) / 4))
    return {"kcal": kcal, "protein_g": protein, "fat_g": fat, "carbs_g": carbs, "day_kind": day_kind}
