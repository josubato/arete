"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { C, Footer, HelpTip, alpha } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

/*
  Kalendarz w dwoch widokach:
    - Tydzien: planer dnia z godzinami. Wlasne bloki (nazwa, od-do, kolor),
      klonowanie na kolejne dni, nad siatka treningi z planu, wykonane
      aktywnosci i sen z Garmina.
    - Miesiace: mapa dni wstecz i w przod (treningi / sen / HRV).
  Link .ics dodaje wszystko (bloki + treningi) do kalendarza w telefonie.
*/

type Act = { type: string; title: string | null; distance_km: number | null; duration_min: number | null;
             avg_hr: number | null; completed: boolean; planned: boolean; custom?: boolean; on_watch?: boolean };
type Day = { date: string; sleep_hours: number | null; sleep_score: number | null; hrv: number | null;
             rhr: number | null; body_battery: number | null; weight_kg: number | null; steps: number | null;
             shift: string | null; activities: Act[]; planned: Act[] };
type Block = { id: string; date: string; start_min: number; end_min: number; title: string; color: string;
               series_id: string | null };
type Draft = Omit<Block, "id" | "series_id"> & { id?: string; series_id?: string | null };

const BLOCK_COLORS: [string, string][] = [["accent", "Pomarańczowy"], ["go", "Zielony"], ["sky", "Niebieski"],
  ["ink", "Grafitowy"], ["halt", "Czerwony"], ["muted", "Szary"]];
const colorOf = (c: string) => (C as Record<string, string>)[c] ?? C.accent;

const TYPE_PL: Record<string, string> = { run: "Bieg", strength: "Siłownia", mobility: "Mobility", other: "Trening" };
const TYPE_COLOR: Record<string, string> = { run: C.go, strength: C.accent, mobility: C.sky, other: C.muted };
const MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień",
  "październik", "listopad", "grudzień"];
const DOW = ["pn", "wt", "śr", "cz", "pt", "so", "nd"];
const DOW_LONG = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"];

const START_H = 5, END_H = 24, HOUR_PX = 44;
const HISTORY_DAYS = 365, AHEAD_DAYS = 120;

const iso = (d: Date) => d.toLocaleDateString("sv-SE");
const parse = (s: string) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (s: string, n: number) => { const d = parse(s); d.setDate(d.getDate() + n); return iso(d); };
const monday = (s: string) => addDays(s, -((parse(s).getDay() + 6) % 7));
const dow = (s: string) => (parse(s).getDay() + 6) % 7;
const hm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const toMin = (t: string) => { const [h, m] = t.split(":").map(Number); return h * 60 + (m || 0); };
const copies = (n: number) => n === 1 ? "kopię"
  : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? "kopie" : "kopii";
const short = (s: string) => `${Number(s.slice(8))}.${Number(s.slice(5, 7))}`;

/** Nachodzace bloki obok siebie: tor (lane) i liczba torow w grupie. */
function layout(blocks: Block[]) {
  const sorted = [...blocks].sort((a, b) => a.start_min - b.start_min || b.end_min - a.end_min);
  const out: { b: Block; lane: number; lanes: number }[] = [];
  let group: typeof out = [];
  let groupEnd = -1;
  const flush = () => { const n = Math.max(...group.map((g) => g.lane)) + 1; group.forEach((g) => (g.lanes = n)); };
  for (const b of sorted) {
    if (b.start_min >= groupEnd && group.length) { flush(); group = []; }
    const ends: number[] = [];
    group.forEach((g) => { ends[g.lane] = Math.max(ends[g.lane] ?? 0, g.b.end_min); });
    let lane = ends.findIndex((e) => e <= b.start_min);
    if (lane < 0) lane = ends.length;
    const item = { b, lane, lanes: 1 };
    group.push(item);
    out.push(item);
    groupEnd = Math.max(groupEnd, b.end_min);
  }
  if (group.length) flush();
  return out;
}

