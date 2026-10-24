"""
Generator dashboardow Grafany dla Arete -> monitoring/grafana/dashboards/*.json.

Dashboardy trzymamy jako kod: zmiana panelu = zmiana tutaj i ponowne
uruchomienie (`python monitoring/grafana/build_dashboards.py`). Grafana wczytuje
JSON-y z provisioningu przy starcie i co ok. 10 s.

  - arete-system.json  - zdrowie aplikacji (Prometheus): API, baza, synchronizacja, alerty,
  - arete-zdrowie.json - zdrowie Kuby (Postgres): sen, HRV, tetno, kroki, waga, kilometry.
"""
import json
from pathlib import Path

OUT = Path(__file__).parent / "dashboards"
PROM = {"type": "prometheus", "uid": "prometheus"}
PG = {"type": "grafana-postgresql-datasource", "uid": "arete-db"}


class Grid:
    """Ukladanie paneli rzedami po 24 kolumny."""

    def __init__(self):
        self.x = self.y = self.row_h = 0

    def place(self, w: int, h: int) -> dict:
        if self.x + w > 24:
            self.x, self.y, self.row_h = 0, self.y + self.row_h, 0
        pos = {"x": self.x, "y": self.y, "w": w, "h": h}
        self.x += w
        self.row_h = max(self.row_h, h)
        return pos


def prom(expr: str, legend: str = "", instant: bool = False) -> dict:
    return {"datasource": PROM, "expr": expr, "legendFormat": legend, "refId": "A",
            "instant": instant, "range": not instant}


def sql(query: str, fmt: str = "time_series", ref: str = "A") -> dict:
    return {"datasource": PG, "rawSql": query, "format": fmt, "refId": ref,
            "editorMode": "code", "rawQuery": True}


def panel(grid: Grid, kind: str, title: str, targets: list, w: int = 8, h: int = 8,
          ds: dict = PROM, unit: str | None = None, desc: str = "", **extra) -> dict:
    p = {"type": kind, "title": title, "description": desc, "datasource": ds,
         "gridPos": grid.place(w, h), "targets": targets,
         "fieldConfig": {"defaults": {}, "overrides": []}, "options": {}}
    if unit:
        p["fieldConfig"]["defaults"]["unit"] = unit
    for k, v in extra.items():
        if k == "defaults":
            p["fieldConfig"]["defaults"].update(v)
        elif k == "options":
            p["options"].update(v)
        else:
            p[k] = v
    return p


def thresholds(*steps) -> dict:
    return {"thresholds": {"mode": "absolute", "steps": [
        {"color": c, "value": v} for v, c in steps]}}


def dashboard(uid: str, title: str, panels: list, time_from: str, tags: list) -> dict:
    for i, p in enumerate(panels, 1):
        p["id"] = i
    return {"uid": uid, "title": title, "tags": tags, "timezone": "browser",
            "schemaVersion": 39, "version": 1, "editable": True, "refresh": "1m",
            "time": {"from": time_from, "to": "now"}, "panels": panels,
            "templating": {"list": []}, "annotations": {"list": []}}


