"use client";

import { useEffect, useMemo, useState } from "react";
import { C, Footer, HelpTip } from "@/components/ui";
import { apiUrl } from "@/lib/api";

const API = apiUrl();

type Day = {
  date: string;
  sleep_hours: number | null;
  sleep_score: number | null;
  hrv: number | null;
  rhr: number | null;
  body_battery: number | null;
  weight_kg: number | null;
  steps: number | null;
  shift: string | null;
  activities: { type: string; title: string | null; distance_km: number | null;
                duration_min: number | null; avg_hr: number | null;
                completed: boolean; planned: boolean }[];
  planned: { type: string; title: string | null; distance_km: number | null;
             duration_min: number | null; completed: boolean }[];
};

const SHIFT_PL: Record<string, string> = {
  morning: "Ranna", afternoon: "Popołudniowa", night: "Nocna",
  day_off: "Wolne", vacation: "Urlop",
};
const TYPE_PL: Record<string, string> = {
  run: "Bieg", strength: "Siłownia", mobility: "Mobility", other: "Inna",
};
const TYPE_COLOR: Record<string, string> = {
  run: C.go, strength: C.laurel, mobility: C.sky, other: C.muted,
};

const MONTHS = ["styczeń","luty","marzec","kwiecień","maj","czerwiec",
  "lipiec","sierpień","wrzesień","październik","listopad","grudzień"];
const DOW = ["pn","wt","śr","cz","pt","so","nd"];

type Mode = "activity" | "sleep" | "hrv";

