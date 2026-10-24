"""Zasady hasel, szyfrowanie, przycinanie tras - bez bazy."""
import base64
import os

import pytest

os.environ.setdefault("DATA_KEY", base64.b64encode(b"k" * 32).decode())

from app import crypto  # noqa: E402
from app.config import settings  # noqa: E402
from app.routers.social import thin, trim_route  # noqa: E402
from app.security import password_problems, verify_password, hash_password  # noqa: E402

settings.data_key = os.environ["DATA_KEY"]


@pytest.mark.parametrize("pw, ok", [
    ("Zielony-Kret-48", True),
    ("krotk1!", False),          # 7 znakow
    ("bezcyfry!!", False),
    ("bezznaku123", False),
    ("12345678!", False),        # bez litery
    ("Ąćęłńóśź9#", True),        # polskie litery sie licza
])
def test_password_rules(pw, ok):
    assert (password_problems(pw) == []) is ok


def test_password_cannot_contain_username():
    assert password_problems("kubaKuba-1234", username="kuba")


def test_argon2_roundtrip_and_unknown_user():
    h = hash_password("Zielony-Kret-48")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "Zielony-Kret-48")
    assert not verify_password(h, "zielony-kret-48")
    assert not verify_password(None, "cokolwiek")   # brak konta - tez False, ten sam czas


def test_encryption_is_bound_to_owner():
    ct = crypto.encrypt("ola@example.com", aad="email:A")
    assert "ola" not in ct and ct.startswith("v1:")
    assert crypto.decrypt(ct, aad="email:A") == "ola@example.com"
    with pytest.raises(Exception):
        crypto.decrypt(ct, aad="email:B")      # przeniesiony do innego konta = nie do odczytu


def test_email_index_is_case_insensitive():
    assert crypto.email_index("Ola@Example.com ") == crypto.email_index("ola@example.com")


def test_tokens_are_stored_as_hash():
    t = crypto.new_token()
    assert len(t) >= 40 and crypto.token_hash(t) != t


def _line(n=400, step=0.0001):
    return [[50.0 + i * step, 19.0] for i in range(n)]   # ~11 m na punkt, ~4,4 km


def test_route_trim_hides_both_ends():
    pts = _line()
    out = trim_route(pts, 300)
    assert out and out[0] != pts[0] and out[-1] != pts[-1]
    assert abs(out[0][0] - pts[0][0]) > 0.0025      # >= ~280 m od startu


def test_short_route_is_hidden_completely():
    assert trim_route(_line(60), 300) == []          # ~650 m - za krotka, nic nie pokazujemy


def test_thin_keeps_endpoints():
    pts = _line(1000)
    out = thin(pts, 100)
    assert len(out) == 100 and out[0] == pts[0] and out[-1] == pts[-1]
