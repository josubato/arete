"""
Migracja 0006 i przyjmowanie danych od dostawcow - na prawdziwym Postgresie.

Test kasuje i zaklada schemat od zera, wiec dziala tylko na wskazanej,
pustej bazie testowej (nazwa musi zawierac "test"):

    ARETE_DB_TESTS=1 DATABASE_URL=postgresql+psycopg://...arete_test \\
    APP_DB_PASSWORD=... DATA_KEY=... SERVICE_TOKEN=... pytest tests/test_providers_db.py
"""
import json
import os
import uuid
from datetime import date
from urllib.parse import urlencode

import pytest

pytestmark = pytest.mark.skipif(os.getenv("ARETE_DB_TESTS") != "1",
                                reason="test na bazie - ustaw ARETE_DB_TESTS=1 i DATABASE_URL")

if os.getenv("ARETE_DB_TESTS") == "1":
    import anyio
    from alembic import command
    from sqlalchemy import text
    from sqlalchemy.engine import make_url

    from app.config import settings
    from app.crypto import credentials_aad, decrypt, encrypt, new_token, token_hash
    from app.db import SessionLocal, admin_engine, set_context
    from app.main import app
    from app.migrate import _alembic, run as migrate

OWNER = uuid.UUID("11111111-1111-4111-8111-111111111111")
OTHER = uuid.UUID("22222222-2222-4222-8222-222222222222")
DAY = date(2026, 10, 20)


class Response:
    def __init__(self, status_code: int, body: bytes):
        self.status_code, self.text = status_code, body.decode()

    def json(self):
        return json.loads(self.text)


class Client:
    """Minimalny klient ASGI - zapytania prosto do aplikacji, bez sieci i bez dodatkowych pakietow."""

    def __init__(self):
        self.cookies: dict[str, str] = {}

    def request(self, method, path, headers=None, json_body=None, params=None):
        body = json.dumps(json_body).encode() if json_body is not None else b""
        hdrs = {"content-type": "application/json", **(headers or {})}
        if self.cookies:
            hdrs["cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        path, _, query = path.partition("?")
        if params:
            query = urlencode(params)
        scope = {"type": "http", "http_version": "1.1", "method": method, "path": path,
                 "raw_path": path.encode(), "query_string": query.encode(), "root_path": "",
                 "scheme": "http", "server": ("test", 80), "client": ("127.0.0.1", 1),
                 "headers": [(k.lower().encode(), v.encode()) for k, v in hdrs.items()]}
        out = {"status": 0, "body": b""}

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(msg):
            if msg["type"] == "http.response.start":
                out["status"] = msg["status"]
            elif msg["type"] == "http.response.body":
                out["body"] += msg.get("body", b"")

        anyio.run(app, scope, receive, send)
        return Response(out["status"], out["body"])

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, json=None, **kw):
        return self.request("POST", path, json_body=json, **kw)

    def put(self, path, json=None, **kw):
        return self.request("PUT", path, json_body=json, **kw)


def _user(conn, uid, username, watch=None):
    conn.execute(text("""
        INSERT INTO users (id, username, email_enc, email_hash, role, email_verified_at, watch)
        VALUES (:id, :u, :e, :h, 'user', now(), :w)
    """), {"id": uid, "u": username, "e": encrypt(f"{username}@x.pl", aad=f"email:{uid}"),
           "h": f"h-{username}", "w": watch})


@pytest.fixture(scope="module")
def client():
    assert "test" in (make_url(settings.database_url).database or ""), "tylko na bazie testowej"
    with admin_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    # schemat sprzed 0006 z danymi z Garmina
    with admin_engine.connect() as conn:
        command.upgrade(_alembic(conn), "0005")
        conn.commit()
        _user(conn, OWNER, "kuba", watch="garmin")
        _user(conn, OTHER, "ola")
        conn.execute(text("""INSERT INTO garmin_accounts (user_id, tokens_enc, status, mode)
                             VALUES (:u, :t, 'linked', 'full')"""),
                     {"u": OWNER, "t": encrypt('{"oauth": "x"}', aad=f"garmin-tokens:{OWNER}")})
        conn.execute(text("""INSERT INTO workouts (id, user_id, date, type, planned, completed,
                                                   garmin_activity_id, title, visibility)
                             VALUES (:id, :u, :d, 'run', false, true, '9001', 'Bieg', 'followers')"""),
                     {"id": uuid.uuid4(), "u": OWNER, "d": DAY})
        conn.execute(text("""INSERT INTO daily_metrics (user_id, date, hrv_overnight_ms, rhr, sync_status)
                             VALUES (:u, :d, 62, 50, 'ok')"""), {"u": OWNER, "d": DAY})
        conn.commit()
    migrate()      # to samo co przy starcie API: migracja do head i role bazy
    yield Client()


def as_worker(user_id):
    return {"Authorization": f"Bearer {settings.service_token}", "X-Arete-User": str(user_id)}


def q(sql, **params):
    with admin_engine.connect() as conn:
        return conn.execute(text(sql), params).all()


