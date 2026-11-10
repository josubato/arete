"use client";

import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { C, chartTooltip, Footer, HelpTip, Panel, Tile, alpha } from "@/components/ui";
import { GarminLibrary } from "@/components/GarminLibrary";
import { WatchPush } from "@/components/WatchPush";
import { apiUrl } from "@/lib/api";

const API = apiUrl();

type Session = {
  date: string; kind: string; title: string;
  distance_km: number | null; duration_min: number | null;
  notes: string | null; completed: boolean; is_today: boolean; is_past: boolean;
  items?: (string | number)[][] | null;
  id: string;
  // co faktycznie zrobiono (silownia A/B) i czy to inna sesja niz w planie
  done_kind: string | null; done_title: string | null; swapped: boolean;
};

type ZoneCard = { name: string; hr: string; pace: string; note: string; tone: "go" | "laurel" | "halt" };

type Plan = {
  imported: boolean;
  name?: string;
  race_date?: string;
  days_to_race?: number;
  goal_time?: string;
  target_label?: string;
  zone_cards?: ZoneCard[] | null;
  current_week?: { start: string; end: string; phase: string; desc: string;
                   number?: number; total?: number } | null;
  week_sessions?: Session[];
  long_runs?: { date: string; km: number | null; title: string; completed: boolean }[];
  compliance?: { planned_so_far: number; completed: number; pct: number | null };
  zones?: { easy_hr_cap: number; mp_hr: number[]; mp_pace: string; easy_pace: string };
  rules?: string[];
};

const KIND_LABEL: Record<string, string> = {
  long: "Długi bieg", easy: "Spokojny", mp: "Tempo maratońskie",
  tempo: "Akcent", test: "Test",
  strength_a: "Siłownia A", strength_b: "Siłownia B", strength_c: "Siłownia C",
  mobility: "Mobility", walk: "Spacer", race: "Start",
};
const KIND_COLOR: Record<string, string> = {
  long: C.accent, easy: C.go, mp: C.halt, race: C.halt, tempo: C.halt, test: C.sky,
  strength_a: C.sky, strength_b: C.sky, strength_c: C.sky, mobility: C.muted, walk: C.muted,
};

const DOW = ["niedziela", "poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota"];

