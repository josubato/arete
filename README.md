# Arete

Codzienna decyzja treningowa oparta na danych z Garmina: co dziś trenować,
a kiedy odpuścić. Redukcja + maraton + siłownia, z adaptacją pod grafik
3-zmianowy.

**Pełny opis i instrukcja obsługi: [docs/PRZEWODNIK.md](docs/PRZEWODNIK.md)**

## Stack

| Część | Technologia | Port |
|---|---|---|
| `api/` | FastAPI, SQLAlchemy, PostgreSQL 16 | 8000 (`/docs` — Swagger) |
| `web/` | Next.js 15, Tailwind, Recharts | 3000 |
| `worker/` | Python, `garminconnect` — demon synchronizacji z Garminem | — |

Wszystko uruchamiane przez `docker compose`.

## Szybki start

```bash
cp .env.example .env                                   # wpisz dane Garmina
docker compose up --build -d
docker compose run --rm worker python garmin_sync.py   # pierwsze logowanie (MFA), raz
```

Strona: <http://localhost:3000> · logi synchronizacji: `docker compose logs -f worker`

## Testy

```bash
cd api
python -m venv .venv && .venv/Scripts/activate   # Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

## Dokumentacja

- [docs/PRZEWODNIK.md](docs/PRZEWODNIK.md) — architektura, obsługa, synchronizacja, logi, rozwiązywanie problemów
- `docs/projekt_techniczny_kuba_v1.docx` — pierwotny projekt techniczny
