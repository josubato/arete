"""
Stan danych dnia w bazie - podstawa decyzji, co pobrac z Garmina jeszcze raz.

Dzien pobrany rano ma juz sen, HRV i tetno spoczynkowe, wiec wygladal na
"pelny", ale kroki, kalorie i Body Battery koncza sie dopiero o polnocy.
Tryb "tylko brakujace" pomijal go potem na zawsze. Dlatego pelny jest tylko
dzien pobrany po swoim koncu (z zapasem na synchronizacje zegarka z telefonem).
"""
from datetime import date, datetime, time, timedelta

from ..timeutil import LOCAL_TZ

# po polnocy zegarek moze jeszcze nie wyslac koncowki dnia do Garmin Connect
FINAL_AFTER = time(3, 0)


def is_final(day: date, fetched_at: datetime | None) -> bool:
    """Czy pobranie objelo caly dzien. Brak znacznika = dane sprzed tej zmiany."""
    if fetched_at is None:
        return True
    cutoff = datetime.combine(day + timedelta(days=1), FINAL_AFTER, tzinfo=LOCAL_TZ)
    return fetched_at >= cutoff


def day_state(day: date, m) -> str:
    """
    "none"    - brak wiersza,
    "stale"   - pobrany przed koncem dnia; zawsze do ponownego pobrania,
    "full"    - sen, HRV, tetno spoczynkowe i kroki,
    "partial" - czegos brakuje mimo pobrania po koncu dnia (np. noc bez zegarka).
    """
    if m is None:
        return "none"
    if not is_final(day, m.fetched_at):
        return "stale"
    if m.sleep_hours and m.hrv_overnight_ms and m.rhr and m.steps:
        return "full"
    return "partial"