export default function Kalendarz() {
  const today = iso(new Date());
  const [view, setView] = useState<"week" | "months">("week");
  const [weekStart, setWeekStart] = useState(monday(today));
  const [mobileDay, setMobileDay] = useState(today);
  const [days, setDays] = useState<Map<string, Day> | null>(null);
  const [blocks, setBlocks] = useState<Block[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [feedOpen, setFeedOpen] = useState(false);

  useEffect(() => {
    api<Day[]>(`/api/calendar?days=${HISTORY_DAYS}&ahead=${AHEAD_DAYS}`)
      .then((rows) => setDays(new Map(rows.map((d) => [d.date, d]))))
      .catch((e) => setErr((e as ApiError).message));
  }, []);

  const weekDays = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart, i)), [weekStart]);
  const loadBlocks = useCallback(() => {
    api<Block[]>(`/api/blocks?date_from=${weekStart}&date_to=${addDays(weekStart, 6)}`)
      .then(setBlocks).catch((e) => setErr((e as ApiError).message));
  }, [weekStart]);
  useEffect(loadBlocks, [loadBlocks]);

  const goWeek = (n: number) => {
    const ws = addDays(weekStart, n * 7);
    setWeekStart(ws);
    setMobileDay(addDays(ws, dow(mobileDay)));
  };
  const openDay = (date: string) => { setWeekStart(monday(date)); setMobileDay(date); setView("week"); };

  return (
    <main className="max-w-6xl mx-auto px-4 sm:px-6 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="label">Treningi, sen i Twój dzień</p>
          <h1 className="display-xl text-[56px] sm:text-[80px] mt-1">Kalendarz</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="grid grid-cols-2 border-2 border-ink" role="tablist">
            {([["week", "Tydzień"], ["months", "Miesiące"]] as const).map(([k, l], i) => (
              <button key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)}
                      className={`min-h-[44px] px-4 text-sm font-semibold ${i ? "border-l-2 border-ink" : ""} ${
                        view === k ? "bg-ink text-paper" : "hover:bg-track"}`}>{l}</button>
            ))}
          </div>
          <button className="btn btn-ghost !min-h-[48px]" onClick={() => setFeedOpen((v) => !v)} aria-expanded={feedOpen}>
            Do kalendarza w telefonie
          </button>
        </div>
      </div>

      {feedOpen && <FeedPanel onClose={() => setFeedOpen(false)} />}
      {err && <p className="text-halt mt-4" role="alert">{err}</p>}

      {view === "week" ? (
        <Week days={days} weekDays={weekDays} blocks={blocks} today={today} mobileDay={mobileDay}
              setMobileDay={setMobileDay} goWeek={goWeek} goToday={() => openDay(today)}
              onCreate={(date, start) => setDraft({ date, start_min: start, end_min: Math.min(1440, start + 60),
                                                    title: "", color: "accent" })}
              onEdit={(b) => setDraft(b)} />
      ) : (
        <Months days={days} today={today} onPlan={openDay} />
      )}

      {draft && (
        <Editor draft={draft} recent={[...new Set(blocks.map((b) => b.title))].slice(0, 6)}
                onClose={() => setDraft(null)} onSaved={() => { setDraft(null); loadBlocks(); }} />
      )}
      <Footer />
    </main>
  );
}

/* ---------- tydzien ---------- */

