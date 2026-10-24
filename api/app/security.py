"""Hasla, limity prob i adres klienta."""
import hashlib
import re
from datetime import datetime, timedelta, timezone

import requests
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings

# Argon2id, parametry RFC 9106 (64 MiB pamieci, 3 przebiegi) - lamanie
# skrotow na kartach graficznych jest drogie
_hasher = PasswordHasher()
# do porownania, gdy konta nie ma - odpowiedz trwa tyle samo, co przy zlym hasle
_DUMMY = _hasher.hash("arete-dummy-password-1!")

PASSWORD_MIN = 8
PASSWORD_MAX = 128
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._]{1,22}[a-z0-9]$")
RESERVED = {"admin", "administrator", "root", "arete", "api", "support", "pomoc",
            "system", "null", "undefined", "grafana", "legacy", "kontakt"}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    try:
        return _hasher.verify(stored or _DUMMY, password) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored: str) -> bool:
    return _hasher.check_needs_rehash(stored)


def password_problems(password: str, username: str = "", email: str = "") -> list[str]:
    """Zasady hasla. Te same sprawdza formularz, ale decyduje serwer."""
    problems = []
    if len(password) < PASSWORD_MIN:
        problems.append(f"co najmniej {PASSWORD_MIN} znaków")
    if len(password) > PASSWORD_MAX:
        problems.append(f"najwyżej {PASSWORD_MAX} znaków")
    if not re.search(r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]", password):
        problems.append("co najmniej jedna litera")
    if not re.search(r"\d", password):
        problems.append("co najmniej jedna cyfra")
    if not re.search(r"[^\w\s]|_", password):
        problems.append("co najmniej jeden znak specjalny (np. ! ? # @ %)")
    low = password.lower()
    if username and len(username) >= 3 and username.lower() in low:
        problems.append("hasło nie może zawierać nazwy użytkownika")
    local = email.split("@")[0].lower() if email else ""
    if len(local) >= 4 and local in low:
        problems.append("hasło nie może zawierać adresu e-mail")
    return problems


def pwned_count(password: str) -> int:
    """
    Ile razy haslo wystapilo w wyciekach (haveibeenpwned.com). Do serwisu idzie
    tylko 5 pierwszych znakow skrotu SHA-1 (k-anonimowosc), haslo nie opuszcza
    serwera. Brak polaczenia = nie blokujemy rejestracji.
    """
    if not settings.hibp_check:
        return 0
    digest = hashlib.sha1(password.encode()).hexdigest().upper()
    try:
        r = requests.get(f"https://api.pwnedpasswords.com/range/{digest[:5]}",
                         headers={"Add-Padding": "true", "User-Agent": "arete"}, timeout=3)
        r.raise_for_status()
    except requests.RequestException:
        return 0
    for line in r.text.splitlines():
        suffix, _, count = line.partition(":")
        if suffix == digest[5:]:
            return int(count or 0)
    return 0


# ---------- limity prob ----------

def hit(db: Session, key: str, limit: int, window: timedelta) -> bool:
    """
    Liczy probe. False = limit w tym oknie przekroczony. Licznik w Postgresie,
    wiec dziala tak samo przy kilku instancjach API.
    """
    now = datetime.now(timezone.utc)
    count = db.execute(text("""
        INSERT INTO throttle (key, count, window_start) VALUES (:k, 1, :now)
        ON CONFLICT (key) DO UPDATE SET
          count = CASE WHEN throttle.window_start < :cut THEN 1 ELSE throttle.count + 1 END,
          window_start = CASE WHEN throttle.window_start < :cut THEN :now
                              ELSE throttle.window_start END
        RETURNING count
    """), {"k": key[:200], "now": now, "cut": now - window}).scalar_one()
    db.commit()
    return count <= limit


def failures(db: Session, key: str, window: timedelta) -> int:
    """Stan licznika bez doliczania proby."""
    cut = datetime.now(timezone.utc) - window
    return db.execute(text("SELECT count FROM throttle WHERE key = :k AND window_start >= :cut"),
                      {"k": key[:200], "cut": cut}).scalar() or 0


def clear(db: Session, key: str) -> None:
    db.execute(text("DELETE FROM throttle WHERE key = :k"), {"k": key[:200]})
    db.commit()


def limit_or_429(db: Session, key: str, limit: int, window: timedelta,
                 msg: str = "Za dużo prób. Spróbuj ponownie za kilka minut.") -> None:
    if not hit(db, key, limit, window):
        raise HTTPException(429, msg)


def client_ip(request: Request) -> str:
    """
    Adres klienta. Za load balancerem GCP naglowek ma postac
    "<cokolwiek wpisal klient>, <klient>, <LB>" - bierzemy wpis dopisany przez
    nasze proxy, nie pierwszy (ten moze podrobic kazdy).
    """
    hops = settings.trusted_proxy_hops
    if hops > 0:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return request.client.host if request.client else "?"
