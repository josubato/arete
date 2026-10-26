"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiUrl } from "@/lib/api";
import { useSession } from "./session";
import { C } from "./ui";

const API = apiUrl();

type Status = {
  last_run_at: string | null;
  last_ok_at: string | null;
  last_status: string | null;
  last_message: string | null;
  age_minutes: number | null;
  requested: boolean;
  requested_at: string | null;
  requested_from: string | null;
  requested_to: string | null;
  running: boolean;
  run_from: string | null;
  run_to: string | null;
  garmin_linked: boolean;
};

type Gaps = { from: string | null; to: string; days: string[]; count: number };
type Day = { date: string; metrics: "full" | "partial" | "stale" | "none"; activities: number };
type Coverage = { from: string; to: string; days: Day[];
                  summary: { full: number; partial: number; stale: number; none: number } };

// zdarzenie po kazdym zakonczonym przebiegu synchronizacji - strony
// nasluchuja go i pobieraja swieze dane bez przeladowania
export const SYNCED_EVENT = "arete:synced";

export function useOnSynced(cb: () => void) {
  const ref = useRef(cb);
  ref.current = cb;
  useEffect(() => {
    const h = () => ref.current();
    window.addEventListener(SYNCED_EVENT, h);
    return () => window.removeEventListener(SYNCED_EVENT, h);
  }, []);
}

const COVERAGE_DAYS = 120;
const DEMON_TIMEOUT_MIN = 3;   // po tylu minutach bez reakcji pokazujemy podpowiedz

const isoLocal = (d: Date) => d.toLocaleDateString("sv-SE");
const daysAgo = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return isoLocal(d); };
const short = (d: string) => `${d.slice(8, 10)}.${d.slice(5, 7)}`;

/** "dziś, 14:32" / "wczoraj, 21:30" / "24.10, 21:30" - kiedy ostatnio pobrano dane */
function when(iso: string | null): string {
  if (!iso) return "jeszcze nigdy";
  const d = new Date(iso);
  if (Date.now() - d.getTime() < 2 * 60000) return "przed chwilą";
  const time = d.toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" });
  const day = isoLocal(d);
  if (day === daysAgo(0)) return `dziś, ${time}`;
  if (day === daysAgo(1)) return `wczoraj, ${time}`;
  return `${short(day)}, ${time}`;
}

const CELL: Record<Day["metrics"], string> = {
  full: C.go, partial: C.accent, stale: C.sky, none: C.line,
};
const CELL_PL: Record<Day["metrics"], string> = {
  full: "pełne metryki", partial: "niepełne metryki",
  stale: "pobrany przed końcem dnia — do odświeżenia", none: "brak metryk",
};

