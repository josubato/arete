"""
Plan "Feniks": powrot do formy i redukcja, 16.10.2026 - 16.04.2027,
potem tydzien testow (do 23.04) i wesele 24-25.04.

Ulozony z danych Arete (stan 15.10.2026): od czerwca 13-31 km biegu
miesiecznie, prawie zero silowni od lutego, Silesia przerwana na ~35 km
przez bol z odcinka L5/S1 promieniujacy do prawego posladka (po fizjo OK).
Cel: 90,5 -> ~80 kg przy zachowaniu miesni, odbudowa bazy tlenowej pod
maraton jesienia 2027, powrot martwego ciagu.

Zasady budowy:
  - 80% biegania w Z2 (136-151 bpm, Karvonen dla HRmax 196 / HRrest 47),
  - objetosc +<=10% tydzien do tygodnia, co 3-4 tydzien lzejszy,
  - martwy ciag wraca etapami (kazdy >= 2 tyg. bez dolegliwosci),
  - zero obciazonego zgiecia z rotacja (russian twist, sit-upy na ilosc,
    wioslowanie sztanga w opadzie).

Szablon tygodnia (praca 8-16, treningi po 17:00; przy zmianach w grafiku
sesje przesuwa sie POST /api/plan/move i /api/plan/swap):

  faza 0-1:  pon wolne | wt bieg | sr silownia A | czw bieg | pt silownia B
             | sob dlugi bieg | nd bieg regeneracyjny (od fazy 1)
  faza 2-3:  pon bieg | wt akcent | sr silownia A | czw bieg + silownia B
             | pt wolne | sob dlugi bieg | nd bieg regeneracyjny

Sesje generowane sa z tabeli tygodni (WEEK_SPEC) - zmiana objetosci
tygodnia to zmiana jednego wiersza.
"""
from datetime import date, timedelta

PLAN_NAME = "Feniks 2026/27"
PLAN_START = date(2026, 10, 16)
RACE_DATE = date(2027, 4, 21)           # glowny test (10 km na czas) - "meta" planu
RACE_DISTANCE_KM = 10.0
GOAL_TIME = "~80 kg i baza tlenowa pod maraton 2027"
TARGET_LABEL = "Do testów"

# strefy (Karvonen: HRmax 196, HRrest 47)
ZONES = [
    {"name": "Z2 — baza", "hr": "136–151", "pace": "7:30–8:00 /km",
     "note": "80% biegania. Marsz pod górkę jest w porządku.", "tone": "go"},
    {"name": "Z3 — tempo", "hr": "151–166", "pace": "6:30–7:00 /km",
     "note": "Akcenty od stycznia: 3×8 → 2×15 min.", "tone": "laurel"},
    {"name": "Z4 — próg", "hr": "166–181", "pace": "6:00–6:20 /km",
     "note": "Od lutego, krótkie odcinki 5–6 min.", "tone": "halt"},
]
EASY_HR_CAP = 151
EASY_PACE = "7:30-8:00"
MP_HR_RANGE = (151, 166)                # tu: tempo Z3 (pola zgodne ze starym API)
MP_PACE = "6:30-7:00"

# ---------- silownia ----------
# (nazwa, serie, ilosc[, "reps"|"time", przerwa_s]) - format jak w worker/garmin_push.py.
# Nazwy dobrane tak, by mapowanie na katalog Garmina nie trafialo w zle cwiczenie.

def _deadlift(week: int) -> tuple:
    """Etapy powrotu martwego ciagu przy L5/S1."""
    if week <= 2:
        return ("Zawias biodrowy z kijem (hip hinge)", 3, 10, "reps", 60)
    if week <= 6:
        return ("RDL z kettlebell / hantlami", 3, 10, "reps", 90)
    if week <= 12:
        return ("Martwy ciag trap bar - wysokie uchwyty", 3, 8, "reps", 120)
    if week <= 16:
        return ("Martwy ciag trap bar z podlogi", 4, 6, "reps", 150)
    return ("Martwy ciag klasyczny (lub trap bar)", 4, 5, "reps", 150)


