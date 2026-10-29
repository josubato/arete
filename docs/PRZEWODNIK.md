# Arete — przewodnik

Arete to osobista aplikacja treningowa. Codziennie rano mówi, **co dziś
trenować** (albo że lepiej odpuścić), na podstawie danych z zegarka Garmin:
snu, HRV, tętna spoczynkowego, Body Battery i grafiku zmian w pracy. Do tego
analizuje formę biegową, sen, wagę i obwody ciała, prowadzi plan treningowy
i wysyła treningi siłowe na zegarek.

Nazwa: *aretē* (gr.) — doskonałość, dążenie do najlepszej wersji siebie.

---

## Spis treści

1. [Jak to działa](#1-jak-to-działa)
2. [Pierwsze uruchomienie](#2-pierwsze-uruchomienie)
3. [Codzienne użycie — strony aplikacji](#3-codzienne-użycie--strony-aplikacji)
4. [Synchronizacja z Garminem](#4-synchronizacja-z-garminem)
5. [Gdzie są logi](#5-gdzie-są-logi)
6. [Pomiary ciała](#6-pomiary-ciała)
7. [Grafik zmian i profil](#7-grafik-zmian-i-profil)
8. [Jak Arete podejmuje decyzję](#8-jak-arete-podejmuje-decyzję)
9. [Trener w Claude Code](#9-trener-w-claude-code)
10. [Ściąga: Docker i baza danych](#10-ściąga-docker-i-baza-danych)
11. [Dla programisty](#11-dla-programisty)
12. [Rozwiązywanie problemów](#12-rozwiązywanie-problemów)
13. [Co dalej](#13-co-dalej)

---

## 1. Jak to działa

Aplikacja składa się z czterech kontenerów Dockera:

```text
                    ┌──────────────┐
  Garmin Connect ◄──┤   worker     │  demon synchronizacji (Python)
                    │  zna hasło   │  - pobiera sen, HRV, tętno, aktywności
                    └──────┬───────┘  - wysyła treningi na zegarek
                           │ HTTP (tylko gotowe dane)
                    ┌──────▼───────┐       ┌──────────────┐
  przeglądarka ────►│     api      ├──────►│      db      │
  (telefon / PC)    │   FastAPI    │       │  PostgreSQL  │
        │           └──────▲───────┘       └──────────────┘
        │                  │
        └──────────►┌──────┴───────┐
                    │     web      │  strona (Next.js)
                    └──────────────┘
```

| Kontener | Port | Co robi |
|---|---|---|
| `arete-web` | 3000 | Strona, którą oglądasz w przeglądarce |
| `arete-api` | 8000 | Logika: decyzja dnia, analityka, plan; dokumentacja API pod `/docs` |
| `arete-db` | 5432 | Baza PostgreSQL; dane w wolumenie `arete_pgdata` (przetrwają restart) |
| `arete-worker` | — | Synchronizacja z Garminem według harmonogramu i na żądanie ze strony |

**Bezpieczeństwo haseł:** login i hasło do Garmina zna tylko kontener `worker`.
API i strona nigdy ich nie widzą — przycisk „Odśwież” zostawia w API tylko
*zgłoszenie*, które worker odbiera w ciągu minuty.

---

## 2. Pierwsze uruchomienie

Potrzebny jest Docker Desktop (Windows) albo Docker z pluginem compose (Linux).

**1. Sekrety.** W katalogu projektu:

```powershell
copy .env.example .env      # Linux: cp .env.example .env
notepad .env                # wpisz GARMIN_EMAIL i GARMIN_PASSWORD
```

Plik `.env` jest w `.gitignore` — nigdy nie trafia na GitHuba.

**2. Start całości:**

```powershell
docker compose up --build -d
docker compose ps           # wszystkie 4 kontenery powinny mieć status Up
```

**3. Pierwsze logowanie do Garmina (raz).** Garmin może poprosić o kod MFA
wysłany mailem, więc pierwszy raz logujemy się interaktywnie:

```powershell
docker compose run --rm worker python garmin_sync.py
```

Wpisz kod z maila, jeśli zapyta. Tokeny sesji zapiszą się w wolumenie
`garmin_tokens` i kolejne synchronizacje pójdą już bez hasła (tokeny
odnawiają się same, zwykle przez kilka miesięcy).

**4. Profil** (wzrost, tętno maksymalne itd.) — przez dokumentację API:
otwórz <http://localhost:8000/docs>, znajdź `POST /api/profile`,
„Try it out” i wpisz dane. Szczegóły w [rozdziale 7](#7-grafik-zmian-i-profil).

**5. Gotowe:** <http://localhost:3000>

### Wejście z telefonu

Telefon w tej samej sieci Wi-Fi: wejdź na `http://<adres-komputera>:3000`,
np. `http://192.168.1.15:3000`. Adres komputera sprawdzisz poleceniem
`ipconfig` (Windows, „Adres IPv4”) albo `ip a` (Linux). Strona sama trafi
do API pod tym samym adresem.

---

## 3. Codzienne użycie — strony aplikacji

| Strona | Do czego |
|---|---|
| **Dziś** | Werdykt dnia: trening albo regeneracja, powody (red flags), kalorie i makro. Na górze pasek synchronizacji. |
| **Plan** | Plan treningowy (obecnie **Feniks**, 16.10.2026–16.04.2027 + tydzień testów): bieżący tydzień z listą ćwiczeń przy siłowni, progresja długich biegów, strefy tętna, zasady. Przycisk ponownego wgrania planu. |
| **Kreator** | Układanie treningu siłowego z katalogu ćwiczeń, podgląd obciążenia partii mięśni na sylwetce, wysyłka na zegarek. |
| **Metryki** | Obciążenie treningowe (forma/zmęczenie), objętość tygodniowa, rozkład intensywności, efektywność tlenowa, HRV względem własnej normy, waga, forma biegowa, prognozy czasów. |
| **Sen** | Długość i jakość snu, dług senny, sen a zmiany w pracy, wpływ snu na HRV. |
| **Pomiary** | Waga i obwody ciała, szacowany % tłuszczu, masa beztłuszczowa. |
| **Kalendarz** | Dzień po dniu: metryki, wykonane treningi, zaplanowane sesje, zmiana w pracy. |
| **Słownik** | Wyjaśnienia pojęć (HRV, TRIMP, VO2max, strefy…). |

Przy większości wykresów jest znak **?** z wyjaśnieniem, jak go czytać.

### Treningi z Kreatora na zegarek

Zapisz trening w Kreatorze (opcjonalnie z datą). Worker wyśle go na zegarek
przy najbliższej synchronizacji — z harmonogramu albo po kliknięciu
„Odśwież”. Status „wysłany na zegarek” pojawi się na liście w Kreatorze.

---

## 4. Synchronizacja z Garminem

### Automatycznie

Worker synchronizuje **ostatnie 3 dni** codziennie o **7:30** i **21:00**
(Garmin czasem uzupełnia dane z opóźnieniem, więc zapas). Za każdym razem:

1. metryki dzienne — sen, HRV, tętno spoczynkowe, Body Battery, VO2max,
   Training Status, prognozy czasów,
2. aktywności — biegi, siłownia, inne,
3. wysyłka treningów z Kreatora na zegarek,
4. dopasowanie wykonanych treningów do planu.

Ponowne pobranie tego samego dnia **niczego nie dubluje** — zapis jest
nadpisywaniem (dzień = jeden wiersz metryk, aktywność rozpoznawana po ID Garmina).

### Na żądanie — ze strony głównej

Pasek na górze strony **Dziś**:

- **Odśwież** — szybka synchronizacja ostatnich 3 dni.
- **Uzupełnij luki (N)** — widoczny, gdy w bazie brakuje dni albo są dni
  pobrane przed swoim końcem. Jednym kliknięciem pobiera je wszystkie od
  pierwszego dnia w bazie (aktywności — od pierwszej luki). Dni *niepełne*
  (np. noc bez zegarka) pomija, bo ponowne pobranie zwykle niczego nie
  dodaje — te można odświeżyć przez „Zakres i log”. Najechanie na przycisk
  pokazuje, których dni dotyczy.
- **Dzień pobrany za wcześnie.** Każdy dzień ma zapisaną godzinę pobrania.
  Dzień pobrany przed 3:00 następnego dnia (np. rano albo wieczorem tego
  samego dnia) ma niepełne kroki, kalorie i Body Battery, więc jest
  „do odświeżenia” i każda synchronizacja „tylko brakujących” pobierze go
  ponownie. Wcześniej taki dzień liczył się jako pełny i zostawał z porannymi liczbami.
- Po zakończeniu każdej synchronizacji (także z harmonogramu) strona **Dziś**
  sama pobiera świeże metryki i werdykt — nie trzeba jej przeładowywać.
- **Zakres i log** — rozwija panel:
  - **Mapa dni** (ostatnie 120): zielony = pełne dane (sen + HRV + tętno + kroki),
    żółty = niepełne (np. noc bez zegarka), niebieski = pobrany przed końcem
    dnia (zostanie pobrany jeszcze raz), szary = brak. Kropka = zapisany trening.
  - **Zakres** — pola Od/Do, skróty 7/30/90 dni albo kliknięcie w mapę
    (pierwszy klik = jeden dzień, klik w późniejszy dzień = rozciągnięcie zakresu).
  - **Tylko brakujące i niepełne dni** (domyślnie włączone) — metryki
    pobierane są tylko dla dni, których nie ma w bazie albo są niepełne.
    Oszczędza czas i zapytania do Garmina. Aktywności pobierane są zawsze
    dla całego zakresu (to jedno zapytanie).
  - **Pobierz z Garmina** — wysyła zgłoszenie; worker podejmuje je w ciągu minuty.
  - **Pokaż log** — log na żywo z bieżącej synchronizacji.

Szacunek czasu: ok. 4 s na dzień metryk (pauzy chronią przed blokadą
Garmina za zbyt częste zapytania). 90 dni ≈ 6 minut.

Jeśli zgłoszenie wisi dłużej niż 3 minuty, pasek zrobi się czerwony z
podpowiedzią — oznacza to, że kontener `worker` nie działa.

### Ręcznie — z terminala

Wszystkie skrypty można uruchomić w kontenerze workera:

```powershell
# metryki
docker compose run --rm worker python garmin_sync.py                    # wczoraj + dziś
docker compose run --rm worker python garmin_sync.py 2026-09-15         # jeden dzień
docker compose run --rm worker python garmin_sync.py --from 2026-09-01 --to 2026-09-30
docker compose run --rm worker python garmin_sync.py --days 120         # zapyta o potwierdzenie
docker compose run --rm worker python garmin_sync.py --missing          # tylko dni, których brakuje w bazie

# aktywności
docker compose run --rm worker python garmin_activities.py --days 30
docker compose run --rm worker python garmin_activities.py --days 30 --with-zones   # + strefy tętna (wolniej)

# wysyłka na zegarek
docker compose run --rm worker python garmin_push.py --custom --dry-run   # podgląd treningów z Kreatora
docker compose run --rm worker python garmin_push.py --custom             # wyślij
docker compose run --rm worker python garmin_push.py --window 7 --dry-run # plan: najbliższe 7 dni
```

---

## 5. Gdzie są logi

| Gdzie | Co widać | Jak otworzyć |
|---|---|---|
| **Strona Dziś** → „Zakres i log” → „Pokaż log” | Bieżąca lub ostatnia synchronizacja, na żywo | w przeglądarce |
| **Logi kontenera workera** | Wszystko, co robi demon, od startu kontenera | `docker compose logs -f worker` |
| **Pliki** `worker/logs/sync-RRRR-MM.log` | Pełna historia, plik na miesiąc | dowolny edytor; zostają po restarcie |
| **Logi API** | Zapytania HTTP i błędy serwera | `docker compose logs -f api` |
| **Docker Desktop** | To samo co wyżej, w okienku | Containers → `arete-worker` → Logs |

`-f` znaczy „śledź na żywo” (wyjście: `Ctrl+C`, kontener działa dalej).
Ostatnie 100 linii: `docker compose logs --tail 100 worker`.

Na Linuksie bez Dockera (usługa systemd, patrz `worker/arete-sync.service`):
`journalctl -u arete-sync -f`.

---

## 6. Pomiary ciała

Strona **Pomiary**: wpisujesz wagę i obwody, aplikacja liczy resztę.

**Jak mierzyć, żeby wyniki były porównywalne:**

- rano, na czczo, po toalecie, przed treningiem,
- waga: codziennie albo kilka razy w tygodniu; obwody: co 1–2 tygodnie,
- miękka taśma krawiecka, płasko, przylega, ale nie wciska skóry,
- mięśnie rozluźnione, brzuch niewciągnięty, pomiar po spokojnym wydechu,
- ręka, udo, łydka — zawsze po tej samej (prawej) stronie.

| Pole | Gdzie mierzyć |
|---|---|
| Brzuch | na wysokości pępka |
| Talia | najwęższe miejsce, nad pępkiem |
| Biodra | najszersze miejsce pośladków |
| Klatka | na linii sutków |
| Ramię | najszerszy biceps, rozluźniony |
| Udo | najszersze miejsce, tuż pod pośladkiem |
| Łydka | najszersze miejsce |
| Szyja | tuż pod krtanią |

**Co liczy aplikacja:**

- **% tłuszczu** — wzorem US Navy z obwodu brzucha, szyi i wzrostu
  z profilu. Pojedynczy wynik może się mylić o 3–4 punkty procentowe,
  ale trend przy powtarzalnym mierzeniu jest wiarygodny.
- **Masa tłuszczu i beztłuszczowa** — waga rozłożona według tego procentu.
  Przy dobrej redukcji waga i masa tłuszczu spadają, a beztłuszczowa stoi.
- **Talia / wzrost** — poniżej 0,5 to zakres uznawany za zdrowy.

Wpisanie wagi aktualizuje też metryki dnia — z najnowszej wagi silnik liczy
dzienne białko. Jeden wpis na dzień: zapis z tą samą datą nadpisuje poprzedni.
Kliknięcie wiersza w historii otwiera go do edycji.

---

## 7. Grafik zmian i profil

Na razie bez formularza na stronie — przez <http://localhost:8000/docs>
(„Try it out”) albo z terminala.

**Zmiana w pracy** (`morning` 6–14, `afternoon` 14–22, `night` 22–6,
`day_off`, `vacation`):

```powershell
curl.exe -X POST http://localhost:8000/api/shifts -H "Content-Type: application/json" `
  -d '{\"date\": \"2026-10-20\", \"shift_type\": \"night\"}'
```

Dzień po nocce Arete automatycznie daje regenerację.

**Profil** (wysyłany w całości):

```json
{
  "birth_date": "2004-07-12", "height_cm": 186, "hr_max": 196, "hr_rest": 47,
  "goal_weight_kg": 80, "weekly_loss_target_kg": 0.6,
  "target_protein_g_per_kg": 2.1, "race_date": "2027-10-03", "race_distance_km": 42.2
}
```

---

## 8. Jak Arete podejmuje decyzję

Decyzja jest **deterministyczna** — te same dane dają zawsze ten sam wynik
(`api/app/services/decision_engine.py`).

**Krok 1 — red flags.** Jeśli wystąpi którakolwiek, dzień jest regeneracyjny:

- HRV spadło o ponad 25% względem średniej z 7 dni,
- tętno spoczynkowe wyższe o ponad 7 uderzeń od średniej z 7 dni,
- Sleep Score poniżej 50 albo sen krótszy niż 5 h,
- Body Battery rano poniżej 25 (tylko gdy odczyt jest wiarygodny),
- wczoraj była nocka (zasada 24 h po nocce),
- Garmin Training Status: przetrenowanie, nieproduktywny lub przeciążenie.

**Krok 2 — koszyk tygodnia.** Co zostało do zrobienia w tym tygodniu
(z planu, a bez planu: długi bieg, interwały, bieg luźny, 2× siłownia,
mobility), w kolejności ważności.

**Krok 3 — wymagania.** Wybierany jest najważniejszy trening, na który
pozwala dzisiejszy stan (np. interwały wymagają HRV ≥ 95% średniej i ≥ 7 h snu).
Jeśli żaden nie pasuje — wersja lżejsza (interwały → bieg luźny, siłownia → mobility).


**Kalorie dnia** (plan Feniks, utrzymanie ~3000 kcal): dzień wolny lub
mobility 2300 kcal, trening 2500, długi bieg lub akcent 2800. Białko
≈ 2 g na kg najnowszej wagi, tłuszcz 70–75 g, reszta węglowodany.

### Plan i jego zmiana

Sesje planu są w `api/app/services/plan_feniks.py` — tabela tygodni
`WEEK_SPEC` (kilometry dzień po dniu, akcenty, tygodnie lżejsze) i zestawy
siłowni zależne od tygodnia (etapy powrotu martwego ciągu). Po zmianie
pliku: strona **Plan** → „Wgraj ponownie”. Ponowny import usuwa tylko
niewykonane sesje od początku planu; wykonane treningi i historia poprzednich
planów zostają.

Gdy zmieni się grafik w pracy, sesje przesuwa się bez edycji pliku
(dokumentacja API, <http://localhost:8000/docs>):

- `POST /api/plan/move?from_date=2026-11-03&to_date=2026-11-04` — przenieś sesje z dnia na dzień,
- `POST /api/plan/swap?date_a=2026-11-03&date_b=2026-11-05` — zamień dwa dni miejscami.

Uwaga: „Wgraj ponownie” przywraca daty z pliku planu, więc cofa przesunięcia i zamiany.

**Układ tygodnia (od 26.10.2026):** pon Siłownia A (nogi), wt bieg Z2, śr Siłownia B
(góra), czw bieg / akcent, pt Siłownia C (całe ciało lżej, dodatkowa), sob długi bieg,
nd wolne + rozciąganie. Każde ćwiczenie ma zakres powtórzeń, RIR i przerwę —
widać je po rozwinięciu listy ćwiczeń na stronie Plan i w opisie kroku na zegarku.

**Która siłownia została zrobiona.** Plan nie zalicza siłowni samą datą. Sprawdza,
który trening z zegarka uruchomiłeś (np. wysłaną sesję B), a gdy to nie był trening
z planu — ćwiczenia wykryte przez zegarek (góra czy nogi), na końcu tytuł. Siłownia B
zrobiona w dniu A nie zalicza A: przy sesji pojawia się „zrobiono Siłownia B” i przycisk
**Zamień z Siłownią B z tego tygodnia**, który zamienia obie sesje miejscami
(`POST /api/plan/realign?session_id=...`). Dopasowanie liczy się od nowa po każdej synchronizacji.

### Plan na zegarku

Na stronie **Plan** panel **„Na zegarku — najbliższe 7 dni”** pokazuje każdą
sesję z okna: *na zegarku*, *do wysłania*, *do aktualizacji*, *do usunięcia*
albo *regeneracja*. Przycisk **„Wyślij na zegarek”** zostawia zgłoszenie,
które worker wykonuje w ciągu minuty:

- wysyła tylko sesje, których na zegarku jeszcze nie ma — kliknięcie po
  4 dniach dorzuca brakujące dni, niczego nie dubluje,
- podmienia sesje przesunięte (`plan/move`, `plan/swap`) albo zmienione w planie,
- **dzisiejszą sesję ocenia po nocy** (te same reguły co werdykt dnia):
  po słabszej nocy akcent / długi bieg → bieg Z2 do 8 km, siłownia → lżejsza
  wersja (2 serie), przy red flagach (np. sen < 5 h, dzień po nocce) trening
  znika z zegarka. Najlepiej klikać rano, po synchronizacji danych o śnie.

Wysyłane są biegi i siłownia; rozciąganie, spacery i starty zostają tylko
w planie. Treningi lądują w kalendarzu Garmin Connect na swój dzień.

To samo z terminala:

```powershell
docker compose run --rm worker python garmin_push.py --window 7 --dry-run   # podgląd
docker compose run --rm worker python garmin_push.py --window 7             # wyślij
```
---

## 9. Trener w Claude Code

W repo jest skill `.claude/skills/trener` — trener i dietetyk, który przed
odpowiedzią czyta dane z Arete. W Claude Code (w katalogu projektu) wpisz
`/trener` albo po prostu zapytaj:

- „co dziś trenuję?”, „ułóż plan na przyszły tydzień, w środę mam nockę”,
- „jak idzie redukcja?”, „ile mam dziś zjeść?”,
- „jak wrócić do martwego ciągu z L5/S1?”.

Osobiste dane (cele, zdrowie, ustalenia) są w `.claude/skills/trener/kontekst.md`
— ten plik jest w `.gitignore`. Szablon dla innych: `kontekst.example.md`.

---

## 10. Ściąga: Docker i baza danych

| Polecenie | Co robi |
|---|---|
| `docker compose up -d` | Uruchamia wszystko w tle |
| `docker compose up -d --build` | To samo, po przebudowaniu obrazów (po zmianach w kodzie) |
| `docker compose ps` | Stan kontenerów |
| `docker compose logs -f worker` | Logi workera na żywo |
| `docker compose restart worker` | Restart jednego kontenera |
| `docker compose stop` | Zatrzymuje (dane zostają) |
| `docker compose down` | Zatrzymuje i usuwa kontenery (dane w wolumenach zostają) |
| `docker compose down -v` | **Usuwa też dane** — bazę i tokeny Garmina. Ostrożnie! |
| `docker exec -it arete-db psql -U arete` | Konsola SQL bazy |

**Kopia zapasowa bazy:**

```powershell
docker exec arete-db pg_dump -U arete arete > backup_2026-10-15.sql
```

**Przywrócenie** (do pustej bazy):

```powershell
Get-Content backup_2026-10-15.sql | docker exec -i arete-db psql -U arete arete
# Linux: docker exec -i arete-db psql -U arete arete < backup_2026-10-15.sql
```

Kod API (`api/app`) jest podmontowany do kontenera — zmiany w Pythonie
działają od razu, bez przebudowy. Zmiany w stronie (`web/`) i workerze
wymagają `docker compose up -d --build web` / `worker`.

---

## 11. Dla programisty

**Struktura:**

```text
arete/
├── api/                    FastAPI + SQLAlchemy
│   ├── app/
│   │   ├── main.py         start, migracje kolumn, CORS
│   │   ├── models.py       tabele bazy
│   │   ├── schemas.py      modele wejścia/wyjścia API
│   │   ├── timeutil.py     „dzisiaj” w strefie Europe/Warsaw
│   │   ├── routers/core.py wszystkie endpointy
│   │   └── services/       silnik decyzji, analityka, plan, pomiary, ćwiczenia
│   └── tests/              pytest
├── web/                    Next.js 15 + Tailwind + Recharts
│   ├── app/<strona>/       jedna strona = jeden katalog
│   └── components/         Nav, Panel, Tile, SyncStatus, Anatomy
├── worker/                 skrypty Garmina + demon (sync_daemon.py)
├── .claude/skills/trener/  skill trenera dla Claude Code
├── docs/                   dokumentacja
└── docker-compose.yml
```

**Testy:**

```powershell
cd api
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Testy migracji, row level security i przyjmowania danych
(`tests/test_providers_db.py`) potrzebują pustej bazy z „test” w nazwie —
**kasują w niej cały schemat**. W CI biegną na Postgresie z joba `test`;
lokalnie: `ARETE_DB_TESTS=1 DATABASE_URL=...arete_test APP_DB_PASSWORD=...
DATA_KEY=... SERVICE_TOKEN=... pytest tests/test_providers_db.py`.

**Dostawcy danych (Garmin, Apple).** Każdy dzień i aktywność mają źródło:

- `provider_connections` — podpięci dostawcy konta (tryb, id konta u
  dostawcy, zaszyfrowane dane dostępowe),
- `workouts.source` + `external_id` — aktywność jest unikalna po
  (konto, źródło, id u dostawcy),
- `daily_metrics_by_source` — dzień tak, jak podał go każdy dostawca;
  `daily_metrics` to dzień **z głównego źródła** konta (zegarek z
  onboardingu), z którego liczą analityka i silnik decyzji. Miar różnych
  dostawców nie mieszamy — HRV Garmina (RMSSD) i Apple (SDNN) to różne liczby,
- `raw_payloads` — surowe odpowiedzi dostawców, zaszyfrowane (przeliczenie
  bez ponownego pobierania).

Dane od dostawców zapisuje wyłącznie worker (`POST /api/metrics`,
`POST /api/workouts` wymagają konta serwisowego) — logika w
`api/app/services/ingest.py`.

**API:** pełna, klikalna lista endpointów — <http://localhost:8000/docs>.
Najważniejsze:

| Endpoint | Co zwraca |
|---|---|
| `GET /api/recommendation/today` | decyzja dnia |
| `GET /api/metrics?limit=30` | metryki dzienne |
| `GET /api/workouts?limit=50` | aktywności |
| `GET /api/analytics?days=120` | pełny raport analityczny |
| `GET /api/calendar?days=30` | widok dzień po dniu |
| `GET /api/plan` | stan planu |
| `GET/POST /api/measurements` | pomiary ciała |
| `GET /api/sync/status` · `/coverage` · `/log` | stan synchronizacji, pokrycie dni, log |
| `POST /api/sync/request?date_from=&date_to=&only_missing=` | zgłoszenie synchronizacji |

**Strefa czasowa:** „dzisiaj” liczone jest w `Europe/Warsaw` (zmienna
`TIMEZONE` w `.env`), znaczniki czasu zapisywane w UTC ze strefą.

---

## 12. Rozwiązywanie problemów

| Objaw | Przyczyna i co zrobić |
|---|---|
| Na stronie „API nie odpowiada” | `docker compose ps` — czy `arete-api` działa? `docker compose logs api` |
| Pasek synchronizacji czerwony, „demon nie odpowiada” | Worker nie działa: `docker compose up -d worker`, potem `docker compose logs -f worker` |
| W logu błąd logowania / MFA | Tokeny wygasły — zaloguj się ponownie: `docker compose run --rm worker python garmin_sync.py` |
| Przy logowaniu `mobile ... returned 429` | Garmin blokuje część metod logowania hasłem; biblioteka próbuje kolejnych. Jeśli na końcu jest „Zalogowano” — wszystko OK, tokeny się zapisały i następne przebiegi pójdą bez hasła. Jeśli logowanie się nie udało — odczekaj godzinę, nie ponawiaj w kółko |
| W logu `429` / Too Many Requests | Garmin ogranicza zapytania. Odczekaj kilkanaście minut, pobieraj krótsze zakresy z „tylko brakujące” |
| Dzisiejszy dzień zawsze żółty | Normalne — sen i HRV z tej nocy są, ale część danych dnia uzupełnia się do wieczora |
| Brak % tłuszczu na Pomiarach | Wpisz brzuch i szyję oraz wzrost w profilu |
| Zmiany w stronie nie widać | `docker compose up -d --build web`, potem odśwież przeglądarkę (Ctrl+F5) |
| Telefon nie łączy się | Ta sama sieć Wi-Fi? Zapora Windows może blokować porty 3000 i 8000 |

---

## 13. Co dalej

- Nowy plan treningowy po Silesii (redukcja do kwietnia 2027, maraton jesień 2027).
- Formularze na stronie: grafik zmian i profil.
- Aktualizacja Next.js (wersja 15.1.6 ma znaną lukę bezpieczeństwa — konieczne przed wystawieniem do internetu).
- Alembic zamiast ręcznych `ALTER TABLE` przy starcie API.
- CI w GitHub Actions: testy i build obrazów przy każdym pushu.
- Uzasadnienia decyzji dnia od Claude API.
- Serwer (Hetzner) i wersja dla znajomych — wymaga logowania i wielu użytkowników.
