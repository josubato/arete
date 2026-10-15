"use client";

import { useEffect, useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { C, Footer, Panel, Tile } from "@/components/ui";
import { apiUrl } from "@/lib/api";

const API = apiUrl();
const short = (d: string) => d.slice(5).replace("-", ".");

const axis = { stroke: C.muted, fontSize: 11 };
const tip = {
  contentStyle: { background: C.panel, border: `1px solid ${C.line}`, borderRadius: 8, fontSize: 12 },
  labelStyle: { color: C.muted },
};

const SHIFT_PL: Record<string, string> = {
  morning: "Ranna", afternoon: "Popołudniowa", night: "Nocna",
  day_off: "Wolne", vacation: "Urlop",
};

type Sleep = {
  available: boolean;
  series: { date: string; hours: number | null; score: number | null;
            deep_min: number | null; avg7: number | null; shift: string | null;
            debt: number | null }[];
  weekly: { week: string; avg: number; debt: number; nights: number }[];
  by_shift: { shift: string; avg: number; nights: number }[];
  impact: { short_nights_avg_h: number; long_nights_avg_h: number;
            hrv_after_short: number; hrv_after_long: number;
            diff_pct: number | null; n: number } | null;
  summary: {
    avg_h: number; median_h: number; avg_score: number | null;
    avg_deep_min: number | null; nights: number; under_6h: number;
    under_6h_pct: number; under_7h_pct: number; over_7h_pct: number;
    worst_streak: number; total_debt_h: number; target_h: number;
  };
};

export default function Sen() {
  const [d, setD] = useState<Sleep | null>(null);
  const [days, setDays] = useState(180);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setD(null);
    fetch(`${API}/api/analytics?days=${days}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.statusText)))
      .then((j) => setD(j.sleep))
      .catch((e) => setErr(String(e)));
  }, [days]);

  if (err) return <main className="max-w-5xl mx-auto p-6" style={{ color: C.halt }}>Błąd: {err}</main>;
  if (!d) return <main className="max-w-5xl mx-auto p-6 text-muted">Wczytuję dane o śnie…</main>;
  if (!d.available) return (
    <main className="max-w-5xl mx-auto p-6">
      <p className="text-muted">Brak danych o śnie w tym zakresie. Uruchom synchronizację z Garminem.</p>
    </main>
  );

  const s = d.summary;
  const tone = s.avg_h >= 7 ? C.go : s.avg_h >= 6.5 ? C.laurel : C.halt;

  return (
    <main className="max-w-5xl mx-auto px-5 py-8">
      <header className="flex items-end justify-between mb-6">
        <div>
          <h1 className="font-display text-3xl">Sen</h1>
          <p className="text-muted text-sm mt-1">
            {s.nights} nocy w zakresie, cel {s.target_h} h
          </p>
        </div>
        <div className="flex gap-2">
          {[30, 90, 180, 365].map((n) => (
            <button key={n} onClick={() => setDays(n)}
              className={`px-3 py-1 rounded text-sm border transition-colors ${
                days === n ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
              }`}>{n === 365 ? "rok" : `${n} dni`}</button>
          ))}
        </div>
      </header>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
        <Tile label="Średnia długość" value={s.avg_h.toFixed(2)} unit="h" tone={tone} delay={0} />
        <Tile label="Nocy poniżej 6 h" value={`${s.under_6h_pct}%`}
              hint={`${s.under_6h} z ${s.nights}`}
              tone={s.under_6h_pct > 30 ? C.halt : C.ivory} delay={40} />
        <Tile label="Nocy 7 h i więcej" value={`${s.over_7h_pct}%`}
              tone={s.over_7h_pct < 30 ? C.halt : C.go} delay={80} />
        <Tile label="Najdłuższa seria krótkich nocy" value={s.worst_streak} unit="dni"
              tone={s.worst_streak > 4 ? C.halt : C.ivory} delay={120} />
      </div>

      <Panel
        title="Długość snu"
        subtitle={`Słupki to pojedyncze noce, linia to średnia z 7 dni. Linia pozioma oznacza cel ${s.target_h} h.`}
        helpTitle="Jak czytać ten wykres"
        help={
          <>
            <p>
              Pojedyncza noc niewiele mówi — organizm radzi sobie z okazjonalnym
              niedoborem. Znaczenie ma linia średniej: jeśli utrzymuje się poniżej
              celu przez tygodnie, deficyt się kumuluje.
            </p>
            <p>
              Zalecenia dla dorosłych mówią o 7–9 godzinach, a osoby regularnie
              trenujące zwykle potrzebują górnej części tego zakresu, bo w czasie
              snu głębokiego zachodzi większość procesów naprawczych i wydzielanie
              hormonu wzrostu.
            </p>
            <p>
              Przewlekły niedobór snu wiąże się z gorszą adaptacją treningową,
              większym ryzykiem kontuzji, zaburzeniem gospodarki hormonalnej
              regulującej apetyt oraz utrudnionym utrzymaniem masy mięśniowej
              w deficycie kalorycznym.
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={250}>
          <AreaChart data={d.series}>
            <defs>
              <linearGradient id="sleepFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={C.sky} stopOpacity={0.3} />
                <stop offset="100%" stopColor={C.sky} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
            <YAxis {...axis} unit=" h" domain={[0, "auto"]} />
            <Tooltip {...tip}
              formatter={(v: number, n) => [v, n === "hours" ? "Sen" : "Średnia 7 dni"]} />
            <ReferenceLine y={s.target_h} stroke={C.go} strokeDasharray="4 4" strokeOpacity={0.6} />
            <Area type="monotone" dataKey="hours" stroke={C.sky} fill="url(#sleepFill)"
                  strokeWidth={1} name="hours" />
            <Area type="monotone" dataKey="avg7" stroke={C.laurel} fill="none"
                  strokeWidth={2} name="avg7" />
          </AreaChart>
        </ResponsiveContainer>
      </Panel>

      <Panel
        title="Dług tygodniowy"
        subtitle={`Ile godzin zabrakło do celu ${s.target_h} h w każdym tygodniu.`}
        helpTitle="Czym jest dług senny"
        help={
          <>
            <p>
              Dług to suma różnic między celem a rzeczywistą długością snu.
              Tydzień z siedmioma nocami po 6 h przy celu 7,5 h daje 10,5 h długu.
            </p>
            <p>
              Badania nad odsypianiem pokazują, że część skutków niedoboru można
              odrobić dłuższym snem w kolejnych dniach, ale nie wszystkie —
              zwłaszcza te dotyczące wrażliwości insulinowej i funkcji poznawczych.
              Traktuj to jako wskaźnik trendu, nie jako księgowość, którą da się
              wyzerować jednym weekendem.
            </p>
            <p className="text-xs">
              Łączny dług w tym zakresie: <b className="text-ivory">{s.total_debt_h} h</b>
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={190}>
          <BarChart data={d.weekly}>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="week" tickFormatter={short} {...axis} minTickGap={20} />
            <YAxis {...axis} unit=" h" />
            <Tooltip {...tip}
              formatter={(v: number, n, p) => [`${v} h długu (śr. ${p.payload.avg} h)`, "Tydzień"]} />
            <Bar dataKey="debt" radius={[4, 4, 0, 0]}>
              {d.weekly.map((w, i) => (
                <Cell key={i} fill={w.debt > 10 ? C.halt : w.debt > 4 ? C.laurel : C.go} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Panel>

      {d.by_shift.length > 0 && (
        <Panel title="Sen a zmiana w pracy"
               subtitle="Średnia długość snu w podziale na typ zmiany.">
          <div className="space-y-3">
            {d.by_shift.map((b) => (
              <div key={b.shift} className="flex items-center gap-4">
                <span className="w-32 text-sm">{SHIFT_PL[b.shift] ?? b.shift}</span>
                <div className="flex-1 h-6 bg-ink rounded overflow-hidden">
                  <div className="h-full rounded transition-all"
                       style={{ width: `${Math.min(100, (b.avg / 9) * 100)}%`,
                                background: b.avg >= 7 ? C.go : b.avg >= 6 ? C.laurel : C.halt }} />
                </div>
                <span className="w-24 text-sm text-right">
                  <b>{b.avg} h</b>
                  <span className="text-muted text-xs ml-1">({b.nights})</span>
                </span>
              </div>
            ))}
          </div>
        </Panel>
      )}

      {d.impact && (
        <Panel title="Wpływ snu na regenerację"
               subtitle="Porównanie HRV następnego dnia po najkrótszych i najdłuższych nocach."
               helpTitle="Jak liczony jest ten wpływ"
               help={
                 <>
                   <p>
                     Noce z zakresu zostały posortowane według długości i podzielone
                     na trzy części. Porównana jest średnia HRV dnia następnego po
                     nocach z dolnej i górnej jednej trzeciej.
                   </p>
                   <p>
                     To porównanie obserwacyjne, nie eksperyment. Na HRV wpływa też
                     obciążenie treningowe, alkohol, infekcje i stres — krótki sen
                     może być skutkiem tych samych czynników, a nie ich przyczyną.
                   </p>
                 </>
               }>
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="bg-ink border border-line rounded-lg p-5">
              <p className="text-muted text-sm mb-1">
                Po krótkich nocach (śr. {d.impact.short_nights_avg_h} h)
              </p>
              <p className="font-display text-3xl" style={{ color: C.halt }}>
                {d.impact.hrv_after_short} <span className="text-base text-muted">ms</span>
              </p>
            </div>
            <div className="bg-ink border border-line rounded-lg p-5">
              <p className="text-muted text-sm mb-1">
                Po długich nocach (śr. {d.impact.long_nights_avg_h} h)
              </p>
              <p className="font-display text-3xl" style={{ color: C.go }}>
                {d.impact.hrv_after_long} <span className="text-base text-muted">ms</span>
              </p>
            </div>
          </div>
          {d.impact.diff_pct !== null && (
            <p className="text-sm mt-4">
              Różnica: <b style={{ color: d.impact.diff_pct > 0 ? C.go : C.halt }}>
                {d.impact.diff_pct > 0 ? "+" : ""}{d.impact.diff_pct}%
              </b>
              <span className="text-muted"> na korzyść dłuższych nocy, n = {d.impact.n}</span>
            </p>
          )}
        </Panel>
      )}

      <Footer />
    </main>
  );
}
