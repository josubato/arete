"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { C, Footer, HelpTip, alpha } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

/*
  Kalendarz w dwoch widokach:
    - Tydzien: planer dnia z godzinami. Wlasne bloki (nazwa, od-do, kolor),
      klonowanie na kolejne dni, nad siatka treningi z planu, wykonane
      aktywnosci i sen z Garmina.
    - Miesiace: jeden miesiac z treningami w kafelkach (podglad po najechaniu),
      tygodnie planu z faza i kilometrami, pasek drogi do celu (rok+ w przod).
  Link .ics dodaje wszystko (bloki + treningi) do kalendarza w telefonie.
*/

type Act = { type: string; title: string | null; distance_km: number | null; duration_min: number | null;
             avg_hr: number | null; completed: boolean; planned: boolean; custom?: boolean; on_watch?: boolean;
             // sesja planu: opis i cwiczenia [nazwa, serie, ilosc, tryb, przerwa, zakres/RIR]
             notes?: string | null; kind?: string | null; items?: (string | number | null)[][] | null };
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
// w przod ponad rok - cala droga do celu (np. bieg jesienia przyszlego roku)
const HISTORY_DAYS = 365, AHEAD_DAYS = 550;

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
type PlanWeek = { n: number; start: string; end: string; phase: string; desc: string | null;
                  total_km: number | null; long_km: number | null };
type PlanInfo = { weeks: PlanWeek[]; total?: number; goal: { date: string; distance_km: number } | null };

const MON_SHORT = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"];
const PHASE_PL: Record<string, string> = { base: "baza", build: "budowa", peak: "szczyt", taper: "przed startem",
  recovery: "regeneracja" };
const PHASE_COLOR: Record<string, string> = { base: C.go, build: C.accent, peak: C.halt, taper: C.sky, recovery: C.muted };
// nazwy cwiczen w planie sa bez polskich znakow (dopasowanie do katalogu Garmina)
const PL_FIX: [RegExp, string][] = [[/lawce/g, "ławce"], [/Wioslowanie/g, "Wiosłowanie"], [/drazku/g, "drążku"],
  [/Podciaganie/g, "Podciąganie"], [/ciag/g, "ciąg"], [/Wspiecia/g, "Wspięcia"], [/jednonoz/g, "jednonóż"],
  [/siedzac/g, "siedząc"], [/wyciag/g, "wyciąg"], [/plaszczkowaty/g, "płaszczkowaty"], [/palcow/g, "palców"],
  [/scianie/g, "ścianie"], [/podlogi/g, "podłogi"], [/Rozpietki/g, "Rozpiętki"], [/bulgarski/g, "bułgarski"],
  [/jesli/g, "jeśli"], [/z guma/g, "z gumą"]];
const pl = (s: string) => PL_FIX.reduce((t, [a, b]) => t.replace(a, b), s);

