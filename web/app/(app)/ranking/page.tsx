"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CountUp, useInView } from "@/components/motion";
import { useSession } from "@/components/session";
import { Avatar, type PublicUser } from "@/components/social";
import { C } from "@/components/ui";
import { api } from "@/lib/api";

type Row = { rank: number; user: PublicUser; value: number; me: boolean };
type Board = { metric: string; from: string; to: string; items: Row[]; me: Row | null; participants: number };

const METRICS = [
  { id: "steps", label: "Kroki", short: "Kroki", unit: "", digits: 0, hint: "Suma kroków z zegarka od poniedziałku." },
  { id: "kcal", label: "Kalorie aktywne", short: "Kalorie", unit: "kcal", digits: 0, hint: "Spalone ponad spoczynkowe - ruch, nie metabolizm." },
  { id: "foot_km", label: "Dystans na nogach", short: "Km na nogach", unit: "km", digits: 1,
    hint: "Bieg, marsz, wędrówka, bieżnia. Rower, rolki i pływanie się nie liczą." },
] as const;

const fmt = (v: number, d: number) => v.toLocaleString("pl-PL", { minimumFractionDigits: d, maximumFractionDigits: d });

function Bars({ rows, digits, unit }: { rows: Row[]; digits: number; unit: string }) {
  const [ref, inView] = useInView<HTMLOListElement>(0.1);
  const max = rows[0]?.value || 1;
  return (
    <ol ref={ref} className={`flex flex-col ${inView ? "in" : ""}`}>
      {rows.map((r, i) => (
        <li key={r.user.username}
            className={`grid grid-cols-[2rem_2.25rem_minmax(0,1fr)_auto] sm:grid-cols-[3rem_2.75rem_12rem_1fr_auto] items-center gap-x-3 py-2.5 border-b border-line ${
              r.me ? "bg-accent/10 -mx-3 px-3" : ""}`}>
          <span className="font-display text-2xl text-muted" style={{ fontStretch: "70%" }}>{r.rank}</span>
          <Link href={`/u/${r.user.username}`}><Avatar user={r.user} size={36} /></Link>
          <Link href={`/u/${r.user.username}`} className="truncate font-semibold hover:underline">
            {r.me ? "Ty" : r.user.display_name}
          </Link>
          <div className="hidden sm:block h-3 bg-track">
            <div className="h-full fill-x" style={{ width: `${(r.value / max) * 100}%`, animationDelay: `${i * 40}ms`,
                                                    background: r.me ? C.accent : C.ink }} />
          </div>
          <span className="font-mono text-right whitespace-nowrap">{fmt(r.value, digits)}{unit && <span className="text-muted"> {unit}</span>}</span>
        </li>
      ))}
    </ol>
  );
}

export default function RankingPage() {
  const { me } = useSession();
  const [metric, setMetric] = useState<(typeof METRICS)[number]["id"]>("steps");
  const [week, setWeek] = useState(0);
  const [b, setB] = useState<Board | null>(null);
  const M = METRICS.find((m) => m.id === metric)!;

  useEffect(() => {
    setB(null);
    api<Board>(`/api/leaderboard?metric=${metric}&week=${week}`).then(setB).catch(() => {});
  }, [metric, week]);

  const podium = b?.items.slice(0, 3) ?? [];
  const range = b ? `${new Date(b.from).toLocaleDateString("pl-PL", { day: "numeric", month: "short" })} – ${
    new Date(b.to).toLocaleDateString("pl-PL", { day: "numeric", month: "short" })}` : "";

  return (
    <main className="max-w-4xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
      <p className="label">Tydzień {range}</p>
      <h1 className="display-xl text-[72px] sm:text-[104px] mt-2">Ranking</h1>

      {/* kategoria: segmenty na cala szerokosc, tydzien: osobny przelacznik */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 mt-6">
        <div className="grid grid-cols-3 border-2 border-ink sm:flex-1 sm:max-w-xl" role="tablist" aria-label="Kategoria">
          {METRICS.map((m, i) => (
            <button key={m.id} role="tab" aria-selected={metric === m.id} onClick={() => setMetric(m.id)}
                    className={`min-h-[44px] px-2 text-sm sm:text-[15px] font-semibold leading-tight transition-colors ${
                      i ? "border-l-2 border-ink" : ""} ${metric === m.id ? "bg-ink text-paper" : "hover:bg-track"}`}>
              {m.short}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-2 border-2 border-ink sm:ml-auto sm:w-64" role="group" aria-label="Tydzień">
          {([[-1, "Poprzedni"], [0, "Ten tydzień"]] as const).map(([wk, label], i) => (
            <button key={wk} onClick={() => setWeek(wk)} aria-pressed={week === wk}
                    className={`min-h-[44px] px-2 text-sm font-semibold ${i ? "border-l-2 border-ink" : ""} ${
                      week === wk ? "bg-ink text-paper" : "hover:bg-track"}`}>{label}</button>
          ))}
        </div>
      </div>
      <p className="text-sm text-muted mt-3">{M.hint}</p>

      {!b && <p className="text-muted mt-10">Liczę…</p>}

      {b && b.items.length === 0 && (
        <div className="border-2 border-ink bg-card p-6 mt-10">
          <p className="font-display text-3xl">Nikt jeszcze nie ruszył.</p>
          <p className="text-muted mt-2">Ranking liczy się od poniedziałku. Pierwszy trening - pierwsze miejsce.</p>
        </div>
      )}

      {podium.length > 0 && (
        <section key={`${metric}${week}`} className="grid grid-cols-3 gap-3 sm:gap-6 items-end mt-10" aria-label="Podium">
          {[podium[1], podium[0], podium[2]].map((r, i) => !r ? <div key={`pusto${i}`} /> : (
            <div key={r.user.username} className="flex flex-col items-center text-center pop-in" style={{ animationDelay: `${i * 120}ms` }}>
              <Avatar user={r.user} size={i === 1 ? 72 : 56} />
              <p className="font-semibold mt-2 truncate max-w-full">{r.me ? "Ty" : r.user.display_name}</p>
              <p className="font-display text-[26px] sm:text-[38px] leading-none mt-1" style={{ fontStretch: "68%" }}>
                <CountUp value={r.value} decimals={M.digits} format={(v) => fmt(v, M.digits)} />
              </p>
              <div className={`w-full mt-3 border-2 border-ink flex items-start justify-center pt-2 ${
                r.rank === 1 ? "h-36 bg-accent text-white" : r.rank === 2 ? "h-24 bg-card" : "h-16 bg-track"}`}>
                <span className="display-xl text-[44px]" style={{ fontStretch: "62%" }}>{r.rank}</span>
              </div>
            </div>
          ))}
        </section>
      )}

      {b && b.items.length > 3 && (
        <section className="mt-10 border-t-2 border-ink">
          <Bars rows={b.items.slice(3)} digits={M.digits} unit={M.unit} />
        </section>
      )}

      {b && (
        <p className="mt-6 text-sm text-muted">
          {b.me ? <>Twoje miejsce: <b className="text-ink">{b.me.rank}</b> z {b.participants}.</>
            : me && !me.public_profile ? <>Nie ma Cię w rankingu - masz prywatny profil (<Link href="/ustawienia#widocznosc" className="underline">zmień</Link>).</>
            : <>Jeszcze Cię tu nie ma - w tej kategorii nie masz w tym tygodniu danych.</>}
        </p>
      )}
    </main>
  );
}
