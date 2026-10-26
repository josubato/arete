"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

/*
  Ankieta treningowa: 4 krotkie kroki. Z odpowiedzi API uklada koszyk tygodnia
  (ile silowni, ile biegow i jakich) i kalorie - dla kont bez wlasnego planu.
  Uzywana w onboardingu i w ustawieniach ("Twoje cele").
*/

export type SurveyData = {
  weight_kg: number | null; height_cm: number | null; birth_year: number | null; sex: "m" | "k" | null;
  goal: "gym" | "run" | "both"; gym_goal: string | null; run_goal: string | null; race_date: string | null;
  body_goal: "lose" | "keep" | "gain"; target_weight_kg: number | null;
  level: "beginner" | "intermediate" | "advanced"; sessions_per_week: number; days: number[];
  session_minutes: number; equipment: "gym" | "home" | "none";
  avoid: string[]; avoid_note: string | null; injuries: string | null;
};

const EMPTY: SurveyData = {
  weight_kg: null, height_cm: null, birth_year: null, sex: null, goal: "both", gym_goal: null, run_goal: null,
  race_date: null, body_goal: "keep", target_weight_kg: null, level: "beginner", sessions_per_week: 3,
  days: [], session_minutes: 60, equipment: "gym", avoid: [], avoid_note: null, injuries: null,
};

const DAYS = ["pn", "wt", "śr", "cz", "pt", "so", "nd"];
const STEPS = ["O Tobie", "Cel", "Tydzień", "Czego unikać"];

function Choice<T extends string | number>({ value, options, onChange, cols = 3 }: {
  value: T | null; options: [T, string, string?][]; onChange: (v: T) => void; cols?: number;
}) {
  return (
    <div className={`grid gap-2 ${cols === 2 ? "grid-cols-2" : cols === 4 ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-1 sm:grid-cols-3"}`}>
      {options.map(([v, label, hint]) => (
        <button key={String(v)} type="button" onClick={() => onChange(v)} aria-pressed={value === v}
                className={`text-left px-3 py-2.5 border-2 transition-colors ${value === v
                  ? "border-ink bg-ink text-paper" : "border-line bg-card hover:border-ink"}`}>
          <b className="block leading-tight">{label}</b>
          {hint && <span className={`text-xs ${value === v ? "text-paper/70" : "text-muted"}`}>{hint}</span>}
        </button>
      ))}
    </div>
  );
}

function Chips({ value, options, onChange }: {
  value: string[]; options: { id: string; label: string }[]; onChange: (v: string[]) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => {
        const on = value.includes(o.id);
        return (
          <button key={o.id} type="button" aria-pressed={on}
                  onClick={() => onChange(on ? value.filter((x) => x !== o.id) : [...value, o.id])}
                  className={`px-3 py-1.5 border-2 text-sm ${on ? "border-ink bg-ink text-paper" : "border-line hover:border-ink"}`}>
            {on ? "✕ " : ""}{o.label}
          </button>
        );
      })}
    </div>
  );
}

const num = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));

