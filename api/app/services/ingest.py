"""
Przyjmowanie danych od dostawcow (Garmin, Apple) - jedna droga dla wszystkich.

Dzien:
  1. wiersz dostawcy w daily_metrics_by_source (zawsze),
  2. jesli dostawca jest glownym zrodlem konta - te same wartosci w
     daily_metrics, z ktorego licza analityka i silnik decyzji.
Miar roznych dostawcow nie mieszamy (HRV: Garmin RMSSD, Apple SDNN; Body
Battery jest tylko u Garmina), dlatego dzien rozstrzygniety pochodzi z
jednego zrodla, a nie ze sklejania pol.

Aktywnosc: idempotentnie po (source, external_id).

Surowa odpowiedz dostawcy (opcjonalnie) trafia zaszyfrowana do raw_payloads.
"""
import json
from datetime import date

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..crypto import digest, encrypt, raw_aad
from ..models import (METRIC_FIELDS, DailyMetrics, DailyMetricsBySource, ProviderConnection,
                      RawPayload, User, Workout, WorkoutType)
from ..timeutil import utcnow

PROVIDERS = ("garmin", "apple")
RAW_MAX_BYTES = 512 * 1024


def primary_source(db: Session) -> str | None:
    """
    Glowne zrodlo konta: zegarek wybrany w onboardingu, jesli ten dostawca
    jest podpiety; inaczej jedyny podpiety dostawca. None = nie da sie
    rozstrzygnac (brak polaczen) - wtedy przyjmujemy dane od kazdego.
    """
    uid = db.info.get("user_id")
    watch = db.execute(select(User.watch).where(User.id == uid)).scalar_one_or_none()
    linked = set(db.execute(select(ProviderConnection.provider)
                            .where(ProviderConnection.user_id == uid)).scalars())
    if watch in linked:
        return watch
    if len(linked) == 1:
        return linked.pop()
    return None


def _merge(row, values: dict) -> None:
    # puste pole od dostawcy nie kasuje wartosci (np. VO2max nie przychodzi codziennie)
    for k, v in values.items():
        if v is not None:
            setattr(row, k, v)


def save_daily(db: Session, source: str, day: date, values: dict) -> DailyMetrics | DailyMetricsBySource:
    """Zapisuje dzien od dostawcy. Zwraca wiersz rozstrzygniety albo - gdy to nie glowne zrodlo - wiersz dostawcy."""
    values = {k: v for k, v in values.items() if k in METRIC_FIELDS}
    now = utcnow()

    by_source = db.execute(select(DailyMetricsBySource).where(
        DailyMetricsBySource.source == source, DailyMetricsBySource.date == day)).scalar_one_or_none()
    if by_source is None:
        by_source = DailyMetricsBySource(source=source, date=day)
        db.add(by_source)
    _merge(by_source, values)
    by_source.fetched_at = now

    primary = primary_source(db)
    if primary is not None and primary != source:
        return by_source
    row = db.execute(select(DailyMetrics).where(DailyMetrics.date == day)).scalar_one_or_none()
    if row is None:
        row = DailyMetrics(date=day)
        db.add(row)
    _merge(row, values)
    row.source = source
    row.fetched_at = now
    return row


def save_workout(db: Session, source: str, external_id: str | None, values: dict) -> Workout:
    """
    Aktywnosc od dostawcy, idempotentnie po (source, external_id). Dla Garmina
    szukamy tez po dawnym garmin_activity_id - wiersze zapisane przez stare
    instancje API w czasie wdrozenia nie maja jeszcze external_id.
    """
    row = None
    if external_id:
        match = (Workout.source == source) & (Workout.external_id == external_id)
        if source == "garmin":
            match = or_(match, Workout.garmin_activity_id == external_id)
        row = db.execute(select(Workout).where(match)).scalars().first()
    if row is None:
        row = Workout(date=values["date"], type=WorkoutType(values["type"]))
        db.add(row)
    _merge(row, values)
    row.type = WorkoutType(values["type"])
    row.source, row.external_id = source, external_id
    if source == "garmin":
        row.garmin_activity_id = external_id
    return row


def save_raw(db: Session, source: str, kind: str, external_id: str, payload: dict) -> None:
    """Surowe dane dostawcy, zaszyfrowane. Bez zmian w tresci - bez zapisu."""
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    if len(data) > RAW_MAX_BYTES:
        raise HTTPException(413, "Surowe dane dostawcy są za duże")
    uid = db.info.get("user_id")
    d = digest(data)
    row = db.get(RawPayload, (uid, source, kind, external_id))
    if row is not None and row.digest == d:
        return
    if row is None:
        row = RawPayload(user_id=uid, source=source, kind=kind, external_id=external_id)
        db.add(row)
    row.payload_enc = encrypt(data.decode(), aad=raw_aad(uid, source, kind, external_id))
    row.digest = d
    row.received_at = utcnow()