const monthKey = (s: string) => s.slice(0, 7);
const addMonths = (key: string, n: number) => {
  const [y, m] = key.split("-").map(Number);
  const d = new Date(y, m - 1 + n, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};
const chip = (a: Act) => {
  const t = (a.title || TYPE_PL[a.type]).split(":")[0];
  return a.distance_km && !/\d\s?km/.test(t) ? `${t} ${a.distance_km} km` : t;
};
const pace = (a: Act) => {
  if (!a.distance_km || !a.duration_min || a.type !== "run") return null;
  const p = a.duration_min / a.distance_km;
  return `${Math.floor(p)}:${String(Math.round((p % 1) * 60)).padStart(2, "0")}/km`;
};

/** Wszystko o jednym dniu: plan (z cwiczeniami), wykonane, sen i metryki. */
function DayDetail({ date, d, goal, compact = false }: {
  date: string; d: Day | undefined; goal: PlanInfo["goal"]; compact?: boolean;
}) {
  const metrics = ([["Sen", d?.sleep_hours != null ? `${d.sleep_hours.toFixed(1)} h` : null],
    ["HRV", d?.hrv != null ? `${d.hrv} ms` : null], ["Tętno spocz.", d?.rhr != null ? `${d.rhr} bpm` : null],
    ["Body Battery", d?.body_battery], ["Kroki", d?.steps?.toLocaleString("pl-PL")],
    ["Waga", d?.weight_kg != null ? `${d.weight_kg} kg` : null]] as [string, unknown][]).filter(([, v]) => v != null);
  const planned = d?.planned ?? [];
  const done = d?.activities ?? [];
  return (
    <div>
      <p className="font-display text-2xl leading-tight">{DOW_LONG[dow(date)]} {short(date)}</p>
      {goal?.date === date && <p className="label !text-accent mt-1">Cel: bieg {goal.distance_km} km</p>}
      {planned.map((a, i) => (
        <div key={`p${i}`} className="mt-3">
          <p className="text-sm font-semibold">
            <span style={{ color: TYPE_COLOR[a.type] }}>○</span> {a.title || TYPE_PL[a.type]}
            {a.completed && <span className="text-go"> · wykonane</span>}
          </p>
          <p className="text-xs text-muted">
            {[a.distance_km && `${a.distance_km} km`, a.duration_min && `~${a.duration_min} min`].filter(Boolean).join(" · ")}
          </p>
          {a.items && a.items.length > 0 ? (
            <ul className="mt-1.5 text-xs space-y-0.5">
              {(compact ? a.items.slice(0, 6) : a.items).map((it, j) => (
                <li key={j} className={compact ? "flex justify-between gap-3" : "border-b border-line/60 pb-1"}>
                  <span className={compact ? "truncate" : "block"}>{pl(String(it[0]))}</span>
                  <span className={`font-mono text-muted ${compact ? "whitespace-nowrap" : "block"}`}>
                    {it[1]} × {it[2]}{it[3] === "time" ? " s" : ""}{!compact && it[5] ? ` · ${it[5]}` : ""}
                  </span>
                </li>
              ))}
              {compact && a.items.length > 6 && <li className="text-muted">+ {a.items.length - 6} więcej - kliknij dzień</li>}
            </ul>
          ) : a.notes && <p className="text-xs text-muted mt-1">{a.notes}</p>}
        </div>
      ))}
      {done.length > 0 && (
        <ul className="mt-3 border-t border-line pt-2 space-y-1 text-sm">
          {done.map((a, i) => (
            <li key={`a${i}`}>
              <span style={{ color: TYPE_COLOR[a.type] }}>●</span> {a.title || TYPE_PL[a.type]}
              <span className="text-muted text-xs"> {[a.distance_km && `${a.distance_km} km`, a.duration_min && `${a.duration_min} min`,
                pace(a), a.avg_hr && `${a.avg_hr} bpm`].filter(Boolean).join(" · ")}</span>
            </li>
          ))}
        </ul>
      )}
      {metrics.length > 0 && (
        <dl className="mt-3 border-t border-line pt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
          {metrics.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2"><dt className="text-muted">{k}</dt><dd>{String(v)}</dd></div>
          ))}
        </dl>
      )}
      {!planned.length && !done.length && !metrics.length && goal?.date !== date && (
        <p className="text-sm text-muted mt-2">Nic tu jeszcze nie ma.</p>
      )}
    </div>
  );
}