function Week({ days, weekDays, blocks, today, mobileDay, setMobileDay, goWeek, goToday, onCreate, onEdit }: {
  days: Map<string, Day> | null; weekDays: string[]; blocks: Block[]; today: string; mobileDay: string;
  setMobileDay: (d: string) => void; goWeek: (n: number) => void; goToday: () => void;
  onCreate: (date: string, start: number) => void; onEdit: (b: Block) => void;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => { scroller.current?.scrollTo({ top: (7 - START_H) * HOUR_PX - 12 }); }, []);
  const hours = Array.from({ length: END_H - START_H }, (_, i) => START_H + i);
  const nowMin = new Date().getHours() * 60 + new Date().getMinutes();

  const column = (date: string) => {
    const mine = blocks.filter((b) => b.date === date);
    return (
      <div key={date} className={`relative border-l border-line ${date === today ? "bg-accent/5" : ""}`}
           style={{ height: (END_H - START_H) * HOUR_PX }}
           onClick={(e) => {
             if (e.target !== e.currentTarget) return;
             const y = e.nativeEvent.offsetY;
             const min = START_H * 60 + Math.floor(y / HOUR_PX * 2) * 30;
             onCreate(date, Math.min(min, 23 * 60));
           }}>
        {hours.map((h) => (
          <div key={h} className="absolute left-0 right-0 border-t border-line/60 pointer-events-none"
               style={{ top: (h - START_H) * HOUR_PX }} />
        ))}
        {date === today && nowMin >= START_H * 60 && (
          <div className="absolute left-0 right-0 h-0.5 bg-halt z-10 pointer-events-none"
               style={{ top: (nowMin - START_H * 60) / 60 * HOUR_PX }} />
        )}
        {layout(mine).map(({ b, lane, lanes }) => {
          const top = Math.max(0, (b.start_min - START_H * 60) / 60 * HOUR_PX);
          const h = Math.max(20, (b.end_min - Math.max(b.start_min, START_H * 60)) / 60 * HOUR_PX - 2);
          const col = colorOf(b.color);
          return (
            <button key={b.id} onClick={() => onEdit(b)}
                    className="absolute flex flex-col items-start justify-start text-left px-1.5 py-1 overflow-hidden text-xs leading-tight border-l-4 hover:brightness-95 focus-visible:ring-2 ring-accent"
                    style={{ top, height: h, left: `calc(${(lane / lanes) * 100}% + 2px)`,
                             width: `calc(${100 / lanes}% - 4px)`, background: alpha(col, 0.18), borderColor: col }}>
              <b className="block truncate">{b.title}</b>
              {h > 30 && <span className="text-muted">{hm(b.start_min)}–{hm(b.end_min)}</span>}
              {b.series_id && h > 44 && <span className="block text-muted">↻ seria</span>}
            </button>
          );
        })}
      </div>
    );
  };

  const header = (date: string) => {
    const d = days?.get(date);
    const items = [...(d?.planned ?? []), ...(d?.activities ?? [])];
    return (
      <div key={date} className={`border-l border-line px-1.5 py-2 min-w-0 ${date === today ? "bg-accent/10" : ""}`}>
        <p className={`text-xs ${date === today ? "text-accent font-semibold" : "text-muted"}`}>
          {DOW[dow(date)]} <b className="text-ink text-base">{Number(date.slice(8))}</b>
        </p>
        <div className="flex flex-col gap-1 mt-1">
          {items.map((a, i) => (
            <span key={i} title={a.title ?? TYPE_PL[a.type]}
                  className="text-[11px] leading-tight px-1 py-0.5 truncate"
                  style={a.planned
                    ? { border: `1px dashed ${TYPE_COLOR[a.type]}`, color: C.ink }
                    : { background: TYPE_COLOR[a.type], color: C.paper }}>
              {a.planned ? (a.completed ? "✓ " : "") : "● "}{a.title || TYPE_PL[a.type]}
              {!a.planned && a.distance_km ? ` ${a.distance_km} km` : ""}
            </span>
          ))}
          {d?.sleep_hours != null && (
            <span className="text-[11px] text-muted" title="Sen z Garmina">☾ {d.sleep_hours.toFixed(1)} h</span>
          )}
        </div>
      </div>
    );
  };

  const range = `${short(weekDays[0])} – ${short(weekDays[6])}`;
  return (
    <section className="mt-6">
      <div className="flex items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <button className="btn btn-ghost !min-h-[40px] !px-3" onClick={() => goWeek(-1)} aria-label="Poprzedni tydzień">←</button>
          <button className="btn btn-ghost !min-h-[40px] !px-3" onClick={() => goWeek(1)} aria-label="Następny tydzień">→</button>
          <button className="label hover:text-ink ml-1" onClick={goToday}>dziś</button>
        </div>
        <p className="font-display text-2xl">{range}</p>
        <HelpTip title="Jak planować dzień">
          <p>Kliknij puste miejsce w siatce, żeby dodać blok - np. „Nauka”, „Praca”, „Sen”. Nazwę i kolor wybierasz sam.</p>
          <p>Kliknij blok, żeby go zmienić, usunąć albo sklonować na inne dni (np. każdy wtorek i czwartek do końca miesiąca).</p>
          <p>Nad siatką: przerywana ramka to trening z planu, pełny kolor to aktywność wykonana (z Garmina), ☾ to sen.</p>
        </HelpTip>
      </div>

      {/* telefon: jeden dzien, przelacznik dni */}
      <div className="sm:hidden grid grid-cols-7 gap-1 mb-3">
        {weekDays.map((d) => (
          <button key={d} onClick={() => setMobileDay(d)} aria-pressed={mobileDay === d}
                  className={`min-h-[48px] border-2 text-sm ${mobileDay === d ? "border-ink bg-ink text-paper"
                    : d === today ? "border-accent" : "border-line"}`}>
            <span className="block text-[11px] opacity-70">{DOW[dow(d)]}</span>{Number(d.slice(8))}
          </button>
        ))}
      </div>

      <div className="border-2 border-ink bg-card">
        <div className="hidden sm:grid grid-cols-[3rem_repeat(7,minmax(0,1fr))] border-b-2 border-ink">
          <div />
          {weekDays.map(header)}
        </div>
        <div className="sm:hidden grid grid-cols-[3rem_minmax(0,1fr)] border-b-2 border-ink">
          <div />
          {header(mobileDay)}
        </div>
        <div ref={scroller} className="overflow-y-auto max-h-[70vh]">
          <div className="grid grid-cols-[3rem_minmax(0,1fr)] sm:grid-cols-[3rem_repeat(7,minmax(0,1fr))]">
            <div className="relative" style={{ height: (END_H - START_H) * HOUR_PX }}>
              {hours.map((h) => (
                <span key={h} className="absolute right-1.5 text-[11px] text-muted font-mono -translate-y-1/2 leading-none"
                      style={{ top: (h - START_H) * HOUR_PX }}>{h > START_H ? `${h}:00` : ""}</span>
              ))}
            </div>
            <div className="sm:hidden">{column(mobileDay)}</div>
            {weekDays.map((d) => <div key={d} className="hidden sm:block">{column(d)}</div>)}
          </div>
        </div>
      </div>
      <p className="text-xs text-muted mt-2">Kliknij puste miejsce, żeby dodać blok. Treningi wysłane na zegarek są też w kalendarzu Garmina.</p>
    </section>
  );
}

