"""
Plan przygotowania do Silesia Marathon (4.10.2026), 47 dni od 18.08.

Zapis planu 1:1 z dokumentu zrodlowego. Zadna sesja nie jest tu wymyslona
ani zmodyfikowana - jesli cos ma sie zmienic, zmieniamy dokument i ten plik
razem, zeby nie rozjechaly sie wersje.

Filozofia planu: zero pracy tempowej i interwalowej. Po szesciu tygodniach
przerwy intensywnosc to glowne ryzyko urazu, a przy 47 dniach nie zdazy dac
korzysci. Cala wartosc siedzi w dlugich biegach i w treningu jelit.

Kategorie sesji (kind):
  long      - dlugi bieg, priorytet bezwzgledny
  easy      - bieg spokojny, HR < 145
  mp        - akcent w tempie maratonskim (tylko dwie sesje w calym planie)
  strength_a- silownia gora + core
  strength_b- prewencja + core + mobility, bez ciezkich nog
  mobility  - mobilnosc, rozciaganie
  walk      - spacer, basen, regeneracja aktywna
  off       - dzien wolny
  race      - start
"""
from datetime import date

PLAN_NAME = "Silesia Marathon 2026"
RACE_DATE = date(2026, 10, 4)
RACE_DISTANCE_KM = 42.195
GOAL_TIME = "4:45-5:15"

# Strefy roboczne planu (max HR ~190, nie 198 jak ustawione w Garminie)
EASY_HR_CAP = 145
MP_HR_RANGE = (155, 165)
MP_PACE = "6:50-7:10"
EASY_PACE = "7:15-7:50"

