"""Surowe bledy workera widzi tylko administrator - bez bazy."""
from app.services import user_messages as msg

RAW = "garmin_sync.py exit 1: HTTPError 429 | sprawdz docker compose logs worker"


def test_admin_sees_raw():
    assert msg.sync_message(RAW, "failed", "owner") == RAW
    assert msg.push_message(RAW, "failed", "owner") == RAW
    assert msg.garmin_error(RAW, "owner") == RAW


def test_user_gets_plain_sentence():
    for text in (msg.sync_message(RAW, "failed", "user"), msg.sync_message(RAW, "partial", "user"),
                 msg.push_message(RAW, "failed", "user"), msg.garmin_error(RAW, "user")):
        assert text and "docker" not in text and "HTTP" not in text and ".py" not in text


def test_user_ok_has_no_message():
    assert msg.sync_message("metryki: nic do pobrania", "ok", "user") is None
    assert msg.garmin_error(None, "user") is None


def test_friendly_worker_message_passes_through():
    m = "Wysyłka na zegarek wymaga trybu pełnego (login do Garmin Connect)"
    assert msg.push_message(m, "failed", "user") == m
