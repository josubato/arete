"use client";

import { usePathname } from "next/navigation";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

export const C = {
  laurel: "#C8A45D",
  go: "#5DB88A",
  halt: "#C25B4E",
  sky: "#6C9BC0",
  line: "#232833",
  muted: "#8B909C",
  ivory: "#EDEAE2",
  panel: "#14171E",
  ink: "#0C0E12",
};

/* ---------- okienko wykresu (Recharts Tooltip) ----------
   Wspolny styl dla wszystkich wykresow. Tekst wpisow w kolorze naglowkow:
   domyslnie Recharts barwi go kolorem serii, a slupki z kolorami ustawianymi
   pojedynczo (<Cell>) serii koloru nie maja - tekst wychodzil czarny na
   ciemnym tle. Podswietlenie pod kursorem stonowane do ciemnego motywu.      */

export const chartTooltip = {
  contentStyle: { background: C.panel, border: `1px solid ${C.line}`, borderRadius: 8,
                  fontSize: 12, color: C.ivory },
  labelStyle: { color: C.ivory, fontWeight: 600, marginBottom: 2 },
  itemStyle: { color: C.ivory },
  cursor: { fill: "rgba(237, 234, 226, 0.06)", stroke: C.muted, strokeOpacity: 0.4 },
};

/* ---------- nawigacja ---------- */

const LINKS = [
  { href: "/", label: "Dziś" },
  { href: "/plan", label: "Plan" },
  { href: "/trening", label: "Kreator" },
  { href: "/metryki", label: "Metryki" },
  { href: "/sen", label: "Sen" },
  { href: "/pomiary", label: "Pomiary" },
  { href: "/kalendarz", label: "Kalendarz" },
  { href: "/slownik", label: "Słownik" },
];

export function Nav() {
  const path = usePathname();
  const today = new Date().toLocaleDateString("pl-PL", {
    weekday: "long", day: "numeric", month: "long",
  });

  return (
    <div className="sticky top-0 z-40 bg-ink/85 backdrop-blur-md border-b border-line">
      <div className="max-w-5xl mx-auto px-5 h-14 flex items-center justify-between gap-4">
        <Link href="/" className="font-display text-lg tracking-wide shrink-0">
          Arete<span style={{ color: C.laurel }}>.</span>
        </Link>

        <nav className="flex items-center gap-1 overflow-x-auto">
          {LINKS.map((l) => {
            const active = path === l.href;
            return (
              <Link key={l.href} href={l.href}
                className={`relative px-3 py-1.5 text-sm rounded-md whitespace-nowrap transition-colors ${
                  active ? "text-ivory bg-panel" : "text-muted hover:text-ivory"
                }`}>
                {l.label}
                {active && (
                  <span className="absolute left-3 right-3 -bottom-[9px] h-px"
                        style={{ background: C.laurel }} />
                )}
              </Link>
            );
          })}
        </nav>

        <span className="text-muted text-xs hidden sm:block shrink-0">{today}</span>
      </div>
    </div>
  );
}

/* ---------- podpowiedz przy naglowku ---------- */

export function HelpTip({ title, children }: { title: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);

  return (
    <span className="relative inline-flex shrink-0"
          onMouseEnter={() => setOpen(true)}
          onMouseLeave={() => setOpen(false)}>
      <button
        aria-label={`Wyjaśnienie: ${title}`}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="w-6 h-6 rounded-full border border-line text-muted text-xs
                   flex items-center justify-center transition-colors
                   hover:border-laurel hover:text-laurel
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-laurel">
        ?
      </button>

      {open && (
        <div role="tooltip"
             className="absolute right-0 top-8 w-[min(22rem,80vw)] z-50 pop-in
                        bg-panel border border-line rounded-lg p-4 shadow-xl shadow-black/60">
          <p className="font-display text-base mb-2">{title}</p>
          <div className="text-sm text-muted leading-relaxed space-y-2">{children}</div>
        </div>
      )}
    </span>
  );
}

/* ---------- panel z wykresem ---------- */

export function Panel({
  title, subtitle, help, helpTitle, children, className = "",
}: {
  title: string;
  subtitle?: string;
  help?: React.ReactNode;
  helpTitle?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`bg-panel border border-line rounded-lg p-5 mb-5 ${className}`}>
      <div className="flex items-start justify-between gap-3 mb-1">
        <h2 className="font-display text-xl">{title}</h2>
        {help && <HelpTip title={helpTitle ?? title}>{help}</HelpTip>}
      </div>
      {subtitle && <p className="text-muted text-sm mb-4 max-w-2xl">{subtitle}</p>}
      {children}
    </section>
  );
}

/* ---------- kafelek metryki ---------- */

export function Tile({
  label, value, unit, hint, tone, delay = 0,
}: {
  label: string; value: string | number; unit?: string;
  hint?: string; tone?: string; delay?: number;
}) {
  return (
    <div className="tile bg-panel border border-line rounded-lg p-4"
         style={{ animationDelay: `${delay}ms` }}>
      <p className="text-muted text-xs mb-1.5">{label}</p>
      <p className="text-2xl font-display" style={{ color: tone ?? C.ivory }}>
        {value}
        {unit && <span className="text-muted text-sm ml-1">{unit}</span>}
      </p>
      {hint && <p className="text-muted text-xs mt-1">{hint}</p>}
    </div>
  );
}

/* ---------- stopka ---------- */

export function Footer({ version = "0.2" }: { version?: string }) {
  return (
    <footer className="mt-14 mb-6 text-center">
      <span className="font-display text-sm text-muted">
        Arete<span style={{ color: C.laurel }}>.</span>
        <span className="ml-2 text-xs">v{version}</span>
      </span>
    </footer>
  );
}


/* ---------- meander reagujacy na scroll i ruch kursora ----------
   Wzor przesuwa sie jak obracane w poziomie kolo: scroll w dol krec w prawo,
   ruch myszy dokłada mniejszy obrót. Bez ruchu wzór dryfuje powoli sam.        */

export function Meander({ className = "" }: { className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const offset = useRef(0);
  const velocity = useRef(0);
  const lastScroll = useRef(0);
  const lastMouse = useRef(0);

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) return;

    lastScroll.current = window.scrollY;
    let raf = 0;

    const onScroll = () => {
      const dy = window.scrollY - lastScroll.current;
      lastScroll.current = window.scrollY;
      velocity.current += dy * 0.55;
    };
    const onMove = (e: MouseEvent) => {
      const dx = e.clientX - lastMouse.current;
      lastMouse.current = e.clientX;
      velocity.current += dx * 0.12;
    };

    const tick = () => {
      // stały dryf + wytracanie predkosci nadanej przez uzytkownika
      offset.current += 0.12 + velocity.current * 0.15;
      velocity.current *= 0.9;
      if (Math.abs(velocity.current) < 0.01) velocity.current = 0;
      if (ref.current) {
        ref.current.style.backgroundPosition = `${offset.current}px 0`;
      }
      raf = requestAnimationFrame(tick);
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("mousemove", onMove, { passive: true });
    raf = requestAnimationFrame(tick);

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("mousemove", onMove);
      cancelAnimationFrame(raf);
    };
  }, []);

  return <div ref={ref} className={`meander meander-live ${className}`} />;
}
