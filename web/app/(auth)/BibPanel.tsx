"use client";

import { useEffect, useState } from "react";
import { BIB_EVENT, type BibReveal, bibLabel } from "@/lib/bib";

// lewa strona ekranow logowania: numer startowy z "zywym" odczytem
const READS = [
  { k: "HRV", v: "82", u: "ms", pos: 53, lo: 22, w: 62 },
  { k: "SEN", v: "7:24", u: "h", pos: 71, lo: 0, w: 78 },
  { k: "RHR", v: "48", u: "bpm", pos: 38, lo: 0, w: 75 },
  { k: "BODY BATTERY", v: "86", u: "", pos: 86, lo: 40, w: 60 },
];

/** Odliczanie 0 -> no (ease-out), zeby numer "wjechal" jak na tablicy wynikow. */
function useCountUp(target: number | null, ms = 1100) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!target) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setV(target); return; }
    const t0 = performance.now();
    let raf = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / ms);
      setV(Math.round(target * (1 - Math.pow(1 - k, 3))));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return v;
}

export function BibPanel() {
  const [i, setI] = useState(0);
  const [bib, setBib] = useState<BibReveal | null>(null);
  const shown = useCountUp(bib?.no ?? null);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t = setInterval(() => setI((x) => (x + 1) % READS.length), 2600);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const h = (e: Event) => setBib((e as CustomEvent<BibReveal>).detail);
    window.addEventListener(BIB_EVENT, h);
    return () => window.removeEventListener(BIB_EVENT, h);
  }, []);
  const r = READS[i];
  const caption = bib && (bib.kind === "welcome"
    ? `Witaj w Arete! Jesteś ${bib.no}. osobą na starcie.`
    : "Witaj z powrotem. Twój numer startowy.");

  return (
    <>
    <aside className="hidden lg:flex flex-col justify-between bg-ink text-paper p-10 xl:p-14 relative overflow-hidden">
      <div className="flex items-center justify-between">
        <span className="display-xl text-[34px]" style={{ fontStretch: "70%" }}>Arete<span className="text-accent">.</span></span>
        <span className="font-mono text-xs tracking-[0.2em] text-paper/60">NR STARTOWY</span>
      </div>

      <div>
        <p className="display-xl text-[clamp(120px,15vw,230px)] text-paper tabular-nums" aria-hidden="true">
          <span className="text-accent">#</span>
          {bib ? bibLabel(shown).slice(1) : <span className="text-paper/20">0000</span>}
        </p>
        {caption && <p className="pop-in text-xl text-paper/80 -mt-2">{caption}</p>}
        <div className="mt-10 max-w-md" aria-hidden="true">
          <div className="flex items-baseline justify-between font-mono text-sm tracking-[0.12em] text-paper/70">
            <span key={`k${i}`} className="flap">{r.k}</span>
            <span key={`v${i}`} className="flap font-display text-5xl text-paper tracking-normal" style={{ fontStretch: "72%" }}>
              {r.v}<span className="text-xl ml-1">{r.u}</span>
            </span>
          </div>
          <div className="relative h-3 mt-4 bg-paper/15">
            <div className="absolute top-0 bottom-0 bg-[#B9CBEE]/40 transition-all duration-700" style={{ left: `${r.lo}%`, width: `${r.w}%` }} />
            <div className="absolute -top-1 w-5 h-5 rounded-full bg-accent border-2 border-ink transition-all duration-700 ease-out"
                 style={{ left: `calc(${r.pos}% - 10px)` }} />
          </div>
          <p className="mt-3 text-paper/60 text-sm">Twoja norma, nie średnia z internetu.</p>
        </div>
      </div>

      <p className="text-paper/70 max-w-sm">
        Zegarek zbiera dane. Arete mówi, co z nimi zrobić - i pozwala dać brawo znajomym.
      </p>
      <div className="absolute -right-24 -bottom-24 w-80 h-80 rounded-full border-[24px] border-paper/5" aria-hidden="true" />
    </aside>

      {/* telefon: panelu z boku nie ma - numer na chwile na caly ekran */}
      {bib && (
        <div className="lg:hidden fixed inset-0 z-50 bg-ink text-paper flex flex-col items-center justify-center p-6 text-center pop-in"
             role="status" aria-live="polite">
          <span className="font-mono text-xs tracking-[0.2em] text-paper/60">NR STARTOWY</span>
          <p className="display-xl text-[clamp(96px,30vw,160px)] tabular-nums mt-2">
            <span className="text-accent">#</span>{bibLabel(shown).slice(1)}
          </p>
          <p className="text-lg text-paper/80 max-w-xs">{caption}</p>
        </div>
      )}
    </>
  );
}
