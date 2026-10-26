"""
Komunikaty o bledach dla zwyklych kont.

Worker zapisuje surowe bledy (wyjatki, ogon logu skryptu, kody HTTP Garmina).
Widzi je tylko administrator (role = 'owner'); reszta dostaje zdanie po
ludzku, bez sciezek, polecen dockera i szczegolow infrastruktury.
"""

SYNC = {
    "ok": None,
    "partial": "Część danych z Garmina nie dotarła. Spróbujemy ponownie przy następnej synchronizacji.",
    "failed": "Nie udało się pobrać danych z Garmina. Spróbujemy ponownie automatycznie.",
}

PUSH = {
    "ok": "Treningi są na zegarku.",
    "failed": "Nie udało się wysłać treningów. Spróbujemy ponownie przy następnej synchronizacji.",
}

# komunikaty, ktore worker pisze juz z mysla o uzytkowniku - przechodza bez zmian
PASS_THROUGH = (
    "Wysyłka na zegarek wymaga trybu pełnego",
)

GARMIN_ERROR = "Garmin wylogował Arete albo zmieniło się hasło."


def is_admin(role: str | None) -> bool:
    return role == "owner"


def _friendly(raw: str | None, status: str | None, table: dict) -> str | None:
    if raw and raw.startswith(PASS_THROUGH):
        return raw
    return table.get(status or "", None) if status else None


def sync_message(raw: str | None, status: str | None, role: str | None) -> str | None:
    return raw if is_admin(role) else _friendly(raw, status, SYNC)


def push_message(raw: str | None, status: str | None, role: str | None) -> str | None:
    return raw if is_admin(role) else _friendly(raw, status, PUSH)


def garmin_error(raw: str | None, role: str | None) -> str | None:
    if raw is None or is_admin(role):
        return raw
    return GARMIN_ERROR
