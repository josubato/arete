"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { C, Footer, Panel, Tile } from "@/components/ui";
import { apiUrl } from "@/lib/api";

const API = apiUrl();
const short = (d: string) => d.slice(5).replace("-", ".");
const todayLocal = () => new Date().toLocaleDateString("sv-SE"); // RRRR-MM-DD w strefie przegladarki

const axis = { stroke: C.muted, fontSize: 11 };
const tip = {
  contentStyle: { background: C.panel, border: `1px solid ${C.line}`, borderRadius: 8, fontSize: 12 },
  labelStyle: { color: C.muted },
};

/*
  lower: czy spadek jest pozadany. true - miejsca, gdzie odklada sie tluszcz
  (spadek na zielono), null - miejsca, gdzie przy redukcji chcemy utrzymac
  miesnie (zmiana bez oceny kolorem, bo spadek moze byc i tluszczem, i miesniem).
*/
const FIELDS = [
  { key: "weight_kg",    label: "Waga",           unit: "kg", lower: true,  hint: "rano, na czczo, po toalecie" },
  { key: "belly_cm",     label: "Brzuch",         unit: "cm", lower: true,  hint: "na wysokości pępka, bez wciągania" },
  { key: "waist_cm",     label: "Talia",          unit: "cm", lower: true,  hint: "najwęższe miejsce, nad pępkiem" },
  { key: "hip_cm",       label: "Biodra",         unit: "cm", lower: true,  hint: "najszersze miejsce pośladków" },
  { key: "chest_cm",     label: "Klatka",         unit: "cm", lower: null,  hint: "na linii sutków, po wydechu" },
  { key: "arm_cm",       label: "Ramię",          unit: "cm", lower: null,  hint: "najszerszy biceps, rozluźniony" },
  { key: "thigh_cm",     label: "Udo",            unit: "cm", lower: null,  hint: "najszersze miejsce, pod pośladkiem" },
  { key: "calf_cm",      label: "Łydka",          unit: "cm", lower: null,  hint: "najszersze miejsce" },
  { key: "neck_cm",      label: "Szyja",          unit: "cm", lower: null,  hint: "tuż pod krtanią" },
  { key: "body_fat_pct", label: "Tłuszcz z wagi", unit: "%",  lower: true,  hint: "opcjonalnie, jeśli waga mierzy" },
] as const;

type FieldKey = (typeof FIELDS)[number]["key"];

type Measurement = { date: string; notes: string | null } & Record<FieldKey, number | null> & {
  est_body_fat_pct: number | null;
  fat_mass_kg: number | null;
  lean_mass_kg: number | null;
  waist_to_height: number | null;
};

type Form = { date: string; notes: string } & Record<FieldKey, string>;

const emptyForm = (date = todayLocal()): Form => ({
  date, notes: "",
  ...(Object.fromEntries(FIELDS.map((f) => [f.key, ""])) as Record<FieldKey, string>),
});

const CIRCUMFERENCES = FIELDS.filter((f) => f.unit === "cm");
const LINE_COLORS = [C.laurel, C.sky, C.go, C.halt, "#A98BC9", "#D98E5A", "#7FC6C2", "#C9C27F", C.muted];

function fmt(v: number | null | undefined, digits = 1) {
  return v === null || v === undefined ? "–" : v.toFixed(digits).replace(".", ",");
}

function deltaTone(delta: number, lower: boolean | null) {
  if (lower === null || Math.abs(delta) < 0.05) return C.muted;
  return (delta < 0) === lower ? C.go : C.halt;
}

function Delta({ delta, lower, unit }: { delta: number | null; lower: boolean | null; unit?: string }) {
  if (delta === null) return null;
  const sign = delta > 0 ? "+" : delta < 0 ? "−" : "±";
  return (
    <span className="text-xs ml-1" style={{ color: deltaTone(delta, lower) }}>
      {sign}{fmt(Math.abs(delta))}{unit ? ` ${unit}` : ""}
    </span>
  );
}