def test_migration_moves_garmin_data(client):
    (mode, enc), = q("SELECT mode, credentials_enc FROM provider_connections WHERE user_id = :u "
                     "AND provider = 'garmin'", u=OWNER)
    assert mode == "full"
    # tokeny przeszly bez przeszyfrowania
    assert decrypt(enc, aad=credentials_aad("garmin", OWNER)) == '{"oauth": "x"}'
    assert q("SELECT source, external_id FROM workouts WHERE user_id = :u", u=OWNER) == [("garmin", "9001")]
    assert q("SELECT source FROM daily_metrics WHERE user_id = :u", u=OWNER) == [("garmin",)]
    (hrv,), = q("SELECT hrv_overnight_ms FROM daily_metrics_by_source WHERE user_id = :u "
                "AND source = 'garmin' AND date = :d", u=OWNER, d=DAY)
    assert float(hrv) == 62


def test_primary_source_goes_to_resolved_day(client):
    r = client.post("/api/metrics", headers=as_worker(OWNER),
                    json={"date": DAY.isoformat(), "source": "garmin", "rhr": 48,
                          "raw": {"stats": {"restingHeartRate": 48}}})
    assert r.status_code == 200, r.text
    assert r.json()["rhr"] == 48 and r.json()["source"] == "garmin"
    assert q("SELECT rhr, hrv_overnight_ms FROM daily_metrics WHERE user_id = :u", u=OWNER)[0][0] == 48
    assert q("SELECT kind, external_id FROM raw_payloads WHERE user_id = :u", u=OWNER) == [
        ("daily", DAY.isoformat())]


def test_other_source_does_not_mix_into_resolved_day(client):
    # Apple (SDNN) przy zegarku Garmin - tylko wiersz dostawcy, dzien rozstrzygniety bez zmian
    r = client.post("/api/metrics", headers=as_worker(OWNER),
                    json={"date": DAY.isoformat(), "source": "apple", "hrv_overnight_ms": 35})
    assert r.status_code == 200, r.text
    (hrv,), = q("SELECT hrv_overnight_ms FROM daily_metrics WHERE user_id = :u", u=OWNER)
    assert float(hrv) == 62
    (apple,), = q("SELECT hrv_overnight_ms FROM daily_metrics_by_source WHERE user_id = :u "
                  "AND source = 'apple'", u=OWNER)
    assert float(apple) == 35


def test_legacy_worker_payload_updates_existing_activity(client):
    # stary worker: tylko garmin_activity_id, bez source/external_id
    r = client.post("/api/workouts", headers=as_worker(OWNER),
                    json={"date": DAY.isoformat(), "type": "run", "garmin_activity_id": "9001",
                          "distance_km": 10.0})
    assert r.status_code == 200, r.text
    rows = q("SELECT source, external_id, distance_km FROM workouts WHERE user_id = :u", u=OWNER)
    assert len(rows) == 1 and rows[0][:2] == ("garmin", "9001") and float(rows[0][2]) == 10.0


def test_activity_without_id_is_rejected(client):
    r = client.post("/api/workouts", headers=as_worker(OWNER),
                    json={"date": DAY.isoformat(), "type": "run", "source": "apple"})
    assert r.status_code == 422


def test_raw_payload_unchanged_is_not_rewritten(client):
    body = {"date": DAY.isoformat(), "type": "run", "source": "garmin", "external_id": "9002",
            "raw": {"activityId": 9002, "distance": 5000}}
    assert client.post("/api/workouts", headers=as_worker(OWNER), json=body).status_code == 200
    (first,), = q("SELECT received_at FROM raw_payloads WHERE external_id = '9002'")
    assert client.post("/api/workouts", headers=as_worker(OWNER), json=body).status_code == 200
    (second,), = q("SELECT received_at FROM raw_payloads WHERE external_id = '9002'")
    assert first == second


def test_browser_session_cannot_ingest(client):
    token = new_token()
    with admin_engine.begin() as conn:
        conn.execute(text("""INSERT INTO sessions (id_hash, user_id, expires_at)
                             VALUES (:h, :u, now() + interval '1 day')"""),
                     {"h": token_hash(token), "u": OWNER})
    client.cookies["arete_session"] = token
    try:
        r = client.post("/api/metrics", json={"date": DAY.isoformat(), "steps": 999999})
        assert r.status_code == 401
        assert client.get("/api/metrics?limit=1").status_code == 200   # odczyt dalej dziala
    finally:
        client.cookies.clear()


def test_rls_hides_other_accounts_provider_data(client):
    db = SessionLocal()
    try:
        set_context(db, user_id=OTHER, scope="")
        for table in ("daily_metrics_by_source", "raw_payloads", "provider_connections"):
            assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0, table
    finally:
        db.close()


