"use client";

import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { C, Footer, HelpTip, Panel, Tile } from "@/components/ui";
import { apiUrl } from "@/lib/api";

const API = apiUrl();

type Session = {
  date: string; kind: string; title: string;
  distance_km: number | null; duration_min: number | null;
  notes: string | null; completed: boolean; is_today: boolean; is_past: boolean;
};

type Plan = {
  imported: boolean;
  name?: string;
  race_date?: string;
  days_to_race?: number;
  goal_time?: string;
  current_week?: { start: string; end: string; phase: string; desc: string } | null;
  week_sessions?: Session[];
  long_runs?: { date: string; km: number | null; title: string; completed: boolean }[];
  compliance?: { planned_so_far: number; completed: number; pct: number | null };
  zones?: { easy_hr_cap: number; mp_hr: number[]; mp_pace: string; easy_pace: string };
  rules?: string[];
};

const KIND_LABEL: Record<string, string> = {
  long: "Długi bieg", easy: "Spokojny", mp: "Tempo maratońskie",
  strength_a: "Siłownia A", strength_b: "Siłownia B",
  mobility: "Mobility", walk: "Spacer", race: "Start",
};
const KIND_COLOR: Record<string, string> = {
  long: C.laurel, easy: C.go, mp: C.halt, race: C.halt,
  strength_a: C.sky, strength_b: C.sky, mobility: C.muted, walk: C.muted,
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

  if (err) return <main className="max-w-4xl mx-auto p-6" style={{ color: C.halt }}>Błąd: {err}</main>;
  if (!p) return <main className="max-w-4xl mx-auto p-6 text-muted">Wczytuję plan…</main>;

  if (!p.imported) {
    return (
      <main className="max-w-4xl mx-auto px-5 py-8">
        <h1 className="font-display text-3xl mb-3">Plan</h1>
        <div className="bg-panel border border-line rounded-lg p-6">
          <p className="text-muted mb-5 max-w-xl">
            Plan przygotowania do Silesia Marathon nie jest jeszcze wgrany.
            Import doda 37 sesji od 18 sierpnia do dnia startu i połączy je
            z treningami pobranymi z Garmina.
          </p>
          <button onClick={runImport} disabled={busy}
            className="px-5 py-2.5 rounded-md border transition-colors disabled:opacity-50"
            style={{ borderColor: C.laurel, color: C.laurel }}>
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
            Start {p.race_date} · cel {p.goal_time}
          </p>
        </div>
        <button onClick={runImport} disabled={busy}
          className="text-muted text-xs border border-line rounded px-3 py-1.5
                     hover:text-ivory transition-colors disabled:opacity-50">
          {busy ? "…" : "Wgraj ponownie"}
        </button>
      </header>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
        <Tile label="Dni do startu" value={p.days_to_race ?? "—"} delay={0}
              tone={(p.days_to_race ?? 99) < 14 ? C.halt : C.laurel} />
        <Tile label="Faza" value={p.current_week?.phase ?? "poza planem"} delay={40} />
        <Tile label="Zrealizowane sesje"
              value={compliance?.pct != null ? `${compliance.pct}%` : "—"}
              hint={compliance ? `${compliance.completed} z ${compliance.planned_so_far}` : undefined}
              tone={(compliance?.pct ?? 0) >= 80 ? C.go : (compliance?.pct ?? 0) >= 50 ? C.laurel : C.halt}
              delay={80} />
        <Tile label="Tempo docelowe" value={p.zones?.mp_pace ?? "—"} unit="/km" delay={120} />
      </div>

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
              Plan celowo nie zawiera pracy interwałowej. Przy powrocie po
              dłuższej przerwie intensywność jest głównym czynnikiem ryzyka
              urazu, a w tak krótkim cyklu nie zdąży przynieść korzyści
              wydolnościowych.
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
                    className={`py-3 flex gap-4 ${s.is_past && !s.completed ? "opacity-50" : ""}`}>
                  <div className="w-24 shrink-0">
                    <p className={`text-sm ${s.is_today ? "text-laurel" : ""}`}>
                      {DOW[d.getDay()].slice(0, 3)} {d.getDate()}.{d.getMonth() + 1}
                    </p>
                    {s.is_today && <p className="text-xs" style={{ color: C.laurel }}>dziś</p>}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="w-1.5 h-1.5 rounded-full shrink-0"
                            style={{ background: KIND_COLOR[s.kind] ?? C.muted }} />
                      <span className="text-sm">{s.title}</span>
                      {s.completed && (
                        <span className="text-xs px-1.5 py-0.5 rounded"
                              style={{ color: C.go, border: `1px solid ${C.go}40` }}>
                          wykonane
                        </span>
                      )}
                    </div>
                    {s.notes && (
                      <p className="text-muted text-xs mt-1 leading-relaxed">{s.notes}</p>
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
        helpTitle="Dlaczego progresja jest tak stroma"
        help={
          <>
            <p>
              Skok z 12 do 25 kilometrów w cztery tygodnie to około 30 procent
              tygodniowo, znacznie powyżej często powtarzanej zasady dziesięciu
              procent. To świadomy kompromis wymuszony terminem startu.
            </p>
            <p>
              Rekompensatą jest to, że cała reszta planu jest łatwa: żadnych
              interwałów, żadnej pracy progowej, siłownia bez ciężkich nóg
              i cztery dni wolne albo bardzo lekkie w każdym tygodniu.
            </p>
            <p>
              Zasada dziesięciu procent nie ma zresztą mocnego wsparcia w
              badaniach — bywa cytowana jako reguła, choć próby jej weryfikacji
              dawały mieszane wyniki. Prawdziwym ogranicznikiem jest tolerancja
              tkanek na obciążenie, a jej sygnałem jest ból, nie zmęczenie.
            </p>
            <p>
              Najważniejszy trening to symulacja 13 września: te same buty,
              ten sam strój, ta sama pora startu i to samo odżywianie co
              na zawodach.
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={longs} margin={{ top: 20 }}>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="date" {...{ stroke: C.muted, fontSize: 11 }}
                   tickFormatter={(d: string) => d.slice(5).replace("-", ".")} />
            <YAxis {...{ stroke: C.muted, fontSize: 11 }} unit=" km" />
            <Tooltip
              contentStyle={{ background: C.panel, border: `1px solid ${C.line}`,
                              borderRadius: 8, fontSize: 12 }}
              labelStyle={{ color: C.muted }}
              formatter={(v: number, n, p2) => [`${v} km`, p2.payload.title]} />
            <Bar dataKey="km" radius={[4, 4, 0, 0]}>
              <LabelList dataKey="km" position="top" fill={C.muted} fontSize={11} />
              {longs.map((l, i) => (
                <Cell key={i} fill={l.completed ? C.go : l.km === 25 ? C.laurel : C.line} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <p className="text-muted text-xs mt-2">
          Zielony oznacza wykonane, złoty to symulacja maratonu.
        </p>
      </Panel>

      {/* strefy */}
      {p.zones && (
        <Panel title="Strefy robocze planu"
               subtitle="Wartości z planu, liczone dla tętna maksymalnego około 190.">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="bg-ink border border-line rounded-lg p-4">
              <p className="text-sm mb-1">Bieg spokojny</p>
              <p className="font-display text-2xl" style={{ color: C.go }}>
                HR &lt; {p.zones.easy_hr_cap}
              </p>
              <p className="text-muted text-sm mt-1">tempo {p.zones.easy_pace} /km</p>
              <p className="text-muted text-xs mt-2">Przerwy marszowe są w porządku.</p>
            </div>
            <div className="bg-ink border border-line rounded-lg p-4">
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
                <span className="shrink-0" style={{ color: C.laurel }}>—</span>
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