export function Survey({ onSaved, onSkip, compact = false }: {
  onSaved: (s: SurveyData) => void; onSkip?: () => void; compact?: boolean;
}) {
  const [s, setS] = useState<SurveyData>(EMPTY);
  const [avoidOptions, setAvoidOptions] = useState<{ id: string; label: string }[]>([]);
  const [step, setStep] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ survey: SurveyData | null; avoid_options: { id: string; label: string }[] }>("/api/survey")
      .then((r) => { setAvoidOptions(r.avoid_options); if (r.survey) setS({ ...EMPTY, ...r.survey }); })
      .catch(() => {});
  }, []);

  const set = <K extends keyof SurveyData>(k: K, v: SurveyData[K]) => setS((x) => ({ ...x, [k]: v }));
  const thisYear = new Date().getFullYear();

  const save = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api<{ survey: SurveyData }>("/api/survey", { method: "PUT", json: s });
      onSaved(r.survey);
    } catch (e) {
      setErr((e as ApiError).message ?? "Nie udało się zapisać. Sprawdź wartości.");
    } finally {
      setBusy(false);
    }
  };

  const runs = s.goal !== "gym";
  const gym = s.goal !== "run";

  return (
    <div>
      {/* kroki */}
      <ol className="grid grid-cols-4 gap-1 mb-6" aria-label="Kroki ankiety">
        {STEPS.map((t, i) => (
          <li key={t}>
            <button type="button" onClick={() => setStep(i)} aria-current={step === i ? "step" : undefined}
                    className="w-full text-left">
              <span className={`block h-1.5 ${i <= step ? "bg-accent" : "bg-track"}`} />
              <span className={`label mt-1.5 block ${step === i ? "text-ink" : ""}`}>{t}</span>
            </button>
          </li>
        ))}
      </ol>

      {step === 0 && (
        <div className="flex flex-col gap-5">
          <p className="text-muted">Z tego liczymy kalorie i białko. Waga z zegarka (jeśli jest) ma pierwszeństwo.</p>
          <div className="grid grid-cols-3 gap-3">
            <label className="label">Waga (kg)
              <input className="field mt-1.5" inputMode="decimal" value={s.weight_kg ?? ""} placeholder="80"
                     onChange={(e) => set("weight_kg", num(e.target.value))} />
            </label>
            <label className="label">Wzrost (cm)
              <input className="field mt-1.5" inputMode="numeric" value={s.height_cm ?? ""} placeholder="180"
                     onChange={(e) => set("height_cm", num(e.target.value))} />
            </label>
            <label className="label">Rok urodzenia
              <input className="field mt-1.5" inputMode="numeric" value={s.birth_year ?? ""} placeholder="2000"
                     max={thisYear - 10} onChange={(e) => set("birth_year", num(e.target.value))} />
            </label>
          </div>
          <div>
            <p className="label mb-2">Płeć (do wzoru na kalorie, możesz pominąć)</p>
            <Choice value={s.sex} cols={3} onChange={(v) => set("sex", v === s.sex ? null : v)}
                    options={[["m", "Mężczyzna"], ["k", "Kobieta"]]} />
          </div>
        </div>
      )}

      {step === 1 && (
        <div className="flex flex-col gap-5">
          <div>
            <p className="label mb-2">Na czym Ci zależy</p>
            <Choice value={s.goal} onChange={(v) => set("goal", v)}
                    options={[["gym", "Siłownia"], ["run", "Bieganie"], ["both", "Jedno i drugie"]]} />
          </div>
          {gym && (
            <div>
              <p className="label mb-2">Cel na siłowni</p>
              <Choice value={s.gym_goal} onChange={(v) => set("gym_goal", v)}
                      options={[["strength", "Siła", "więcej na sztandze"], ["muscle", "Masa mięśniowa", "sylwetka"],
                                ["fitness", "Sprawność i zdrowie", "kręgosłup, kondycja"]]} />
            </div>
          )}
          {runs && (
            <div>
              <p className="label mb-2">Cel w bieganiu</p>
              <Choice value={s.run_goal} cols={4} onChange={(v) => set("run_goal", v)}
                      options={[["general", "Forma"], ["5k", "5 km"], ["10k", "10 km"], ["half", "Półmaraton"], ["marathon", "Maraton"]]} />
              {s.run_goal && s.run_goal !== "general" && (
                <label className="label mt-3 block">Data startu (jeśli masz)
                  <input type="date" className="field mt-1.5 max-w-[220px]" value={s.race_date ?? ""}
                         onChange={(e) => set("race_date", e.target.value || null)} />
                </label>
              )}
            </div>
          )}
          <div>
            <p className="label mb-2">Waga</p>
            <Choice value={s.body_goal} onChange={(v) => set("body_goal", v)}
                    options={[["lose", "Chcę schudnąć"], ["keep", "Utrzymać"], ["gain", "Przytyć"]]} />
            {s.body_goal !== "keep" && (
              <label className="label mt-3 block">Docelowa waga (kg, opcjonalnie)
                <input className="field mt-1.5 max-w-[160px]" inputMode="decimal" value={s.target_weight_kg ?? ""}
                       onChange={(e) => set("target_weight_kg", num(e.target.value))} />
              </label>
            )}
          </div>
          <div>
            <p className="label mb-2">Twój poziom</p>
            <Choice value={s.level} onChange={(v) => set("level", v)}
                    options={[["beginner", "Początkujący", "trenuję < pół roku"], ["intermediate", "Średni", "regularnie od roku+"],
                              ["advanced", "Zaawansowany", "kilka lat, plany, starty"]]} />
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="flex flex-col gap-5">
          <div>
            <p className="label mb-2">Ile treningów w tygodniu</p>
            <div className="grid grid-cols-7 border-2 border-ink">
              {[1, 2, 3, 4, 5, 6, 7].map((n, i) => (
                <button key={n} type="button" onClick={() => set("sessions_per_week", n)} aria-pressed={s.sessions_per_week === n}
                        className={`min-h-[44px] font-semibold ${i ? "border-l-2 border-ink" : ""} ${
                          s.sessions_per_week === n ? "bg-ink text-paper" : "hover:bg-track"}`}>{n}</button>
              ))}
            </div>
          </div>
          <div>
            <p className="label mb-2">W które dni możesz trenować (puste = dowolne)</p>
            <div className="grid grid-cols-7 gap-1.5">
              {DAYS.map((d, i) => {
                const on = s.days.includes(i);
                return (
                  <button key={d} type="button" aria-pressed={on}
                          onClick={() => set("days", on ? s.days.filter((x) => x !== i) : [...s.days, i].sort())}
                          className={`min-h-[44px] border-2 font-semibold ${on ? "border-ink bg-ink text-paper" : "border-line hover:border-ink"}`}>
                    {d}
                  </button>
                );
              })}
            </div>
            {s.days.length > 0 && s.days.length < s.sessions_per_week && (
              <p className="text-sm mt-2" style={{ color: "rgb(var(--accent))" }}>
                Dni: {s.days.length}, treningów: {s.sessions_per_week} - w niektóre dni będą dwa albo plan je skróci.
              </p>
            )}
          </div>
          <div>
            <p className="label mb-2">Ile czasu na trening</p>
            <Choice value={s.session_minutes} cols={4} onChange={(v) => set("session_minutes", v)}
                    options={[[30, "30 min"], [45, "45 min"], [60, "1 h"], [90, "1,5 h"]]} />
          </div>
          {gym && (
            <div>
              <p className="label mb-2">Gdzie trenujesz siłowo</p>
              <Choice value={s.equipment} onChange={(v) => set("equipment", v)}
                      options={[["gym", "Siłownia"], ["home", "Dom, hantle"], ["none", "Bez sprzętu"]]} />
            </div>
          )}
        </div>
      )}

      {step === 3 && (
        <div className="flex flex-col gap-5">
          <div>
            <p className="label mb-2">Czego nie chcesz robić</p>
            <Chips value={s.avoid} options={avoidOptions} onChange={(v) => set("avoid", v)} />
          </div>
          <label className="label">Coś jeszcze (opcjonalnie)
            <input className="field mt-1.5" maxLength={300} value={s.avoid_note ?? ""} placeholder="np. bez bieżni, nie lubię rano"
                   onChange={(e) => set("avoid_note", e.target.value)} />
          </label>
          <label className="label">Kontuzje i ograniczenia (opcjonalnie)
            <textarea className="field mt-1.5 min-h-[72px]" maxLength={300} value={s.injuries ?? ""}
                      placeholder="np. dyskopatia L5/S1, kolano po skręceniu"
                      onChange={(e) => set("injuries", e.target.value)} />
          </label>
          <p className="text-xs text-muted">Widzisz to tylko Ty. Arete nie zastępuje lekarza ani fizjoterapeuty.</p>
        </div>
      )}

      {err && <p className="text-halt mt-4" role="alert">{err}</p>}

      <div className={`flex items-center justify-between gap-3 ${compact ? "mt-6" : "mt-8 border-t border-line pt-5"}`}>
        {step > 0
          ? <button type="button" className="label hover:text-ink" onClick={() => setStep(step - 1)}>← wstecz</button>
          : onSkip ? <button type="button" className="label hover:text-ink" onClick={onSkip}>Później</button> : <span />}
        {step < STEPS.length - 1
          ? <button type="button" className="btn btn-primary" onClick={() => setStep(step + 1)}>Dalej →</button>
          : <button type="button" className="btn btn-primary" disabled={busy} onClick={save}>
              {busy ? "Zapisuję…" : "Zapisz i ułóż plan"}
            </button>}
      </div>
    </div>
  );
}
