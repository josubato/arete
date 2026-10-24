"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Kudos, type KudosHandle } from "./Kudos";
import { type Activity, Avatar, keyStats, RouteMap, sportLabel, whenLabel } from "./social";

export function ActivityCard({ a }: { a: Activity }) {
  const kudos = useRef<KudosHandle>(null);
  const router = useRouter();
  const clickTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [burst, setBurst] = useState(0);
  const stats = keyStats(a);
  const href = `/aktywnosc/${a.id}`;

  // klik w mape = szczegoly, podwojny klik = brawo (jak serduszko na zdjeciu)
  const onMapClick = () => {
    if (clickTimer.current) return;
    clickTimer.current = setTimeout(() => { clickTimer.current = null; router.push(href); }, 260);
  };
  const onMapDouble = () => {
    if (clickTimer.current) clearTimeout(clickTimer.current);
    clickTimer.current = null;
    if (a.mine) return;
    setBurst((b) => b + 1);
    kudos.current?.burst();
  };

  return (
    <article className="border-2 border-ink bg-card shadow-[6px_6px_0_rgb(var(--shadow))]">
      <header className="flex items-center gap-3 px-4 sm:px-5 pt-4">
        <Link href={`/u/${a.user.username}`} className="shrink-0"><Avatar user={a.user} size={42} /></Link>
        <div className="min-w-0 flex-1">
          <Link href={`/u/${a.user.username}`} className="font-semibold hover:underline">
            {a.mine ? "Ty" : a.user.display_name}
          </Link>
          <p className="label">{sportLabel(a)} · {whenLabel(a)}</p>
        </div>
        {a.visibility === "private" && <span className="label border border-line px-2 py-0.5">tylko Ty</span>}
        {a.limited && <span className="label border border-line px-2 py-0.5" title="Szczegóły widzą obserwujący">skrót</span>}
      </header>

      <Link href={href} className="block px-4 sm:px-5 pt-3">
        <h3 className="font-display text-3xl leading-tight hover:text-accent transition-colors">
          {a.title || sportLabel(a)}
        </h3>
      </Link>

      <dl className="grid grid-cols-3 gap-3 px-4 sm:px-5 py-4">
        {stats.map((s) => (
          <div key={s.label} className="min-w-0">
            <dt className="label">{s.label}</dt>
            <dd className="font-display text-[28px] leading-none mt-1 whitespace-nowrap" style={{ fontStretch: "72%" }}>
              {s.value}{s.unit && <span className="text-base font-medium text-muted ml-1">{s.unit}</span>}
            </dd>
          </div>
        ))}
      </dl>

      {a.route.length > 1 && (
        <div className="relative border-y-2 border-ink cursor-pointer" onClick={onMapClick}
             onDoubleClick={onMapDouble} title={a.mine ? undefined : "Kliknij dwa razy, żeby dać brawo"}>
          <RouteMap route={a.route} className="h-56 sm:h-72" />
          {burst > 0 && (
            <span key={burst} aria-hidden="true"
                  className="big-burst absolute left-1/2 top-1/2 w-36 h-36 rounded-full bg-accent text-white
                             flex items-center justify-center pointer-events-none shadow-[6px_6px_0_rgb(var(--shadow))]">
              <span className="display-xl text-5xl" style={{ fontStretch: "62%" }}>BRAWO</span>
            </span>
          )}
        </div>
      )}

      <footer className="flex items-center gap-4 px-4 sm:px-5 py-3">
        <Kudos ref={kudos} activityId={a.id} initial={a.kudos} kudoed={a.kudoed} disabled={a.mine} />
        {a.limited ? (
          <Link href={`/u/${a.user.username}`} className="text-sm text-muted hover:text-ink ml-auto">
            Obserwuj, żeby zobaczyć mapę i szczegóły →
          </Link>
        ) : (
          <Link href={`${href}#komentarze`} className="inline-flex items-center gap-2 h-11 px-3 rounded-full hover:bg-track">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <path d="M4 5h16v11H9l-5 4V5Z" strokeLinejoin="round" />
            </svg>
            <span className="font-mono text-sm">{a.comments}</span>
            <span className="sr-only">komentarzy</span>
          </Link>
        )}
      </footer>
    </article>
  );
}
