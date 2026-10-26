"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { logout, useSession } from "./session";
import { Avatar } from "./social";
import { ThemeToggle } from "./ThemeToggle";

const PRIMARY = [
  { href: "/dzis", label: "Dziś" },
  { href: "/feed", label: "Feed" },
  { href: "/ranking", label: "Ranking" },
  { href: "/plan", label: "Plan" },
  { href: "/metryki", label: "Metryki" },
  { href: "/sen", label: "Sen" },
  { href: "/znajomi", label: "Znajomi" },
];
const MORE = [
  { href: "/trening", label: "Kreator treningu" },
  { href: "/pomiary", label: "Pomiary" },
  { href: "/kalendarz", label: "Kalendarz" },
  { href: "/slownik", label: "Słownik" },
];

type Notifications = {
  requests: number;
  events: { kind: "kudos" | "comment"; user: { username: string; display_name: string };
            activity_id: string; title: string | null; body?: string; at: string }[];
};

const SEEN_KEY = "arete.notifications.seen";

function useOutside(ref: React.RefObject<HTMLElement | null>, close: () => void) {
  useEffect(() => {
    const on = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && close();
    document.addEventListener("mousedown", on);
    return () => document.removeEventListener("mousedown", on);
  }, [ref, close]);
}

function Bell() {
  const [n, setN] = useState<Notifications | null>(null);
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useOutside(ref, () => setOpen(false));

  useEffect(() => {
    try { setSeen(localStorage.getItem(SEEN_KEY) ?? ""); } catch { /* prywatne okno */ }
    const load = () => api<Notifications>("/api/notifications").then(setN).catch(() => {});
    load();
    const t = setInterval(load, 60_000);
    return () => clearInterval(t);
  }, []);

  const fresh = (n?.events ?? []).filter((e) => e.at > seen).length + (n?.requests ?? 0);
  const toggle = () => {
    setOpen((v) => !v);
    const latest = n?.events[0]?.at;
    if (latest) {
      setSeen(latest);
      try { localStorage.setItem(SEEN_KEY, latest); } catch { /* bez znaczenia */ }
    }
  };

  return (
    <div className="relative" ref={ref}>
      <button onClick={toggle} aria-label={`Powiadomienia${fresh ? `: ${fresh} nowe` : ""}`}
              aria-expanded={open}
              className="relative w-10 h-10 flex items-center justify-center rounded-full hover:bg-track">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
             aria-hidden="true">
          <path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4l2-2Z" strokeLinejoin="round" />
          <path d="M10 21h4" strokeLinecap="round" />
        </svg>
        {fresh > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-accent
                           text-white text-[11px] font-mono flex items-center justify-center count-roll">
            {fresh > 9 ? "9+" : fresh}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-12 w-[min(22rem,88vw)] z-50 pop-in bg-card border-2 border-ink
                        shadow-[6px_6px_0_rgb(var(--shadow))] max-h-[70vh] overflow-y-auto">
          {n && n.requests > 0 && (
            <Link href="/znajomi" onClick={() => setOpen(false)}
                  className="block px-4 py-3 border-b border-line bg-accent/10 font-semibold">
              {n.requests} {n.requests === 1 ? "prośba" : "prośby"} o obserwowanie →
            </Link>
          )}
          {(n?.events ?? []).length === 0 && !n?.requests && (
            <p className="px-4 py-6 text-sm text-muted">Cisza. Zrób trening, to ktoś da brawo.</p>
          )}
          {(n?.events ?? []).map((e, i) => (
            <Link key={i} href={`/aktywnosc/${e.activity_id}`} onClick={() => setOpen(false)}
                  className="flex gap-3 px-4 py-3 border-b border-line last:border-0 hover:bg-track">
              <Avatar user={e.user} size={32} />
              <span className="text-sm min-w-0">
                <b>{e.user.display_name}</b>{" "}
                {e.kind === "kudos" ? "daje brawo za" : "komentuje"}{" "}
                <span className="font-semibold">{e.title ?? "aktywność"}</span>
                {e.body && <span className="block text-muted truncate">„{e.body}”</span>}
                <span className="block label mt-0.5">{new Date(e.at).toLocaleString("pl-PL", {
                  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
              </span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function AccountMenu() {
  const { me } = useSession();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useOutside(ref, () => setOpen(false));
  if (!me) return <span className="w-10 h-10 rounded-full bg-track animate-pulse" />;
  const user = { username: me.username, display_name: me.display_name ?? me.username };
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-label="Konto"
              className="rounded-full focus-visible:ring-2 ring-accent">
        <Avatar user={user} size={40} />
      </button>
      {open && (
        <div className="absolute right-0 top-12 w-56 z-50 pop-in bg-card border-2 border-ink shadow-[6px_6px_0_rgb(var(--shadow))]">
          <p className="px-4 pt-3 pb-2 border-b border-line">
            <b className="block">{user.display_name}</b>
            <span className="label normal-case">@{me.username}</span>
          </p>
          {[
            { href: `/u/${me.username}`, label: "Mój profil" },
            ...MORE,
            { href: "/ustawienia", label: "Ustawienia" },
            ...(me.role === "owner" ? [{ href: "/admin", label: "Panel admina" }] : []),
          ].map((l) => (
            <Link key={l.href} href={l.href} onClick={() => setOpen(false)}
                  className="block px-4 py-2.5 hover:bg-track">{l.label}</Link>
          ))}
          <div className="flex items-center justify-between px-4 py-2.5 border-t border-line sm:hidden">
            <span>Ciemny motyw</span><ThemeToggle />
          </div>
          <button onClick={logout} className="w-full text-left px-4 py-2.5 border-t border-line hover:bg-track text-halt">
            Wyloguj
          </button>
        </div>
      )}
    </div>
  );
}

export function Nav() {
  const path = usePathname();
  const active = (href: string) => path === href || path.startsWith(href + "/") ||
    (href === "/feed" && path.startsWith("/aktywnosc"));

  return (
    <header className="sticky top-0 z-40 bg-paper/90 backdrop-blur-md border-b-2 border-ink">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center gap-4 sm:gap-8">
        <Link href="/dzis" className="display-xl text-[30px] leading-none tracking-[0.04em] shrink-0"
              style={{ fontStretch: "70%" }}>
          Arete<span className="text-accent">.</span>
        </Link>
        <nav aria-label="Główna" className="flex-1 min-w-0 flex items-center gap-1 sm:gap-5 overflow-x-auto
                                            [scrollbar-width:none] [-webkit-mask-image:linear-gradient(90deg,#000_85%,transparent)] sm:[-webkit-mask-image:none]">
          {PRIMARY.map((l) => (
            <Link key={l.href} href={l.href} aria-current={active(l.href) ? "page" : undefined}
                  className={`px-2 py-1 whitespace-nowrap text-[15px] border-b-[3px] transition-colors ${
                    active(l.href) ? "border-accent font-semibold" : "border-transparent hover:border-line"
                  }`}>
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="flex items-center gap-2 shrink-0">
          <ThemeToggle className="hidden sm:inline-flex" />
          <Bell />
          <AccountMenu />
        </div>
      </div>
    </header>
  );
}
