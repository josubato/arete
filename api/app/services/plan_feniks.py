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

Szablon tygodnia od 26.10.2026 (przebudowa 20.10: 3 silownie + 3 biegi, jedna
sesja dziennie - praca 8-16, nauka LFCS ~2 h, sen od 21:30; przy zmianach
w grafiku sesje przesuwa sie POST /api/plan/move i /api/plan/swap):

  pon silownia A (nogi) | wt akcent (od 1.12: 4x4 / prog) | sr silownia B (gora) | czw bieg Z2
  | pt silownia C (cale cialo, lzej) | sob dlugi bieg | nd wolne + rozciaganie

Tydzien minimum (ciezki tydzien, nocki): A + B + dlugi bieg + jeden spokojny
bieg. Silownia C i drugi bieg to dodatki. W lzejszych tygodniach C zamienia
sie w mobility (deload).

Silownia wg materialow, ktore Kuba przekazal 20.10 (poradnik ARF, Sakowski):
  - kazde cwiczenie ma zakres powtorzen, RIR i przerwe; progresja podwojna
    (najpierw powtorzenia do gornej granicy przy tym samym RIR, potem ciezar),
  - przerwy: ciezkie zlozone 3 min, pozostale zlozone 2 min, akcesoria i core 45-90 s,
  - priorytet pierwszy: wyciskanie przed podciaganiem (drazek przed lawka zabieral sile),
  - martwy ciag i RDL zawsze RIR 3-4 (L5/S1), nigdy do upadku; izolacje RIR 0-1.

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
# (nazwa, serie, ilosc, "reps"|"time", przerwa_s, "zakres · RIR") - format jak
# w worker/garmin_push.py. Zegarek potrzebuje jednej liczby, wiec `ilosc` to
# GORNA granica zakresu (cel podwojnej progresji), a zakres i RIR sa w opisie.
# Nazwy dobrane tak, by mapowanie na katalog Garmina nie trafialo w zle cwiczenie.

def _deadlift(week: int) -> tuple:
    """Etapy powrotu martwego ciagu przy L5/S1. Zawsze RIR 3-4."""
    if week <= 2:
        return ("Zawias biodrowy z kijem (hip hinge)", 3, 10, "reps", 60,
                "8–10 · technika, bez ciężaru")
    if week <= 6:
        return ("RDL z kettlebell / hantlami", 3, 10, "reps", 150, "8–10 · RIR 3–4")
    if week <= 12:
        return ("Martwy ciag trap bar - wysokie uchwyty", 3, 8, "reps", 180, "6–8 · RIR 3–4")
    if week <= 16:
        return ("Martwy ciag trap bar z podlogi", 4, 6, "reps", 180, "4–6 · RIR 3")
    return ("Martwy ciag klasyczny (lub trap bar)", 4, 5, "reps", 180, "3–5 · RIR 3")


def _with_sets(item: tuple, sets: int) -> tuple:
    return item[:1] + (sets,) + item[2:]


def strength_a(week: int, light: bool = False) -> list[tuple]:
    """Nogi: zawias, przysiad, jednonoz, posladki, lydki + plank boczny. ~65 min."""
    sets = 2 if light else 3
    squat = ("Goblet squat", sets, 12, "reps", 150, "8–12 · RIR 2") if week <= 12 \
        else ("Front squat", sets, 8, "reps", 180, "6–8 · RIR 2–3")
    items = [
        _with_sets(_deadlift(week), sets),
        squat,
        ("BSS - przysiad bulgarski", sets, 10, "reps", 90, "8–10 na stronę · RIR 2"),
        ("Hip thrust / glute bridge", sets, 12, "reps", 90, "10–12 · RIR 1–2"),
        ("Wspiecia na palce jednonoz", sets, 15, "reps", 60, "12–15 na stronę · RIR 1"),
    ]
    if week >= 13:
        items.append(("Nordic curl - negatywy", 2, 6, "reps", 90, "4–6 · kontrola opuszczania"))
    items += [
        ("Plank boczny - lewa", 2, 40, "time", 45, "30–40 s"),
        ("Plank boczny - prawa", 2, 40, "time", 45, "30–40 s"),
    ]
    return items


