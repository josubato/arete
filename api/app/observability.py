"""
Metryki dla Prometheusa pod GET /metrics.

Dwie warstwy:
  - ruch HTTP (prometheus-fastapi-instrumentator): liczba zapytan, czasy, kody,
  - stan aplikacji liczony z bazy przy kazdym scrapie: synchronizacja z Garminem,
    wysylka planu na zegarek, pokrycie dni danymi. Worker nie ma wlasnego
    serwera HTTP - raportuje do API (sync_state), wiec tu jest jedno zrodlo prawdy.

Danych zdrowotnych (sen, HRV, waga) tu nie ma - Grafana czyta je wprost z Postgresa.
"""
from datetime import timedelta

from prometheus_client import REGISTRY
from prometheus_client.core import GaugeMetricFamily
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import select

from .db import SessionLocal
from .models import DailyMetrics, SyncState
from .services.coverage import day_state
from .timeutil import local_today, utcnow

COVERAGE_DAYS = 30


def _age(ts) -> float:
    return (utcnow() - ts).total_seconds() if ts else float("nan")


class AreteCollector:
    """Gauge'e liczone na zadanie - zawsze aktualne, bez osobnego procesu."""

    def collect(self):
        db = SessionLocal()
        try:
            s = db.get(SyncState, 1)
            today = local_today()
            start = today - timedelta(days=COVERAGE_DAYS - 1)
            rows = {m.date: m for m in db.execute(
                select(DailyMetrics).where(DailyMetrics.date >= start)
            ).scalars().all()}
        finally:
            db.close()

        last_run = GaugeMetricFamily("arete_sync_last_run_age_seconds",
                                     "Sekundy od zakonczenia ostatniej synchronizacji")
        last_ok = GaugeMetricFamily("arete_sync_last_ok_age_seconds",
                                    "Sekundy od ostatniej udanej synchronizacji")
        status = GaugeMetricFamily("arete_sync_last_status",
                                   "Wynik ostatniej synchronizacji (1 = ten status)",
                                   labels=["status"])
        running = GaugeMetricFamily("arete_sync_running", "1 gdy synchronizacja trwa")
        pending = GaugeMetricFamily("arete_sync_request_pending",
                                    "1 gdy zgloszenie z przegladarki czeka na demona")
        push_age = GaugeMetricFamily("arete_push_last_age_seconds",
                                     "Sekundy od ostatniej wysylki planu na zegarek")
        push_status = GaugeMetricFamily("arete_push_last_status",
                                        "Wynik ostatniej wysylki planu (1 = ten status)",
                                        labels=["status"])
        coverage = GaugeMetricFamily("arete_metrics_days",
                                     f"Dni z ostatnich {COVERAGE_DAYS} wg stanu danych",
                                     labels=["state"])

        if s:
            last_run.add_metric([], _age(s.last_run_at))
            last_ok.add_metric([], _age(s.last_ok_at))
            for st in ("ok", "partial", "failed"):
                status.add_metric([st], 1.0 if s.last_status == st else 0.0)
            running.add_metric([], 1.0 if s.running_since and
                               _age(s.running_since) < 3600 else 0.0)
            pending.add_metric([], 1.0 if s.requested_at else 0.0)
            push_age.add_metric([], _age(s.last_push_at))
            for st in ("ok", "failed"):
                push_status.add_metric([st], 1.0 if s.last_push_status == st else 0.0)

        counts = {k: 0 for k in ("full", "partial", "stale", "none")}
        d = start
        while d <= today:
            counts[day_state(d, rows.get(d))] += 1
            d += timedelta(days=1)
        for k, v in counts.items():
            coverage.add_metric([k], v)

        yield from (last_run, last_ok, status, running, pending,
                    push_age, push_status, coverage)


_registered = False


def setup(app) -> None:
    global _registered
    Instrumentator(
        excluded_handlers=["/metrics", "/api/health"],
        should_group_status_codes=False,
    ).instrument(app).expose(app, include_in_schema=False)
    # --reload w dev importuje modul ponownie - nie rejestrujemy kolektora dwa razy
    if not _registered:
        REGISTRY.register(AreteCollector())
        _registered = True
