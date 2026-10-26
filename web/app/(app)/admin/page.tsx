"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useSession } from "@/components/session";
import { C, Footer } from "@/components/ui";
import { api } from "@/lib/api";
import { bibLabel } from "@/lib/bib";

/*
  Panel administratora (role = owner): wszystkie konta, ich Garmin,
  synchronizacja i surowe bledy workera. Zwykle konto dostaje 403 z API,
  a strona nawet nie probuje pytac.
*/

type U = {
  user_id: string; member_no: number | null; username: string; role: string; watch: string | null;
  created_at: string; last_login_at: string | null; verified: boolean; onboarded: boolean;
  garmin_mode: string | null; garmin_status: string | null; garmin_error: string | null;
  last_run_at: string | null; last_status: string | null; last_message: string | null;
  running_since: string | null; requested_at: string | null;
  last_push_at: string | null; last_push_status: string | null; last_push_message: string | null;
};
type Overview = { users: U[]; summary: { accounts: number; verified: number; garmin: number;
                                         failing: number; watches: Record<string, number> } };

const dt = (v: string | null) => v
  ? new Date(v).toLocaleString("pl-PL", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })
  : "—";

const STATUS_COLOR: Record<string, string> = { ok: C.go, partial: C.accent, failed: C.halt };

export default function Admin() {
  const { me } = useSession();
  const [data, setData] = useState<Overview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [log, setLog] = useState<{ user: string; text: string } | null>(null);

  const load = useCallback(() => {
    api<Overview>("/api/admin/overview").then(setData).catch((e) => setErr(String(e.message ?? e)));
  }, []);
  useEffect(() => { if (me?.role === "owner") load(); }, [me, load]);

  if (!me) return null;
  if (me.role !== "owner") {
    return (
      <main className="max-w-3xl mx-auto px-5 py-16">
        <h1 className="display-xl text-[56px]">Brak dostępu</h1>
        <Link href="/dzis" className="btn btn-ghost mt-6">← Dziś</Link>
      </main>
    );
  }

  const showLog = async (u: U) => {
    const r = await api<{ log: string }>(`/api/admin/log/${u.user_id}`);
    setLog({ user: u.username, text: r.log || "(pusty log)" });
  };

  const s = data?.summary;
  return (
    <main className="max-w-6xl mx-auto px-4 sm:px-6 py-8">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <p className="label">Tylko dla Ciebie</p>
          <h1 className="display-xl text-[56px] sm:text-[72px] mt-1">Panel admina</h1>
        </div>
        <button className="btn btn-ghost" onClick={load}>Odśwież</button>
      </div>

      {err && <p className="text-halt mt-4">{err}</p>}

      {s && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6">
          {[["Konta", s.accounts], ["Potwierdzone", s.verified], ["Z Garminem", s.garmin], ["Z błędem", s.failing]].map(([k, v]) => (
            <div key={k} className="border-2 border-ink bg-card p-4">
              <p className="label">{k}</p>
              <p className="font-display text-4xl mt-1" style={k === "Z błędem" && v ? { color: C.halt } : undefined}>{v}</p>
            </div>
          ))}
        </div>
      )}
      {s && (
        <p className="text-sm text-muted mt-3">
          Wybrane zegarki: {Object.entries(s.watches).map(([w, n]) => `${w} ${n}`).join(" · ")}
        </p>
      )}

      {data && (
        <div className="mt-8 overflow-x-auto border border-line">
          <table className="w-full text-sm min-w-[900px]">
            <thead className="bg-track text-left">
              <tr>
                {["Nr", "Konto", "Garmin", "Synchronizacja", "Zegarek (wysyłka)", "Logowanie", ""].map((h) => (
                  <th key={h} className="px-3 py-2 font-semibold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.users.map((u) => (
                <tr key={u.user_id} className="border-t border-line align-top">
                  <td className="px-3 py-2 font-mono">{u.member_no ? bibLabel(u.member_no) : "—"}</td>
                  <td className="px-3 py-2">
                    <Link href={`/u/${u.username}`} className="font-semibold hover:underline">@{u.username}</Link>
                    <span className="block text-xs text-muted">
                      {u.role === "owner" ? "admin · " : ""}{u.verified ? "potwierdzone" : "bez potwierdzenia"}
                      {!u.onboarded && " · bez onboardingu"} · {u.watch ?? "brak zegarka"}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    {u.garmin_mode
                      ? <><span style={{ color: u.garmin_status === "error" ? C.halt : C.go }}>{u.garmin_mode} · {u.garmin_status}</span>
                          {u.garmin_error && <span className="block text-xs text-halt max-w-[220px] break-words">{u.garmin_error}</span>}</>
                      : <span className="text-muted">nie podpięty</span>}
                  </td>
                  <td className="px-3 py-2">
                    <span style={{ color: STATUS_COLOR[u.last_status ?? ""] ?? C.muted }}>{u.last_status ?? "—"}</span>
                    {" "}{dt(u.last_run_at)}
                    {u.running_since && <span className="block text-xs" style={{ color: C.accent }}>trwa od {dt(u.running_since)}</span>}
                    {u.requested_at && !u.running_since && <span className="block text-xs" style={{ color: C.accent }}>w kolejce od {dt(u.requested_at)}</span>}
                    {u.last_message && u.last_status !== "ok" && (
                      <span className="block text-xs text-muted max-w-[280px] break-words">{u.last_message}</span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <span style={{ color: STATUS_COLOR[u.last_push_status ?? ""] ?? C.muted }}>{u.last_push_status ?? "—"}</span>
                    {" "}{dt(u.last_push_at)}
                    {u.last_push_message && u.last_push_status !== "ok" && (
                      <span className="block text-xs text-muted max-w-[220px] break-words">{u.last_push_message}</span>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">{dt(u.last_login_at)}</td>
                  <td className="px-3 py-2">
                    {u.last_run_at && <button className="text-xs underline" onClick={() => showLog(u)}>log</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {log && (
        <section className="mt-6">
          <div className="flex items-center justify-between">
            <p className="font-semibold">Log ostatniej synchronizacji: @{log.user}</p>
            <button className="text-xs underline" onClick={() => setLog(null)}>zamknij</button>
          </div>
          <pre className="mt-2 max-h-96 overflow-auto bg-card border border-line p-3 text-[11px] leading-relaxed whitespace-pre-wrap">
            {log.text}
          </pre>
        </section>
      )}
      <Footer />
    </main>
  );
}