def system() -> dict:
    g = Grid()
    up_map = {"mappings": [{"type": "value", "options": {
        "0": {"text": "DOWN", "color": "red"}, "1": {"text": "UP", "color": "green"}}}]}
    ok_map = {"mappings": [{"type": "value", "options": {
        "0": {"text": "błąd", "color": "red"}, "1": {"text": "OK", "color": "green"}}}]}
    stat_opts = {"colorMode": "background", "graphMode": "none", "textMode": "value",
                 "reduceOptions": {"calcs": ["lastNotNull"]}}
    panels = [
        panel(g, "stat", "API", [prom('up{job="arete-api"}', instant=True)], w=4, h=4,
              defaults=up_map, options=stat_opts),
        panel(g, "stat", "Baza", [prom("pg_up", instant=True)], w=4, h=4,
              defaults=up_map, options=stat_opts),
        panel(g, "stat", "Ostatnia synchronizacja", [prom(
            'sum(arete_sync_last_status{status="ok"})', instant=True)], w=4, h=4,
              defaults=ok_map, options=stat_opts),
        panel(g, "stat", "Od udanej synchronizacji",
              [prom("arete_sync_last_ok_age_seconds", instant=True)], w=4, h=4, unit="s",
              defaults=thresholds((None, "green"), (13 * 3600, "orange"), (26 * 3600, "red")),
              options={**stat_opts, "colorMode": "value"},
              desc="Harmonogram: 7:30 i 21:30. Po 13 h alert GarminSyncStale."),
        panel(g, "stat", "Od wysyłki na zegarek",
              [prom("arete_push_last_age_seconds", instant=True)], w=4, h=4, unit="s",
              options={**stat_opts, "colorMode": "none"}),
        panel(g, "stat", "Aktywne alerty", [prom('count(ALERTS{alertstate="firing"}) or vector(0)',
                                                 instant=True)], w=4, h=4,
              defaults=thresholds((None, "green"), (1, "red")), options=stat_opts),

        panel(g, "bargauge", "Dane z ostatnich 30 dni",
              [prom("arete_metrics_days", "{{state}}", instant=True)], w=8, h=7,
              desc="full = komplet; stale = pobrany przed końcem dnia; none = brak.",
              options={"orientation": "horizontal", "displayMode": "basic",
                       "reduceOptions": {"calcs": ["lastNotNull"]}},
              defaults={"max": 30, **thresholds((None, "blue"))}),
        panel(g, "table", "Alerty (Prometheus)",
              [prom('ALERTS{alertstate="firing"}', instant=True)], w=16, h=7,
              options={"showHeader": True},
              transformations=[{"id": "labelsToFields", "options": {}},
                               {"id": "organize", "options": {"excludeByName": {
                                   "Time": True, "Value": True, "__name__": True,
                                   "alertstate": True}}}]),

        panel(g, "timeseries", "Zapytania do API / s",
              [prom('sum by (handler) (rate(http_requests_total{job="arete-api"}[5m]))',
                    "{{handler}}")], w=12, h=8, unit="reqps"),
        panel(g, "timeseries", "Czas odpowiedzi API (p95)",
              [prom('histogram_quantile(0.95, sum by (le, handler) '
                    '(rate(http_request_duration_seconds_bucket{job="arete-api"}[5m])))',
                    "{{handler}}")], w=12, h=8, unit="s"),
        panel(g, "timeseries", "Błędy API (4xx / 5xx)",
              [prom('sum by (status) (rate(http_requests_total{job="arete-api", '
                    'status=~"[45].."}[5m]))', "{{status}}")], w=12, h=8, unit="reqps"),
        panel(g, "timeseries", "Synchronizacja trwa / zgłoszenie czeka",
              [prom("arete_sync_running", "trwa"), prom("arete_sync_request_pending", "czeka")],
              w=12, h=8, defaults={"custom": {"drawStyle": "line", "lineInterpolation": "stepAfter",
                                              "fillOpacity": 20}}),
        panel(g, "timeseries", "Połączenia z bazą",
              [prom('pg_stat_database_numbackends{datname="arete"}', "połączenia")], w=12, h=7),
        panel(g, "timeseries", "Rozmiar bazy",
              [prom('pg_database_size_bytes{datname="arete"}', "arete")], w=12, h=7,
              unit="bytes"),
    ]
    # w targetach z dwoma zapytaniami refId musi byc rozny
    panels[-3]["targets"][1]["refId"] = "B"
    return dashboard("arete-system", "Arete — system", panels, "now-24h", ["arete", "system"])


