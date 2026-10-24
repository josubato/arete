"""
Szyfrowanie danych w bazie.

Z jednego klucza glownego (DATA_KEY, Secret Manager) HKDF wyprowadza osobne
klucze do roznych celow:
  - "enc"   AES-256-GCM: maile, tokeny Garmina, login Garmina na czas podpinania,
  - "index" HMAC-SHA256: skrot maila do wyszukiwania i unikalnosci.

Szyfrogram: "v1:" + base64(nonce 12 B || dane || tag). AAD wiaze szyfrogram
z kontem (user_id) i przeznaczeniem - przeniesiony do innego wiersza nie da sie
odszyfrowac. Wersja w prefiksie pozwala kiedys obrocic klucz.

Zrzut bazy albo kopia zapasowa bez klucza nie zdradza maili ani tokenow.
Klucz zna tylko dzialajace API (i Terraform, ktory go wygenerowal).
"""
import base64
import hashlib
import hmac
import os
import secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .config import settings

PREFIX = "v1:"


def _derive(purpose: bytes) -> bytes:
    if not settings.data_key:
        raise RuntimeError("brak DATA_KEY - ustaw klucz danych (32 bajty w base64)")
    master = base64.b64decode(settings.data_key)
    if len(master) < 32:
        raise RuntimeError("DATA_KEY musi miec co najmniej 32 bajty")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"arete-v1",
                info=purpose).derive(master)


_keys: dict[bytes, bytes] = {}


def _key(purpose: bytes) -> bytes:
    if purpose not in _keys:
        _keys[purpose] = _derive(purpose)
    return _keys[purpose]


def encrypt(plaintext: str, aad: str) -> str:
    nonce = os.urandom(12)
    ct = AESGCM(_key(b"enc")).encrypt(nonce, plaintext.encode(), aad.encode())
    return PREFIX + base64.b64encode(nonce + ct).decode()


def decrypt(token: str, aad: str) -> str:
    if not token.startswith(PREFIX):
        raise ValueError("nieznany format szyfrogramu")
    raw = base64.b64decode(token[len(PREFIX):])
    return AESGCM(_key(b"enc")).decrypt(raw[:12], raw[12:], aad.encode()).decode()


def email_index(email: str) -> str:
    return hmac.new(_key(b"index"), normalize_email(email).encode(), hashlib.sha256).hexdigest()


def normalize_email(email: str) -> str:
    return email.strip().lower()


# ---------- losowe tokeny (sesje, linki z maili, zaproszenia) ----------

def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(token: str) -> str:
    """Do bazy trafia tylko skrot - wyciek tabeli nie daje dzialajacych linkow ani sesji."""
    return hashlib.sha256(token.encode()).hexdigest()