/* ---------- edycja bloku ---------- */

function Editor({ draft, recent, onClose, onSaved }: {
  draft: Draft; recent: string[]; onClose: () => void; onSaved: () => void;
}) {
  const [d, setD] = useState(draft);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cloneDays, setCloneDays] = useState<number[]>([dow(draft.date)]);
  const [until, setUntil] = useState(addDays(draft.date, 27));
  const editing = !!d.id;

  const cloneDates = useMemo(() => {
    const out: string[] = [];
    for (let x = addDays(d.date, 1); x <= until && out.length < 120; x = addDays(x, 1)) {
      if (cloneDays.includes(dow(x))) out.push(x);
    }
    return out;
  }, [d.date, until, cloneDays]);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErr(null);
    try { await fn(); onSaved(); } catch (e) { setErr((e as ApiError).message); } finally { setBusy(false); }
  };
  const body = { date: d.date, start_min: d.start_min, end_min: d.end_min, title: d.title, color: d.color };
  const save = () => run(() => editing
    ? api(`/api/blocks/${d.id}`, { method: "PATCH", json: body })
    : api("/api/blocks", { method: "POST", json: body }));
  const remove = (series: boolean) => run(() => api(`/api/blocks/${d.id}?series=${series}`, { method: "DELETE" }));
  const clone = () => run(async () => {
    if (editing) await api(`/api/blocks/${d.id}`, { method: "PATCH", json: body });
    await api(`/api/blocks/${d.id}/clone`, { method: "POST", json: { dates: cloneDates } });
  });

  return (
    <div className="fixed inset-0 z-[60] bg-black/50 flex items-end sm:items-center justify-center p-0 sm:p-6"
         role="dialog" aria-modal="true" aria-labelledby="blk-title" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <form className="w-full sm:max-w-lg bg-paper border-2 border-ink shadow-[10px_10px_0_rgb(var(--shadow))] p-5 sm:p-7 pop-in max-h-[92vh] overflow-y-auto"
            onSubmit={(e) => { e.preventDefault(); save(); }}>
        <div className="flex items-center justify-between">
          <p id="blk-title" className="label">{editing ? "Blok" : "Nowy blok"} · {DOW_LONG[dow(d.date)]} {short(d.date)}</p>
          <button type="button" className="label hover:text-ink" onClick={onClose}>zamknij ✕</button>
        </div>

        <label className="label block mt-4">Nazwa
          <input className="field mt-1.5" required maxLength={60} autoFocus value={d.title}
                 placeholder="np. Nauka, Praca, Sen, Trening" onChange={(e) => setD({ ...d, title: e.target.value })} />
        </label>
        {!editing && recent.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mt-2">
            {recent.map((t) => (
              <button key={t} type="button" className="text-xs px-2 py-1 border border-line hover:border-ink"
                      onClick={() => setD({ ...d, title: t })}>{t}</button>
            ))}
          </div>
        )}

        <div className="grid grid-cols-3 gap-3 mt-4">
          <label className="label">Dzień
            <input type="date" className="field mt-1.5" required value={d.date} onChange={(e) => setD({ ...d, date: e.target.value })} />
          </label>
          <label className="label">Od
            <input type="time" className="field mt-1.5" required step={300} value={hm(d.start_min)}
                   onChange={(e) => setD({ ...d, start_min: toMin(e.target.value) })} />
          </label>
          <label className="label">Do
            <input type="time" className="field mt-1.5" required step={300} value={d.end_min === 1440 ? "23:59" : hm(d.end_min)}
                   onChange={(e) => { const m = toMin(e.target.value); setD({ ...d, end_min: m === 1439 ? 1440 : m }); }} />
          </label>
        </div>

        <p className="label mt-4 mb-2">Kolor</p>
        <div className="flex gap-2">
          {BLOCK_COLORS.map(([c, name]) => (
            <button key={c} type="button" aria-label={name} aria-pressed={d.color === c} onClick={() => setD({ ...d, color: c })}
                    className={`w-9 h-9 border-2 ${d.color === c ? "border-ink scale-110" : "border-transparent"}`}
                    style={{ background: colorOf(c) }} />
          ))}
        </div>

        {err && <p className="text-halt mt-4" role="alert">{err}</p>}

        <div className="flex flex-wrap gap-2 mt-6">
          <button className="btn btn-primary" disabled={busy || !d.title.trim()}>{editing ? "Zapisz" : "Dodaj"}</button>
          {editing && <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => remove(false)}>Usuń</button>}
          {editing && d.series_id && (
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => remove(true)}>Usuń serię od tego dnia</button>
          )}
        </div>

        {editing && (
          <fieldset className="border-t border-line mt-6 pt-5">
            <legend className="label pr-2">Sklonuj na kolejne dni</legend>
            <div className="grid grid-cols-7 gap-1 mt-1">
              {DOW.map((n, i) => {
                const on = cloneDays.includes(i);
                return (
                  <button key={n} type="button" aria-pressed={on}
                          onClick={() => setCloneDays(on ? cloneDays.filter((x) => x !== i) : [...cloneDays, i])}
                          className={`min-h-[40px] border-2 text-sm ${on ? "border-ink bg-ink text-paper" : "border-line"}`}>{n}</button>
                );
              })}
            </div>
            <div className="flex flex-wrap items-end gap-3 mt-3">
              <label className="label">Do dnia
                <input type="date" className="field mt-1.5" value={until} min={addDays(d.date, 1)} max={addDays(d.date, 180)}
                       onChange={(e) => setUntil(e.target.value)} />
              </label>
              <div className="flex gap-1.5 pb-1">
                {[["tydzień", 7], ["miesiąc", 28], ["3 mies.", 90]].map(([l, n]) => (
                  <button key={l} type="button" className="text-xs px-2 py-1 border border-line hover:border-ink"
                          onClick={() => setUntil(addDays(d.date, Number(n)))}>{l}</button>
                ))}
              </div>
            </div>
            <button type="button" className="btn btn-ghost mt-4" disabled={busy || cloneDates.length === 0} onClick={clone}>
              Utwórz {cloneDates.length} {copies(cloneDates.length)}
            </button>
          </fieldset>
        )}
      </form>
    </div>
  );
}

