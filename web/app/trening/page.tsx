"use client";

import { useEffect, useMemo, useState } from "react";
import { apiUrl } from "@/lib/api";
import { Anatomy, AnatomyLegend, type MuscleLoad } from "@/components/Anatomy";
import { C, Footer, HelpTip } from "@/components/ui";

const API = apiUrl();

type Exercise = {
  name: string; group: string; category: string; garmin_name: string;
  primary: string[]; secondary: string[];
  default_sets: number; default_reps: number; mode: string; default_rest: number;
  note: string | null; garmin_verified: boolean;
};

type Picked = { name: string; sets: number; reps: number; rest: number; weight_kg?: number | null };

type Saved = {
  id: string; name: string; exercises: Picked[];
  scheduled_for: string | null; pushed_at: string | null;
  garmin_workout_id: string | null;
};

const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const wikiUrl = (n: string) =>
  `https://musclewiki.com/pl-pl/search?q=${encodeURIComponent(n)}`;

export default function Kreator() {
  const [lib, setLib] = useState<{ exercises: Exercise[]; muscles: Record<string, string>; groups: string[] } | null>(null);
  const [picked, setPicked] = useState<Picked[]>([]);
  const [load, setLoad] = useState<MuscleLoad>({});
  const [sex, setSex] = useState<"male" | "female">("male");
  const [group, setGroup] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [name, setName] = useState("");
  const [when, setWhen] = useState("");
  const [saved, setSaved] = useState<Saved[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API}/api/exercises`).then((r) => r.json()).then(setLib).catch(() => {});
    loadSaved();
  }, []);

  const loadSaved = () =>
    fetch(`${API}/api/custom-workouts`).then((r) => r.json()).then(setSaved).catch(() => {});

  // przeliczenie obciazenia przy kazdej zmianie zestawu
  useEffect(() => {
    if (!picked.length) { setLoad({}); return; }
    fetch(`${API}/api/exercises/load`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(picked.map((p) => ({ name: p.name, sets: p.sets }))),
    }).then((r) => r.json()).then((d) => setLoad(d.load || {})).catch(() => {});
  }, [picked]);

  const visible = useMemo(() => {
    if (!lib) return [];
    const needle = norm(q.trim());
    return lib.exercises.filter((e) => {
      if (group && e.group !== group) return false;
      if (!needle) return true;
      return norm(e.name).includes(needle) || norm(e.group).includes(needle);
    });
  }, [lib, group, q]);

  const add = (e: Exercise) => {
    if (picked.some((p) => p.name === e.name)) return;
    setPicked([...picked, {
      name: e.name, sets: e.default_sets, reps: e.default_reps, rest: e.default_rest,
    }]);
  };

  const update = (i: number, field: keyof Picked, value: number) =>
    setPicked(picked.map((p, idx) => (idx === i ? { ...p, [field]: value } : p)));

  const move = (i: number, dir: -1 | 1) => {
    const j = i + dir;
    if (j < 0 || j >= picked.length) return;
    const copy = [...picked];
    [copy[i], copy[j]] = [copy[j], copy[i]];
    setPicked(copy);
  };

  const save = async () => {
    if (!picked.length || !name.trim()) {
      setMsg("Podaj nazwę i dodaj przynajmniej jedno ćwiczenie.");
      return;
    }
    try {
      const r = await fetch(`${API}/api/custom-workouts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(), sex, exercises: picked,
          scheduled_for: when || null,
        }),
      });
      if (!r.ok) throw new Error(await r.text());
      setMsg("Zapisano. Wyślij na zegarek poleceniem: python garmin_push.py --custom");
      setName(""); setPicked([]); setWhen("");
      loadSaved();
    } catch (e) {
      setMsg(`Nie udało się zapisać: ${String(e).slice(0, 120)}`);
    }
  };

  const remove = async (id: string) => {
    await fetch(`${API}/api/custom-workouts/${id}`, { method: "DELETE" });
    loadSaved();
  };

  const byName = useMemo(
    () => Object.fromEntries((lib?.exercises ?? []).map((e) => [e.name, e])),
    [lib]);

  const topMuscles = Object.entries(load).sort((a, b) => b[1] - a[1]).slice(0, 6);

  if (!lib) return <main className="max-w-6xl mx-auto p-6 text-muted">Wczytuję bibliotekę…</main>;

  return (
    <main className="max-w-6xl mx-auto px-5 py-8">
      <header className="flex items-end justify-between mb-6 gap-4">
        <div>
          <h1 className="font-display text-3xl">Kreator treningu</h1>
          <p className="text-muted text-sm mt-1">
            {lib.exercises.length} ćwiczeń w bibliotece
          </p>
        </div>
        <div className="flex gap-2">
          {(["male", "female"] as const).map((s) => (
            <button key={s} onClick={() => setSex(s)}
              className={`px-3 py-1 rounded text-sm border transition-colors ${
                sex === s ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
              }`}>{s === "male" ? "Mężczyzna" : "Kobieta"}</button>
          ))}
        </div>
      </header>

      <div className="grid lg:grid-cols-[1fr,22rem] gap-6 items-start">
        {/* lewa kolumna: biblioteka i wybrane */}
        <div>
          {/* wybrane cwiczenia */}
          <section className="bg-panel border border-line rounded-lg p-5 mb-5">
            <div className="flex items-start justify-between gap-3 mb-4">
              <h2 className="font-display text-xl">
                Twój trening
                {picked.length > 0 && (
                  <span className="text-muted text-sm ml-2">{picked.length} ćwiczeń</span>
                )}
              </h2>
              <HelpTip title="Jak to działa">
                <p>
                  Wybierasz ćwiczenia z biblioteki po prawej, ustawiasz serie,
                  powtórzenia i przerwy. Sylwetka obok pokazuje, które partie
                  zbierają najwięcej pracy.
                </p>
                <p>
                  Obciążenie liczone jest z liczby serii: mięsień główny waży
                  pełną wartość, pomocniczy niecałą połowę. Skala jest względna
                  w obrębie jednego treningu — pokazuje proporcje, nie
                  bezwzględne obciążenie, bo nie uwzględnia ciężaru.
                </p>
                <p>
                  Po zapisaniu trening czeka w kolejce. Wysyłasz go na zegarek
                  poleceniem <code className="text-ivory">python garmin_push.py --custom</code>.
                  Dane logowania do Garmina zostają na Twoim komputerze i nie
                  trafiają do aplikacji.
                </p>
              </HelpTip>
            </div>

            {picked.length === 0 ? (
              <p className="text-muted text-sm">
                Dodaj ćwiczenia z biblioteki poniżej.
              </p>
            ) : (<>
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted mb-4
                              border-b border-line pb-3">
                <span>Serie łącznie: <b className="text-ivory">
                  {picked.reduce((a, p) => a + p.sets, 0)}</b></span>
                <span>Szacowany czas: <b className="text-ivory">
                  {Math.round(picked.reduce((a, p) => {
                    const e = byName[p.name];
                    const work = e?.mode === "time" ? p.reps : p.reps * 3;
                    return a + p.sets * (work + p.rest);
                  }, 0) / 60) + 18} min</b></span>
                <span>Partie: <b className="text-ivory">{Object.keys(load).length}</b></span>
              </div>
              <ul className="space-y-2 mb-5">
                {picked.map((p, i) => {
                  const e = byName[p.name];
                  const isTime = e?.mode === "time";
                  return (
                    <li key={p.name} className="bg-ink border border-line rounded-lg p-3">
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <div className="min-w-0">
                          <p className="text-sm">{p.name}</p>
                          <p className="text-muted text-xs mt-0.5">
                            {e?.group}
                            {!e?.garmin_verified && (
                              <span title="Nazwa w katalogu Garmina niepotwierdzona">
                                {" "}· animacja niepewna
                              </span>
                            )}
                          </p>
                        </div>
                        <div className="flex gap-1 shrink-0">
                          <button onClick={() => move(i, -1)} disabled={i === 0}
                            className="text-muted hover:text-ivory disabled:opacity-30 px-1">↑</button>
                          <button onClick={() => move(i, 1)} disabled={i === picked.length - 1}
                            className="text-muted hover:text-ivory disabled:opacity-30 px-1">↓</button>
                          <button onClick={() => setPicked(picked.filter((_, j) => j !== i))}
                            className="text-muted hover:text-halt px-1">✕</button>
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-3 text-xs">
                        <label className="flex items-center gap-1.5">
                          <span className="text-muted">serie</span>
                          <input type="number" min={1} max={10} value={p.sets}
                            onChange={(ev) => update(i, "sets", +ev.target.value)}
                            className="w-12 bg-panel border border-line rounded px-1.5 py-0.5
                                       text-center focus:outline-none focus:border-laurel" />
                        </label>
                        <label className="flex items-center gap-1.5">
                          <span className="text-muted">{isTime ? "sekundy" : "powt."}</span>
                          <input type="number" min={1} max={300} value={p.reps}
                            onChange={(ev) => update(i, "reps", +ev.target.value)}
                            className="w-14 bg-panel border border-line rounded px-1.5 py-0.5
                                       text-center focus:outline-none focus:border-laurel" />
                        </label>
                        <label className="flex items-center gap-1.5">
                          <span className="text-muted">przerwa</span>
                          <input type="number" min={0} max={300} step={15} value={p.rest}
                            onChange={(ev) => update(i, "rest", +ev.target.value)}
                            className="w-14 bg-panel border border-line rounded px-1.5 py-0.5
                                       text-center focus:outline-none focus:border-laurel" />
                          <span className="text-muted">s</span>
                        </label>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </>)}

            <div className="flex flex-wrap gap-2 items-center border-t border-line pt-4">
              <input value={name} onChange={(e) => setName(e.target.value)}
                placeholder="Nazwa treningu"
                className="flex-1 min-w-[12rem] bg-ink border border-line rounded px-3 py-2 text-sm
                           placeholder:text-muted focus:outline-none focus:border-laurel" />
              <input type="date" value={when} onChange={(e) => setWhen(e.target.value)}
                className="bg-ink border border-line rounded px-3 py-2 text-sm
                           focus:outline-none focus:border-laurel" />
              <button onClick={save} disabled={!picked.length || !name.trim()}
                className="px-4 py-2 rounded border text-sm transition-colors disabled:opacity-40"
                style={{ borderColor: C.laurel, color: C.laurel }}>
                Zapisz
              </button>
            </div>
            {msg && <p className="text-sm mt-3" style={{ color: C.laurel }}>{msg}</p>}
          </section>

          {/* biblioteka */}
          <section className="bg-panel border border-line rounded-lg p-5">
            <h2 className="font-display text-xl mb-4">Biblioteka</h2>

            <input value={q} onChange={(e) => setQ(e.target.value)}
              placeholder="Szukaj ćwiczenia"
              className="w-full bg-ink border border-line rounded px-3 py-2 text-sm mb-3
                         placeholder:text-muted focus:outline-none focus:border-laurel" />

            <div className="flex flex-wrap gap-2 mb-4">
              <button onClick={() => setGroup(null)}
                className={`px-3 py-1 rounded text-xs border transition-colors ${
                  group === null ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
                }`}>Wszystko</button>
              {lib.groups.map((g) => (
                <button key={g} onClick={() => setGroup(group === g ? null : g)}
                  className={`px-3 py-1 rounded text-xs border transition-colors ${
                    group === g ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
                  }`}>{g}</button>
              ))}
            </div>

            <ul className="grid sm:grid-cols-2 gap-2">
              {visible.map((e) => {
                const already = picked.some((p) => p.name === e.name);
                return (
                  <li key={e.name}
                      className={`bg-ink border rounded-lg p-3 ${already ? "border-laurel/40" : "border-line"}`}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-sm">{e.name}</p>
                        <p className="text-muted text-xs mt-0.5">
                          {e.primary.map((m) => lib.muscles[m]).filter(Boolean).join(", ")}
                        </p>
                      </div>
                      <button onClick={() => add(e)} disabled={already}
                        className="shrink-0 text-lg leading-none px-1 disabled:opacity-30
                                   hover:text-laurel transition-colors"
                        title={already ? "Już dodane" : "Dodaj"}>+</button>
                    </div>
                    {e.note && <p className="text-muted text-xs mt-2 leading-relaxed">{e.note}</p>}
                    <a href={wikiUrl(e.name)} target="_blank" rel="noopener noreferrer"
                       className="text-xs text-muted hover:text-laurel transition-colors
                                  inline-block mt-2">
                      technika ↗
                    </a>
                  </li>
                );
              })}
            </ul>
            {visible.length === 0 && (
              <p className="text-muted text-sm">Nic nie pasuje do wyszukiwania.</p>
            )}
          </section>
        </div>

        {/* prawa kolumna: sylwetka i zapisane */}
        <aside className="lg:sticky lg:top-20 space-y-5">
          <section className="bg-panel border border-line rounded-lg p-5">
            <h2 className="font-display text-lg mb-3">Obciążone partie</h2>
            <Anatomy load={load} sex={sex} className="w-full h-auto mb-3" />
            <AnatomyLegend />
            {topMuscles.length > 0 && (
              <ul className="mt-4 space-y-1.5 border-t border-line pt-4">
                {topMuscles.map(([m, v]) => (
                  <li key={m} className="flex items-center gap-2 text-xs">
                    <span className="flex-1 text-muted">{lib.muscles[m] ?? m}</span>
                    <span className="w-20 h-1.5 bg-ink rounded overflow-hidden">
                      <span className="block h-full rounded"
                            style={{ width: `${v * 100}%`,
                                     background: v >= 0.55 ? C.halt : C.laurel }} />
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {saved.length > 0 && (
            <section className="bg-panel border border-line rounded-lg p-5">
              <h2 className="font-display text-lg mb-3">Zapisane treningi</h2>
              <ul className="space-y-2">
                {saved.map((w) => {
                  const open = openId === w.id;
                  return (
                    <li key={w.id} className="bg-ink border border-line rounded-lg overflow-hidden">
                      <div className="flex items-start justify-between gap-2 p-3">
                        <button onClick={() => setOpenId(open ? null : w.id)}
                          className="min-w-0 text-left flex-1">
                          <p className="text-sm truncate">{w.name}</p>
                          <p className="text-muted text-xs mt-0.5">
                            {w.exercises.length} ćwiczeń
                            {w.scheduled_for && ` · ${w.scheduled_for}`}
                            <span className="ml-1">{open ? "▴" : "▾"}</span>
                          </p>
                        </button>
                        <div className="flex gap-1 shrink-0">
                          <button onClick={() => setPicked(w.exercises.map((e) => ({ ...e })))}
                            title="Wczytaj do kreatora"
                            className="text-muted hover:text-laurel px-1 text-sm">↺</button>
                          <button onClick={() => remove(w.id)}
                            className="text-muted hover:text-halt px-1">✕</button>
                        </div>
                      </div>

                      {open && (
                        <div className="px-3 pb-3 pop-in">
                          <table className="w-full text-xs border-t border-line pt-2">
                            <thead>
                              <tr className="text-muted">
                                <th className="text-left font-normal py-1">Ćwiczenie</th>
                                <th className="text-right font-normal">Serie</th>
                                <th className="text-right font-normal">Ilość</th>
                                <th className="text-right font-normal">Przerwa</th>
                              </tr>
                            </thead>
                            <tbody>
                              {w.exercises.map((e, i) => {
                                const lib_e = byName[e.name];
                                const isTime = lib_e?.mode === "time";
                                return (
                                  <tr key={i} className="border-t border-line/60">
                                    <td className="py-1 pr-2">{e.name}</td>
                                    <td className="text-right text-muted">{e.sets}</td>
                                    <td className="text-right text-muted">
                                      {e.reps}{isTime ? " s" : ""}
                                    </td>
                                    <td className="text-right text-muted">{e.rest} s</td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                          <p className="text-muted text-xs mt-2">
                            Łącznie {w.exercises.reduce((a, e) => a + e.sets, 0)} serii
                          </p>
                        </div>
                      )}

                      <p className="text-xs px-3 pb-3"
                         style={{ color: w.pushed_at ? C.go : C.muted }}>
                        {w.pushed_at ? "wysłany na zegarek" : "czeka na wysyłkę"}
                      </p>
                    </li>
                  );
                })}
              </ul>
              <p className="text-muted text-xs mt-4 leading-relaxed">
                Wysyłka: <code className="text-ivory">python garmin_push.py --custom</code>
              </p>
            </section>
          )}
        </aside>
      </div>

      <Footer />
    </main>
  );
}
