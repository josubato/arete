"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Kudos, type KudosHandle } from "@/components/Kudos";
import { Reveal } from "@/components/motion";
import {
  type Activity, Avatar, fmtDuration, fmtPace, type PublicUser, RouteMap, sportLabel, whenLabel,
} from "@/components/social";
import { api, ApiError } from "@/lib/api";

type Detail = Activity & {
  comments_list: { id: string; user: PublicUser; body: string; created_at: string; can_delete: boolean }[];
  kudos_list: PublicUser[];
  max_hr?: number | null;
  cadence_spm?: number | null;
};

export default function ActivityPage() {
  const { id } = useParams<{ id: string }>();
  const [a, setA] = useState<Detail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);
  const kudos = useRef<KudosHandle>(null);

  const load = () => api<Detail>(`/api/activities/${id}`).then(setA)
    .catch((e: ApiError) => setErr(e.message));
  useEffect(() => { load(); }, [id]);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!body.trim()) return;
    setSending(true);
    try {
      await api(`/api/activities/${id}/comments`, { method: "POST", json: { body } });
      setBody("");
      await load();
    } catch (e) {
      setErr((e as ApiError).message);
    } finally {
      setSending(false);
    }
  };

  const remove = async (cid: string) => {
    await api(`/api/comments/${cid}`, { method: "DELETE" });
    load();
  };

  const setVisibility = async (v: "followers" | "private") => {
    await api(`/api/activities/${id}`, { method: "PATCH", json: { visibility: v } });
    load();
  };

  if (err && !a) {
    return (
      <main className="max-w-2xl mx-auto px-4 py-12">
        <p className="font-display text-3xl">{err}</p>
        <Link href="/feed" className="btn btn-ghost mt-6">← Feed</Link>
      </main>
    );
  }
  if (!a) return <main className="max-w-5xl mx-auto px-4 py-12 text-muted">Wczytuję…</main>;

  const stats = [
    a.distance_km && { label: "Dystans", value: a.distance_km.toFixed(2).replace(".", ","), unit: "km" },
    { label: "Czas", value: fmtDuration(a.duration_min) },
    a.avg_pace_min_per_km && a.distance_km && { label: "Tempo", value: fmtPace(a.avg_pace_min_per_km), unit: "/km" },
    a.avg_hr && { label: "Tętno śr.", value: String(a.avg_hr), unit: "bpm" },
    a.max_hr && { label: "Tętno max", value: String(a.max_hr), unit: "bpm" },
    a.elevation_gain_m && { label: "Przewyższenie", value: String(a.elevation_gain_m), unit: "m" },
    a.calories && { label: "Kalorie", value: String(a.calories), unit: "kcal" },
    a.aerobic_te && { label: "Efekt tlenowy", value: a.aerobic_te.toFixed(1).replace(".", ",") },
    a.cadence_spm && { label: "Kadencja", value: String(Math.round(a.cadence_spm)), unit: "spm" },
  ].filter(Boolean) as { label: string; value: string; unit?: string }[];

  return (
    <main className="max-w-5xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
      <Link href="/feed" className="label hover:text-ink">← Feed</Link>

      <header className="flex items-center gap-3 mt-6">
        <Link href={`/u/${a.user.username}`}><Avatar user={a.user} size={48} /></Link>
        <div>
          <Link href={`/u/${a.user.username}`} className="font-semibold hover:underline">
            {a.mine ? "Ty" : a.user.display_name}
          </Link>
          <p className="label">{sportLabel(a)} · {whenLabel(a)}</p>
        </div>
      </header>
      <h1 className="display-xl text-[56px] sm:text-[96px] mt-4 verdict-in">{a.title || sportLabel(a)}</h1>
      {a.limited && (
        <p className="mt-4 border-2 border-ink bg-card p-4 max-w-xl">
          Widzisz skrót. Mapę, tętno i komentarze zobaczysz, gdy {a.user.display_name} zaakceptuje Twoją prośbę.{" "}
          <Link href={`/u/${a.user.username}`} className="underline font-semibold">Przejdź do profilu →</Link>
        </p>
      )}

      {a.route.length > 1 && (
        <div className="relative mt-8 border-2 border-ink shadow-[8px_8px_0_rgb(var(--shadow))]">
          <RouteMap route={a.route} interactive className="h-[52vh] min-h-[320px]" />
          {!a.mine && (
            <p className="absolute left-3 bottom-3 label bg-card/90 px-2 py-1 pointer-events-none">
              początek i koniec trasy ukryte dla prywatności
            </p>
          )}
        </div>
      )}

      <dl className="grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-6 mt-10">
        {stats.map((s, i) => (
          <Reveal key={s.label} delay={i * 50} className="border-t-2 border-ink pt-3">
            <dt className="label">{s.label}</dt>
            <dd className="font-display text-[40px] leading-none mt-2" style={{ fontStretch: "70%" }}>
              {s.value}{s.unit && <span className="text-lg font-medium text-muted ml-1">{s.unit}</span>}
            </dd>
          </Reveal>
        ))}
      </dl>

      <section className="mt-12 flex flex-wrap items-center gap-6 border-y-2 border-ink py-5">
        <Kudos ref={kudos} activityId={a.id} initial={a.kudos} kudoed={a.kudoed} disabled={a.mine} size="lg" />
        <div className="flex -space-x-2">
          {a.kudos_list.slice(0, 8).map((u) => (
            <Link key={u.username} href={`/u/${u.username}`} title={u.display_name}
                  className="ring-2 ring-paper rounded-full"><Avatar user={u} size={34} /></Link>
          ))}
        </div>
        {a.kudos_list.length > 0 && (
          <p className="text-sm text-muted">
            Brawo od {a.kudos_list.slice(0, 2).map((u) => u.display_name).join(", ")}
            {a.kudos_list.length > 2 && ` i ${a.kudos_list.length - 2} innych`}
          </p>
        )}
        {a.mine && (
          <label className="ml-auto flex items-center gap-2 text-sm">
            <span className="label">Kto widzi</span>
            <select className="field !min-h-0 !py-1.5 !w-auto" value={a.visibility}
                    onChange={(e) => setVisibility(e.target.value as "followers" | "private")}>
              <option value="followers">Obserwujący</option>
              <option value="private">Tylko ja</option>
            </select>
          </label>
        )}
      </section>

      {!a.limited && <section id="komentarze" className="mt-10 max-w-2xl">
        <h2 className="font-display text-4xl">Komentarze <span className="text-muted">{a.comments_list.length}</span></h2>
        <ul className="mt-6 flex flex-col gap-5">
          {a.comments_list.map((c) => (
            <li key={c.id} className="flex gap-3 pop-in">
              <Link href={`/u/${c.user.username}`}><Avatar user={c.user} size={36} /></Link>
              <div className="min-w-0 flex-1">
                <p className="text-sm">
                  <b>{c.user.display_name}</b>{" "}
                  <span className="label normal-case">{new Date(c.created_at).toLocaleString("pl-PL",
                    { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
                </p>
                <p className="mt-0.5 whitespace-pre-wrap break-words">{c.body}</p>
              </div>
              {c.can_delete && (
                <button onClick={() => remove(c.id)} className="label hover:text-halt self-start" aria-label="Usuń komentarz">
                  usuń
                </button>
              )}
            </li>
          ))}
        </ul>
        <form onSubmit={send} className="mt-8 flex flex-col gap-3">
          <label htmlFor="comment" className="label">Twój komentarz</label>
          <textarea id="comment" className="field min-h-[96px]" maxLength={500} value={body}
                    onChange={(e) => setBody(e.target.value)} placeholder="Mocne tempo! Jak nogi?" />
          <div className="flex items-center justify-between">
            <span className="label">{body.length}/500</span>
            <button className="btn btn-primary" disabled={sending || !body.trim()}>
              {sending ? "Wysyłam…" : "Skomentuj"}
            </button>
          </div>
          {err && <p className="text-halt text-sm">{err}</p>}
        </form>
      </section>}
    </main>
  );
}