def strength_a(week: int, light: bool = False) -> list[tuple]:
    """Dol ciala + zawias + core antyrotacyjny."""
    sets = 2 if light else 3
    squat = ("Goblet squat", sets, 10) if week <= 12 else ("Front squat", sets, 8, "reps", 120)
    items = [
        _deadlift(week)[:1] + (sets,) + _deadlift(week)[2:],
        squat,
        ("BSS - przysiad bulgarski", sets, 8),
        ("Hip thrust / glute bridge", sets, 12),
        ("Wspiecia na palce jednonoz", sets, 15, "reps", 45),
    ]
    if week >= 13:
        items.append(("Nordic curl - negatywy", sets, 5))
    items += [
        ("Pallof press", sets, 10, "reps", 45),
        ("Plank boczny", sets, 30, "time", 30),
    ]
    return items


def strength_b(week: int, light: bool = False) -> list[tuple]:
    """Gora + core antyprostowny + chwyt (bez obciazania kregoslupa w opadzie)."""
    sets = 2 if light else 3
    pull = ("Lat pulldown - sciaganie drazka", sets, 10) if week <= 12 \
        else ("Podciaganie (z guma jesli trzeba)", sets, 6)
    return [
        pull,
        ("Wyciskanie hantli na lawce", sets, 10),
        ("Wioslowanie hantlem z podparciem", sets, 10),
        ("OHP hantlami siedzac z oparciem", sets, 10),
        ("Face pull", sets, 15, "reps", 60),
        ("Spacer farmera 30 m", sets + 1, 40, "time", 60),
        ("Dead bug", sets, 8, "reps", 45),
        ("Bird dog", sets, 8, "reps", 45),
    ]


# ---------- tabela tygodni ----------
# (tydzien, poniedzialek, faza, opis, lekki?, mon, tue, thu, sat_long, sun, akcent)
#  mon/tue/thu/sun: km biegu (0 = brak), akcent: opis sesji wtorkowej albo None
WEEK_SPEC = [
    # --- faza 0: restart ---
    (2,  "2026-10-26", "restart", "Pierwszy pełny tydzień, tylko Z2", False, 0, 5, 5, 8, 0, None),
    (3,  "2026-11-02", "restart", "RDL z kettlebellem wchodzi do siłowni A", False, 0, 6, 6, 9, 0, None),
    (4,  "2026-11-09", "restart", "Lżejszy tydzień + test tlenowy", True, 0, 5, 5, 7, 0, "test"),
    # --- faza 1: baza ---
    (5,  "2026-11-16", "baza", "4 biegi w tygodniu, przebieżki", False, 0, 6, 5, 9, 4, "strides"),
    (6,  "2026-11-23", "baza", "Budowa objętości", False, 0, 6, 6, 10, 4, "strides"),
    (7,  "2026-11-30", "baza", "Trap bar z wysokich uchwytów", False, 0, 7, 6, 11, 5, "strides"),
    (8,  "2026-12-07", "baza", "Lżejszy tydzień + test tlenowy", True, 0, 5, 5, 8, 4, "test"),
    (9,  "2026-12-14", "baza", "Budowa objętości", False, 0, 7, 6, 12, 6, "strides"),
    (10, "2026-12-21", "baza", "Święta: lżej, kalorie na zero (diet break)", True, 0, 6, 5, 9, 4, None),
    (11, "2026-12-28", "baza", "Powrót po świętach", False, 0, 7, 7, 13, 6, "strides"),
    (12, "2027-01-04", "baza", "Najdłuższy tydzień bazy", False, 0, 8, 7, 14, 7, "strides"),
    # --- faza 2: budowa ---
    (13, "2027-01-11", "budowa", "Pierwszy akcent tempowy, trap bar z podłogi", False, 4, 8, 7, 15, 5, "tempo_3x8"),
    (14, "2027-01-18", "budowa", "Lżejszy tydzień + test tlenowy", True, 0, 7, 6, 13, 7, "test"),
    (15, "2027-01-25", "budowa", "Dłuższe odcinki tempa", False, 5, 9, 7, 16, 5, "tempo_2x12"),
    (16, "2027-02-01", "budowa", "Podbiegi — siła biegowa", False, 5, 8, 8, 17, 6, "hills_8"),
    (17, "2027-02-08", "budowa", "Klasyczny martwy ciąg, jeśli plecy pozwalają", False, 6, 10, 8, 18, 6, "tempo_3x10"),
    (18, "2027-02-15", "budowa", "Lżejszy tydzień + test tlenowy", True, 0, 7, 7, 15, 9, "test"),
    (19, "2027-02-22", "budowa", "Pierwszy próg", False, 6, 10, 9, 19, 8, "threshold_4x6"),
    (20, "2027-03-01", "budowa", "Szczyt objętości fazy", False, 6, 11, 9, 20, 8, "tempo_2x15"),
    # --- faza 3: sprawdzian ---
    (21, "2027-03-08", "sprawdzian", "Długi z końcówką w Z3", False, 6, 9, 10, 20, 9, "hills_10"),
    (22, "2027-03-15", "sprawdzian", "Lżejszy tydzień + test 10 km w sobotę", True, 0, 7, 5, 0, 4, "race10"),
    (23, "2027-03-22", "sprawdzian", "Najdłuższy bieg planu", False, 6, 11, 10, 21, 6, "threshold_3x10"),
    (24, "2027-03-29", "sprawdzian", "Długi progresywny", False, 6, 11, 9, 18, 8, "progressive_40"),
    (25, "2027-04-05", "sprawdzian", "Ostatni mocny tydzień", False, 6, 10, 9, 18, 5, "threshold_5x5"),
]