export default function Pomiary() {
  const [rows, setRows] = useState<Measurement[] | null>(null);
  const [goal, setGoal] = useState<number | null>(null);
  const [height, setHeight] = useState<number | null>(null);
  const [form, setForm] = useState<Form>(emptyForm());
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [shown, setShown] = useState<FieldKey[]>(["belly_cm", "waist_cm", "hip_cm", "arm_cm", "thigh_cm"]);

  const load = () =>
    fetch(`${API}/api/measurements`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.statusText)))
      .then(setRows)
      .catch((e) => setErr(String(e)));

  useEffect(() => {
    load();
    fetch(`${API}/api/profile`).then((r) => r.json()).then((p) => {
      if (p?.goal_weight_kg) setGoal(Number(p.goal_weight_kg));
      if (p?.height_cm) setHeight(Number(p.height_cm));
    }).catch(() => {});
  }, []);

  // wybranie daty, dla ktorej jest juz wpis, wczytuje go do edycji
  const pickDate = (date: string) => {
    const existing = rows?.find((r) => r.date === date);
    if (!existing) {
      // nowy wpis: zmiana daty nie kasuje wpisanych liczb, chyba ze wlasnie
      // edytowalismy istniejacy pomiar - wtedy zaczynamy od pustego formularza
      setForm((f) => (editing ? emptyForm(date) : { ...f, date }));
      return;
    }
    setForm({
      date, notes: existing.notes ?? "",
      ...(Object.fromEntries(FIELDS.map((f) => [
        f.key, existing[f.key] === null ? "" : String(existing[f.key]).replace(".", ","),
      ])) as Record<FieldKey, string>),
    });
  };

  const editing = rows?.some((r) => r.date === form.date) ?? false;

  const save = async () => {
    const payload: Record<string, unknown> = { date: form.date, notes: form.notes.trim() || null };
    for (const f of FIELDS) {
      const raw = form[f.key].trim().replace(",", ".");
      if (raw === "") { payload[f.key] = null; continue; }
      const n = Number(raw);
      if (!Number.isFinite(n) || n <= 0) {
        setMsg({ text: `${f.label}: "${form[f.key]}" to nie jest poprawna liczba`, ok: false });
        return;
      }
      payload[f.key] = n;
    }
    if (FIELDS.every((f) => payload[f.key] === null)) {
      setMsg({ text: "Wpisz przynajmniej jeden pomiar", ok: false });
      return;
    }
    setSaving(true);
    setMsg(null);
    try {
      const r = await fetch(`${API}/api/measurements`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!r.ok) throw new Error(await r.text());
      await load();
      setMsg({ text: editing ? "Zaktualizowano pomiar" : "Zapisano pomiar", ok: true });
    } catch (e) {
      setMsg({ text: `Nie udało się zapisać: ${String(e).slice(0, 120)}`, ok: false });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (date: string) => {
    if (!confirm(`Usunąć pomiar z ${date}?`)) return;
    await fetch(`${API}/api/measurements/${date}`, { method: "DELETE" });
    await load();
    if (form.date === date) setForm(emptyForm(date));
  };

  // pierwsza i ostatnia znana wartosc kazdego pola - do kafelkow "od startu"
  const stats = useMemo(() => {
    const first = (k: keyof Measurement) => rows?.find((r) => r[k] !== null)?.[k] as number | undefined;
    const last = (k: keyof Measurement) =>
      [...(rows ?? [])].reverse().find((r) => r[k] !== null)?.[k] as number | undefined;
    const pair = (k: keyof Measurement) => {
      const a = first(k), b = last(k);
      return { now: b ?? null, delta: a !== undefined && b !== undefined ? b - a : null };
    };
    return {
      weight: pair("weight_kg"), belly: pair("belly_cm"),
      fat: pair("est_body_fat_pct"), lean: pair("lean_mass_kg"),
      fatMass: pair("fat_mass_kg"),
    };
  }, [rows]);

  if (err) return <main className="max-w-5xl mx-auto p-6" style={{ color: C.halt }}>Błąd: {err}</main>;
  if (!rows) return <main className="max-w-5xl mx-auto p-6 text-muted">Wczytuję pomiary…</main>;

  const toGoal = goal && stats.weight.now ? stats.weight.now - goal : null;
  const history = [...rows].reverse();

  return (
    <main className="max-w-5xl mx-auto px-5 py-8">
      <header className="mb-6">
        <h1 className="font-display text-3xl">Pomiary</h1>
        <p className="text-muted text-sm mt-1">
          Waga i obwody ciała. Zmiany liczone od pierwszego wpisu
          {rows.length > 0 && ` (${rows[0].date})`}.
        </p>
      </header>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
        <Tile label="Waga" value={fmt(stats.weight.now)} unit="kg" delay={0}
              hint={toGoal !== null ? `do celu ${fmt(toGoal)} kg` : undefined}
              tone={stats.weight.delta !== null ? deltaTone(stats.weight.delta, true) : undefined} />
        <Tile label="Brzuch (pępek)" value={fmt(stats.belly.now)} unit="cm" delay={40}
              hint={stats.belly.delta !== null ? `${stats.belly.delta > 0 ? "+" : ""}${fmt(stats.belly.delta)} cm od startu` : undefined}
              tone={stats.belly.delta !== null ? deltaTone(stats.belly.delta, true) : undefined} />
        <Tile label="Tłuszcz (szacunek)" value={fmt(stats.fat.now)} unit="%" delay={80}
              hint={stats.fatMass.now !== null ? `${fmt(stats.fatMass.now)} kg tłuszczu` : "wpisz brzuch i szyję"} />
        <Tile label="Masa beztłuszczowa" value={fmt(stats.lean.now)} unit="kg" delay={120}
              hint={stats.lean.delta !== null ? `${stats.lean.delta > 0 ? "+" : ""}${fmt(stats.lean.delta)} kg od startu` : undefined}
              tone={stats.lean.delta !== null && stats.lean.delta < -1 ? C.halt : undefined} />
      </div>

      <Panel
        title={editing ? `Edycja pomiaru z ${form.date}` : "Nowy pomiar"}
        subtitle="Wpisz to, co zmierzyłeś — puste pola zostaną pominięte. Przecinek albo kropka, bez różnicy."
        helpTitle="Jak mierzyć, żeby wyniki były porównywalne"
        help={
          <>
            <p>
              Zawsze w tych samych warunkach: rano, na czczo, po toalecie, przed
              treningiem. Waga codziennie albo kilka razy w tygodniu, obwody co 1–2 tygodnie
              — częściej nie ma sensu, bo zmiany giną w błędzie pomiaru.
            </p>
            <p>
              Miękka taśma krawiecka przyłożona płasko, przylega do skóry, ale jej
              nie wciska. Mięśnie rozluźnione, brzuch nie wciągnięty, pomiar po
              spokojnym wydechu. Kończyny zawsze po tej samej (prawej) stronie.
            </p>
            <p>
              Szacunek tłuszczu liczony jest wzorem US Navy z obwodu brzucha, szyi
              i wzrostu z profilu. Pojedynczy wynik może mylić się o kilka punktów
              procentowych, ale trend przy powtarzalnym mierzeniu jest wiarygodny.
            </p>
          </>
        }>
        <div className="flex flex-wrap items-end gap-3 mb-4">
          <label className="text-sm">
            <span className="block text-muted text-xs mb-1">Data</span>
            <input type="date" value={form.date} max={todayLocal()}
                   onChange={(e) => pickDate(e.target.value)}
                   className="bg-ink border border-line rounded px-3 py-2 text-sm focus:outline-none focus:border-laurel" />
          </label>
          {editing && (
            <button onClick={() => setForm(emptyForm())}
                    className="px-3 py-2 rounded text-sm border border-line text-muted hover:text-ivory">
              Nowy wpis
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 mb-4">
          {FIELDS.map((f) => (
            <label key={f.key} className="text-sm">
              <span className="block text-xs mb-1">
                {f.label} <span className="text-muted">({f.unit})</span>
              </span>
              <input type="text" inputMode="decimal" value={form[f.key]}
                     onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                     className="w-full bg-ink border border-line rounded px-3 py-2 text-sm focus:outline-none focus:border-laurel" />
              <span className="block text-muted text-[11px] mt-1 leading-tight">{f.hint}</span>
            </label>
          ))}
        </div>

        <label className="block text-sm mb-4">
          <span className="block text-muted text-xs mb-1">Notatka (opcjonalnie)</span>
          <input type="text" value={form.notes} placeholder="np. po nocce, po dniu ładowania węgli"
                 onChange={(e) => setForm({ ...form, notes: e.target.value })}
                 className="w-full bg-ink border border-line rounded px-3 py-2 text-sm focus:outline-none focus:border-laurel" />
        </label>

        <div className="flex items-center gap-4">
          <button onClick={save} disabled={saving}
                  className="px-5 py-2 rounded text-sm font-medium transition-opacity disabled:opacity-50"
                  style={{ background: C.laurel, color: C.ink }}>
            {saving ? "Zapisuję…" : editing ? "Zapisz zmiany" : "Zapisz pomiar"}
          </button>
          {msg && <span className="text-sm" style={{ color: msg.ok ? C.go : C.halt }}>{msg.text}</span>}
        </div>
      </Panel>

      {rows.length === 0 ? (
        <p className="text-muted text-sm">Brak pomiarów. Pierwszy wpis będzie punktem odniesienia.</p>
      ) : (
        <>
          <Panel
            title="Waga i skład ciała"
            subtitle="Masa beztłuszczowa powinna stać w miejscu, gdy waga i masa tłuszczu spadają."
            helpTitle="Dlaczego masa beztłuszczowa"
            help={
              <>
                <p>
                  Waga minus szacowana masa tłuszczu. Obejmuje mięśnie, ale też wodę
                  i glikogen, więc po dniu z dużą ilością węglowodanów potrafi skoczyć
                  o kilogram.
                </p>
                <p>
                  Liczy się kierunek w skali tygodni: jeśli przez miesiąc spada wyraźnie
                  szybciej niż masa tłuszczu, deficyt jest za duży albo za mało białka
                  i treningu siłowego.
                </p>
              </>
            }>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={rows}>
                <CartesianGrid stroke={C.line} vertical={false} />
                <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={30} />
                <YAxis {...axis} unit=" kg" domain={["auto", "auto"]} />
                <Tooltip {...tip} formatter={(v: number) => `${fmt(v)} kg`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {goal && <ReferenceLine y={goal} stroke={C.go} strokeDasharray="4 4" strokeOpacity={0.6} />}
                <Line type="monotone" dataKey="weight_kg" name="Waga" stroke={C.laurel}
                      strokeWidth={2} dot={{ r: 3 }} connectNulls />
                <Line type="monotone" dataKey="lean_mass_kg" name="Masa beztłuszczowa" stroke={C.go}
                      strokeWidth={1.5} dot={{ r: 2 }} connectNulls />
                <Line type="monotone" dataKey="fat_mass_kg" name="Masa tłuszczu" stroke={C.halt}
                      strokeWidth={1.5} dot={{ r: 2 }} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </Panel>

          <Panel title="Obwody" subtitle="Kliknij nazwę, żeby pokazać lub ukryć linię.">
            <div className="flex flex-wrap gap-2 mb-4">
              {CIRCUMFERENCES.map((f, i) => {
                const on = shown.includes(f.key);
                return (
                  <button key={f.key}
                          onClick={() => setShown(on ? shown.filter((k) => k !== f.key) : [...shown, f.key])}
                          className="px-3 py-1 rounded text-sm border transition-colors"
                          style={on ? { color: LINE_COLORS[i], borderColor: LINE_COLORS[i] }
                                    : { color: C.muted, borderColor: C.line }}>
                    {f.label}
                  </button>
                );
              })}
            </div>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={rows}>
                <CartesianGrid stroke={C.line} vertical={false} />
                <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={30} />
                <YAxis {...axis} unit=" cm" domain={["auto", "auto"]} />
                <Tooltip {...tip} formatter={(v: number) => `${fmt(v)} cm`} />
                {CIRCUMFERENCES.map((f, i) => shown.includes(f.key) && (
                  <Line key={f.key} type="monotone" dataKey={f.key} name={f.label}
                        stroke={LINE_COLORS[i]} strokeWidth={1.5} dot={{ r: 2 }} connectNulls />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </Panel>

          <Panel title="Historia" subtitle="Zmiana względem poprzedniego pomiaru tej samej partii. Kliknij wiersz, żeby go edytować.">
            <div className="overflow-x-auto -mx-5 px-5">
              <table className="w-full text-sm whitespace-nowrap">
                <thead>
                  <tr className="text-muted text-xs text-left">
                    <th className="py-2 pr-4 font-normal">Data</th>
                    {FIELDS.map((f) => <th key={f.key} className="py-2 pr-4 font-normal">{f.label}</th>)}
                    <th className="py-2 pr-4 font-normal">Tłuszcz*</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {history.map((r, idx) => {
                    const older = history.slice(idx + 1);
                    const prevOf = (k: FieldKey) => older.find((o) => o[k] !== null)?.[k] ?? null;
                    return (
                      <tr key={r.date} onClick={() => { pickDate(r.date); window.scrollTo({ top: 0, behavior: "smooth" }); }}
                          className={`border-t border-line cursor-pointer hover:bg-ink ${r.date === form.date ? "bg-ink" : ""}`}>
                        <td className="py-2 pr-4">
                          {r.date}
                          {r.notes && <span className="block text-muted text-[11px] max-w-[12rem] truncate">{r.notes}</span>}
                        </td>
                        {FIELDS.map((f) => {
                          const v = r[f.key];
                          const p = prevOf(f.key);
                          return (
                            <td key={f.key} className="py-2 pr-4">
                              {fmt(v)}
                              {v !== null && p !== null && <Delta delta={v - p} lower={f.lower} />}
                            </td>
                          );
                        })}
                        <td className="py-2 pr-4 text-muted">{r.est_body_fat_pct !== null ? `${fmt(r.est_body_fat_pct)}%` : "–"}</td>
                        <td className="py-2 text-right">
                          <button onClick={(e) => { e.stopPropagation(); remove(r.date); }}
                                  aria-label={`Usuń pomiar z ${r.date}`}
                                  className="text-muted hover:text-halt text-xs px-2">usuń</button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="text-muted text-xs mt-3">
              * szacunek US Navy z obwodu brzucha, szyi i wzrostu
              {height ? ` (${height} cm z profilu)` : " — uzupełnij wzrost w profilu"}.
              Zielony to zmiana w dobrą stronę; przy ramieniu, klatce, udach, łydkach
              i szyi zmiana nie jest oceniana kolorem, bo spadek może oznaczać zarówno tłuszcz, jak i mięśnie.
            </p>
          </Panel>
        </>
      )}

      <Footer />
    </main>
  );
}