/*
  Pasek stanu synchronizacji z rozwijanym panelem.

  Przyciski nie pobieraja danych same - zostawiaja w API zgloszenie (z zakresem
  dni), ktore demon synchronizacji (kontener worker) podejmuje w ciagu minuty.
  Dzieki temu haslo do Garmina nigdy nie przechodzi przez przegladarke ani API.
*/
export function SyncStatus() {
  // log demona, polecenia dockera i surowe bledy - tylko administrator
  const admin = useSession().me?.role === "owner";
  const [s, setS] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [cov, setCov] = useState<Coverage | null>(null);
  const [from, setFrom] = useState(daysAgo(6));
  const [to, setTo] = useState(isoLocal(new Date()));
  const [onlyMissing, setOnlyMissing] = useState(true);
  const [logText, setLogText] = useState("");
  const [showLog, setShowLog] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [gaps, setGaps] = useState<Gaps | null>(null);
  const logRef = useRef<HTMLPreElement>(null);

  const active = !!s && (s.running || s.requested || busy);

  const load = useCallback(() =>
    fetch(`${API}/api/sync/status`).then((r) => r.json()).then(setS).catch(() => {}), []);
  const loadCoverage = useCallback(() =>
    fetch(`${API}/api/sync/coverage?days=${COVERAGE_DAYS}`).then((r) => r.json())
      .then(setCov).catch(() => {}), []);
  const loadGaps = useCallback(() =>
    fetch(`${API}/api/sync/gaps`).then((r) => r.json()).then(setGaps).catch(() => {}), []);
  const loadLog = useCallback(() => !admin ? Promise.resolve() :
    fetch(`${API}/api/sync/log`).then((r) => r.json())
      .then((j) => setLogText(j.log || "")).catch(() => {}), [admin]);

  // w trakcie synchronizacji odswiezamy czesto, poza nia rzadko
  useEffect(() => {
    load();
    const t = setInterval(load, active ? 3000 : 20000);
    return () => clearInterval(t);
  }, [load, active]);

  useEffect(() => { if (open) loadCoverage(); }, [open, loadCoverage]);
  useEffect(() => { loadGaps(); }, [loadGaps]);

  useEffect(() => {
    if (!showLog) return;
    loadLog();
    if (!active) return;
    const t = setInterval(loadLog, 3000);
    return () => clearInterval(t);
  }, [showLog, active, loadLog]);

  // po zakonczeniu przebiegu odswiez mape dni i daj znac stronie. Koniec
  // poznajemy po zmianie last_run_at, nie po "trwa" -> "nie trwa": krotki
  // przebieg z harmonogramu potrafi zmiescic sie miedzy dwoma odpytaniami.
  const lastRun = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (!s) return;
    const prev = lastRun.current;
    lastRun.current = s.last_run_at;
    if (prev === undefined || prev === s.last_run_at) return;
    loadCoverage(); loadLog(); loadGaps();
    window.dispatchEvent(new Event(SYNCED_EVENT));
  }, [s, loadCoverage, loadLog, loadGaps]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logText]);

  const request = async (range?: { from: string; to: string; onlyMissing: boolean;
                                    skipPartial?: boolean }) => {
    setBusy(true);
    setErr(null);
    try {
      const q = range
        ? `?date_from=${range.from}&date_to=${range.to}&only_missing=${range.onlyMissing}`
          + `&skip_partial=${!!range.skipPartial}`
        : "";
      const r = await fetch(`${API}/api/sync/request${q}`, { method: "POST" });
      if (!r.ok) setErr((await r.json()).detail ?? r.statusText);
      await load();
      if (range) setShowLog(true);
    } catch (e) {
      setErr(String(e));
    }
    setBusy(false);
  };

  // jedno klikniecie: wszystkie dni bez danych od poczatku historii w bazie
  const fillGaps = () => {
    if (!gaps || gaps.count === 0) return;
    const first = gaps.days[0], last = gaps.days[gaps.days.length - 1];
    const min = Math.max(1, Math.round(gaps.count * 4 / 60));
    if (!confirm(`Pobrać ${gaps.count} dni do uzupełnienia (${short(first)}–${short(last)})? Potrwa ok. ${min} min.`)) return;
    setOpen(true);
    request({ from: first, to: gaps.to, onlyMissing: true, skipPartial: true });
  };

  if (!s) return null;

  if (!s.garmin_linked) {
    return (
      <div className="mb-6 bg-card border border-line rounded-lg px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <span className="text-sm text-muted">Arete nie pobiera jeszcze Twoich danych - podepnij Garmina.</span>
        <Link href="/ustawienia#garmin" className="text-xs px-3 py-1 rounded border"
              style={{ borderColor: C.accent, color: C.accent }}>Podepnij Garmina →</Link>
      </div>
    );
  }

  const failed = s.last_status === "failed";
  // ostatnie pobranie: takze czesciowe (np. jeden dzien bez snu) - liczy sie,
  // kiedy dane faktycznie splynely; nieudane - wtedy ostatnie udane
  const lastFetch = failed ? s.last_ok_at : s.last_run_at ?? s.last_ok_at;
  const fetchAgeMin = lastFetch ? (Date.now() - new Date(lastFetch).getTime()) / 60000 : null;
  const stale = fetchAgeMin !== null && fetchAgeMin > 60 * 20;
  const dot = active ? C.accent : failed ? C.halt : stale ? C.accent : C.go;

  // zgloszenie wisi, a demon go nie podjal - prawie na pewno nie dziala
  const waitingMin = s.requested && !s.running && s.requested_at
    ? (Date.now() - new Date(s.requested_at).getTime()) / 60000 : 0;
  const demonSilent = waitingMin > DEMON_TIMEOUT_MIN;

  const rangeDays = Math.round((new Date(to).getTime() - new Date(from).getTime()) / 86400000) + 1;
  const inRange = cov?.days.filter((d) => d.date >= from && d.date <= to) ?? [];
  const toFetch = onlyMissing ? inRange.filter((d) => d.metrics !== "full").length : rangeDays;

  return (
    <div className="mb-6 bg-card border border-line rounded-lg">
      <div className="flex items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className={`w-2 h-2 rounded-full shrink-0 ${active ? "animate-pulse" : ""}`}
                style={{ background: demonSilent ? C.halt : dot }} />
          <span className="text-sm text-muted truncate">
            {s.running
              ? <>Synchronizacja w toku{s.run_from && ` (${short(s.run_from)}–${short(s.run_to ?? s.run_from)})`}…</>
              : s.requested
                ? demonSilent
                  ? admin ? "Zgłoszenie czeka — demon synchronizacji nie odpowiada" : "Synchronizacja chwilowo nie odpowiada"
                  : admin ? "Czeka na demona synchronizacji…" : "W kolejce do pobrania…"
                : <>Dane zaktualizowane <span className="text-ink">{when(lastFetch)}</span>
                    {s.last_status === "partial" && <span> (część danych)</span>}</>}
          </span>
          {failed && !active && s.last_message && (
            <span className="text-xs truncate hidden sm:inline" style={{ color: C.halt }}>
              {admin ? s.last_message.slice(0, 60) : s.last_message}
            </span>
          )}
        </div>

        <div className="flex gap-2 shrink-0">
          {gaps && gaps.count > 0 && (
            <button onClick={fillGaps} disabled={active}
              title={`Dni bez danych albo pobrane przed końcem dnia: ${gaps.days.slice(0, 8).join(", ")}${gaps.count > 8 ? "…" : ""}`}
              className="text-xs px-3 py-1 rounded border transition-colors disabled:opacity-40"
              style={{ borderColor: C.accent, color: C.accent }}>
              Uzupełnij luki ({gaps.count})
            </button>
          )}
          <button onClick={() => setOpen((v) => !v)} aria-expanded={open}
            className="text-xs px-3 py-1 rounded border transition-colors hover:text-ink"
            style={{ borderColor: open ? C.accent : C.line, color: open ? C.accent : C.muted }}>
            {open ? "Zwiń" : admin ? "Zakres i log" : "Zakres dni"}
          </button>
          <button onClick={() => request()} disabled={active}
            className="text-xs px-3 py-1 rounded border transition-colors disabled:opacity-40 hover:text-ink"
            style={{ borderColor: C.line, color: active ? C.accent : C.muted }}>
            {active ? "…" : "Odśwież"}
          </button>
        </div>
      </div>

      {demonSilent && !admin && (
        <p className="px-4 pb-3 text-xs text-muted">
          Po naszej stronie coś się zacięło - już o tym wiemy. Dane pobiorą się same, gdy wszystko wróci do normy.
        </p>
      )}
      {demonSilent && admin && (
        <p className="px-4 pb-3 text-xs" style={{ color: C.halt }}>
          Zgłoszenie z {new Date(s.requested_at!).toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" })} nie
          zostało podjęte. Sprawdź, czy działa kontener: <code className="text-ink">docker compose ps worker</code>,
          logi: <code className="text-ink">docker compose logs -f worker</code>.
        </p>
      )}

      {open && (
        <div className="border-t border-line px-4 py-4 space-y-5">
          {/* mapa pokrycia */}
          <div>
            <div className="flex items-baseline justify-between gap-3 mb-2">
              <p className="text-sm">Dane w bazie — ostatnie {COVERAGE_DAYS} dni</p>
              {cov && (
                <p className="text-xs text-muted">
                  <span style={{ color: C.go }}>{cov.summary.full} pełnych</span>
                  {" · "}<span style={{ color: C.accent }}>{cov.summary.partial} niepełnych</span>
                  {cov.summary.stale > 0 && <>
                    {" · "}<span style={{ color: C.sky }}>{cov.summary.stale} do odświeżenia</span></>}
                  {" · "}{cov.summary.none} pustych
                </p>
              )}
            </div>
            {cov ? (
              <div className="flex flex-wrap gap-[3px]">
                {cov.days.map((d) => {
                  const sel = d.date >= from && d.date <= to;
                  return (
                    <button key={d.date}
                      title={`${d.date}: ${CELL_PL[d.metrics]}, aktywności: ${d.activities}`}
                      onClick={() => {
                        // pierwszy klik wybiera jeden dzien, klik w pozniejszy dzien
                        // rozciaga zakres do niego; kazdy kolejny zaczyna od nowa
                        if (from === to && d.date > from) setTo(d.date);
                        else { setFrom(d.date); setTo(d.date); }
                      }}
                      className="w-3.5 h-3.5 rounded-[3px] relative"
                      style={{ background: CELL[d.metrics],
                               outline: sel ? `1.5px solid ${C.ink}` : "none", outlineOffset: 1 }}>
                      {d.activities > 0 && (
                        <span className="absolute inset-0 m-auto w-1 h-1 rounded-full"
                              style={{ background: C.paper }} />
                      )}
                    </button>
                  );
                })}
              </div>
            ) : <p className="text-xs text-muted">Wczytuję…</p>}
            <p className="text-[11px] text-muted mt-2">
              Zielony: sen, HRV, tętno spoczynkowe i kroki. Żółty: część danych (np. noc bez
              zegarka). Niebieski: dzień pobrany przed swoim końcem (np. rano) — kroki i kalorie
              są niepełne, więc pobierze się jeszcze raz. Kropka: zapisany trening. Kliknij dzień, żeby zacząć zakres; kliknij późniejszy,
              żeby go zakończyć.
            </p>
          </div>

          {/* wybor zakresu */}
          <div className="flex flex-wrap items-end gap-3">
            <label className="text-xs text-muted">Od
              <input type="date" value={from} max={to}
                     onChange={(e) => setFrom(e.target.value)}
                     className="block mt-1 bg-paper border border-line rounded px-2 py-1.5 text-sm text-ink focus:outline-none focus:border-accent" />
            </label>
            <label className="text-xs text-muted">Do
              <input type="date" value={to} min={from} max={isoLocal(new Date())}
                     onChange={(e) => setTo(e.target.value)}
                     className="block mt-1 bg-paper border border-line rounded px-2 py-1.5 text-sm text-ink focus:outline-none focus:border-accent" />
            </label>
            <div className="flex gap-1">
              {[7, 30, 90].map((n) => (
                <button key={n} onClick={() => { setFrom(daysAgo(n - 1)); setTo(isoLocal(new Date())); }}
                  className="text-xs px-2 py-1.5 rounded border border-line text-muted hover:text-ink">
                  {n} dni
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm pb-1.5 cursor-pointer">
              <input type="checkbox" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)}
                     className="accent-[rgb(var(--accent))]" />
              tylko brakujące i niepełne dni
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button disabled={active || toFetch === 0 && onlyMissing && !!cov}
              onClick={() => request({ from, to, onlyMissing })}
              className="px-4 py-2 rounded text-sm font-medium disabled:opacity-40"
              style={{ background: C.accent, color: C.paper }}>
              Pobierz z Garmina
            </button>
            <span className="text-xs text-muted">
              {rangeDays} dni w zakresie
              {onlyMissing && cov && <> · metryki do pobrania: <b className="text-ink">{toFetch}</b></>}
              {" · "}ok. {Math.max(1, Math.round((onlyMissing && cov ? toFetch : rangeDays) * 4 / 60))} min
            </span>
            {err && <span className="text-xs" style={{ color: C.halt }}>{err}</span>}
          </div>

          {/* log - tylko administrator */}
          {admin && <div>
            <button onClick={() => setShowLog((v) => !v)}
              className="text-xs text-muted hover:text-ink">
              {showLog ? "▾ Ukryj log" : "▸ Pokaż log"} {s.running ? "(na żywo)" : "ostatniej synchronizacji"}
            </button>
            {showLog && (
              <pre ref={logRef}
                className="mt-2 max-h-72 overflow-auto bg-paper border border-line rounded p-3 text-[11px] leading-relaxed text-muted whitespace-pre-wrap">
                {logText || "Brak logu — synchronizacja jeszcze się nie odbyła albo demon nie działa."}
              </pre>
            )}
          </div>}
        </div>
      )}
    </div>
  );
}
