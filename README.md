# Arete

Codzienna decyzja treningowa oparta na danych z Garmina. Redukcja + polmaraton + silownia,
z adaptacja pod grafik 3-zmianowy.

> Dokument techniczny: `docs/` (wrzuc tu projekt_techniczny_kuba_v1.docx)

## Struktura

```
arete/
├── api/       FastAPI + SQLAlchemy (port 8000)
├── web/       Next.js dashboard (port 3000)
├── worker/    garmin_sync.py - pobieranie danych z Garmin Connect
└── docker-compose.yml
```

## Uruchomienie (pierwszy raz)

```bash
# 1. Konfiguracja sekretow
cp .env.example .env
# edytuj .env - wpisz dane Garmina

# 2. Stack (Postgres + API + frontend)
docker compose up --build
# API:      http://localhost:8000/docs  (Swagger)
# Frontend: http://localhost:3000

# 3. Profil startowy (raz)
curl -X POST http://localhost:8000/api/profile \
  -H 'Content-Type: application/json' \
  -d '{"height_cm": 186, "hr_max": 196, "hr_rest": 50, "goal_weight_kg": 80, "race_date": "2026-10-15"}'

# 4. Pierwszy sync z Garmina (lokalnie, poza dockerem)
cd worker
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python garmin_sync.py          # wczoraj + dzis
```

Po syncu wejdz na http://localhost:3000 - werdykt dnia powinien byc wyliczony z Twoich danych.

## Reczne wpisywanie danych (bez Garmina)

```bash
curl -X POST http://localhost:8000/api/metrics -H 'Content-Type: application/json' -d '{
  "date": "2026-05-25", "sleep_hours": 7.4, "sleep_score": 78,
  "hrv_overnight_ms": 62, "body_battery_morning": 71, "rhr": 49, "weight_kg": 92.6
}'
```

## Grafik zmian

```bash
curl -X POST http://localhost:8000/api/shifts -H 'Content-Type: application/json' \
  -d '{"date": "2026-05-27", "shift_type": "night"}'
```

Dzien po nocce algorytm automatycznie daje regeneracje.

## Testy

```bash
cd api
python -m venv .venv && .venv/Scripts/activate   # Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

## Znane ograniczenia v0.1

- Tabele tworzone przez `create_all` na starcie API. Przed realnymi danymi historycznymi
  przechodzimy na Alembic (tydzien 2).
- Koszyk tygodnia jest na sztywno (faza BASE). Docelowo czytany z `training_plans`.
- Klucze odpowiedzi z Garmin API w `garmin_sync.py` moga wymagac korekty po pierwszym
  realnym uruchomieniu - struktura odpowiedzi nieoficjalnego API bywa zmienna.
- Brak uzasadnien Claude API (dochodzi w tygodniu 3) - na razie werdykt + surowe fakty.