def strength_b(week: int, light: bool = False) -> list[tuple]:
    """
    Gora: wyciskanie PIERWSZE (priorytet), potem podciaganie - drazek przed
    lawka zabieral sile. Bez obciazania kregoslupa w opadzie. ~70 min.
    """
    sets = 2 if light else 3
    if week >= 5:
        # od 16.11 klatka priorytetem (zacofana): 4 serie wyciskania + skos sztanga,
        # biceps przechodzi do C, zeby B zmiescila sie w ~70 min
        chest = [
            ("Wyciskanie hantli na lawce", sets + 1, 10, "reps", 180, "6–10 · RIR 2"),
            ("Wyciskanie sztangi na skosie (30°)", sets, 8, "reps", 150, "6–10 · RIR 2"),
        ]
        arms = []
    else:
        chest = [("Wyciskanie hantli na lawce", sets, 10, "reps", 180, "6–10 · RIR 2")]
        arms = [("Biceps - uginanie hantli", 2, 12, "reps", 45, "10–12 · RIR 0–1")]
    return chest + [
        ("Podciaganie na drazku (z guma jesli trzeba)", sets, 8, "reps", 150, "4–8 · RIR 2"),
        ("Wioslowanie hantlem z podparciem", sets, 12, "reps", 90, "8–12 na stronę · RIR 2"),
        ("OHP hantlami siedzac z oparciem", 2, 12, "reps", 120, "8–12 · RIR 2"),
        ("Face pull", 2, 15, "reps", 60, "12–15 · RIR 1"),
    ] + arms + [
        ("Triceps - wyciag", 2, 12, "reps", 45, "10–12 · RIR 0–1"),
        ("Hanging knee raise - kolana do klatki", sets, 12, "reps", 60, "8–12 · kontrola"),
        ("Dead bug", 2, 8, "reps", 45, "8 na stronę · powoli"),
    ]


def strength_c(week: int) -> list[tuple]:
    """
    Cale cialo lzej (RIR 3), w piatek przed dlugim biegiem: jednonoz, kostki
    i lydki pod biegi ultra, bez ciezkiego zawiasu. ~55 min (od 16.11 ~65 min:
    druga dawka klatki i biceps z B).
    """
    chest_extra = [("Rozpietki na skosie (lub brama)", 2, 15, "reps", 60, "12–15 · RIR 1")]         if week >= 5 else []
    arms = [("Biceps - uginanie hantli", 2, 12, "reps", 45, "10–12 · RIR 0–1")] if week >= 5 else []
    return [
        ("Split squat z hantlami", 3, 10, "reps", 90, "8–10 na stronę · RIR 3"),
        ("Wyciskanie hantli na skosie", 3, 12, "reps", 120, "8–12 · RIR 2–3"),
    ] + chest_extra + [
        ("Wioslowanie na wyciagu siedzac", 3, 12, "reps", 90, "10–12 · RIR 2–3"),
        ("Single-leg RDL z hantlem", 2, 8, "reps", 90, "8 na stronę · RIR 3–4, równowaga"),
        ("Wspiecia na palce siedzac (plaszczkowaty)", 2, 20, "reps", 45, "15–20 · RIR 1"),
        ("Tibialis raise - unoszenie palcow przy scianie", 2, 20, "reps", 45, "15–20"),
        ("Single-leg balance - kostka, oczy zamkniete", 2, 40, "time", 30, "40 s na stronę"),
        ("Wznosy bokiem hantlami", 2, 15, "reps", 60, "12–20 · RIR 1"),
    ] + arms + [
        ("Plank", 2, 45, "time", 45, "30–45 s"),
    ]


