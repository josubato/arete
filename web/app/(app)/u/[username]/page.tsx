"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ActivityCard } from "@/components/ActivityCard";
import { CountUp, Reveal, useInView } from "@/components/motion";
import { type Activity, Avatar } from "@/components/social";
import { C } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

type Profile = {
  username: string; display_name: string; me: boolean; visible: boolean; public: boolean;
  following: "none" | "pending" | "accepted"; follows_you: string;
  followers_count: number; following_count: number; shared: string[];
  metrics: Record<string, { date: string; value: number }[]>;
  activities: Activity[];
  totals: { days: number; count: number; km: number; minutes: number } | null;
};

const METRIC: Record<string, { label: string; unit: string; digits: number; color: string; lowerBetter?: boolean }> = {
  hrv_overnight_ms: { label: "HRV nocne", unit: "ms", digits: 0, color: C.sky },
  sleep_hours: { label: "Sen", unit: "h", digits: 1, color: C.ink },
  sleep_score: { label: "Ocena snu", unit: "pkt", digits: 0, color: C.neutral },
  rhr: { label: "Tętno spoczynkowe", unit: "bpm", digits: 0, color: C.accent, lowerBetter: true },
  weight_kg: { label: "Waga", unit: "kg", digits: 1, color: C.ink },
  body_battery_morning: { label: "Body Battery rano", unit: "", digits: 0, color: C.go },
  steps: { label: "Kroki", unit: "", digits: 0, color: C.ink },
  vo2max_running: { label: "VO2max", unit: "", digits: 1, color: C.accent },
};

function Spark({ data, color }: { data: { value: number }[]; color: string }) {
  const [ref, inView] = useInView<HTMLDivElement>(0.3);
  if (data.length < 2) return <div ref={ref} className="h-16" />;
  const vs = data.map((d) => d.value);
  const min = Math.min(...vs), max = Math.max(...vs);
  const pts = vs.map((v, i) => [(i / (vs.length - 1)) * 300, 56 - ((v - min) / (max - min || 1)) * 48]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  return (
    <div ref={ref} className={inView ? "in" : ""}>
      <svg viewBox="0 0 300 60" className="w-full h-16" preserveAspectRatio="none" aria-hidden="true">
        <path d={`${d}L300,60L0,60Z`} fill={color} opacity="0.08" />
        <path d={d} pathLength={1} className="draw" fill="none" stroke={color} strokeWidth="2.5"
              vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      </svg>
    </div>
  );
}

export default function ProfilePage() {
  const { username } = useParams<{ username: string }>();
  const [p, setP] = useState<Profile | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = () => api<Profile>(`/api/profiles/${username}`).then(setP).catch((e: ApiError) => setErr(e.message));
  useEffect(() => { load(); }, [username]);

  const follow = async (method: "POST" | "DELETE") => {
    await api(`/api/follows/${username}`, { method });
    load();
  };

  if (err) return <main className="max-w-3xl mx-auto px-4 py-12"><p className="font-display text-3xl">{err}</p></main>;
  if (!p) return <main className="max-w-3xl mx-auto px-4 py-12 text-muted">Wczytuję…</main>;

  const user = { username: p.username, display_name: p.display_name };
  const metricKeys = Object.keys(p.metrics).filter((k) => p.metrics[k].length > 0);

  return (
    <main className="max-w-4xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
      <header className="flex flex-wrap items-end gap-6 border-b-2 border-ink pb-8">
        <Avatar user={user} size={104} />
        <div className="min-w-0 flex-1">
          <p className="label normal-case">@{p.username}</p>
          <h1 className="display-xl text-[56px] sm:text-[88px] break-words">{p.display_name}</h1>
          <p className="mt-2 font-mono text-sm">
            <b>{p.followers_count}</b> obserwujących · obserwuje <b>{p.following_count}</b>
          </p>
        </div>
        {!p.me && (
          <div>
            {p.following === "none" && <button className="btn btn-primary" onClick={() => follow("POST")}>Obserwuj</button>}
            {p.following === "pending" && <button className="btn btn-ghost" onClick={() => follow("DELETE")}>Prośba wysłana · cofnij</button>}
            {p.following === "accepted" && <button className="btn btn-ghost" onClick={() => follow("DELETE")}>Obserwujesz ✓</button>}
          </div>
        )}
        {p.me && <Link href="/ustawienia#udostepnianie" className="btn btn-ghost">Co widzą inni</Link>}
      </header>

      {!p.visible && (
        <div className="mt-10 border-2 border-ink bg-card p-6">
          <p className="font-display text-3xl">{p.public ? "Widzisz skrót." : "Profil prywatny."}</p>
          <p className="text-muted mt-2">
            {p.following === "pending"
              ? `${p.display_name} musi zaakceptować Twoją prośbę - wtedy zobaczysz mapy, tętno i udostępnione metryki.`
              : `Wyślij prośbę - ${p.display_name} zdecyduje, czy i co Ci pokazać.`}
          </p>
        </div>
      )}

      {p.totals && (p.visible || p.public) && (
        <section className="grid grid-cols-3 gap-6 mt-10">
          {[
            { label: "Aktywności · 4 tyg.", v: p.totals.count, d: 0, unit: "" },
            { label: "Kilometry", v: p.totals.km, d: 1, unit: "km" },
            { label: "Godziny", v: p.totals.minutes / 60, d: 1, unit: "h" },
          ].map((t) => (
            <div key={t.label} className="border-t-2 border-ink pt-3">
              <p className="label">{t.label}</p>
              <p className="font-display text-[48px] sm:text-[64px] leading-none mt-2" style={{ fontStretch: "68%" }}>
                <CountUp value={t.v} decimals={t.d} />
                {t.unit && <span className="text-xl font-medium text-muted ml-1">{t.unit}</span>}
              </p>
            </div>
          ))}
        </section>
      )}

      {p.visible && metricKeys.length > 0 && (
        <section className="mt-12">
          <h2 className="font-display text-4xl">Ostatnie 30 dni</h2>
          <div className="grid sm:grid-cols-2 gap-x-10 gap-y-8 mt-6">
            {metricKeys.map((k, i) => {
              const m = METRIC[k];
              const series = p.metrics[k];
              const last = series[series.length - 1].value;
              const avg = series.reduce((s, x) => s + x.value, 0) / series.length;
              return (
                <Reveal key={k} delay={i * 70} className="border-t-2 border-ink pt-3">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="font-semibold">{m?.label ?? k}</span>
                    <span className="font-display text-[34px] leading-none" style={{ fontStretch: "75%" }}>
                      {last.toFixed(m?.digits ?? 0).replace(".", ",")}
                      <span className="text-base font-medium ml-1">{m?.unit}</span>
                    </span>
                  </div>
                  <Spark data={series} color={m?.color ?? C.ink} />
                  <p className="label normal-case">średnia {avg.toFixed(m?.digits ?? 0).replace(".", ",")} {m?.unit}</p>
                </Reveal>
              );
            })}
          </div>
        </section>
      )}

      {p.activities.length > 0 && (
        <section className="mt-14">
          <h2 className="font-display text-4xl mb-6">Ostatnie aktywności</h2>
          <div className="flex flex-col gap-8 max-w-2xl">
            {p.activities.map((a) => <Reveal key={a.id}><ActivityCard a={a} /></Reveal>)}
          </div>
        </section>
      )}
      {p.visible && !p.shared.includes("activities") && !p.me && (
        <p className="mt-10 text-muted">{p.display_name} nie udostępnia aktywności.</p>
      )}
    </main>
  );
}
