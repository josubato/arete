"use client";

import { useEffect, useRef, useState } from "react";

// kolory jako zmienne CSS - wykresy (SVG) zmieniaja sie razem z motywem
export const C = {
  accent: "rgb(var(--accent))",
  go: "rgb(var(--go))",
  halt: "rgb(var(--halt))",
  sky: "rgb(var(--sky))",
  line: "rgb(var(--line))",
  track: "rgb(var(--track))",
  muted: "rgb(var(--muted))",
  ink: "rgb(var(--ink))",
  card: "rgb(var(--card))",
  paper: "rgb(var(--paper))",
  neutral: "rgb(var(--neutral))",
};

/** Kolor z przezroczystoscia, np. alpha(C.go, 0.25) */
export const alpha = (color: string, a: number) => `color-mix(in srgb, ${color} ${Math.round(a * 100)}%, transparent)`;

/* ---------- okienko wykresu (Recharts Tooltip) ----------
   Wspolny styl dla wszystkich wykresow. Tekst wpisow w kolorze naglowkow:
   domyslnie Recharts barwi go kolorem serii, a slupki z kolorami ustawianymi
   pojedynczo (<Cell>) serii koloru nie maja - tekst wychodzil czarny na
   jasnym tle. Okienko jak metka: ramka w kolorze druku, cyfry monospace.    */

export const chartTooltip = {
  contentStyle: { background: C.card, border: `2px solid ${C.ink}`, borderRadius: 2,
                  fontSize: 12, color: C.ink, fontFamily: "var(--font-mono)" },
  labelStyle: { color: C.ink, fontWeight: 600, marginBottom: 2 },
  itemStyle: { color: C.ink },
  cursor: { fill: "rgb(var(--ink) / 0.05)", stroke: C.muted, strokeOpacity: 0.4 },
};

/* ---------- nawigacja: components/Nav.tsx ---------- */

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
        className="w-6 h-6 rounded-full border-2 border-ink text-ink text-xs font-semibold
                   flex items-center justify-center transition-colors
                   hover:border-accent hover:text-accent
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-accent">
        ?
      </button>

      {open && (
        <div role="tooltip"
             className="absolute right-0 top-8 w-[min(22rem,80vw)] z-50 pop-in
                        bg-card border-2 border-ink p-4 shadow-[6px_6px_0_rgb(var(--shadow))]">
          <p className="font-display text-xl mb-2">{title}</p>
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
    <section className={`reveal-panel border-t-2 border-ink pt-5 pb-8 mb-4 ${className}`}>
      <div className="flex items-start justify-between gap-3 mb-1">
        <h2 className="font-display text-2xl">{title}</h2>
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
    <div className="tile border-t-2 border-ink pt-3 pb-1"
         style={{ animationDelay: `${delay}ms` }}>
      <p className="label mb-1.5">{label}</p>
      <p className="text-4xl font-display leading-none" style={{ color: tone ?? C.ink }}>
        {value}
        {unit && <span className="text-muted text-sm ml-1">{unit}</span>}
      </p>
      {hint && <p className="text-muted text-xs mt-1">{hint}</p>}
    </div>
  );
}

/* ---------- stopka ---------- */

export function Footer({ version = "2.10" }: { version?: string }) {
  return (
    <footer className="mt-14 mb-6 text-center">
      <span className="label">
        Arete<span style={{ color: C.accent }}>.</span> v{version}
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
