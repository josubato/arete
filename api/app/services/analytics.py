"""
Arete - warstwa analityczna.

Wszystko liczone deterministycznie. Zadna metryka nie pochodzi z modelu jezykowego.
Zrodla modeli podane przy kazdej funkcji - warto je znac, bo czesc ma w literaturze
mieszane wsparcie i traktujemy je jako sygnal, nie wyrocznie.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DailyMetrics, ShiftSchedule, UserProfile, Workout, WorkoutType
from ..timeutil import local_today


# =====================================================================
# 1. OBCIAZENIE TRENINGOWE
# =====================================================================

def trimp_banister(duration_min: float, avg_hr: int, hr_rest: int, hr_max: int,
                   male: bool = True) -> float:
    """
    Banister TRIMP - obciazenie wazone intensywnoscia.
    Model z lat 90., szeroko stosowany. Wykladnik 1.92 dla mezczyzn.

    TRIMP = czas * HRr * 0.64 * e^(1.92 * HRr),  HRr = (HR-HRrest)/(HRmax-HRrest)
    """
    if not duration_min or not avg_hr or hr_max <= hr_rest:
        return 0.0
    hrr = (avg_hr - hr_rest) / (hr_max - hr_rest)
    hrr = max(0.0, min(1.0, hrr))
    k = 1.92 if male else 1.67
    return round(duration_min * hrr * 0.64 * math.exp(k * hrr), 1)


def trimp_from_zones(zone_minutes: dict, weights=(1, 2, 3, 4, 5)) -> float:
    """
    TRIMP strefowy (Edwards).

    UWAGA: daje wartosci ~1.6x wyzsze niz Banister dla tego samego treningu,
    wiec NIE mieszamy obu metod w jednej serii czasowej - CTL i ATL by sie
    rozjechaly. Zostawione do porownan miedzy trenigami tego samego typu.
    """
    if not zone_minutes:
        return 0.0
    total = 0.0
    for i, w in enumerate(weights, start=1):
        total += float(zone_minutes.get(f"z{i}", 0) or 0) * w
    return round(total, 1)


# --- strefy wg Karvonena (rezerwa tetna), nie wg %HRmax jak u Garmina ---

KARVONEN_BOUNDS = (0.50, 0.60, 0.70, 0.80, 0.90)  # dolne granice Z1..Z5 w %HRR


def hr_to_karvonen_zone(hr: int, hr_rest: int, hr_max: int) -> str:
    """
    Tetno -> strefa wg %HRR.
    Przy HRmax 196 / HRrest 50: 150 bpm = 68.5% HRR = Z2
    (Garmin zaliczylby to samo tetno do Z3, bo liczy %HRmax: 150/196 = 76.5%).
    """
    if hr_max <= hr_rest:
        return "z1"
    hrr = (hr - hr_rest) / (hr_max - hr_rest)
    for i in range(4, -1, -1):
        if hrr >= KARVONEN_BOUNDS[i]:
            return f"z{i + 1}"
    return "z1"


def remap_garmin_zones(zone_minutes: dict, hr_rest: int, hr_max: int) -> dict:
    """
    Garmin liczy strefy jako %HRmax, my uzywamy Karvonena (%HRR). Kubelki
    trzeba przeliczyc.

    Metoda: kazdy kubelek Garmina to przedzial tetna w bpm. Nasze strefy tez.
    Minuty rozdzielamy proporcjonalnie do czesci wspolnej przedzialow.

    Wczesniejsza wersja przypisywala caly kubelek do strefy, w ktorej lezal
    jego srodek - przez to zadna minuta nie trafiala do Z3 i rozklad byl
    znieksztalcony. Ta wersja dzieli kubelek miedzy strefy.

    Nadal jest to przyblizenie: zaklada rownomierny rozklad czasu w obrebie
    kubelka Garmina. Dokladny wynik wymagalby surowego szeregu tetna.
    """
    out = {f"z{i}": 0.0 for i in range(1, 6)}
    if hr_max <= hr_rest:
        return out

    hrr_span = hr_max - hr_rest
    # granice naszych stref w bpm
    ours = []
    for i, lo in enumerate(KARVONEN_BOUNDS):
        hi = KARVONEN_BOUNDS[i + 1] if i + 1 < len(KARVONEN_BOUNDS) else 1.0
        ours.append((f"z{i + 1}", hr_rest + lo * hrr_span, hr_rest + hi * hrr_span))

    for i in range(1, 6):
        minutes = float(zone_minutes.get(f"z{i}", 0) or 0)
        if not minutes:
            continue
        g_lo = (0.5 + 0.1 * (i - 1)) * hr_max          # granice kubelka Garmina
        g_hi = (0.5 + 0.1 * i) * hr_max
        width = g_hi - g_lo
        if width <= 0:
            continue

        assigned = 0.0
        for name, o_lo, o_hi in ours:
            overlap = min(g_hi, o_hi) - max(g_lo, o_lo)
            if overlap > 0:
                share = minutes * (overlap / width)
                out[name] += share
                assigned += share
        # reszta ponizej Z1 albo powyzej Z5 - dosypujemy do skrajnej strefy
        leftover = minutes - assigned
        if leftover > 0.01:
            out["z1" if g_hi <= ours[0][1] else "z5"] += leftover

    return {k: round(v, 1) for k, v in out.items()}


@dataclass
class LoadPoint:
    date: date
    daily_load: float
    ctl: float   # chronic training load - "forma", EMA 42 dni
    atl: float   # acute training load - "zmeczenie", EMA 7 dni
    tsb: float   # training stress balance = ctl - atl, "swiezosc"
    acwr: float  # acute:chronic workload ratio


def load_series(db: Session, start: date, end: date, hr_rest: int, hr_max: int) -> list[LoadPoint]:
    """
    Model impulse-response (Banister / Coggan). CTL i ATL to wykladnicze
    srednie kroczace obciazenia dziennego.

    UWAGA: progi ACWR (>1.5 = podwyzszone ryzyko kontuzji) maja w literaturze
    sportowej mieszane wsparcie - czesc nowszych prac je podwaza. Traktuj jako
    sygnal do sprawdzenia, nie jako diagnoze.
    """
    workouts = db.execute(
        select(Workout).where(Workout.date >= start - timedelta(days=42),
                              Workout.date <= end,
                              Workout.planned.is_(False))
    ).scalars().all()

    # JEDNA metoda dla wszystkich treningow. Mieszanie Edwards/Banister
    # rozjezdzalo CTL i ATL, bo skale roznia sie okolo 1.6x.
    per_day: dict[date, float] = {}
    for w in workouts:
        load = trimp_banister(w.duration_min or 0, w.avg_hr or 0, hr_rest, hr_max)
        per_day[w.date] = per_day.get(w.date, 0.0) + load

    ctl = atl = 0.0
    ctl_tau, atl_tau = 42.0, 7.0
    out: list[LoadPoint] = []

    day = start - timedelta(days=42)
    while day <= end:
        load = per_day.get(day, 0.0)
        ctl += (load - ctl) / ctl_tau
        atl += (load - atl) / atl_tau
        if day >= start:
            acwr = round(atl / ctl, 2) if ctl > 1 else 0.0
            out.append(LoadPoint(day, round(load, 1), round(ctl, 1),
                                 round(atl, 1), round(ctl - atl, 1), acwr))
        day += timedelta(days=1)
    return out


# =====================================================================
# 2. EFEKTYWNOSC BIEGU
# =====================================================================

def efficiency_factor(distance_km: float, duration_min: float, avg_hr: int) -> float | None:
    """
    Efficiency Factor = predkosc / tetno (m/min na uderzenie).

    To jest metryka, ktora pokazuje progres niewidoczny na VO2max Garmina:
    jesli biegniesz szybciej przy tym samym tetnie, EF rosnie.
    Porownywac tylko biegi o podobnym charakterze (dlugie Z2 z dlugimi Z2).
    """
    if not (distance_km and duration_min and avg_hr):
        return None
    speed_m_per_min = (distance_km * 1000) / duration_min
    return round(speed_m_per_min / avg_hr, 3)


def aerobic_efficiency_series(db: Session, start: date, end: date,
                              min_km: float = 6.0, max_hr_cap: int = 160) -> list[dict]:
    """
    EF tylko dla biegow tlenowych (dlugosc >= min_km, srednie tetno <= cap),
    zeby porownywac porownywalne. Interwaly zaburzalyby trend.
    """
    runs = db.execute(
        select(Workout).where(Workout.type == WorkoutType.run,
                              Workout.date >= start, Workout.date <= end,
                              Workout.planned.is_(False))
        .order_by(Workout.date)
    ).scalars().all()

    out = []
    for r in runs:
        if not (r.distance_km and r.duration_min and r.avg_hr):
            continue
        if float(r.distance_km) < min_km or r.avg_hr > max_hr_cap:
            continue
        ef = efficiency_factor(float(r.distance_km), r.duration_min, r.avg_hr)
        if ef:
            out.append({
                "date": r.date.isoformat(),
                "ef": ef,
                "distance_km": float(r.distance_km),
                "avg_hr": r.avg_hr,
                "pace": float(r.avg_pace_min_per_km) if r.avg_pace_min_per_km else None,
            })
    return out


# =====================================================================
# 3. HRV - BASELINE I ODCHYLENIA
# =====================================================================

def hrv_baseline(db: Session, end: date, window: int = 60) -> list[dict]:
    """
    Baseline HRV = srednia kroczaca 60 dni + odchylenie standardowe.
    Wlasciwa interpretacja: pojedynczy dzien poza pasmem (baseline +/- 1 SD)
    znaczy wiecej niz sztywny prog procentowy.

    To jest dokladniejsza metoda niz "spadek o 25%" z pierwotnego dokumentu.
    """
    rows = db.execute(
        select(DailyMetrics).where(DailyMetrics.date <= end,
                                   DailyMetrics.hrv_overnight_ms.is_not(None))
        .order_by(DailyMetrics.date)
    ).scalars().all()

    vals = [(r.date, float(r.hrv_overnight_ms)) for r in rows]
    out = []
    for i, (d, v) in enumerate(vals):
        hist = [x for _, x in vals[max(0, i - window):i + 1]]
        if len(hist) < 7:
            continue
        mean = sum(hist) / len(hist)
        var = sum((x - mean) ** 2 for x in hist) / len(hist)
        sd = math.sqrt(var)
        out.append({
            "date": d.isoformat(),
            "hrv": round(v, 1),
            "baseline": round(mean, 1),
            "lower": round(mean - sd, 1),
            "upper": round(mean + sd, 1),
            "status": "low" if v < mean - sd else ("high" if v > mean + sd else "normal"),
        })
    return out


# =====================================================================
# 4. PREDYKCJA CZASU NA DYSTANSIE
# =====================================================================

def riegel_prediction(known_distance_km: float, known_time_min: float,
                      target_distance_km: float, exponent: float = 1.06) -> float:
    """
    Formula Riegela (1981): T2 = T1 * (D2/D1)^1.06

    Dziala rozsadnie dla dystansow 1500 m - maraton przy zalozeniu adekwatnego
    przygotowania do dluzszego dystansu. Przy braku bazy wytrzymalosciowej
    zawyza mozliwosci na dlugim dystansie - traktuj jako gorny pulap.
    """
    if known_distance_km <= 0 or known_time_min <= 0:
        return 0.0
    return round(known_time_min * (target_distance_km / known_distance_km) ** exponent, 1)


def best_efforts(db: Session, start: date, end: date) -> list[dict]:
    """Najszybsze biegi w kilku przedzialach dystansu - baza do predykcji."""
    runs = db.execute(
        select(Workout).where(Workout.type == WorkoutType.run,
                              Workout.date >= start, Workout.date <= end,
                              Workout.distance_km.is_not(None),
                              Workout.planned.is_(False))
    ).scalars().all()

    buckets = {"5k": (4.5, 6.0), "8k": (7.0, 9.0), "10k": (9.5, 11.0),
               "15k": (14.0, 16.5), "20k+": (18.0, 45.0)}
    out = []
    for name, (lo, hi) in buckets.items():
        candidates = [r for r in runs if lo <= float(r.distance_km) <= hi
                      and r.avg_pace_min_per_km]
        if not candidates:
            continue
        best = min(candidates, key=lambda r: float(r.avg_pace_min_per_km))
        out.append({
            "bucket": name,
            "date": best.date.isoformat(),
            "distance_km": float(best.distance_km),
            "duration_min": best.duration_min,
            "pace": float(best.avg_pace_min_per_km),
            "avg_hr": best.avg_hr,
        })
    return out


def half_marathon_forecast(db: Session, start: date, end: date) -> dict | None:
    """
    Predykcja na 21.1 km.

    Kluczowe: bierzemy wysilek dajacy NAJLEPSZA prognoze, nie najdluzszy bieg.
    Wczesniejsza wersja wybierala najdluzszy dystans, przez co spokojne
    wybieganie przebijalo szybszy krotszy bieg i zanizalo wynik.
    """
    efforts = best_efforts(db, start, end)
    usable = [e for e in efforts if e.get("duration_min")]
    if not usable:
        return None

    scored = []
    for e in usable:
        pred = riegel_prediction(e["distance_km"], e["duration_min"], 21.1)
        if pred > 0:
            scored.append((pred, e))
    if not scored:
        return None

    scored.sort(key=lambda x: x[0])
    pred, ref = scored[0]          # najlepsza (najszybsza) prognoza
    worst_pred, worst_ref = scored[-1]

    return {
        "based_on": f'{ref["distance_km"]:.1f} km z {ref["date"]} '
                    f'(tempo {ref["pace"]:.2f} min/km, tetno {ref["avg_hr"] or "?"})',
        "predicted_min": pred,
        "predicted_time": f"{int(pred // 60)}:{int(pred % 60):02d}",
        "pace_min_per_km": round(pred / 21.1, 2),
        "range_time": f"{int(worst_pred // 60)}:{int(worst_pred % 60):02d}",
        "extrapolation_factor": round(21.1 / ref["distance_km"], 1),
        "caveat": "Formula Riegela zaklada adekwatne przygotowanie do dystansu docelowego. "
                  "Im wiekszy przeskok dystansu, tym bardziej optymistyczna prognoza. "
                  "Przy braku regularnych dlugich wybiegan realny czas bedzie gorszy.",
    }


# =====================================================================
# 5. ROZKLAD INTENSYWNOSCI
# =====================================================================

def intensity_distribution(db: Session, start: date, end: date,
                           hr_max: int, hr_rest: int) -> dict:
    """
    Ile czasu w strefach. Klucz do pytania 'dlaczego nie widze progresu':
    model polaryzacyjny mowi ~80% objetosci nisko, ~20% wysoko.
    Rozklad z duza iloscia Z3 ('szara strefa') to czesta przyczyna stagnacji.
    """
    runs = db.execute(
        select(Workout).where(Workout.type == WorkoutType.run,
                              Workout.date >= start, Workout.date <= end,
                              Workout.planned.is_(False))
    ).scalars().all()

    totals = {f"z{i}": 0.0 for i in range(1, 6)}
    from_zones, from_avg = 0, 0

    for r in runs:
        if r.zone_distribution:
            # przeliczamy kubelki Garmina (%HRmax) na nasze strefy Karvonena
            mapped = remap_garmin_zones(r.zone_distribution, hr_rest, hr_max)
            for k, v in mapped.items():
                totals[k] += v
            from_zones += 1
        elif r.avg_hr and r.duration_min:
            z = hr_to_karvonen_zone(r.avg_hr, hr_rest, hr_max)
            totals[z] += r.duration_min
            from_avg += 1

    total_min = sum(totals.values())
    pct = {k: round(v / total_min * 100, 1) if total_min else 0.0 for k, v in totals.items()}
    easy = pct["z1"] + pct["z2"]
    hard = pct["z4"] + pct["z5"]

    return {
        "minutes": {k: round(v, 1) for k, v in totals.items()},
        "percent": pct,
        "total_min": round(total_min, 1),
        "runs_with_zones": from_zones,
        "runs_estimated": from_avg,
        "easy_pct": round(easy, 1),
        "gray_zone_pct": pct["z3"],
        "hard_pct": round(hard, 1),
    }


# =====================================================================
# 6. KORELACJE
# =====================================================================

def pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 5:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return round(num / (dx * dy), 3) if dx and dy else None


def correlations(db: Session, start: date, end: date) -> list[dict]:
    """
    Korelacje miedzy metrykami. Pearson na parach dostepnych dni.

    UWAGA INTERPRETACYJNA: korelacja to nie przyczynowosc, a przy n < 30
    wynik jest bardzo niestabilny. Traktuj jako podpowiedz gdzie szukac,
    nie jako dowod.
    """
    rows = db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end)
        .order_by(DailyMetrics.date)
    ).scalars().all()

    by_date = {r.date: r for r in rows}
    out = []

    def pair(name: str, getter_x, getter_y, desc: str, shift_days: int = 0):
        xs, ys = [], []
        for r in rows:
            y_row = by_date.get(r.date + timedelta(days=shift_days))
            if y_row is None:
                continue
            x, y = getter_x(r), getter_y(y_row)
            if x is not None and y is not None:
                xs.append(float(x)); ys.append(float(y))
        c = pearson(xs, ys)
        if c is not None:
            out.append({"name": name, "r": c, "n": len(xs), "description": desc})

    pair("Sen -> HRV nastepnego dnia",
         lambda r: r.sleep_hours, lambda r: r.hrv_overnight_ms,
         "Czy dluzszy sen przeklada sie na wyzsze HRV kolejnej nocy", shift_days=1)
    pair("Sleep score -> Body Battery",
         lambda r: r.sleep_score, lambda r: r.body_battery_morning,
         "Jakosc snu a poranna energia")
    pair("HRV -> RHR",
         lambda r: r.hrv_overnight_ms, lambda r: r.rhr,
         "Zwykle ujemna: wyzsze HRV = nizsze tetno spoczynkowe")
    pair("Kalorie spalone -> sen tej nocy",
         lambda r: r.calories_burned_total, lambda r: r.sleep_hours,
         "Czy ciezszy dzien wydluza sen")
    pair("Kroki -> HRV nastepnego dnia",
         lambda r: r.steps, lambda r: r.hrv_overnight_ms,
         "Aktywnosc dzienna a regeneracja", shift_days=1)
    return out


# =====================================================================
# 7. TREND WAGI
# =====================================================================

def weight_trend(db: Session, start: date, end: date, window: int = 7) -> dict:
    """
    Srednia kroczaca wagi + regresja liniowa dla tempa zmian.
    Pojedyncze wazenie jest zaszumione (woda, glikogen) - liczy sie trend.
    """
    rows = db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end,
                                   DailyMetrics.weight_kg.is_not(None))
        .order_by(DailyMetrics.date)
    ).scalars().all()

    pts = [(r.date, float(r.weight_kg)) for r in rows]
    series = []
    for i, (d, w) in enumerate(pts):
        win = [x for _, x in pts[max(0, i - window + 1):i + 1]]
        series.append({"date": d.isoformat(), "weight": w,
                       "trend": round(sum(win) / len(win), 2)})

    rate = None
    if len(pts) >= 4:
        x0 = pts[0][0]
        xs = [(d - x0).days for d, _ in pts]
        ys = [w for _, w in pts]
        n = len(xs)
        mx, my = sum(xs) / n, sum(ys) / n
        den = sum((x - mx) ** 2 for x in xs)
        if den:
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
            rate = round(slope * 7, 3)  # kg/tydzien

    return {"series": series, "kg_per_week": rate, "points": len(pts)}


# =====================================================================
# AGREGAT
# =====================================================================

def full_report(db: Session, days: int = 120, pred_source: str = "runs") -> dict:
    end = local_today()
    start = end - timedelta(days=days)

    profile = db.execute(select(UserProfile)).scalars().first()
    hr_max = profile.hr_max if profile else 196
    hr_rest = profile.hr_rest if profile else 50

    loads = load_series(db, start, end, hr_rest, hr_max)
    latest = loads[-1] if loads else None

    return {
        "range": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "load": {
            "series": [{"date": p.date.isoformat(), "daily": p.daily_load, "ctl": p.ctl,
                        "atl": p.atl, "tsb": p.tsb, "acwr": p.acwr} for p in loads],
            "current": {"ctl": latest.ctl, "atl": latest.atl, "tsb": latest.tsb,
                        "acwr": latest.acwr} if latest else None,
        },
        "efficiency": aerobic_efficiency_series(db, start, end),
        "hrv": hrv_baseline(db, end),
        "intensity": intensity_distribution(db, start, end, hr_max, hr_rest),
        "weight": weight_trend(db, start, end),
        "best_efforts": best_efforts(db, start, end),
        "forecast": half_marathon_forecast(db, start, end),
        "correlations": correlations(db, start, end),
        "volume": weekly_volume(db, start, end),
        "top_loads": top_load_days(db, start, end, hr_rest, hr_max),
        "sleep": sleep_analysis(db, start, end),
        "races": race_predictions(db, start, end),
        "form": running_form(db, start, end),
        "prediction_history": prediction_history(db, start, end, source=pred_source),
        "vo2max": vo2max_series(db, start, end),
        "progress": progress_summary(db, days=min(days // 2, 90)),
    }


# =====================================================================
# 8. OBJETOSC I ANOMALIE
# =====================================================================

def weekly_volume(db: Session, start: date, end: date) -> list[dict]:
    """Kilometry i minuty biegania w rozbiciu tygodniowym - kontrola ciaglosci."""
    runs = db.execute(
        select(Workout).where(Workout.type == WorkoutType.run,
                              Workout.date >= start, Workout.date <= end,
                              Workout.planned.is_(False))
        .order_by(Workout.date)
    ).scalars().all()

    weeks: dict[date, dict] = {}
    d = start - timedelta(days=start.weekday())
    while d <= end:
        weeks[d] = {"week": d.isoformat(), "km": 0.0, "minutes": 0, "runs": 0}
        d += timedelta(days=7)

    for r in runs:
        wk = r.date - timedelta(days=r.date.weekday())
        if wk in weeks:
            weeks[wk]["km"] += float(r.distance_km or 0)
            weeks[wk]["minutes"] += r.duration_min or 0
            weeks[wk]["runs"] += 1

    out = [{**v, "km": round(v["km"], 1)} for v in weeks.values()]
    return out


def top_load_days(db: Session, start: date, end: date,
                  hr_rest: int, hr_max: int, limit: int = 5) -> list[dict]:
    """
    Najciezsze pojedyncze aktywnosci. Sluzy do wychwycenia anomalii -
    jedna dluga wycieczka potrafi wywindowac ATL i ACWR tak, ze wyglada
    to jak blad, choc jest poprawnie policzone.
    """
    workouts = db.execute(
        select(Workout).where(Workout.date >= start, Workout.date <= end,
                              Workout.planned.is_(False))
    ).scalars().all()

    scored = []
    for w in workouts:
        load = trimp_banister(w.duration_min or 0, w.avg_hr or 0, hr_rest, hr_max)
        if load > 0:
            scored.append({
                "date": w.date.isoformat(),
                "title": w.title or "",
                "type": w.type.value if hasattr(w.type, "value") else str(w.type),
                "duration_min": w.duration_min,
                "avg_hr": w.avg_hr,
                "trimp": round(load, 1),
            })
    scored.sort(key=lambda x: -x["trimp"])
    return scored[:limit]


# =====================================================================
# 9. SEN
# =====================================================================

SLEEP_TARGET_H = 7.5   # dolna granica zalecen dla doroslego sportowca


def sleep_analysis(db: Session, start: date, end: date) -> dict:
    """
    Analiza snu. Przy pracy zmianowej i deficycie kalorycznym sen jest
    czynnikiem ograniczajacym adaptacje treningowa - stad osobny modul.

    Dlug senny liczymy wzgledem 7.5 h. To wartosc orientacyjna: zalecenia
    dla doroslych mowia o 7-9 h, a osoby trenujace zwykle potrzebuja gornej
    czesci tego zakresu. Indywidualne zapotrzebowanie sie rozni.
    """
    rows = db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end)
        .order_by(DailyMetrics.date)
    ).scalars().all()

    shifts = {s.date: s.shift_type for s in db.execute(
        select(ShiftSchedule).where(ShiftSchedule.date >= start, ShiftSchedule.date <= end)
    ).scalars().all()}

    series, hours, scores, deep = [], [], [], []
    for i, r in enumerate(rows):
        h = float(r.sleep_hours) if r.sleep_hours else None
        if h is not None:
            hours.append(h)
        if r.sleep_score:
            scores.append(r.sleep_score)
        if r.sleep_deep_min:
            deep.append(r.sleep_deep_min)

        # srednia kroczaca 7 dni
        window = [float(x.sleep_hours) for x in rows[max(0, i - 6):i + 1] if x.sleep_hours]
        sh = shifts.get(r.date)
        series.append({
            "date": r.date.isoformat(),
            "hours": h,
            "score": r.sleep_score,
            "deep_min": r.sleep_deep_min,
            "avg7": round(sum(window) / len(window), 2) if window else None,
            "shift": sh.value if sh else None,
            "debt": round(SLEEP_TARGET_H - h, 2) if h is not None else None,
        })

    if not hours:
        return {"series": series, "available": False}

    n = len(hours)
    srt = sorted(hours)
    med = srt[n // 2] if n % 2 else (srt[n // 2 - 1] + srt[n // 2]) / 2
    under6 = sum(1 for h in hours if h < 6)
    under7 = sum(1 for h in hours if h < 7)
    over7 = sum(1 for h in hours if h >= 7)

    # najdluzsza seria nocy ponizej 6 h
    streak = worst = 0
    for h in hours:
        streak = streak + 1 if h < 6 else 0
        worst = max(worst, streak)

    # dlug tygodniowy
    weekly: dict[str, dict] = {}
    for s in series:
        if s["hours"] is None:
            continue
        d = date.fromisoformat(s["date"])
        wk = (d - timedelta(days=d.weekday())).isoformat()
        w = weekly.setdefault(wk, {"week": wk, "nights": 0, "total": 0.0})
        w["nights"] += 1
        w["total"] += s["hours"]
    weekly_list = [{"week": w["week"], "avg": round(w["total"] / w["nights"], 2),
                    "debt": round(w["nights"] * SLEEP_TARGET_H - w["total"], 1),
                    "nights": w["nights"]}
                   for w in sorted(weekly.values(), key=lambda x: x["week"])]

    # sen wg typu zmiany
    by_shift: dict[str, list[float]] = {}
    for s in series:
        if s["hours"] is not None and s["shift"]:
            by_shift.setdefault(s["shift"], []).append(s["hours"])
    shift_stats = [{"shift": k, "avg": round(sum(v) / len(v), 2), "nights": len(v)}
                   for k, v in sorted(by_shift.items())]

    # sen a HRV nastepnego dnia - podzial na tercyle
    pairs = []
    by_date = {r.date: r for r in rows}
    for r in rows:
        nxt = by_date.get(r.date + timedelta(days=1))
        if r.sleep_hours and nxt and nxt.hrv_overnight_ms:
            pairs.append((float(r.sleep_hours), float(nxt.hrv_overnight_ms)))
    impact = None
    if len(pairs) >= 15:
        pairs.sort(key=lambda p: p[0])
        third = len(pairs) // 3
        low = pairs[:third]
        high = pairs[-third:]
        lo_avg = sum(p[1] for p in low) / len(low)
        hi_avg = sum(p[1] for p in high) / len(high)
        impact = {
            "short_nights_avg_h": round(sum(p[0] for p in low) / len(low), 2),
            "long_nights_avg_h": round(sum(p[0] for p in high) / len(high), 2),
            "hrv_after_short": round(lo_avg, 1),
            "hrv_after_long": round(hi_avg, 1),
            "diff_pct": round((hi_avg / lo_avg - 1) * 100, 1) if lo_avg else None,
            "n": len(pairs),
        }

    return {
        "available": True,
        "series": series,
        "weekly": weekly_list,
        "by_shift": shift_stats,
        "impact": impact,
        "summary": {
            "avg_h": round(sum(hours) / n, 2),
            "median_h": round(med, 2),
            "avg_score": round(sum(scores) / len(scores)) if scores else None,
            "avg_deep_min": round(sum(deep) / len(deep)) if deep else None,
            "nights": n,
            "under_6h": under6,
            "under_6h_pct": round(under6 / n * 100),
            "under_7h_pct": round(under7 / n * 100),
            "over_7h_pct": round(over7 / n * 100),
            "worst_streak": worst,
            "total_debt_h": round(n * SLEEP_TARGET_H - sum(hours), 1),
            "target_h": SLEEP_TARGET_H,
        },
    }


# =====================================================================
# 10. PROGNOZY NA WIELE DYSTANSOW
# =====================================================================

RACE_DISTANCES = [
    ("5 km", 5.0), ("10 km", 10.0), ("Półmaraton", 21.0975), ("Maraton", 42.195),
]


def race_predictions(db: Session, start: date, end: date) -> dict:
    """
    Prognoza dla kilku dystansow z tego samego wysilku odniesienia.

    Im wiekszy przeskok dystansu, tym mniej wiarygodna prognoza. Dla maratonu
    wyliczonego z 5-kilometrowki wynik nalezy traktowac jako czysto teoretyczny
    gorny pulap, osiagalny wylacznie przy odpowiednim przygotowaniu objetosciowym.
    """
    efforts = [e for e in best_efforts(db, start, end) if e.get("duration_min")]
    if not efforts:
        return {"available": False, "predictions": [], "reference": None}

    scored = sorted(
        ((riegel_prediction(e["distance_km"], e["duration_min"], 21.0975), e) for e in efforts),
        key=lambda x: x[0],
    )
    _, ref = scored[0]

    preds = []
    for name, dist in RACE_DISTANCES:
        minutes = riegel_prediction(ref["distance_km"], ref["duration_min"], dist)
        factor = dist / ref["distance_km"]
        preds.append({
            "name": name,
            "distance_km": dist,
            "minutes": minutes,
            "time": f"{int(minutes // 60)}:{int(minutes % 60):02d}:{int((minutes % 1) * 60):02d}"
                    if minutes >= 60 else f"{int(minutes)}:{int((minutes % 1) * 60):02d}",
            "pace_min_per_km": round(minutes / dist, 2),
            "extrapolation": round(factor, 2),
            "confidence": "wysoka" if 0.5 <= factor <= 2 else
                          ("srednia" if factor <= 4 else "niska"),
        })

    return {
        "available": True,
        "reference": {
            "distance_km": ref["distance_km"],
            "date": ref["date"],
            "pace": ref["pace"],
            "avg_hr": ref["avg_hr"],
            "duration_min": ref["duration_min"],
        },
        "predictions": preds,
        "all_efforts": efforts,
    }


# =====================================================================
# 11. FORMA BIEGOWA (kadencja, GCT, oscylacja)
# =====================================================================

# Progi wg analizy eksportu Garmina z czerwca 2026. Wartosci referencyjne
# dla amatora - nie sa uniwersalnymi normami, roznia sie z tempem i wzrostem.
FORM_TARGETS = {
    "cadence_spm": {"label": "Kadencja", "unit": "spm", "target": 172,
                    "good": 170, "poor": 165, "higher_better": True,
                    "baseline": 159},
    "ground_contact_ms": {"label": "Czas kontaktu z podlozem", "unit": "ms", "target": 270,
                          "good": 280, "poor": 300, "higher_better": False,
                          "baseline": 291},
    "vertical_ratio_pct": {"label": "Stosunek pionowy", "unit": "%", "target": 8.0,
                           "good": 8.6, "poor": 9.5, "higher_better": False,
                           "baseline": 9.0},
    "vertical_oscillation_cm": {"label": "Oscylacja pionowa", "unit": "cm", "target": 8.0,
                                "good": 9.0, "poor": 10.5, "higher_better": False,
                                "baseline": 8.09},
    "stride_length_m": {"label": "Dlugosc kroku", "unit": "m", "target": 1.0,
                        "good": 0.95, "poor": 0.85, "higher_better": True,
                        "baseline": 0.90},
}


def running_form(db: Session, start: date, end: date) -> dict:
    """
    Metryki formy biegowej w czasie, zestawione z wartosciami bazowymi
    z analizy eksportu Garmina (listopad 2025 - czerwiec 2026).

    Kadencja jest tu najwazniejsza: to metryka, ktora najlatwiej poprawic
    swiadomie (metronom, drillsy), a jej wzrost pociaga za soba skrocenie
    czasu kontaktu z podlozem i zmniejszenie oscylacji.
    """
    runs = db.execute(
        select(Workout).where(Workout.type == WorkoutType.run,
                              Workout.date >= start, Workout.date <= end,
                              Workout.planned.is_(False))
        .order_by(Workout.date)
    ).scalars().all()

    series, available = [], set()
    for r in runs:
        row = {"date": r.date.isoformat(),
               "distance_km": float(r.distance_km) if r.distance_km else None}
        for key in FORM_TARGETS:
            v = getattr(r, key, None)
            if v is not None:
                row[key] = float(v)
                available.add(key)
        if len(row) > 2:
            series.append(row)

    summary = []
    for key, cfg in FORM_TARGETS.items():
        vals = [s[key] for s in series if key in s]
        if not vals:
            summary.append({**cfg, "key": key, "current": None, "n": 0,
                            "status": "brak danych", "delta_vs_baseline": None})
            continue
        recent = vals[-5:] if len(vals) >= 5 else vals
        cur = sum(recent) / len(recent)

        if cfg["higher_better"]:
            status = "dobrze" if cur >= cfg["good"] else ("slabo" if cur < cfg["poor"] else "srednio")
        else:
            status = "dobrze" if cur <= cfg["good"] else ("slabo" if cur > cfg["poor"] else "srednio")

        summary.append({
            **cfg, "key": key,
            "current": round(cur, 2),
            "n": len(vals),
            "status": status,
            "delta_vs_baseline": round(cur - cfg["baseline"], 2),
        })

    return {
        "available": bool(available),
        "series": series,
        "summary": summary,
        "note": "Wartosci biezace to srednia z ostatnich pieciu biegow z zapisanymi "
                "danymi formy. Wartosci bazowe pochodza z analizy eksportu Garmina "
                "obejmujacej okres listopad 2025 - czerwiec 2026.",
    }


# =====================================================================
# 12. HISTORIA PROGNOZ
# =====================================================================

def prediction_history(db: Session, start: date, end: date,
                       window_days: int = 120, step_days: int = 3,
                       fitness_k: float = 0.15, source: str = "runs") -> dict:
    """
    Prognoza liczona wstecz, skorygowana o biezaca forme.

    Sam wzor Riegela odpowiada tylko na pytanie "co wynika z najlepszego
    wyniku". Nie wie nic o tym, czy od tamtego wyniku trenowales, czy lezales
    szesc tygodni. Dlatego prognoza z samego okna czasowego stoi w miejscu
    mimo utraty formy - i to bylo widac w poprzedniej wersji.

    Korekta: czas = czas_bazowy * (CTL_przy_wysilku / CTL_teraz) ^ k

    CTL liczone jest WYLACZNIE z biegow. Wliczanie marszow i wycieczek
    zawyzaloby forme biegowa - dziesieciogodzinny marsz daje kilkaset punktow
    obciazenia, ktore nie przekladaja sie na tempo na 21 kilometrach.

    Wykladnik k = 0.15 dobrany tak, zeby model odtwarzal przebieg prognoz
    Garmina na danych z tego konta. To kalibracja empiryczna na jednym
    zestawie danych, nie stala fizjologiczna - przy innym profilu treningowym
    moze wymagac korekty.
    """
    # source="runs"  - tylko bieganie (domyslne, najbardziej adekwatne)
    # source="all"    - wszystkie aktywnosci: rower, marsze, silownia
    q = select(Workout).where(Workout.date >= start - timedelta(days=window_days + 120),
                              Workout.date <= end, Workout.planned.is_(False))
    if source == "runs":
        q = q.where(Workout.type == WorkoutType.run)
    runs = db.execute(q.order_by(Workout.date)).scalars().all()

    profile = db.execute(select(UserProfile)).scalars().first()
    hr_max = profile.hr_max if profile else 196
    hr_rest = profile.hr_rest if profile else 50

    # dzienne obciazenie tylko z biegow
    per_day: dict[date, float] = {}
    for r in runs:
        load = trimp_banister(r.duration_min or 0, r.avg_hr or 0, hr_rest, hr_max)
        per_day[r.date] = per_day.get(r.date, 0.0) + load

    def ctl_on(target: date) -> float:
        ctl = 0.0
        d = target - timedelta(days=120)
        while d <= target:
            ctl += (per_day.get(d, 0.0) - ctl) / 42.0
            d += timedelta(days=1)
        return ctl

    # Do samej prognozy czasu bierzemy wylacznie biegi niezaleznie od zrodla:
    # z przejazdu rowerem albo marszu nie da sie wyliczyc tempa biegowego.
    # Przelacznik zmienia to, co wchodzi do obciazenia uzywanego przy korekcie formy.
    usable = [r for r in runs
              if r.type == WorkoutType.run and r.distance_km
              and float(r.distance_km) >= 3.0 and (r.duration_min or 0) > 0]

    series = []
    cursor = start
    while cursor <= end:
        win_start = cursor - timedelta(days=window_days)
        pool = [r for r in usable if win_start <= r.date <= cursor]

        point: dict = {"date": cursor.isoformat(), "runs_in_window": len(pool)}
        if pool:
            best = None
            for r in pool:
                p = riegel_prediction(float(r.distance_km), r.duration_min, 21.0975)
                if p > 0 and (best is None or p < best[0]):
                    best = (p, r)
            if best:
                _, ref = best
                ctl_now = ctl_on(cursor)
                ctl_ref = ctl_on(ref.date)
                # forma nizsza niz w dniu wysilku => prognoza gorsza
                factor = (max(ctl_ref, 1.0) / max(ctl_now, 1.0)) ** fitness_k
                factor = max(0.9, min(factor, 1.6))   # ograniczenie skrajnosci

                for name, dist in RACE_DISTANCES:
                    raw = riegel_prediction(float(ref.distance_km), ref.duration_min, dist)
                    point[name] = round(raw * factor, 1)
                    point[f"{name} (bez korekty)"] = round(raw, 1)

                point["reference"] = {
                    "date": ref.date.isoformat(),
                    "distance_km": float(ref.distance_km),
                    "pace": float(ref.avg_pace_min_per_km) if ref.avg_pace_min_per_km else None,
                    "avg_hr": ref.avg_hr,
                    "age_days": (cursor - ref.date).days,
                }
                point["ctl_now"] = round(ctl_now, 1)
                point["ctl_at_reference"] = round(ctl_ref, 1)
                point["fitness_factor"] = round(factor, 3)
        series.append(point)
        cursor += timedelta(days=step_days)

    garmin_rows = db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end)
        .order_by(DailyMetrics.date)
    ).scalars().all()

    garmin = []
    for r in garmin_rows:
        vals = {}
        for attr, name in [("race_pred_5k_s", "5 km"), ("race_pred_10k_s", "10 km"),
                           ("race_pred_half_s", "Półmaraton"),
                           ("race_pred_marathon_s", "Maraton")]:
            v = getattr(r, attr, None)
            if v:
                vals[name] = round(v / 60, 1)
        if vals:
            garmin.append({"date": r.date.isoformat(), **vals})

    return {
        "series": series,
        "garmin": garmin,
        "garmin_available": bool(garmin),
        "window_days": window_days,
        "fitness_k": fitness_k,
        "source": source,
        "distances": [n for n, _ in RACE_DISTANCES],
        "note": "Prognoza opiera sie na najlepszym wysilku z okna "
                f"{window_days} dni, skorygowanym o stosunek biezacej formy "
                "biegowej do formy z dnia tego wysilku. Bez tej korekty "
                "prognoza nie zmienialaby sie mimo przerw w treningu. "
                "Garmin liczy wlasnym modelem, uwzgledniajacym takze tetno "
                "i regeneracje - obie wartosci moga sie roznic. "
                + ("Forma liczona ze wszystkich aktywnosci - marsze i rower "
                   "podnosza ja, choc nie przekladaja sie wprost na tempo biegowe."
                   if source == "all" else
                   "Forma liczona wylacznie z biegow."),
    }

# =====================================================================
# 13. VO2MAX I POSTEP OGOLNY
# =====================================================================

def vo2max_series(db: Session, start: date, end: date) -> dict:
    """
    Historia szacowanego VO2max z zegarka.

    Garmin liczy go z relacji tempa do tetna podczas biegow. Reaguje mocno
    na szybkie biegi i na mase ciala, a slabo na budowanie bazy tlenowej -
    dlatego potrafi stac w miejscu mimo realnego postepu. Warto czytac go
    razem z efektywnoscia tlenowa (EF), ktora lapie te druga czesc.

    Wartosc jest szacunkiem z zegarka, nie pomiarem laboratoryjnym.
    """
    rows = db.execute(
        select(DailyMetrics).where(DailyMetrics.date >= start, DailyMetrics.date <= end,
                                   DailyMetrics.vo2max_running.is_not(None))
        .order_by(DailyMetrics.date)
    ).scalars().all()

    series = [{"date": r.date.isoformat(), "vo2max": float(r.vo2max_running)} for r in rows]
    if not series:
        return {"available": False, "series": []}

    vals = [s["vo2max"] for s in series]
    first, last = vals[0], vals[-1]
    return {
        "available": True,
        "series": series,
        "current": last,
        "min": min(vals),
        "max": max(vals),
        "change": round(last - first, 1),
        "change_pct": round((last / first - 1) * 100, 1) if first else None,
        "n": len(vals),
    }


def progress_summary(db: Session, days: int = 90) -> dict:
    """
    Postep wzgledem wlasnego punktu odniesienia: porownanie ostatnich
    `days` dni z poprzedzajacym je okresem tej samej dlugosci.

    Porownanie zawsze z wlasnymi danymi - nie z normami populacyjnymi
    ani z innymi uzytkownikami. Przy krotkich okresach i malej liczbie
    treningow roznice moga byc szumem, dlatego podajemy liczebnosc probek.
    """
    end = local_today()
    mid = end - timedelta(days=days)
    start = mid - timedelta(days=days)

    profile = db.execute(select(UserProfile)).scalars().first()
    hr_max = profile.hr_max if profile else 196
    hr_rest = profile.hr_rest if profile else 50

    def window(a: date, b: date) -> dict:
        metrics = db.execute(
            select(DailyMetrics).where(DailyMetrics.date >= a, DailyMetrics.date < b)
        ).scalars().all()
        runs = db.execute(
            select(Workout).where(Workout.type == WorkoutType.run, Workout.planned.is_(False),
                                  Workout.date >= a, Workout.date < b)
        ).scalars().all()

        def avg(vals):
            vals = [float(v) for v in vals if v is not None]
            return sum(vals) / len(vals) if vals else None

        efs = [efficiency_factor(float(r.distance_km), r.duration_min, r.avg_hr)
               for r in runs
               if r.distance_km and r.duration_min and r.avg_hr
               and float(r.distance_km) >= 5 and r.avg_hr <= 160]
        efs = [e for e in efs if e]

        return {
            "hrv": avg([m.hrv_overnight_ms for m in metrics]),
            "rhr": avg([m.rhr for m in metrics]),
            "sleep": avg([m.sleep_hours for m in metrics]),
            "vo2max": avg([m.vo2max_running for m in metrics]),
            "km": round(sum(float(r.distance_km or 0) for r in runs), 1),
            "runs": len(runs),
            "ef": avg(efs),
            "cadence": avg([r.cadence_spm for r in runs]),
        }

    prev, cur = window(start, mid), window(mid, end + timedelta(days=1))

    # (klucz, etykieta, czy wyzej znaczy lepiej, liczba miejsc po przecinku)
    fields = [
        ("hrv", "HRV", True, 1), ("rhr", "Tetno spoczynkowe", False, 1),
        ("sleep", "Sen", True, 2), ("vo2max", "VO2max", True, 1),
        ("km", "Kilometry", True, 1), ("ef", "Efektywnosc tlenowa", True, 3),
        ("cadence", "Kadencja", True, 1),
    ]

    out = []
    for key, label, higher, digits in fields:
        a, b = prev.get(key), cur.get(key)
        if a is None or b is None or a == 0:
            out.append({"key": key, "label": label, "previous": a, "current": b,
                        "change_pct": None, "improved": None})
            continue
        pct = (b / a - 1) * 100
        out.append({
            "key": key, "label": label,
            "previous": round(a, digits), "current": round(b, digits),
            "change_pct": round(pct, 1),
            "improved": (pct > 0) if higher else (pct < 0),
        })

    return {
        "window_days": days,
        "previous_period": {"from": start.isoformat(), "to": mid.isoformat(),
                            "runs": prev["runs"]},
        "current_period": {"from": mid.isoformat(), "to": end.isoformat(),
                           "runs": cur["runs"]},
        "fields": out,
        "note": "Porownanie ostatnich " + str(days) + " dni z poprzedzajacym okresem "
                "tej samej dlugosci. Przy malej liczbie treningow roznice moga byc "
                "przypadkowe - patrz liczba biegow w kazdym okresie.",
    }