# ---------- tabela tygodni ----------
# (tydzien, poniedzialek, faza, opis, lekki?, tue, thu, sat_long, akcent)
#  tue/thu/sat: km biegu, akcent: klucz ACCENTS (wtorek), "test" (czwartek),
#  "race10" (test 10 km w sobote zamiast dlugiego) albo None
# 10.11.2026: od tygodnia 4 wiecej objetosci (plecy spokojne, w maju bylo 55 km/tydz.):
# jednorazowy skok w tygodniu VOLUME_JUMP (20 -> 26 km), potem ~10% na tydzien;
# biegi w tygodniu do 10 km (<= 80 min)
VOLUME_JUMP = date(2026, 11, 16)
WEEK_SPEC = [
    # --- faza 0: restart ---
    (2,  "2026-10-26", "restart", "Nowy układ: 3 siłownie + 3 biegi, kalibracja RIR", False, 5, 5, 8, None),
    (3,  "2026-11-02", "restart", "RDL z kettlebellem wchodzi do siłowni A", False, 6, 5, 9, None),
    (4,  "2026-11-09", "restart", "Lżejszy tydzień + test tlenowy (w biegu 8 km)", True, 5, 8, 13, "test"),
    # --- faza 1: baza ---
    (5,  "2026-11-16", "baza", "Przebieżki we wtorek", False, 7, 7, 12, "strides"),
    (6,  "2026-11-23", "baza", "Budowa objętości", False, 8, 8, 13, "strides"),
    # 26.11.2026: od tygodnia 7 akcent co tydzien we WTOREK, rotacja interwaly
    # 4x4 (VO2max, metoda NTNU) <-> prog/tempo; czwartek zostaje spokojnym Z2.
    # Na start 3x4 (tydz. 7 i 11), od tygodnia 13 pelne 4x4.
    (7,  "2026-11-30", "baza", "Trap bar z wysokich uchwytów; wtorek: interwały 3×4", False, 8, 9, 15, "vo2_3x4"),
    (8,  "2026-12-07", "baza", "Lżejszy tydzień + test tlenowy", True, 7, 5, 13, "test"),
    (9,  "2026-12-14", "baza", "Budowa objętości; wtorek: próg 3×8", False, 9, 9, 16, "threshold_3x8"),
    (10, "2026-12-21", "baza", "Święta: lżej, kalorie na zero (diet break)", True, 7, 6, 12, None),
    (11, "2026-12-28", "baza", "Powrót po świętach; wtorek: interwały 3×4", False, 9, 9, 16, "vo2_3x4"),
    (12, "2027-01-04", "baza", "Najdłuższy tydzień bazy; wtorek: próg 3×8", False, 10, 9, 17, "threshold_3x8"),
    # --- faza 2: budowa (akcent we wtorek, rotacja) ---
    (13, "2027-01-11", "budowa", "Trap bar z podłogi; wtorek: pełne 4×4", False, 9, 9, 17, "vo2_4x4"),
    (14, "2027-01-18", "budowa", "Lżejszy tydzień + test tlenowy", True, 8, 7, 14, "test"),
    (15, "2027-01-25", "budowa", "Dłuższe odcinki tempa", False, 10, 9, 18, "tempo_2x12"),
    (16, "2027-02-01", "budowa", "Interwały 4×4", False, 10, 9, 18, "vo2_4x4"),
    (17, "2027-02-08", "budowa", "Klasyczny martwy ciąg, jeśli plecy pozwalają", False, 10, 10, 19, "tempo_3x10"),
    (18, "2027-02-15", "budowa", "Lżejszy tydzień + test tlenowy", True, 8, 8, 15, "test"),
    (19, "2027-02-22", "budowa", "Interwały 4×4 po lżejszym tygodniu", False, 10, 10, 20, "vo2_4x4"),
    (20, "2027-03-01", "budowa", "Szczyt objętości fazy", False, 10, 10, 22, "tempo_2x15"),
    # --- faza 3: sprawdzian ---
    (21, "2027-03-08", "sprawdzian", "Długi z końcówką w Z3; wtorek: podbiegi", False, 10, 10, 21, "hills_10"),
    (22, "2027-03-15", "sprawdzian", "Lżejszy tydzień + test 10 km w sobotę", True, 7, 5, 0, "race10"),
    (23, "2027-03-22", "sprawdzian", "Najdłuższy bieg planu", False, 10, 10, 23, "threshold_3x10"),
    (24, "2027-03-29", "sprawdzian", "Długi progresywny", False, 10, 10, 19, "progressive_40"),
    (25, "2027-04-05", "sprawdzian", "Ostatni mocny tydzień: 4×4", False, 10, 9, 19, "vo2_4x4"),
]

VO2_NOTE = ("2 km rozgrzewki Z2, {n}×4 min mocno (8/10, da się powiedzieć 2–3 słowa; "
            "tętno w 2. połowie odcinka 170–182), 3 min truchtu między odcinkami, "
            "1,5 km wybiegania. Pierwsze 2 min odcinka na odczucie — tętno rośnie z opóźnieniem. "
            "Po ciężkich nogach w poniedziałek pierwszy odcinek spokojniej; "
            "ból w klatce, kołatanie albo zawroty = koniec treningu.")