def health() -> dict:
    g = Grid()
    day = "date::timestamp"
    where = f"WHERE $__timeFilter({day})"

    def series(title, col, unit=None, w=12, avg7=False, bars=False, desc=""):
        q = f"SELECT {day} AS time, {col} AS \"{title}\""
        if avg7:
            q += (f", avg({col}) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)"
                  " AS \"średnia 7 dni\"")
        q += f" FROM daily_metrics {where} AND {col} IS NOT NULL ORDER BY 1"
        style = {"drawStyle": "bars", "fillOpacity": 60} if bars else \
            {"drawStyle": "line", "lineWidth": 2, "pointSize": 4, "showPoints": "always",
             "spanNulls": True}
        return panel(g, "timeseries", title, [sql(q)], w=w, h=8, ds=PG, unit=unit, desc=desc,
                     defaults={"custom": style})

    return dashboard("arete-zdrowie", "Arete — zdrowie i forma", [
        panel(g, "stat", "Waga (ostatnia)", [sql(
            "SELECT weight_kg AS \"kg\" FROM daily_metrics WHERE weight_kg IS NOT NULL "
            "ORDER BY date DESC LIMIT 1", "table")], w=6, h=4, ds=PG, unit="kg",
            options={"graphMode": "none"}),
        panel(g, "stat", "HRV (ostatnia noc)", [sql(
            "SELECT hrv_overnight_ms AS \"ms\" FROM daily_metrics WHERE hrv_overnight_ms "
            "IS NOT NULL ORDER BY date DESC LIMIT 1", "table")], w=6, h=4, ds=PG, unit="ms",
            options={"graphMode": "none"}),
        panel(g, "stat", "Sen — średnia 7 dni", [sql(
            "SELECT avg(sleep_hours) AS \"h\" FROM (SELECT sleep_hours FROM daily_metrics "
            "WHERE sleep_hours IS NOT NULL ORDER BY date DESC LIMIT 7) s", "table")],
              w=6, h=4, ds=PG, unit="h",
              defaults={"decimals": 1, **thresholds((None, "red"), (6, "orange"), (7, "green"))},
              options={"graphMode": "none", "colorMode": "value"}),
        panel(g, "stat", "Bieg — ten tydzień", [sql(
            "SELECT coalesce(sum(distance_km), 0) AS \"km\" FROM workouts WHERE type = 'run' "
            "AND planned = false AND date >= date_trunc('week', now())::date", "table")],
              w=6, h=4, ds=PG, unit="lengthkm", options={"graphMode": "none"}),

        series("Sen", "sleep_hours", "h", avg7=True,
               desc="Cel ≥ 7 h — największy hamulec regeneracji."),
        series("HRV nocne", "hrv_overnight_ms", "ms", avg7=True,
               desc="Spadek > 25% względem średniej to red flag w silniku Arete."),
        series("Tętno spoczynkowe", "rhr", "none", avg7=True),
        series("Body Battery rano", "body_battery_morning", "percent"),
        series("Kroki", "steps", "none", bars=True),
        series("Kalorie spalone", "calories_burned_total", "kcal", bars=True),
        series("Waga", "weight_kg", "kg", avg7=True, w=24,
               desc="Oceniamy średnią 7-dniową, nie pojedynczy pomiar. Cel ~80 kg do 04.2027."),
        panel(g, "timeseries", "Kilometry biegu tygodniowo", [sql(
            "SELECT date_trunc('week', date)::timestamp AS time, sum(distance_km) AS \"km\" "
            "FROM workouts WHERE type = 'run' AND planned = false "
            "AND $__timeFilter(date::timestamp) GROUP BY 1 ORDER BY 1")], w=12, h=8, ds=PG,
              unit="lengthkm", defaults={"custom": {"drawStyle": "bars", "fillOpacity": 60}}),
        panel(g, "timeseries", "Treningi tygodniowo wg rodzaju", [sql(
            "SELECT date_trunc('week', date)::timestamp AS time, type::text AS metric, "
            "count(*) AS value FROM workouts WHERE planned = false "
            "AND $__timeFilter(date::timestamp) GROUP BY 1, 2 ORDER BY 1")], w=12, h=8, ds=PG,
              defaults={"custom": {"drawStyle": "bars", "fillOpacity": 60,
                                   "stacking": {"mode": "normal"}}}),
    ], "now-90d", ["arete", "zdrowie"])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, d in (("arete-system", system()), ("arete-zdrowie", health())):
        (OUT / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
        print(f"zapisano {name}.json ({len(d['panels'])} paneli)")