export default function Kalendarz() {
  const [data, setData] = useState<Day[] | null>(null);
  const [sel, setSel] = useState<Day | null>(null);
  const [mode, setMode] = useState<Mode>("activity");
  const [days, setDays] = useState(180);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setSel(null);
    fetch(`${API}/api/calendar?days=${days}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.statusText)))
      .then(setData).catch((e) => setErr(String(e)));
  }, [days]);

  /*
    Kazdy miesiac dostaje pelna siatke: puste pola przed pierwszym dnia
    miesiaca (zeby kolumny zgadzaly sie z dniami tygodnia) oraz null tam,
    gdzie brakuje danych. Wczesniej offset liczony byl dla pierwszego dnia
    miesiaca, a dane zaczynaly sie od 4 maja - przez co caly maj byl
    przesuniety o trzy kolumny.
  */
  const months = useMemo(() => {
    if (!data) return [];
    const byDate = new Map(data.map((d) => [d.date, d]));
    const keys = [...new Set(data.map((d) => d.date.slice(0, 7)))].sort();

    return keys.map((ym) => {
      const [y, m] = ym.split("-").map(Number);
      const daysInMonth = new Date(y, m, 0).getDate();
      const offset = (new Date(y, m - 1, 1).getDay() + 6) % 7; // pn = 0

      const cells: (Day | null)[] = Array(offset).fill(null);
      for (let day = 1; day <= daysInMonth; day++) {
        const iso = `${ym}-${String(day).padStart(2, "0")}`;
        cells.push(byDate.get(iso) ?? null);
      }
      while (cells.length % 7 !== 0) cells.push(null);

      return { ym, y, m, cells, offset };
    });
  }, [data]);

  if (err) return <main className="max-w-5xl mx-auto p-6" style={{ color: C.halt }}>Błąd: {err}</main>;
  if (!data) return <main className="max-w-5xl mx-auto p-6 text-muted">Wczytuję kalendarz…</main>;

  const cellStyle = (d: Day): { background: string; border: string } => {
    const none = { background: "transparent", border: `1px solid ${C.line}` };
    if (mode === "activity") {
      if (!d.activities.length) return none;
      const main = d.activities.find((a) => a.type === "run")
        ?? d.activities.find((a) => a.type === "strength") ?? d.activities[0];
      const km = d.activities.reduce((s, a) => s + (a.distance_km ?? 0), 0);
      const strength = Math.min(1, 0.35 + km / 25);
      const col = TYPE_COLOR[main.type] ?? C.muted;
      return { background: col, border: `1px solid ${col}`, ...{ opacity: strength } } as never;
    }
    if (mode === "sleep") {
      if (d.sleep_hours == null) return none;
      const col = d.sleep_hours >= 7 ? C.go : d.sleep_hours >= 6 ? C.laurel : C.halt;
      return { background: col, border: `1px solid ${col}` };
    }
    if (d.hrv == null) return none;
    const col = d.hrv >= 85 ? C.go : d.hrv >= 70 ? C.laurel : C.halt;
    return { background: col, border: `1px solid ${col}` };
  };

  return (
    <main className="max-w-5xl mx-auto px-5 py-8">
      <header className="flex items-end justify-between mb-6 gap-4">
        <div>
          <h1 className="font-display text-3xl">Kalendarz</h1>
          <div className="flex gap-2 mt-2">
            {[90, 180, 365].map((n) => (
              <button key={n} onClick={() => setDays(n)}
                className={`px-2.5 py-0.5 rounded text-xs border transition-colors ${
                  days === n ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
                }`}>{n === 365 ? "rok" : `${n} dni`}</button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {([["activity", "Treningi"], ["sleep", "Sen"], ["hrv", "HRV"]] as [Mode, string][]).map(
            ([k, label]) => (
              <button key={k} onClick={() => { setMode(k); setSel(null); }}
                className={`px-3 py-1 rounded text-sm border transition-colors ${
                  mode === k ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
                }`}>{label}</button>
            ))}
          <HelpTip title="Jak czytać kalendarz">
            <p>
              Kolor pola zależy od wybranego widoku. W widoku treningów kolor
              oznacza rodzaj aktywności, a intensywność koloru rośnie z liczbą
              kilometrów.
            </p>
            <p>
              W widoku snu zielony to 7 godzin i więcej, złoty to 6–7 godzin,
              czerwony poniżej 6. W widoku HRV progi to 85 i 70 ms — dobrane pod
              Twój zakres wartości, nie uniwersalne.
            </p>
            <p>
              Kolor pola pochodzi wyłącznie z aktywności faktycznie wykonanych.
              Sesje z planu treningowego są w osobnej sekcji po kliknięciu dnia
              i oznaczone pustym kółkiem w lewym dolnym rogu.
              Czerwona kropka w prawym górnym rogu to nocka w pracy.
            </p>
          </HelpTip>
        </div>
      </header>

      <div className="grid lg:grid-cols-[1fr,20rem] gap-6 items-start">
        <div>
          {months.map(({ ym, y, m, cells, offset }) => (
            <section key={ym} className="mb-7">
              <h2 className="font-display text-lg mb-3">{MONTHS[m - 1]} {y}</h2>
              <div className="grid grid-cols-7 gap-1.5 mb-1.5">
                {DOW.map((w) => (
                  <span key={w} className="text-muted text-[11px] text-center">{w}</span>
                ))}
              </div>
              <div className="grid grid-cols-7 gap-1.5">
                {cells.map((d, i) => {
                  if (!d) {
                    // pole poza zakresem danych albo przed pierwszym dniem miesiaca
                    const dayNum = i - offset + 1;
                    const inMonth = dayNum >= 1 && dayNum <= new Date(y, m, 0).getDate();
                    return (
                      <span key={`e${i}`}
                            className="aspect-square rounded relative text-[11px]"
                            style={inMonth ? { border: `1px dashed ${C.line}` } : undefined}>
                        {inMonth && (
                          <span className="absolute inset-0 flex items-center justify-center"
                                style={{ color: C.line }}>{dayNum}</span>
                        )}
                      </span>
                    );
                  }
                  const st = cellStyle(d);
                  const active = sel?.date === d.date;
                  return (
                    <button key={d.date} onClick={() => setSel(active ? null : d)}
                      title={d.date}
                      className={`aspect-square rounded relative text-[11px] transition-transform
                                  hover:scale-110 focus:outline-none focus-visible:ring-2
                                  focus-visible:ring-laurel ${active ? "ring-2 ring-laurel" : ""}`}
                      style={st}>
                      <span className="absolute inset-0 flex items-center justify-center
                                       text-ivory mix-blend-difference">
                        {Number(d.date.slice(8))}
                      </span>
                      {d.shift === "night" && (
                        <span className="absolute top-0.5 right-0.5 w-1.5 h-1.5 rounded-full"
                              style={{ background: C.halt }} />
                      )}
                      {d.planned?.length > 0 && !d.activities.length && (
                        <span className="absolute bottom-0.5 left-0.5 w-1.5 h-1.5 rounded-full
                                         border" style={{ borderColor: C.laurel }} />
                      )}
                    </button>
                  );
                })}
              </div>
            </section>
          ))}
        </div>

        {/* panel szczegolow */}
        <aside className="lg:sticky lg:top-20">
          {sel ? (
            <div className="bg-panel border border-line rounded-lg p-5 pop-in">
              <p className="font-display text-xl mb-1">
                {new Date(sel.date).toLocaleDateString("pl-PL",
                  { weekday: "long", day: "numeric", month: "long" })}
              </p>
              {sel.shift && (
                <p className="text-muted text-sm mb-4">Zmiana: {SHIFT_PL[sel.shift] ?? sel.shift}</p>
              )}

              <dl className="space-y-2 text-sm border-t border-line pt-4">
                {[
                  ["Sen", sel.sleep_hours != null ? `${sel.sleep_hours} h` : null],
                  ["Ocena snu", sel.sleep_score],
                  ["HRV", sel.hrv != null ? `${sel.hrv} ms` : null],
                  ["Tętno spoczynkowe", sel.rhr != null ? `${sel.rhr} bpm` : null],
                  ["Body Battery", sel.body_battery],
                  ["Kroki", sel.steps?.toLocaleString("pl-PL")],
                  ["Waga", sel.weight_kg != null ? `${sel.weight_kg} kg` : null],
                ].filter(([, v]) => v != null).map(([k, v]) => (
                  <div key={String(k)} className="flex justify-between">
                    <dt className="text-muted">{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>

              {sel.activities.length > 0 && (
                <div className="border-t border-line mt-4 pt-4">
                  <p className="text-muted text-sm mb-3">Aktywności</p>
                  <ul className="space-y-3">
                    {sel.activities.map((a, i) => (
                      <li key={i} className="text-sm">
                        <div className="flex items-baseline gap-2">
                          <span className="w-1.5 h-1.5 rounded-full shrink-0"
                                style={{ background: TYPE_COLOR[a.type] }} />
                          <span>{a.title || TYPE_PL[a.type]}</span>
                        </div>
                        <p className="text-muted text-xs ml-3.5">
                          {[a.distance_km && `${a.distance_km} km`,
                            a.duration_min && `${a.duration_min} min`,
                            a.avg_hr && `${a.avg_hr} bpm`].filter(Boolean).join(" · ")}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {!sel.activities.length && (
                <p className="text-muted text-sm border-t border-line mt-4 pt-4">
                  Brak wykonanych aktywności.
                </p>
              )}

              {sel.planned?.length > 0 && (
                <div className="border-t border-line mt-4 pt-4">
                  <p className="text-muted text-sm mb-3">Zaplanowane</p>
                  <ul className="space-y-2">
                    {sel.planned.map((a, i) => (
                      <li key={i} className="text-sm flex items-baseline gap-2">
                        <span className="w-1.5 h-1.5 rounded-full shrink-0 border"
                              style={{ borderColor: TYPE_COLOR[a.type], background: "transparent" }} />
                        <span className={a.completed ? "" : "text-muted"}>
                          {a.title || TYPE_PL[a.type]}
                        </span>
                        {a.completed && (
                          <span className="text-xs" style={{ color: C.go }}>wykonane</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : (
            <div className="bg-panel border border-line rounded-lg p-5 text-muted text-sm">
              Wybierz dzień z kalendarza, żeby zobaczyć metryki i aktywności.
            </div>
          )}
        </aside>
      </div>

      <Footer />
    </main>
  );
}