ACCENTS = {
    "strides": ("easy", "Bieg Z2 + 6×20 s przebieżki",
                "Po biegu 6 przebieżek po 20 s (szybko, luźno, nie sprint), 60 s marszu między."),
    "vo2_3x4": ("tempo", "Interwały 3×4 min", VO2_NOTE.format(n=3)),
    "vo2_4x4": ("tempo", "Interwały 4×4 min", VO2_NOTE.format(n=4)),
    "threshold_3x8": ("tempo", "Próg 3×8 min",
                      "2 km rozgrzewki Z2, 3×8 min równo ok. 5:35–5:45/km (tętno 160–170), "
                      "2 min truchtu między, 1,5 km wybiegania."),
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


GYM_NOTE = ("Zakres i RIR przy każdym ćwiczeniu. Ciężar dokładasz, gdy we wszystkich "
            "seriach dojdziesz do górnej granicy przy tym samym RIR. Zapisuj kg × powt. @ RIR.")


def _week_sessions(spec: tuple) -> list[tuple]:
    week, monday, _phase, _desc, light, tue, thu, sat, accent = spec
    m = date.fromisoformat(monday)
    day = lambda i: m + timedelta(days=i)  # noqa: E731
    lzej = " (lżej)" if light else ""
    out: list[tuple] = []

    # poniedzialek: silownia A
    out.append((day(0).isoformat(), "strength_a", f"Siłownia A: nogi + zawias{lzej}",
                None, 65, "Martwy ciąg: RIR 3–4, technika przed ciężarem, neutralny kręgosłup. "
                + GYM_NOTE, strength_a(week, light)))

    # wtorek: akcent tygodnia (od 26.11 rotacja 4x4 / prog) albo Z2 z przebiezkami
    if accent in ACCENTS:
        kind, title, note = ACCENTS[accent]
        out.append(_run(day(1), tue, title, note, kind))
    else:
        out.append(_run(day(1), tue))

    # sroda: silownia B
    out.append((day(2).isoformat(), "strength_b", f"Siłownia B: góra + core{lzej}",
                None, 70, "Wyciskanie pierwsze, przerwa 3 min. " + GYM_NOTE,
                strength_b(week, light)))

    # czwartek: test tlenowy (lzejszy tydzien) albo spokojny bieg Z2
    if accent == "test":
        out.append((day(3).isoformat(),) + TEST_AEROBIC[:1] + (TEST_AEROBIC[1], thu,
                                                              round(thu * 7.5), TEST_AEROBIC[2]))
    else:
        out.append(_run(day(3), thu))

    # piatek: silownia C - dodatek; w lzejszym tygodniu tylko mobility (deload)
    if light:
        out.append((day(4).isoformat(), "mobility", "Mobility 30 min (lżejszy tydzień)",
                    None, 30, MOBILITY_NOTE))
    else:
        out.append((day(4).isoformat(), "strength_c", "Siłownia C: całe ciało lżej (dodatkowa)",
                    None, 55, "Dzień przed długim biegiem: RIR 3, bez ciężkiego zawiasu. "
                    "W ciężkim tygodniu odpuść ją jako pierwszą.", strength_c(week)))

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

    # niedziela: wolne od treningu
    out.append((day(6).isoformat(), "mobility", "Wolne + rozciąganie 30 min",
                None, 30, MOBILITY_NOTE))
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
          ("Dead bug", 3, 8, "reps", 45)]),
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
        ("2027-04-12", "strength_a", "Siłownia A: ostatnia w planie (lżej)", None, 50,
         "70% ciężarów z poprzednich tygodni, RIR 4.", strength_a(26, light=True)),
        _run(date(2027, 4, 13), 6, "Bieg Z2 6 km + 4×20 s przebieżki"),
        ("2027-04-14", "strength_b", "Siłownia B: ostatnia w planie (lżej)", None, 50,
         "70% ciężarów z poprzednich tygodni, RIR 4.", strength_b(26, light=True)),
        _run(date(2027, 4, 15), 5, "Bieg Z2 5 km"),
        ("2027-04-16", "mobility", "Mobility 30 min — koniec planu Feniks", None, 30, MOBILITY_NOTE),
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
    "Jedna sesja dziennie. Tydzień minimum: siłownia A + B + długi bieg + 1 spokojny bieg. "
    "Siłownia C i drugi bieg to dodatki — odpuszczasz je pierwsze.",
    "Siłownia: zakres + RIR przy każdym ćwiczeniu. Ciężar w górę dopiero, gdy wszystkie serie "
    "dojdą do górnej granicy przy tym samym RIR. Martwy ciąg i RDL zawsze RIR 3–4.",
    "Przerwy: wyciskanie, podciąganie, martwy, przysiad 2,5–3 min; pozostałe złożone 1,5–2 min; "
    "izolacje i core 45–60 s. Brakuje czasu — usuń ćwiczenie, nie skracaj przerw.",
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