# (data, kind, tytul, km, minuty, notatka)
SESSIONS: list[tuple] = [
    # --- T1: 18-23.08, reintrodukcja (~26 km) ---
    ("2026-08-18", "easy", "Bieg 5 km easy", 5, 40,
     "Pierwszy bieg po przerwie. HR ponizej 145. Przerwy marszowe bez wyrzutow."),
    ("2026-08-19", "strength_a", "Silownia A: gora + core", None, 65, None),
    ("2026-08-20", "easy", "Bieg 6 km easy + 4x100 m strides", 6, 45, None),
    ("2026-08-21", "off", "Wolne", None, None, "Spacer, basen albo sauna."),
    ("2026-08-22", "long", "Long 12 km", 12, 95,
     "Bardzo spokojnie, HR ponizej 145. Woda ze soba. Marszobieg 9:1 jesli trzeba."),
    ("2026-08-23", "strength_b", "Silownia B: prewencja + core + mobility", None, 45, None),

    # --- T2: 24-30.08, budowa (~36 km) ---
    ("2026-08-24", "off", "Wolne", None, None, "Spacer 30 min."),
    ("2026-08-25", "easy", "Bieg 7 km easy", 7, 52, "Metronom 170 spm."),
    ("2026-08-26", "strength_a", "Silownia A: gora + core", None, 65, None),
    ("2026-08-27", "easy", "Bieg 6 km easy + 4x100 m strides", 6, 45, None),
    ("2026-08-28", "off", "Wolne", None, None, None),
    ("2026-08-29", "long", "Long 16 km", 16, 125,
     "Pierwszy gel w polowie. Trening jelit, nie opcja."),
    ("2026-08-30", "strength_b", "Silownia B: prewencja + core + mobility", None, 45, None),

    # --- T3: 31.08-6.09, budowa (~42 km) ---
    ("2026-08-31", "off", "Wolne", None, None, None),
    ("2026-09-01", "easy", "Bieg 8 km easy", 8, 60, None),
    ("2026-09-02", "strength_a", "Silownia A: gora + core", None, 65, None),
    ("2026-09-03", "easy", "Bieg 7 km easy + 6x100 m strides", 7, 52, None),
    ("2026-09-04", "off", "Wolne", None, None, None),
    ("2026-09-05", "long", "Long 20 km", 20, 150,
     "Gel co 40 min (2-3 sztuki), elektrolity. Tempo 7:15-7:30."),
    ("2026-09-06", "strength_b", "Silownia B lzejsza", None, 40, "Po 20 km - lzej niz zwykle."),

    # --- T4: 7-13.09, szczyt (~46 km) ---
    ("2026-09-07", "off", "Wolne", None, None, None),
    ("2026-09-08", "easy", "Bieg 8 km easy", 8, 60, None),
    ("2026-09-09", "strength_a", "Silownia A: ostatnia pelna", None, 65, None),
    ("2026-09-10", "easy", "Bieg 6 km easy", 6, 45, None),
    ("2026-09-11", "off", "Wolne", None, None, "Priorytet: sen, jedzenie, hydracja."),
    ("2026-09-12", "off", "Wolne", None, None, "Przygotowanie do jutrzejszego longa."),
    ("2026-09-13", "long", "Long 25 km: pelna symulacja maratonu", 25, 185,
     "Najwazniejszy trening planu. Ten sam stroj i buty co na start, gele co 40 min "
     "(4 sztuki), elektrolity, tempo 7:00-7:15. Startuj o tej porze co maraton."),

    # --- T5: 14-20.09, pierwsze cofniecie (~36 km) ---
    ("2026-09-14", "off", "Wolne", None, None, "Regeneracja po 25 km."),
    ("2026-09-15", "walk", "Spacer 30 min albo basen", None, 30, None),
    ("2026-09-16", "easy", "Bieg 6 km easy", 6, 45, None),
    ("2026-09-17", "strength_a", "Silownia A: tylko gora, bez nog", None, 55,
     "Od dzis zero pracy na nogi - caly budzet regeneracyjny idzie na longi."),
    ("2026-09-18", "easy", "Bieg 6 km easy + strides", 6, 45, None),
    ("2026-09-19", "mp", "Long 17 km z blokiem 5 km w tempie maratonskim", 17, 130,
     "Srodkowe 5 km w tempie 6:50-7:00. Sprawdzenie, czy tempo docelowe siedzi."),
    ("2026-09-20", "mobility", "Core + mobility", None, 30, "Bez ciezarow."),

    # --- T6: 21-27.09, taper (~26 km) ---
    ("2026-09-21", "off", "Wolne", None, None, None),
    ("2026-09-22", "mp", "Bieg 30 min z 3x3 min w tempie maratonskim", 5, 30,
     "Rozbieg 10 min, 3x3 min MP z 2 min truchtu, wybieg."),
    ("2026-09-23", "strength_a", "Silownia A lekko: ostatnia w cyklu", None, 45,
     "60 procent ciezarow, tylko gora."),
    ("2026-09-24", "easy", "Bieg 6 km easy + 4x100 m strides", 6, 45, None),
    ("2026-09-25", "off", "Wolne", None, None, None),
    ("2026-09-26", "long", "Long 12 km", 12, 95, "Luzno, HR ponizej 145."),
    ("2026-09-27", "mobility", "Mobility 20 min + spacer", None, 40, None),

    # --- Tydzien startowy: 28.09-3.10 (~12 km) ---
    ("2026-09-28", "easy", "Bieg 5 km easy + 4x100 m strides", 5, 40,
     "Od dzis zero alkoholu."),
    ("2026-09-29", "mobility", "Mobility 15 min", None, 15, None),
    ("2026-09-30", "easy", "Bieg 25 min easy", 3.5, 25, None),
    ("2026-10-01", "easy", "Trucht 4 km + 2-3 ozywki 20 s", 4, 30, None),
    ("2026-10-02", "off", "Wolne: start ladowania weglowodanow", None, None,
     "8-10 g wegli na kilogram, okolo 730-900 g dziennie przez dwa dni. "
     "Malo tluszczu i blonnika. Duzo wody i elektrolitow. Sen o 22:00."),
    ("2026-10-03", "easy", "Trucht 15 min + 2-3 ozywki", 2, 15,
     "Pakowanie: numer, 6 geli, lekka koszulka, bez plecaka, wazelina. "
     "Sprawdz prognoze pogody. Sen o 21:30."),

    # --- Start ---
    ("2026-10-04", "race", "Silesia Marathon", 42.195, 300,
     "Km 1-10 w tempie 7:15-7:25 (bedzie sie wydawac za wolno - to wlasciwe). "
     "Km 11-32 w 7:00-7:15. Km 33-42 co zostalo. Marszobieg 9:1 od startu zalecany. "
     "Gel co 35-40 min od 40. minuty, 6 sztuk. Izotonik na kazdym punkcie."),

    # --- Po maratonie ---
    ("2026-10-18", "race", "Polmaraton Gliwice: fun run", 21.0975, 140,
     "Bez scigania. Tempo 6:30 i wolniej, HR ponizej 160. Dwa tygodnie po maratonie "
     "miesnie sa w przebudowie."),
]

# tygodnie planu: (poczatek, koniec, nazwa fazy, opis)
WEEKS = [
    ("2026-08-18", "2026-08-23", "reintrodukcja", "Powrot po szesciu tygodniach przerwy"),
    ("2026-08-24", "2026-08-30", "budowa", "Pierwszy gel na dlugim biegu"),
    ("2026-08-31", "2026-09-06", "budowa", "Long 20 km"),
    ("2026-09-07", "2026-09-13", "szczyt", "Symulacja maratonu na 25 km"),
    ("2026-09-14", "2026-09-20", "cofniecie", "Sprawdzenie tempa docelowego"),
    ("2026-09-21", "2026-09-27", "taper", "Zbijanie objetosci"),
    ("2026-09-28", "2026-10-04", "start", "Tydzien startowy i maraton"),
]

RULES = [
    "Dlugie biegi sa nienaruszalne. Kazdy inny trening mozna przesunac.",
    "Progresja longow 12 do 25 km jest agresywna (okolo 30 procent tygodniowo zamiast "
    "typowych 10). Dlatego wszystko inne jest latwe.",
    "Bol - piszczel, kolano, achilles - to nie jest zmeczenie. Przerywasz trening.",
    "Fueling cwiczysz na kazdym dlugim biegu od 29.08. Bez wyjatkow.",
    "Sen co najmniej 7 godzin. Przy tak skompresowanym planie regeneracja to polowa treningu.",
    "Training Readiness ponizej 40 rano zamienia trening w spacer.",
    "Alkohol do 27.09 ograniczony, od 28.09 zero.",
]
