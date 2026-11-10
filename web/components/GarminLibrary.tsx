"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { C, Panel } from "./ui";

type Item = {
  id: string; name: string | null; sport: string | null; created: string | null;
  origin: "plan" | "kreator" | "arete" | null; date: string | null;
  old: boolean; pending_delete: boolean;
};
type Library = {
  items: Item[]; fetched_at: string | null; refresh_requested: boolean;
  auto_clean: boolean; keep_days: number; old_count: number;
  last_cleaned_at: string | null; last_deleted: number | null; last_message: string | null;
};
type Filter = "all" | "arete" | "old" | "mine";

const ORIGIN: Record<string, string> = { plan: "plan", kreator: "Kreator", arete: "Arete" };
const FILTERS: [Filter, string][] = [["all", "Wszystkie"], ["arete", "Z Arete"], ["old", "Stare"], ["mine", "Twoje"]];

// 1 trening, 2-4 treningi, 5+ (i 12-14) treningow
const plural = (n: number) =>
  n === 1 ? "trening" : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? "treningi" : "treningów";
const when = (iso: string) =>
  new Date(iso).toLocaleString("pl-PL", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
const day = (iso: string) => {
  const [, m, d] = iso.split("-");
  return `${Number(d)}.${Number(m)}`;
};

/*
  Treningi w bibliotece Garmin Connect. Liste czyta i usuwa worker (API nie
  laczy sie z Garminem): przyciski zostawiaja zgloszenie, ktore demon podejmuje
  w ciagu minuty. Stare treningi Arete znikaja same przy kazdej synchronizacji.
*/
export function GarminLibrary() {
  const [lib, setLib] = useState<Library | null>(null);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [filter, setFilter] = useState<Filter>("arete");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api<Library>("/api/garmin/library").then(setLib).catch(() => {}), []);

  useEffect(() => {
    load();
    const t = setInterval(load, lib?.refresh_requested ? 4000 : 60000);
    return () => clearInterval(t);
  }, [load, lib?.refresh_requested]);

  const call = async (path: string, init: RequestInit & { json?: unknown }) => {
    setBusy(true);
    setErr(null);
    try {
      setLib(await api<Library>(path, init));
      setSel(new Set());
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Nie udało się - spróbuj za chwilę.");
    } finally {
      setBusy(false);
    }
  };

  if (!lib) return null;
  const waiting = lib.refresh_requested;
  const shown = lib.items.filter((i) =>
    filter === "all" ? true : filter === "arete" ? !!i.origin : filter === "old" ? i.old : !i.origin);
  const toggle = (id: string) => setSel((s) => {
    const n = new Set(s);
    if (n.has(id)) n.delete(id); else n.add(id);
    return n;
  });

  return (
    <Panel
      title="Treningi w Garmin Connect"
      subtitle={lib.fetched_at
        ? `${lib.items.length} w bibliotece · lista z ${when(lib.fetched_at)}`
        : "Pobierz listę, żeby zobaczyć, co jest na Twoim koncie Garmin."}
      helpTitle="Porządki w treningach"
      help={
        <>
          <p>
            Każda wysyłka na zegarek zostawia trening w bibliotece Garmin Connect
            i zostaje on tam także po wykonaniu. Tu widzisz całą listę i usuwasz,
            co niepotrzebne. Wykonane aktywności zostają - znika tylko szablon treningu.
          </p>
          <p>
            Przy włączonym sprzątaniu treningi z Arete (z datą w nazwie, np. „24.10 Siłownia A”)
            starsze niż {lib.keep_days} dni znikają same przy każdej synchronizacji.
            Twoich własnych treningów i tych z Kreatora bez daty sprzątanie nie rusza.
          </p>
          <p>
            Usunięty dzisiejszy albo przyszły trening z planu wróci przy następnej
            wysyłce - żeby z niego zrezygnować, przesuń albo zmień sesję w planie.
          </p>
        </>
      }>
      <label className="flex items-center gap-2 text-sm mb-4 cursor-pointer w-fit">
        <input type="checkbox" checked={lib.auto_clean} disabled={busy}
               onChange={(e) => call("/api/garmin/library/settings", { method: "PUT", json: { auto_clean: e.target.checked } })} />
        Sprzątaj treningi Arete starsze niż {lib.keep_days} dni
      </label>

      {lib.items.length > 0 && (
        <div className="grid grid-cols-4 border-2 border-ink mb-3 max-w-md" role="tablist" aria-label="Filtr">
          {FILTERS.map(([f, label], i) => (
            <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
                    className={`min-h-[40px] px-1 text-sm font-semibold ${i ? "border-l-2 border-ink" : ""} ${
                      filter === f ? "bg-ink text-paper" : "hover:bg-track"}`}>{label}</button>
          ))}
        </div>
      )}

      {lib.fetched_at && shown.length === 0 && (
        <p className="text-sm text-muted mb-4">
          {filter === "old" ? "Nie ma starych treningów - porządek." : "Nic tu nie ma."}
        </p>
      )}
      {shown.length > 0 && (
        <ul className="divide-y divide-line mb-4 max-h-[420px] overflow-y-auto">
          {shown.map((i) => (
            <li key={i.id} className={`py-2 flex gap-3 items-center ${i.pending_delete ? "opacity-50" : ""}`}>
              <input type="checkbox" aria-label={`Zaznacz ${i.name ?? i.id}`} className="shrink-0"
                     checked={sel.has(i.id)} disabled={i.pending_delete} onChange={() => toggle(i.id)} />
              <span className="w-12 shrink-0 text-sm text-muted">{i.date ? day(i.date) : "—"}</span>
              <p className="flex-1 min-w-0 text-sm truncate">{i.name || "(bez nazwy)"}</p>
              {i.pending_delete
                ? <span className="text-xs shrink-0" style={{ color: C.halt }}>usuwam…</span>
                : i.origin && (
                  <span className="text-xs px-1.5 py-0.5 rounded shrink-0"
                        style={{ color: i.old ? C.muted : C.accent, border: `1px solid ${i.old ? C.muted : C.accent}55` }}>
                    {i.old ? "stary" : ORIGIN[i.origin]}
                  </span>
                )}
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <button className="btn btn-ghost !min-h-[42px]" disabled={busy || waiting}
                onClick={() => call("/api/garmin/library/refresh", { method: "POST" })}>
          {waiting ? "Czekam na Garmina…" : lib.fetched_at ? "Odśwież listę" : "Pobierz listę"}
        </button>
        {lib.old_count > 0 && (
          <button className="btn btn-ghost !min-h-[42px]" disabled={busy}
                  onClick={() => { setFilter("old"); setSel(new Set(lib.items.filter((i) => i.old && !i.pending_delete).map((i) => i.id))); }}>
            Zaznacz stare ({lib.old_count})
          </button>
        )}
        {sel.size > 0 && (
          <button className="btn !min-h-[42px]" disabled={busy}
                  style={{ background: C.halt, color: C.paper }}
                  onClick={() => {
                    if (!confirm(`Usunąć ${sel.size} ${plural(sel.size)} z Garmin Connect? Tego nie da się cofnąć.`)) return;
                    call("/api/garmin/library/delete", { method: "POST", json: { ids: [...sel] } });
                  }}>
            Usuń zaznaczone ({sel.size})
          </button>
        )}
        {lib.last_cleaned_at && (
          <span className="text-xs text-muted">
            Ostatnie porządki: {when(lib.last_cleaned_at)}{lib.last_message && <> - {lib.last_message}</>}
          </span>
        )}
      </div>
      {err && <p className="text-sm mt-3" style={{ color: C.halt }} role="status">{err}</p>}
    </Panel>
  );
}