ACCENTS = {
    "strides": ("easy", "Bieg Z2 + 6×20 s przebieżki",
                "Po biegu 6 przebieżek po 20 s (szybko, luźno, nie sprint), 60 s marszu między."),
    "tempo_3x8": ("tempo", "Tempo 3×8 min Z3",
                  "2 km rozgrzewki Z2, 3×8 min w Z3 (151–166) z 2 min truchtu, 1,5 km wybiegania."),
    "tempo_2x12": ("tempo", "Tempo 2×12 min Z3",
                   "2 km rozgrzewki, 2×12 min Z3 z 3 min truchtu, 1,5 km wybiegania."),
    "tempo_3x10": ("tempo", "Tempo 3×10 min Z3/Z4",
                   "2 km rozgrzewki, 3×10 min na granicy Z3/Z4 (160–168) z 2 min truchtu, wybieganie."),
    "tempo_2x15": ("tempo", "Tempo 2×15 min Z3",
                   "2 km rozgrzewki, 2×15 min Z3 z 3 min truchtu, wybieganie."),
    "hills_8": ("tempo", "Podbiegi 8×45 s",
                "2 km rozgrzewki, 8×45 s pod górę mocno (nie sprint), powrót truchtem w dół, wybieganie."),
    "hills_10": ("tempo", "Podbiegi 10×45 s",
                 "2 km rozgrzewki, 10×45 s pod górę mocno, powrót truchtem, wybieganie."),
    "threshold_4x6": ("tempo", "Próg 4×6 min Z4",
                      "2 km rozgrzewki, 4×6 min w Z4 (166–175) z 2 min truchtu, wybieganie."),
    "threshold_3x10": ("tempo", "Próg 3×10 min",
                       "2 km rozgrzewki, 3×10 min 163–170 bpm z 2 min truchtu, wybieganie."),
    "threshold_5x5": ("tempo", "Próg 5×5 min Z4",
                      "2 km rozgrzewki, 5×5 min w Z4 z 90 s truchtu, wybieganie."),
    "progressive_40": ("tempo", "Bieg progresywny 40 min",
                       "Co 10 min szybciej: Z2 → górna Z2 → Z3 → granica Z4. Rozgrzewka i wybieganie po 1,5 km."),
}

TEST_AEROBIC = ("test", "Test tlenowy 30 min",
                "Rozgrzewka 10 min, potem 30 min równo przy tętnie 145–148, płaski teren. "
                "Zapisz średnie tempo — porównujemy z poprzednim testem.")

MOBILITY_NOTE = ("McGill big 3 + couch stretch, 90/90, pigeon, ślizgi nerwu kulszowego, "
                 "dorsiflexja, open book, roller. 30 min.")


def _run(d: date, km: float, title: str | None = None, note: str | None = None,
         kind: str = "easy") -> tuple:
    minutes = round(km * 7.75)
    return (d.isoformat(), kind, title or f"Bieg Z2 {km:g} km", km, minutes,
            note or "Tętno 136–151. Przerwy marszowe pod górkę są OK.")