function Months({ days, today, onPlan }: { days: Map<string, Day> | null; today: string; onPlan: (d: string) => void }) {
  const [mode, setMode] = useState<Mode>("activity");
  const [cursor, setCursor] = useState(monthKey(today));
  const [sel, setSel] = useState<string | null>(null);
  const [hover, setHover] = useState<{ date: string; x: number; y: number; below: boolean } | null>(null);
  const [plan, setPlan] = useState<PlanInfo | null>(null);
  const [goalEdit, setGoalEdit] = useState<{ date: string; km: string } | null>(null);

  const loadPlan = useCallback(() => {
    api<PlanInfo>("/api/plan/weeks").then(setPlan).catch(() => setPlan({ weeks: [], goal: null }));
  }, []);
  useEffect(loadPlan, [loadPlan]);

  // cel trzymamy w profilu (data i dystans startu); POST profilu nadpisuje calosc, wiec scalamy
  const saveGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalEdit) return;
    const prof = await api<Record<string, unknown> | null>("/api/profile");
    await api("/api/profile", { method: "POST", json: { ...(prof ?? {}), race_date: goalEdit.date,
                                                         race_distance_km: Number(goalEdit.km) } });
    setGoalEdit(null);
    loadPlan();
  };

  const goal = plan?.goal ?? null;
  const first = addMonths(monthKey(today), -(Math.ceil(HISTORY_DAYS / 31) - 1));
  const last = useMemo(() => {
    let lastPlanned = monthKey(today);
    days?.forEach((d) => { if (d.planned.length && monthKey(d.date) > lastPlanned) lastPlanned = monthKey(d.date); });
    const candidates = [lastPlanned, addMonths(monthKey(today), 12), goal ? addMonths(monthKey(goal.date), 1) : ""];
    return candidates.sort().at(-1)!;
  }, [days, today, goal]);

  const weekInfo = useMemo(() => new Map((plan?.weeks ?? []).map((w) => [w.start, w])), [plan]);

  // sciezka: od poprzedniego miesiaca do celu - kilometry (zrobione albo w planie) i faza
  const path = useMemo(() => {
    const out: { key: string; km: number; done: boolean; phase: string | null; goal: boolean }[] = [];
    for (let k = addMonths(monthKey(today), -1); k <= last; k = addMonths(k, 1)) {
      let km = 0;
      days?.forEach((d) => {
        if (monthKey(d.date) !== k) return;
        const src = d.date < today ? d.activities : d.planned;
        km += src.filter((a) => a.type === "run").reduce((s, a) => s + (a.distance_km ?? 0), 0);
      });
      const w = plan?.weeks.find((x) => monthKey(x.start) === k);
      out.push({ key: k, km: Math.round(km), done: k < monthKey(today), phase: w?.phase ?? null,
                 goal: !!goal && monthKey(goal.date) === k });
    }
    return out;
  }, [days, today, last, plan, goal]);
  const maxKm = Math.max(1, ...path.map((p) => p.km));

  if (!days) return <p className="text-muted mt-6">Wczytuję kalendarz…</p>;

  const [y, m] = cursor.split("-").map(Number);
  const gridStart = monday(`${cursor}-01`);
  const monthEnd = iso(new Date(y, m, 0));
  const rows: string[][] = [];
  for (let wk = gridStart; wk <= monthEnd; wk = addDays(wk, 7)) rows.push(Array.from({ length: 7 }, (_, i) => addDays(wk, i)));

  const heat = (d: Day | undefined): React.CSSProperties => {
    if (mode === "activity" || !d) return {};
    const v = mode === "sleep" ? d.sleep_hours : d.hrv;
    if (v == null) return {};
    const [hi, lo] = mode === "sleep" ? [7, 6] : [85, 70];
    return { background: alpha(v >= hi ? C.go : v >= lo ? C.accent : C.halt, 0.22) };
  };

  const showTip = (date: string, el: HTMLElement) => {
    const r = el.getBoundingClientRect();
    const below = r.top < 320;
    setHover({ date, x: Math.min(Math.max(8, r.left + r.width / 2 - 150), window.innerWidth - 308),
               y: below ? r.bottom + 6 : r.top - 6, below });
  };

  return (
    <section className="mt-6">
      {/* sciezka do celu */}
      <div className="border-2 border-ink bg-card p-4 mb-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
          <p className="label">Droga do celu · kilometry biegu w miesiącu</p>
          {goalEdit ? (
            <form className="flex flex-wrap items-end gap-2" onSubmit={saveGoal}>
              <label className="label">Data startu
                <input type="date" id="goal-date" className="field mt-1 !min-h-[38px]" required min={today} value={goalEdit.date}
                       onChange={(e) => setGoalEdit({ ...goalEdit, date: e.target.value })} />
              </label>
              <label className="label">Dystans (km)
                <input type="number" id="goal-km" className="field mt-1 !min-h-[38px] w-24" required min={1} max={500} step={0.1}
                       value={goalEdit.km} onChange={(e) => setGoalEdit({ ...goalEdit, km: e.target.value })} />
              </label>
              <button className="btn btn-primary !min-h-[38px]">Zapisz cel</button>
              <button type="button" className="label hover:text-ink" onClick={() => setGoalEdit(null)}>anuluj</button>
            </form>
          ) : goal ? (
            <p className="text-sm">Cel: <b>bieg {goal.distance_km} km</b> · {new Date(goal.date).toLocaleDateString("pl-PL", { day: "numeric", month: "long", year: "numeric" })}
              <button className="label hover:text-ink ml-3" onClick={() => setGoalEdit({ date: goal.date, km: String(goal.distance_km) })}>zmień</button></p>
          ) : (
            <button className="btn btn-ghost !min-h-[38px]" onClick={() => setGoalEdit({ date: "", km: "100" })}>Ustaw cel →</button>
          )}
        </div>
        <div className="overflow-x-auto -mx-1 px-1 pb-1">
          <div className="flex gap-1.5 items-end min-w-max">
            {path.map((p) => (
              <button key={p.key} onClick={() => { setCursor(p.key); setSel(null); }} aria-pressed={cursor === p.key}
                      className={`w-14 flex flex-col items-stretch text-center ${cursor === p.key ? "" : "opacity-80 hover:opacity-100"}`}>
                <span className="font-mono text-[11px] tabular-nums">{p.km || ""}</span>
                <span className="block h-16 flex items-end">
                  <span className="block w-full" style={{
                    height: `${Math.max(3, (p.km / maxKm) * 100)}%`,
                    background: p.goal ? C.accent : p.done ? C.ink : alpha(PHASE_COLOR[p.phase ?? ""] ?? C.muted, 0.55),
                  }} />
                </span>
                <span className={`text-[11px] mt-1 border-t-2 pt-0.5 ${cursor === p.key ? "border-ink font-semibold" : "border-transparent"}`}>
                  {MON_SHORT[Number(p.key.slice(5)) - 1]} {p.key.slice(2, 4)}
                </span>
                {p.goal && <span className="text-[10px] font-semibold" style={{ color: C.accent }}>CEL</span>}
              </button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2 text-xs text-muted">
          <span><i className="inline-block w-2.5 h-2.5 mr-1 align-middle" style={{ background: C.ink }} />zrobione</span>
          <span><i className="inline-block w-2.5 h-2.5 mr-1 align-middle" style={{ background: alpha(C.go, 0.55) }} />plan: baza</span>
          <span><i className="inline-block w-2.5 h-2.5 mr-1 align-middle" style={{ background: alpha(C.accent, 0.55) }} />plan: budowa</span>
          <span><i className="inline-block w-2.5 h-2.5 mr-1 align-middle" style={{ background: alpha(C.muted, 0.55) }} />poza planem</span>
          {path.some((p) => !p.done && !p.km && !p.goal) && <span>pusty miesiąc = plan jeszcze nie ułożony</span>}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <button className="btn btn-ghost !min-h-[40px] !px-3" disabled={cursor <= first}
                  onClick={() => { setCursor(addMonths(cursor, -1)); setSel(null); }} aria-label="Poprzedni miesiąc">←</button>
          <h2 className="font-display text-3xl whitespace-nowrap px-1">{MONTHS[m - 1]} {y}</h2>
          <button className="btn btn-ghost !min-h-[40px] !px-3" disabled={cursor >= last}
                  onClick={() => { setCursor(addMonths(cursor, 1)); setSel(null); }} aria-label="Następny miesiąc">→</button>
          {cursor !== monthKey(today) && (
            <button className="label hover:text-ink ml-1" onClick={() => { setCursor(monthKey(today)); setSel(today); }}>dziś</button>
          )}
        </div>
        <div className="flex items-center gap-2">
          <div className="grid grid-cols-3 border-2 border-ink">
            {([["activity", "Treningi"], ["sleep", "Sen"], ["hrv", "HRV"]] as [Mode, string][]).map(([k, l], i) => (
              <button key={k} onClick={() => setMode(k)} aria-pressed={mode === k}
                      className={`min-h-[40px] px-3 text-sm font-semibold ${i ? "border-l-2 border-ink" : ""} ${
                        mode === k ? "bg-ink text-paper" : "hover:bg-track"}`}>{l}</button>
            ))}
          </div>
          <HelpTip title="Jak czytać miesiąc">
            <p>Przerywana ramka to trening z planu, pełny kolor - wykonany (z Garmina). Najedź na dzień, żeby zobaczyć szczegóły, kliknij, żeby je przypiąć obok.</p>
            <p>Po lewej numer tygodnia planu, faza i kilometry. Pasek u góry pokazuje całą drogę do celu - kliknij miesiąc, żeby do niego przejść.</p>
            <p>Sen: zielony 7 h i więcej, pomarańczowy 6-7 h, czerwony poniżej 6. HRV: progi 85 i 70 ms.</p>
          </HelpTip>
        </div>
      </div>

      <div className="grid lg:grid-cols-[minmax(0,1fr)_20rem] gap-6 items-start">
        <div className="border-2 border-ink bg-card min-w-0">
          <div className="grid grid-cols-7 sm:grid-cols-[5.5rem_repeat(7,minmax(0,1fr))] border-b-2 border-ink">
            <span className="hidden sm:block" />
            {DOW.map((w) => <span key={w} className="label text-center py-1.5">{w}</span>)}
          </div>
          {rows.map((row) => {
            const w = weekInfo.get(row[0]);
            return (
              <div key={row[0]} className="grid grid-cols-7 sm:grid-cols-[5.5rem_repeat(7,minmax(0,1fr))] border-b border-line last:border-b-0">
                <div className="hidden sm:flex flex-col justify-center px-2 border-r border-line text-[11px] leading-tight"
                     style={w ? { borderLeft: `4px solid ${PHASE_COLOR[w.phase] ?? C.muted}` } : undefined}>
                  {w ? (
                    <>
                      <b className="text-ink">tydz. {w.n}{plan?.total ? `/${plan.total}` : ""}</b>
                      <span className="text-muted">{PHASE_PL[w.phase] ?? w.phase}</span>
                      {w.total_km != null && <span className="font-mono">{w.total_km} km</span>}
                    </>
                  ) : <span className="text-muted">—</span>}
                </div>
                {row.map((date) => {
                  const d = days.get(date);
                  const inMonth = monthKey(date) === cursor;
                  const items = [...(d?.planned ?? []).map((a) => ({ a, done: false })),
                                 ...(d?.activities ?? []).map((a) => ({ a, done: true }))];
                  const isGoal = goal?.date === date;
                  return (
                    <button key={date}
                            onClick={() => setSel(sel === date ? null : date)}
                            onMouseEnter={(e) => showTip(date, e.currentTarget)} onMouseLeave={() => setHover(null)}
                            onFocus={(e) => showTip(date, e.currentTarget)} onBlur={() => setHover(null)}
                            aria-label={`${DOW_LONG[dow(date)]} ${short(date)}`}
                            className={`relative text-left align-top min-h-[56px] sm:min-h-[96px] p-1 sm:p-1.5 border-l border-line
                              flex flex-col gap-0.5 overflow-hidden hover:bg-track/60 focus-visible:z-10 ${
                              inMonth ? "" : "opacity-40"} ${sel === date ? "ring-2 ring-inset ring-ink" : ""}`}
                            style={heat(d)}>
                      <span className={`text-xs ${date === today ? "bg-accent text-paper px-1 font-bold self-start" : "text-muted"}`}>
                        {Number(date.slice(8))}
                      </span>
                      {isGoal && <span className="text-[10px] font-bold px-1 self-start" style={{ background: C.accent, color: C.paper }}>CEL {goal!.distance_km} km</span>}
                      {/* telefon: kropki, wiekszy ekran: nazwy */}
                      <span className="flex gap-0.5 sm:hidden flex-wrap">
                        {items.map(({ a, done }, i) => (
                          <i key={i} className="w-2 h-2 rounded-full" style={done ? { background: TYPE_COLOR[a.type] }
                            : { border: `1.5px solid ${TYPE_COLOR[a.type]}` }} />
                        ))}
                      </span>
                      {items.slice(0, 3).map(({ a, done }, i) => (
                        <span key={i} className="hidden sm:block text-[11px] leading-tight px-1 py-0.5 truncate"
                              style={done ? { background: TYPE_COLOR[a.type], color: C.paper }
                                : { border: `1px dashed ${TYPE_COLOR[a.type]}` }}>
                          {!done && a.completed ? "✓ " : ""}{chip(a)}
                        </span>
                      ))}
                      {items.length > 3 && <span className="hidden sm:block text-[10px] text-muted">+{items.length - 3}</span>}
                      {mode !== "activity" && d && (mode === "sleep" ? d.sleep_hours : d.hrv) != null && (
                        <span className="hidden sm:block text-[10px] font-mono text-muted mt-auto">
                          {mode === "sleep" ? `☾ ${d.sleep_hours!.toFixed(1)} h` : `HRV ${d.hrv}`}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>

        <aside className="lg:sticky lg:top-20 border-2 border-ink bg-card p-5">
          {sel ? (
            <div className="pop-in">
              <DayDetail date={sel} d={days.get(sel)} goal={goal} />
              <button className="btn btn-primary w-full mt-5" onClick={() => onPlan(sel)}>Planuj ten dzień →</button>
            </div>
          ) : (
            <p className="text-muted text-sm">
              <span className="hidden sm:inline">Najedź na dzień, żeby podejrzeć trening, albo kliknij, żeby</span>
              <span className="sm:hidden">Dotknij dzień, żeby</span> zobaczyć wszystkie ćwiczenia, sen i metryki - i zaplanować go godzina po godzinie.
            </p>
          )}
        </aside>
      </div>

      {hover && hover.date !== sel && (
        <div role="tooltip"
             className="hidden sm:block fixed z-50 w-[300px] bg-paper border-2 border-ink p-3 shadow-[6px_6px_0_rgb(var(--shadow))] pointer-events-none"
             style={{ left: hover.x, top: hover.y, transform: hover.below ? undefined : "translateY(-100%)" }}>
          <DayDetail date={hover.date} d={days.get(hover.date)} goal={goal} compact />
        </div>
      )}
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
