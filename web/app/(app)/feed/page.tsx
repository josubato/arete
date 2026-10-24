"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ActivityCard } from "@/components/ActivityCard";
import { Reveal } from "@/components/motion";
import { useSession } from "@/components/session";
import type { Activity } from "@/components/social";
import { api } from "@/lib/api";

type Feed = { items: Activity[]; more: boolean };

export default function FeedPage() {
  const { me } = useSession();
  const [items, setItems] = useState<Activity[] | null>(null);
  const [page, setPage] = useState(0);
  const [more, setMore] = useState(false);
  const [loading, setLoading] = useState(false);

  const load = async (p: number) => {
    setLoading(true);
    try {
      const r = await api<Feed>(`/api/feed?page=${p}`);
      setItems((prev) => (p === 0 ? r.items : [...(prev ?? []), ...r.items]));
      setMore(r.more);
      setPage(p);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(0); }, []);

  return (
    <main className="max-w-2xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
      <p className="label">Ty i ludzie, których obserwujesz</p>
      <h1 className="display-xl text-[72px] sm:text-[104px] mt-2 mb-8">Feed</h1>

      {items === null && <p className="text-muted">Wczytuję…</p>}

      {items?.length === 0 && (
        <div className="border-2 border-ink p-6 bg-card">
          <p className="font-display text-3xl">Jeszcze pusto.</p>
          <p className="mt-2 text-muted max-w-prose">
            Tu pojawią się Twoje treningi z Garmina i aktywności znajomych.
            {me && !me.garmin && <> Najpierw <Link href="/ustawienia#garmin" className="underline">podepnij Garmina</Link>.</>}
          </p>
          <Link href="/znajomi" className="btn btn-primary mt-5">Znajdź znajomych</Link>
        </div>
      )}

      <div className="flex flex-col gap-8">
        {items?.map((a, i) => (
          <Reveal key={a.id} delay={Math.min(i % 15, 4) * 60}>
            <ActivityCard a={a} />
          </Reveal>
        ))}
      </div>

      {more && (
        <div className="mt-10 text-center">
          <button className="btn btn-ghost" onClick={() => load(page + 1)} disabled={loading}>
            {loading ? "Wczytuję…" : "Starsze aktywności"}
          </button>
        </div>
      )}
    </main>
  );
}