def _week_sessions(spec: tuple) -> list[tuple]:
    week, monday, phase, _desc, light, mon, tue, thu, sat, sun, accent = spec
    m = date.fromisoformat(monday)
    day = lambda i: m + timedelta(days=i)  # noqa: E731
    late = phase in ("budowa", "sprawdzian")
    out: list[tuple] = []

    # poniedzialek
    if mon:
        out.append(_run(day(0), mon, f"Bieg regeneracyjny {mon:g} km",
                        "Z1–Z2, tętno do 145. Luźno po weekendzie."))
    else:
        out.append((day(0).isoformat(), "mobility", "Mobility 30 min + spacer",
                    None, 30, MOBILITY_NOTE))

    # wtorek: akcent albo bieg Z2
    if accent in ACCENTS:
        kind, title, note = ACCENTS[accent]
        out.append(_run(day(1), tue, title, note, kind))
    elif accent == "race10" or accent == "test" or accent is None:
        out.append(_run(day(1), tue))

    # sroda: silownia A
    out.append((day(2).isoformat(), "strength_a",
                f"Siłownia A: nogi + zawias + core{' (lżej)' if light else ''}",
                None, 60, "Martwy ciąg: technika przed ciężarem, RPE ≤ 7, neutralny kręgosłup.",
                strength_a(week, light)))

    # czwartek: bieg (albo test tlenowy) + w fazie 2-3 silownia B tego samego dnia
    if accent == "test":
        out.append((day(3).isoformat(),) + TEST_AEROBIC[:1] + (TEST_AEROBIC[1], thu,
                                                              round(thu * 7.5), TEST_AEROBIC[2]))
    else:
        out.append(_run(day(3), thu))

    b_day = day(3) if late else day(4)
    out.append((b_day.isoformat(), "strength_b",
                f"Siłownia B: góra + core{' (lżej)' if light else ''}",
                None, 55, "Po biegu, jeśli tego samego dnia." if late else None,
                strength_b(week, light)))

    # piatek w fazie 2-3 wolny
    if late:
        out.append((day(4).isoformat(), "mobility", "Wolne + mobility 15 min",
                    None, 15, "Dzień przed długim biegiem: sen, jedzenie, nawodnienie."))

    # sobota
    if accent == "race10":
        out.append((day(5).isoformat(), "test", "Test 10 km na czas", 14, 75,
                    "2 km rozgrzewki, 10 km równo mocno (cel: tempo, które utrzymasz do końca), "
                    "2 km wybiegania. Wynik porównamy z testem 21.04."))
    elif sat:
        note = "Z2 cały czas. Woda ze sobą; powyżej 90 min żel co 40 min."
        if week == 21:
            note = "Z2, ostatnie 3 km w Z3 (151–166)."
        if accent == "progressive_40":
            note = "Progresywnie: ostatnie 6 km w Z3."
        out.append((day(5).isoformat(), "long", f"Długi bieg {sat:g} km", sat,
                    round(sat * 7.8), note))

    # niedziela
    if sun:
        out.append(_run(day(6), sun, f"Bieg regeneracyjny {sun:g} km",
                        "Z1, tętno do 140, bardzo luźno."))
    return out