/* ---------- miesiace ---------- */

type Mode = "activity" | "sleep" | "hrv";

function Months({ days, today, onPlan }: { days: Map<string, Day> | null; today: string; onPlan: (d: string) => void }) {
  const [mode, setMode] = useState<Mode>("activity");
  const [sel, setSel] = useState<Day | null>(null);
  const [span, setSpan] = useState(6);

  const months = useMemo(() => {
    const start = parse(today);
    start.setDate(1);
    start.setMonth(start.getMonth() - (span - 2));
    return Array.from({ length: span }, (_, i) => {
      const y = start.getFullYear() + Math.floor((start.getMonth() + i) / 12);
      const m = (start.getMonth() + i) % 12;
      const n = new Date(y, m + 1, 0).getDate();
      const offset = (new Date(y, m, 1).getDay() + 6) % 7;
      const cells: (string | null)[] = Array(offset).fill(null);
      for (let d = 1; d <= n; d++) cells.push(`${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`);
      return { key: `${y}-${m}`, y, m, cells };
    }).reverse();
  }, [today, span]);

  if (!days) return <p className="text-muted mt-6">Wczytuję kalendarz…</p>;

  const style = (d: Day | undefined, date: string): React.CSSProperties => {
    const none = { border: `1px solid ${C.line}` };
    if (!d) return none;
    if (mode === "activity") {
      if (d.activities.length) {
        const main = d.activities.find((a) => a.type === "run") ?? d.activities[0];
        const km = d.activities.reduce((s, a) => s + (a.distance_km ?? 0), 0);
        return { background: alpha(TYPE_COLOR[main.type] ?? C.muted, Math.min(1, 0.45 + km / 25)), border: "1px solid transparent" };
      }
      if (d.planned.length && date >= today) return { border: `2px dashed ${TYPE_COLOR[d.planned[0].type] ?? C.accent}` };
      return none;
    }
    const v = mode === "sleep" ? d.sleep_hours : d.hrv;
    if (v == null) return none;
    const [hi, lo] = mode === "sleep" ? [7, 6] : [85, 70];
    const col = v >= hi ? C.go : v >= lo ? C.accent : C.halt;
    return { background: col, border: `1px solid ${col}` };
  };

  return (
    <section className="mt-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="grid grid-cols-3 border-2 border-ink">
          {([["activity", "Treningi"], ["sleep", "Sen"], ["hrv", "HRV"]] as [Mode, string][]).map(([k, l], i) => (
            <button key={k} onClick={() => { setMode(k); setSel(null); }} aria-pressed={mode === k}
                    className={`min-h-[40px] px-3 text-sm font-semibold ${i ? "border-l-2 border-ink" : ""} ${
                      mode === k ? "bg-ink text-paper" : "hover:bg-track"}`}>{l}</button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          {[6, 12].map((n) => (
            <button key={n} onClick={() => setSpan(n)} className={`label ${span === n ? "text-ink underline" : "hover:text-ink"}`}>
              {n} mies.</button>
          ))}
          <HelpTip title="Jak czytać mapę">
            <p>Treningi: kolor to rodzaj aktywności, mocniejszy przy większej liczbie kilometrów. Przerywana ramka to trening zaplanowany.</p>
            <p>Sen: zielony 7 h i więcej, pomarańczowy 6-7 h, czerwony poniżej 6. HRV: progi 85 i 70 ms.</p>
          </HelpTip>
        </div>
      </div>

      <div className="grid lg:grid-cols-[1fr_20rem] gap-6 items-start">
        <div className="grid sm:grid-cols-2 gap-x-8 gap-y-7">
          {months.map(({ key, y, m, cells }) => (
            <div key={key}>
              <h2 className="font-display text-xl mb-2">{MONTHS[m]} {y}</h2>
              <div className="grid grid-cols-7 gap-1 mb-1">
                {DOW.map((w) => <span key={w} className="text-muted text-[11px] text-center">{w}</span>)}
              </div>
              <div className="grid grid-cols-7 gap-1">
                {cells.map((date, i) => {
                  if (!date) return <span key={`e${i}`} />;
                  const d = days.get(date);
                  const active = sel?.date === date;
                  return (
                    <button key={date} onClick={() => setSel(active ? null : d ?? { date, sleep_hours: null, sleep_score: null,
                              hrv: null, rhr: null, body_battery: null, weight_kg: null, steps: null, shift: null,
                              activities: [], planned: [] })}
                            className={`aspect-square text-[11px] relative hover:scale-110 transition-transform ${
                              active ? "ring-2 ring-ink" : ""} ${date === today ? "font-bold underline" : ""}`}
                            style={style(d, date)} title={date}>
                      {Number(date.slice(8))}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        <aside className="lg:sticky lg:top-20 border-2 border-ink bg-card p-5">
          {sel ? (
            <div className="pop-in">
              <p className="font-display text-2xl">{DOW_LONG[dow(sel.date)]} {short(sel.date)}</p>
              <dl className="mt-3 space-y-1.5 text-sm">
                {([["Sen", sel.sleep_hours != null ? `${sel.sleep_hours} h` : null], ["Ocena snu", sel.sleep_score],
                   ["HRV", sel.hrv != null ? `${sel.hrv} ms` : null], ["Tętno spoczynkowe", sel.rhr != null ? `${sel.rhr} bpm` : null],
                   ["Body Battery", sel.body_battery], ["Kroki", sel.steps?.toLocaleString("pl-PL")],
                   ["Waga", sel.weight_kg != null ? `${sel.weight_kg} kg` : null]] as [string, unknown][])
                  .filter(([, v]) => v != null).map(([k, v]) => (
                    <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd>{String(v)}</dd></div>
                  ))}
              </dl>
              {[...sel.activities, ...sel.planned].length > 0 && (
                <ul className="mt-4 border-t border-line pt-3 space-y-2 text-sm">
                  {sel.activities.map((a, i) => (
                    <li key={`a${i}`}><span style={{ color: TYPE_COLOR[a.type] }}>●</span> {a.title || TYPE_PL[a.type]}
                      <span className="text-muted"> {[a.distance_km && `${a.distance_km} km`, a.duration_min && `${a.duration_min} min`]
                        .filter(Boolean).join(" · ")}</span></li>
                  ))}
                  {sel.planned.map((a, i) => (
                    <li key={`p${i}`} className="text-muted">○ {a.title || TYPE_PL[a.type]} {a.completed ? "(wykonane)" : "(plan)"}</li>
                  ))}
                </ul>
              )}
              <button className="btn btn-primary w-full mt-5" onClick={() => onPlan(sel.date)}>Planuj ten dzień →</button>
            </div>
          ) : (
            <p className="text-muted text-sm">Wybierz dzień, żeby zobaczyć sen, metryki i treningi - albo zaplanować go godzina po godzinie.</p>
          )}
        </aside>
      </div>
    </section>
  );
}

/* ---------- link .ics ---------- */

function FeedPanel({ onClose }: { onClose: () => void }) {
  const [st, setSt] = useState<{ active: boolean; created_at: string | null; last_fetch_at: string | null } | null>(null);
  const [link, setLink] = useState<{ url: string; webcal: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = () => api<typeof st>("/api/calendar/feed").then(setSt).catch(() => {});
  useEffect(() => { load(); }, []);

  const create = async () => {
    if (st?.active && !confirm("Nowy link wyłączy poprzedni - kalendarz w telefonie trzeba będzie dodać jeszcze raz. Dalej?")) return;
    try { setLink(await api("/api/calendar/feed", { method: "POST" })); load(); } catch (e) { setErr((e as ApiError).message); }
  };
  const disable = async () => {
    if (!confirm("Wyłączyć link? Kalendarz w telefonie przestanie się aktualizować.")) return;
    await api("/api/calendar/feed", { method: "DELETE" });
    setLink(null);
    load();
  };
  const copy = async () => {
    if (!link) return;
    try { await navigator.clipboard.writeText(link.url); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* brak uprawnien */ }
  };

  return (
    <section className="mt-6 border-2 border-ink bg-card p-5 sm:p-6 pop-in">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-display text-2xl">Kalendarz w telefonie</p>
          <p className="text-sm text-muted mt-1 max-w-[60ch]">
            Twoje bloki i treningi pojawią się w kalendarzu iPhone'a (albo Google / Outlook) i będą się same aktualizować co ok. godzinę.
            Treningi wysłane na zegarek są też w kalendarzu Garmina.
          </p>
        </div>
        <button className="label hover:text-ink shrink-0" onClick={onClose}>zamknij ✕</button>
      </div>

      {link ? (
        <div className="mt-5">
          <p className="label mb-2">Twój prywatny link - nie udostępniaj go</p>
          <div className="flex flex-col sm:flex-row gap-2">
            <input className="field font-mono text-xs" readOnly value={link.url} onFocus={(e) => e.target.select()} />
            <button className="btn btn-ghost shrink-0" onClick={copy}>{copied ? "Skopiowano ✓" : "Kopiuj"}</button>
          </div>
          <a href={link.webcal} className="btn btn-primary mt-3">Otwórz w kalendarzu iPhone'a →</a>
          <ol className="mt-4 text-sm text-muted list-decimal ml-5 space-y-1">
            <li>Na iPhonie: przycisk powyżej albo Ustawienia → Kalendarz → Konta → Dodaj konto → Inne → Dodaj subskrybowany kalendarz → wklej link.</li>
            <li>Google Calendar (komputer): Inne kalendarze → + → Z adresu URL → wklej link.</li>
          </ol>
          <p className="text-xs text-muted mt-3">Pełny link widać tylko teraz. Zgubisz go - utwórz nowy (stary przestanie działać).</p>
        </div>
      ) : (
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button className="btn btn-primary" onClick={create}>{st?.active ? "Utwórz nowy link" : "Utwórz link"}</button>
          {st?.active && (
            <>
              <span className="text-sm text-muted">
                Link działa od {new Date(st.created_at!).toLocaleDateString("pl-PL")}
                {st.last_fetch_at && `, ostatnio pobrany ${new Date(st.last_fetch_at).toLocaleString("pl-PL", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" })}`}.
              </span>
              <button className="label hover:text-halt" onClick={disable}>wyłącz link</button>
            </>
          )}
        </div>
      )}
      {err && <p className="text-halt mt-3">{err}</p>}
    </section>
  );
}
