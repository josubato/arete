"""
Czas w aplikacji.

Kontener API dziala w UTC, a "dzisiaj" uzytkownika to dzien w Polsce.
Miedzy polnoca a 1:00/2:00 date.today() w kontenerze zwracalo wczoraj,
wiec werdykt liczyl sie dla zlego dnia. Dlatego:

  - local_today() - dzien kalendarzowy w strefie uzytkownika (domyslnie
    Europe/Warsaw, zmienna TIMEZONE w .env),
  - utcnow() - znacznik czasu ze strefa, do kolumn DateTime(timezone=True).
    Naiwne datetime.now() Postgres interpretuje w strefie sesji, co po
    zmianie strefy kontenera przesuneloby zapisy o 1-2 h.
"""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from .config import settings

LOCAL_TZ = ZoneInfo(settings.timezone)


def local_today() -> date:
    return datetime.now(LOCAL_TZ).date()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
