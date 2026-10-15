"use client";

import { useEffect, useState } from "react";
import { apiUrl } from "@/lib/api";
import { C } from "./ui";

const API = apiUrl();

type Status = {
  last_ok_at: string | null;
  last_status: string | null;
  last_message: string | null;
  age_minutes: number | null;
  requested: boolean;
  running: boolean;
};

function ago(min: number | null): string {
  if (min === null) return "nigdy";
  if (min < 2) return "przed chwilą";
  if (min < 60) return `${min} min temu`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} godz. temu`;
  const d = Math.floor(h / 24);
  return d === 1 ? "wczoraj" : `${d} dni temu`;
}

/*
  Pasek stanu synchronizacji.

  Przycisk nie pobiera danych sam - zostawia w API znacznik, ktory demon
  dzialajacy na komputerze podejmuje w ciagu minuty. Dzieki temu haslo do
  Garmina nigdy nie przechodzi przez przegladarke ani przez API.
*/
export function SyncStatus() {
  const [s, setS] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () =>
    fetch(`${API}/api/sync/status`).then((r) => r.json()).then(setS).catch(() => {});

  useEffect(() => {
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, []);

  const request = async () => {
    setBusy(true);
    try {
      await fetch(`${API}/api/sync/request`, { method: "POST" });
      await load();
    } catch { /* stan odswiezy sie przy nastepnym cyklu */ }
    setBusy(false);
  };

  if (!s) return null;

  const active = s.running || s.requested || busy;
  const stale = s.age_minutes !== null && s.age_minutes > 60 * 20;
  const failed = s.last_status === "failed";

  const dot = active ? C.laurel : failed ? C.halt : stale ? C.laurel : C.go;

  return (
    <div className="flex items-center justify-between gap-3 mb-6
                    bg-panel border border-line rounded-lg px-4 py-2.5">
      <div className="flex items-center gap-2.5 min-w-0">
        <span className={`w-2 h-2 rounded-full shrink-0 ${active ? "animate-pulse" : ""}`}
              style={{ background: dot }} />
        <span className="text-sm text-muted truncate">
          {active
            ? "Synchronizacja w toku…"
            : <>Dane zaktualizowane <span className="text-ivory">{ago(s.age_minutes)}</span></>}
        </span>
        {failed && s.last_message && (
          <span className="text-xs truncate hidden sm:inline" style={{ color: C.halt }}>
            {s.last_message.slice(0, 60)}
          </span>
        )}
      </div>

      <button onClick={request} disabled={active}
        className="shrink-0 text-xs px-3 py-1 rounded border transition-colors
                   disabled:opacity-40 hover:text-ivory"
        style={{ borderColor: C.line, color: active ? C.laurel : C.muted }}>
        {active ? "…" : "Odśwież"}
      </button>
    </div>
  );
}