export default function PlanPage() {
  const [p, setP] = useState<Plan | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () =>
    fetch(`${API}/api/plan`).then((r) => r.json()).then(setP).catch((e) => setErr(String(e)));

  useEffect(() => { load(); }, []);

  const runImport = async () => {
    setBusy(true);
    try {
      await fetch(`${API}/api/plan/import`, { method: "POST" });
      await load();
    } catch (e) { setErr(String(e)); }
    setBusy(false);
  };

  // zrobiona inna silownia niz w planie - zamiana z sesja tego rodzaju w tym tygodniu
  const realign = async (s: Session) => {
    setBusy(true);
    try {
      const r = await fetch(`${API}/api/plan/realign?session_id=${s.id}`, { method: "POST" });
      const j = await r.json();
      if (!r.ok) setErr(j.detail ?? r.statusText);
      else if (!j.swapped) alert(j.reason);
      await load();
    } catch (e) { setErr(String(e)); }
    setBusy(false);
  };

  if (err) return <main className="max-w-4xl mx-auto p-6" style={{ color: C.halt }}>Błąd: {err}</main>;
  if (!p) return <main className="max-w-4xl mx-auto p-6 text-muted">Wczytuję plan…</main>;

  if (!p.imported) {
    return (
      <main className="max-w-4xl mx-auto px-5 py-8">
        <h1 className="font-display text-3xl mb-3">Plan</h1>
        <div className="bg-card border border-line rounded-lg p-6">
          <p className="text-muted mb-5 max-w-xl">
            Plan {p.name ?? "treningowy"} nie jest jeszcze wgrany. Import doda
            jego sesje do kalendarza i połączy je z treningami pobranymi
            z Garmina. Treningi wykonane wcześniej zostają nietknięte.
          </p>
          <button onClick={runImport} disabled={busy}
            className="px-5 py-2.5 rounded-md border transition-colors disabled:opacity-50"
            style={{ borderColor: C.accent, color: C.accent }}>
            {busy ? "Wgrywam…" : "Wgraj plan"}
          </button>
        </div>
        <Footer />
      </main>
    );
  }

  const longs = (p.long_runs ?? []).filter((l) => l.km && l.km >= 10);
  const week = p.week_sessions ?? [];
  const compliance = p.compliance;

  return (
    <main className="max-w-4xl mx-auto px-5 py-8">
      <header className="flex items-end justify-between mb-6 gap-4">
        <div>
          <h1 className="font-display text-3xl">{p.name}</h1>
          <p className="text-muted text-sm mt-1">
            {p.current_week?.number != null && p.current_week.total
              ? `Tydzień ${p.current_week.number} z ${p.current_week.total} · ` : ""}
            cel: {p.goal_time}
          </p>
        </div>
        <button onClick={runImport} disabled={busy}
          className="text-muted text-xs border border-line rounded px-3 py-1.5
                     hover:text-ink transition-colors disabled:opacity-50">
          {busy ? "…" : "Wgraj ponownie"}
        </button>
      </header>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
        <Tile label={p.target_label ?? "Dni do startu"} value={p.days_to_race ?? "—"} delay={0}
              tone={(p.days_to_race ?? 99) < 14 ? C.halt : C.accent} />
        <Tile label="Faza" value={p.current_week?.phase ?? "poza planem"} delay={40} />
        <Tile label="Zrealizowane sesje"
              value={compliance?.pct != null ? `${compliance.pct}%` : "—"}
              hint={compliance ? `${compliance.completed} z ${compliance.planned_so_far}` : undefined}
              tone={(compliance?.pct ?? 0) >= 80 ? C.go : (compliance?.pct ?? 0) >= 50 ? C.accent : C.halt}
              delay={80} />
        {p.zone_cards
          ? <Tile label="Bieg Z2" value={p.zone_cards[0].hr} unit="bpm" delay={120}
                  hint={p.zone_cards[0].pace} />
          : <Tile label="Tempo docelowe" value={p.zones?.mp_pace ?? "—"} unit="/km" delay={120} />}
      </div>

      <WatchPush />
      <GarminLibrary />

      {/* biezacy tydzien */}
      <Panel
        title="Ten tydzień"
        subtitle={p.current_week
          ? `${p.current_week.desc} · ${p.current_week.start} — ${p.current_week.end}`
          : "Dzisiejsza data wypada poza zakresem planu."}
        helpTitle="Jak czytać ten tydzień"
        help={
          <>
            <p>
              Sesje pochodzą wprost z planu przygotowania. Zaznaczone jako
              wykonane są te, do których udało się dopasować trening pobrany
              z Garmina — zgodność sprawdzana jest po dacie i rodzaju aktywności,
              z tolerancją jednego dnia.
            </p>
            <p>
              Przy siłowni liczy się też, co faktycznie zrobiłeś: trening
              uruchomiony z zegarka albo ćwiczenia wykryte przez zegarek (góra
              czy nogi). Siłownia B w dniu A nie zalicza A — możesz wtedy
              zamienić obie sesje miejscami jednym przyciskiem.
            </p>
            <p>
              Sesje da się przesuwać, gdy zmieni się grafik w pracy — długi
              bieg zostawiamy na dzień z dala od nocki, resztę układamy wokół.
            </p>
            <p>
              Rekomendacja na stronie głównej wybiera spośród sesji z tego
              tygodnia, więc nie zaproponuje treningu spoza planu.
            </p>
          </>
        }>
        {week.length === 0 ? (
          <p className="text-muted text-sm">Brak sesji w tym tygodniu.</p>
        ) : (
          <ul className="divide-y divide-line">
            {week.map((s) => {
              const d = new Date(s.date);
              return (
                <li key={s.date + s.title}
                    className={`py-3 flex gap-4 ${s.is_past && !s.completed && !s.swapped ? "opacity-50" : ""}`}>
                  <div className="w-24 shrink-0">
                    <p className={`text-sm ${s.is_today ? "text-accent" : ""}`}>
                      {DOW[d.getDay()].slice(0, 3)} {d.getDate()}.{d.getMonth() + 1}
                    </p>
                    {s.is_today && <p className="text-xs" style={{ color: C.accent }}>dziś</p>}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="w-1.5 h-1.5 rounded-full shrink-0"
                            style={{ background: KIND_COLOR[s.kind] ?? C.muted }} />
                      <span className="text-sm">{s.title}</span>
                      {s.completed && (
                        <span className="text-xs px-1.5 py-0.5 rounded"
                              style={{ color: C.go, border: `1px solid ${alpha(C.go, 0.25)}` }}>
                          wykonane
                        </span>
                      )}
                      {s.swapped && (
                        <span className="text-xs px-1.5 py-0.5 rounded"
                              style={{ color: C.accent, border: `1px solid ${alpha(C.accent, 0.25)}` }}>
                          zrobiono {KIND_LABEL[s.done_kind!] ?? s.done_kind}
                        </span>
                      )}
                    </div>
                    {s.swapped && (
                      <div className="mt-1.5 text-xs leading-relaxed" style={{ color: C.accent }}>
                        <p>
                          Z zegarka: „{s.done_title ?? "trening siłowy"}” — to {KIND_LABEL[s.done_kind!]},
                          a w planie była {KIND_LABEL[s.kind]}. Sesja nie jest zaliczona,
                          bo {s.kind === "strength_a" ? "nogi" : "góra"} dalej czeka.
                        </p>
                        <button onClick={() => realign(s)} disabled={busy}
                          className="mt-1.5 px-2.5 py-1 rounded border transition-colors disabled:opacity-50"
                          style={{ borderColor: C.accent, color: C.accent }}>
                          Zamień z {KIND_LABEL[s.done_kind!]} z tego tygodnia
                        </button>
                      </div>
                    )}
                    {s.notes && (
                      <p className="text-muted text-xs mt-1 leading-relaxed">{s.notes}</p>
                    )}
                    {s.items && s.items.length > 0 && (
                      <details className="mt-1.5">
                        <summary className="text-xs text-muted cursor-pointer hover:text-ink">
                          {s.items.length} ćwiczeń
                        </summary>
                        <ul className="mt-1.5 space-y-0.5 text-xs">
                          {s.items.map((it, i) => (
                            <li key={i} className="flex gap-2">
                              <span className="text-muted w-14 shrink-0">
                                {it[1]}× {it[2]}{it[3] === "time" ? " s" : ""}
                              </span>
                              <span className="flex-1 min-w-0">
                                {it[0]}
                                {it[5] && <span className="text-muted"> · {it[5]}</span>}
                              </span>
                              {it[4] != null && (
                                <span className="text-muted shrink-0">
                                  przerwa {Number(it[4]) >= 120 ? `${Number(it[4]) / 60} min` : `${it[4]} s`}
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </div>

                  <div className="text-right text-sm text-muted shrink-0">
                    {s.distance_km && <p>{s.distance_km} km</p>}
                    {s.duration_min && <p className="text-xs">{s.duration_min} min</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      {/* progresja longow */}
      <Panel
        title="Progresja długich biegów"
        subtitle="Rdzeń planu. Każdy inny trening można przesunąć, długi bieg musi się odbyć."
        helpTitle="Jak rośnie długi bieg"
        help={
          <>
            <p>
              Długi bieg rośnie o 1 km tygodniowo, a co 3–4 tygodnie wypada
              tydzień lżejszy, w którym się skraca. Cały tydzień biegowy rośnie
              najwyżej o 10 procent.
            </p>
            <p>
              Tempo nie ma znaczenia — liczy się czas na nogach w strefie Z2.
              Powyżej 90 minut bierz żel co 40 minut: to też trening jelit
              przed maratonem jesienią 2027.
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={longs} margin={{ top: 20 }}>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="date" {...{ stroke: C.muted, fontSize: 11 }}
                   tickFormatter={(d: string) => d.slice(5).replace("-", ".")} />
            <YAxis {...{ stroke: C.muted, fontSize: 11 }} unit=" km" />
            <Tooltip {...chartTooltip}
              formatter={(v: number, n, p2) => [`${v} km`, p2.payload.title]} />
            <Bar dataKey="km" radius={[4, 4, 0, 0]}>
              <LabelList dataKey="km" position="top" fill={C.muted} fontSize={11} />
              {longs.map((l, i) => (
                <Cell key={i} fill={l.completed ? C.go : C.line} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <p className="text-muted text-xs mt-2">
          Zielony oznacza wykonane.
        </p>
      </Panel>

      {/* strefy */}
      {p.zone_cards ? (
        <Panel title="Strefy robocze planu"
               subtitle="Tętno liczone metodą Karvonena z tętna maksymalnego i spoczynkowego z profilu.">
          <div className="grid sm:grid-cols-3 gap-4">
            {p.zone_cards.map((z) => (
              <div key={z.name} className="bg-paper border border-line rounded-lg p-4">
                <p className="text-sm mb-1">{z.name}</p>
                <p className="font-display text-2xl" style={{ color: z.tone === "laurel" ? C.accent : C[z.tone] }}>
                  {z.hr} <span className="text-sm text-muted">bpm</span>
                </p>
                <p className="text-muted text-sm mt-1">{z.pace}</p>
                <p className="text-muted text-xs mt-2">{z.note}</p>
              </div>
            ))}
          </div>
        </Panel>
      ) : p.zones && (
        <Panel title="Strefy robocze planu"
               subtitle="Wartości z planu, liczone dla tętna maksymalnego około 190.">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="bg-paper border border-line rounded-lg p-4">
              <p className="text-sm mb-1">Bieg spokojny</p>
              <p className="font-display text-2xl" style={{ color: C.go }}>
                HR &lt; {p.zones.easy_hr_cap}
              </p>
              <p className="text-muted text-sm mt-1">tempo {p.zones.easy_pace} /km</p>
              <p className="text-muted text-xs mt-2">Przerwy marszowe są w porządku.</p>
            </div>
            <div className="bg-paper border border-line rounded-lg p-4">
              <p className="text-sm mb-1">Tempo maratońskie</p>
              <p className="font-display text-2xl" style={{ color: C.halt }}>
                HR {p.zones.mp_hr[0]}–{p.zones.mp_hr[1]}
              </p>
              <p className="text-muted text-sm mt-1">tempo {p.zones.mp_pace} /km</p>
              <p className="text-muted text-xs mt-2">Tylko dwie sesje w całym planie.</p>
            </div>
          </div>
        </Panel>
      )}

      {/* zasady */}
      {p.rules && (
        <Panel title="Zasady planu">
          <ul className="space-y-2.5">
            {p.rules.map((r, i) => (
              <li key={i} className="text-sm flex gap-3">
                <span className="shrink-0" style={{ color: C.accent }}>—</span>
                <span>{r}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <Footer />
    </main>
  );
}
