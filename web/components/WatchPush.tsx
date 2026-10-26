"use client";

import { useCallback, useEffect, useState } from "react";
import { apiUrl } from "@/lib/api";
import { useSession } from "./session";
import { C, Panel } from "./ui";

const API = apiUrl();
const DOW = ["nd", "pn", "wt", "śr", "cz", "pt", "sb"];

type Item = {
  session_id: string; date: string; planned_title: string;
  action: "send" | "update" | "remove" | "ok" | "rest";
  reason: string | null;
  spec: { title: string; distance_km: number | null } | null;
};
type Manifest = { from: string; to: string; today_data: boolean; items: Item[];
                  counts: Record<Item["action"], number> };
type Status = { running: boolean; push_requested: boolean; push_requested_at: string | null;
                last_push_at: string | null; last_push_status: string | null;
                last_push_message: string | null };

const ACTION: Record<Item["action"], { label: string; color: string }> = {
  ok: { label: "na zegarku", color: C.go },
  send: { label: "do wysłania", color: C.accent },
  update: { label: "do aktualizacji", color: C.sky },
  remove: { label: "do usunięcia", color: C.halt },
  rest: { label: "regeneracja", color: C.muted },
};

/*
  Okno kroczace planu na zegarku. Przycisk zostawia zgloszenie, ktore demon
  synchronizacji (kontener worker) podejmuje w ciagu minuty - haslo do Garmina
  nie przechodzi przez przegladarke. Ponowne klikniecie wysyla tylko brakujace
  albo zmienione sesje; dzisiejsza jest dopasowywana do regeneracji po nocy.
*/
export function WatchPush({ days = 7 }: { days?: number }) {
  const admin = useSession().me?.role === "owner";
  const [m, setM] = useState<Manifest | null>(null);
  const [s, setS] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => Promise.all([
    fetch(`${API}/api/plan/push-manifest?days=${days}`).then((r) => r.json()).then(setM),
    fetch(`${API}/api/sync/status`).then((r) => r.json()).then(setS),
  ]).catch(() => {}), [days]);

  const active = !!s && (s.push_requested || (s.running && !!s.push_requested_at)) || busy;

  useEffect(() => {
    load();
    const t = setInterval(load, active ? 4000 : 30000);
    return () => clearInterval(t);
  }, [load, active]);

  const request = async () => {
    setBusy(true);
    try {
      await fetch(`${API}/api/plan/push-request?days=${days}`, { method: "POST" });
      await load();
    } finally {
      setBusy(false);
    }
  };

  if (!m) return null;
  const pending = m.counts.send + m.counts.update + m.counts.remove;
  const waitingMin = s?.push_requested && s.push_requested_at
    ? (Date.now() - new Date(s.push_requested_at).getTime()) / 60000 : 0;

  return (
    <Panel
      title="Na zegarku — najbliższe 7 dni"
      subtitle={pending === 0
        ? "Wszystko aktualne. Wysłane zostanie tylko to, czego brakuje albo co się zmieniło."
        : `${pending} ${pending === 1 ? "zmiana czeka" : "zmiany czekają"} na wysłanie.`}
      helpTitle="Jak działa wysyłka"
      help={
        <>
          <p>
            Treningi trafiają do kalendarza Garmin Connect na swój dzień, a zegarek
            podsuwa je jako trening na dziś. Wysyłane są tylko biegi i siłownia —
            rozciąganie i spacery zostają w planie.
          </p>
          <p>
            Ponowne kliknięcie niczego nie dubluje: wysyła brakujące sesje,
            a podmienia te przesunięte albo zmienione w planie.
          </p>
          <p>
            Dzisiejsza sesja jest oceniana po nocy, tymi samymi regułami co werdykt
            dnia: po słabszej nocy akcent albo długi bieg zamienia się w krótki bieg
            Z2, siłownia w lżejszą wersję, a przy red flagach trening znika z zegarka.
            Najlepiej kliknąć rano, po synchronizacji danych o śnie.
          </p>
        </>
      }>
      {!m.today_data && (
        <p className="text-xs mb-3" style={{ color: C.accent }}>
          Brak dzisiejszych danych o śnie — zsynchronizuj dane, żeby dzisiejsza sesja
          została oceniona po nocy.
        </p>
      )}

      {m.items.length === 0 ? (
        <p className="text-sm text-muted mb-4">W najbliższych dniach nie ma biegów ani siłowni.</p>
      ) : (
        <ul className="divide-y divide-line mb-4">
          {m.items.map((i) => {
            const d = new Date(i.date);
            const a = ACTION[i.action];
            return (
              <li key={i.session_id} className="py-2 flex gap-3 items-start">
                <span className="w-16 shrink-0 text-sm text-muted">
                  {DOW[d.getDay()]} {d.getDate()}.{d.getMonth() + 1}
                </span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm">{i.spec?.title ?? i.planned_title}</p>
                  {i.reason && <p className="text-xs text-muted mt-0.5">{i.reason}</p>}
                </div>
                <span className="text-xs px-1.5 py-0.5 rounded shrink-0"
                      style={{ color: a.color, border: `1px solid ${a.color}55` }}>
                  {a.label}
                </span>
              </li>
            );
          })}
        </ul>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <button onClick={request} disabled={active || pending === 0}
          className="px-4 py-2 rounded text-sm font-medium disabled:opacity-40"
          style={{ background: C.accent, color: C.paper }}>
          {active ? "Wysyłam…" : "Wyślij na zegarek"}
        </button>
        <span className="text-xs text-muted">
          {waitingMin > 3
            ? admin
              ? <span style={{ color: C.halt }}>Demon nie podjął zgłoszenia — sprawdź <code>docker compose ps worker</code></span>
              : <span>Wysyłka czeka w kolejce - ruszy sama, gdy tylko będzie mogła.</span>
            : s?.last_push_at
              ? <>Ostatnio: {new Date(s.last_push_at).toLocaleString("pl-PL", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" })}
                  {s.last_push_message && <> — {s.last_push_message}</>}</>
              : "Jeszcze nic nie wysłano."}
        </span>
      </div>
    </Panel>
  );
}