def test_worker_lists_connections_and_legacy_alias(client):
    svc = {"Authorization": f"Bearer {settings.service_token}"}
    rows = client.get("/api/internal/connections", params={"provider": "garmin"}, headers=svc).json()
    assert [(r["username"], r["credentials"]) for r in rows] == [("kuba", '{"oauth": "x"}')]
    legacy = client.get("/api/internal/garmin/accounts", headers=svc).json()
    assert legacy[0]["tokens"] == '{"oauth": "x"}'
    r = client.put(f"/api/internal/connections/garmin/{OWNER}", headers=svc,
                   json={"credentials": '{"oauth": "y"}'})
    assert r.status_code == 200
    (enc,), = q("SELECT credentials_enc FROM provider_connections WHERE user_id = :u", u=OWNER)
    assert decrypt(enc, aad=credentials_aad("garmin", OWNER)) == '{"oauth": "y"}'


def test_route_by_source(client):
    r = client.put("/api/workouts/by-source/garmin/9001/route", headers=as_worker(OWNER),
                   json={"points": [[50.0, 19.0], [50.001, 19.001]]})
    assert r.status_code == 200, r.text
    assert client.get("/api/workouts/route-ids", headers=as_worker(OWNER)).json() == ["9001"]


# ---------- porzadki w bibliotece Garmin Connect (0007) ----------

def _browser_as_owner(client):
    token = new_token()
    with admin_engine.begin() as conn:
        conn.execute(text("""INSERT INTO sessions (id_hash, user_id, expires_at)
                             VALUES (:h, :u, now() + interval '1 day')"""),
                     {"h": token_hash(token), "u": OWNER})
    client.cookies["arete_session"] = token


def test_garmin_library_flow(client):
    from app.timeutil import local_today
    future = local_today().isoformat()
    future_id = uuid.uuid4()
    with admin_engine.begin() as conn:
        # dzisiejsza sesja planu juz na zegarku (id 501)
        conn.execute(text("""INSERT INTO workouts (id, user_id, date, type, planned, completed, title,
                                                   pushed_workout_id, pushed_signature, visibility)
                             VALUES (:id, :u, :d, 'strength', true, false, 'Siłownia A', '501', 'sig',
                                     'followers')"""),
                     {"id": future_id, "u": OWNER, "d": future})
    items = [{"id": "500", "name": "01.10 Siłownia A", "created": "2026-09-30T10:00:00"},
             {"id": "501", "name": "Siłownia A"},
             {"id": "502", "name": "Mój trening", "created": "2026-09-30T10:00:00"}]
    r = client.post("/api/garmin/library/items", headers=as_worker(OWNER), json={"items": items})
    assert r.status_code == 200, r.text
    assert r.json()["delete"] == ["500"]          # stary z Arete; wlasny i dzisiejszy zostaja

    _browser_as_owner(client)
    try:
        # przegladarka nie podszyje sie pod workera
        assert client.post("/api/garmin/library/items", json={"items": []}).status_code == 401
        assert client.post("/api/garmin/library/delete", json={"ids": ["999"]}).status_code == 422
        r = client.post("/api/garmin/library/delete", json={"ids": ["501", "502"]})
        assert r.status_code == 200, r.text
        assert r.json()["refresh_requested"]
        assert client.get("/api/sync/status").json()["library_requested"]
        r = client.put("/api/garmin/library/settings", json={"auto_clean": False})
        assert r.json()["auto_clean"] is False
    finally:
        client.cookies.clear()

    r = client.post("/api/garmin/library/items", headers=as_worker(OWNER), json={"items": items})
    assert sorted(r.json()["delete"]) == ["501", "502"]   # bez sprzatania tylko zaznaczone
    r = client.post("/api/garmin/library/report", headers=as_worker(OWNER),
                    json={"deleted": ["501", "502"], "message": "usunięto 2 z 2"})
    assert r.status_code == 200, r.text
    (items_left, delete_ids, requested), = q(
        "SELECT items, delete_ids, refresh_requested_at FROM garmin_library WHERE user_id = :u", u=OWNER)
    assert [i["id"] for i in items_left] == ["500"] and delete_ids == [] and requested is None
    # dzisiejsza sesja usunieta z Garmina pojdzie przy nastepnej wysylce od nowa
    assert q("SELECT pushed_workout_id FROM workouts WHERE id = :id", id=future_id) == [(None,)]


def test_garmin_library_is_private(client):
    db = SessionLocal()
    try:
        set_context(db, user_id=OTHER, scope="")
        assert db.execute(text("SELECT count(*) FROM garmin_library")).scalar() == 0
    finally:
        db.close()


def test_survey_popup_skipped_when_account_has_plan(client):
    from app.timeutil import local_today
    _browser_as_owner(client)
    try:
        assert client.get("/api/auth/me").json()["survey_done"] is True   # sesja planu z testu wyzej
        with admin_engine.begin() as conn:
            conn.execute(text("DELETE FROM workouts WHERE user_id = :u AND planned AND date >= :d"),
                         {"u": OWNER, "d": local_today()})
        assert client.get("/api/auth/me").json()["survey_done"] is False
        r = client.get("/api/plan/weeks")
        assert r.status_code == 200 and r.json()["goal"] is None
    finally:
        client.cookies.clear()