def _build() -> list[tuple]:
    s: list[tuple] = [
        # --- przed planem: tydzien polmaratonu ---
        ("2026-10-16", "strength_b", "Siłownia B: góra (przed półmaratonem)", None, 50,
         "RPE 6–7, bez nóg i bez obciążania kręgosłupa w opadzie.",
         # 16.10: na prosbe Kuby podciaganie zamiast sciagania drazka i mocniejszy blok
         # brzucha (kolana do KLATKI, nie do brody - pelne zgiecie ledzwi przy L5/S1 pozniej)
         [("Podciaganie na drazku (z guma jesli trzeba)", 3, 6, "reps", 120),
          ("Wyciskanie hantli na lawce", 3, 10),
          ("Wioslowanie hantlem z podparciem", 3, 10), ("OHP hantlami siedzac z oparciem", 3, 10),
          ("Face pull", 3, 15, "reps", 60), ("Biceps - uginanie hantli", 2, 12),
          ("Triceps - wyciag", 2, 12, "reps", 60),
          ("Hanging knee raise - kolana do klatki", 3, 10, "reps", 60),
          ("Plank boczny - lewa", 3, 35, "time", 30), ("Plank boczny - prawa", 3, 35, "time", 30),
          ("Pallof press", 3, 10, "reps", 45), ("Dead bug", 3, 8, "reps", 45)]),
        ("2026-10-17", "mobility", "Rozciąganie 25 min", None, 25, MOBILITY_NOTE),
        ("2026-10-18", "race", "Półmaraton Gliwice na luzie", 21.0975, 165,
         "Cel ≤ 2:45 (7:35–7:50/km). Tętno do 150 przez 15 km, potem do 155. "
         "Żel co 45 min. Ból z kręgosłupa do pośladka = schodzisz z trasy."),
        # --- tydzien 1: regeneracja po polmaratonie ---
        ("2026-10-19", "walk", "Spacer 30 min + rozciąganie", None, 55, MOBILITY_NOTE),
        ("2026-10-20", "strength_a", "Siłownia A: nogi + zawias + core (lekko)", None, 50,
         "Pierwsza siłownia nóg od dawna: RPE 6.", strength_a(1, light=True)),
        _run(date(2026, 10, 21), 4, "Bieg Z1–Z2 30 min", "Tętno do 145. Pierwszy bieg po półmaratonie."),
        ("2026-10-22", "mobility", "Rozciąganie 25 min", None, 25, MOBILITY_NOTE),
        ("2026-10-23", "strength_b", "Siłownia B: góra + core", None, 55, None, strength_b(1)),
        _run(date(2026, 10, 24), 5.5, "Bieg Z2 45 min"),
    ]
    for spec in WEEK_SPEC:
        s += _week_sessions(spec)

    # --- tydzien 26: zejscie przed testami (plan konczy sie 16.04) ---
    s += [
        ("2027-04-12", "mobility", "Mobility 30 min + spacer", None, 30, MOBILITY_NOTE),
        _run(date(2027, 4, 13), 6, "Bieg Z2 6 km + 4×20 s przebieżki"),
        ("2027-04-14", "strength_a", "Siłownia A: ostatnia w planie (lżej)", None, 50,
         "70% ciężarów z poprzednich tygodni.", strength_a(26, light=True)),
        _run(date(2027, 4, 15), 5, "Bieg Z2 5 km"),
        ("2027-04-16", "strength_b", "Siłownia B: ostatnia w planie (lżej)", None, 45,
         "Koniec planu Feniks.", strength_b(26, light=True)),
        # --- testy ---
        ("2027-04-17", "mobility", "Pomiary ciała + rozciąganie", None, 30,
         "Rano na czczo: waga i obwody na stronie Pomiary — porównanie z 15.10.2026."),
        ("2027-04-18", "test", "Test tlenowy 30 min", 6, 45, TEST_AEROBIC[2]),
        _run(date(2027, 4, 19), 4, "Bieg Z1 30 min", "Luźno, tętno do 140."),
        ("2027-04-21", "test", "Test 10 km na czas", 14, 75,
         "Jak 20.03: 2 km rozgrzewki, 10 km równo mocno, 2 km wybiegania. "
         "Porównujemy czas i średnie tętno."),
        ("2027-04-22", "walk", "Spacer + rozciąganie", None, 40, None),
    ]
    return s


SESSIONS: list[tuple] = _build()

WEEKS = [
    ("2026-10-16", "2026-10-18", "przed planem", "Siłownia góra, rozciąganie, półmaraton Gliwice"),
    ("2026-10-19", "2026-10-25", "restart", "Regeneracja po półmaratonie"),
] + [
    (monday, (date.fromisoformat(monday) + timedelta(days=6)).isoformat(), phase, desc)
    for _w, monday, phase, desc, *_ in WEEK_SPEC
] + [
    ("2027-04-12", "2027-04-16", "sprawdzian", "Zejście z objętości — koniec planu 16.04"),
    ("2027-04-17", "2027-04-23", "testy", "Pomiary, test tlenowy, test 10 km. 24–25.04 wesele"),
]

RULES = [
    "Codziennie 10–15 min: McGill big 3 (curl-up, plank boczny, bird dog) + biodra (couch stretch, 90/90).",
    "80% biegania w Z2 (136–151). Jeśli tętno ucieka — zwolnij albo maszeruj, tempo nie ma znaczenia.",
    "Martwy ciąg: technika przed ciężarem, RPE ≤ 7–8, bez maksów. Następny etap dopiero po 2 tygodniach bez dolegliwości.",
    "Ból z kręgosłupa schodzący do pośladka albo nogi = przerywasz trening i dzwonisz do fizjo.",
    "Po nocce dzień regeneracyjny (Arete pilnuje tego samo). Sesje przesuwaj, nie skreślaj długiego biegu.",
    "Kalorie: 2300 dzień wolny, 2500 trening, 2800 długi bieg/akcent. Białko ~185 g codziennie.",
    "Waga codziennie rano, obwody co 2 tygodnie (strona Pomiary). Oceniamy średnią 7-dniową.",
    "Sen minimum 7 h — w tym roku średnio miałeś 5,5–6,5 h i to największy hamulec formy.",
    "Tydzień 10 (Święta): kalorie na zero, bez wyrzutów. To część planu, nie porażka.",
]
