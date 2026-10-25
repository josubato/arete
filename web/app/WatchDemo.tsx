"use client";

import { useEffect, useRef, useState } from "react";

/*
  Hero landingu: trening ulozony w Arete -> jedno klikniecie -> na zegarku.
  Trening wybiera Hero (razem z celem w naglowku); klikniecie odtwarza wysylke.
  prefers-reduced-motion: od razu stan koncowy, bez lotu.
*/

export const WORKOUTS = [
  { title: "Siłownia A", sub: "nogi + zawias", kind: "SIŁA", steps: [
    ["Przysiad ze sztangą", "3 × 8"], ["Martwy ciąg rumuński", "3 × 10"],
    ["Wyciskanie hantli", "3 × 10"], ["Plank", "3 × 45 s"]] },
  { title: "Interwały 6 × 800 m", sub: "pod 10 km", kind: "BIEG", steps: [
    ["Rozgrzewka", "15 min · strefa 2"], ["6 × 800 m", "4:35 /km"],
    ["Przerwa w truchcie", "2 min"], ["Schłodzenie", "10 min"]] },
  { title: "Długi bieg 16 km", sub: "półmaraton, tydzień 6", kind: "BIEG", steps: [
    ["Spokojnie", "12 km · 6:05 /km"], ["Tempo startowe", "3 km · 5:20 /km"],
    ["Wybieganie", "1 km"], ["Rozciąganie", "8 min"]] },
];

export function WatchDemo({ index }: { index: number }) {
  const i = index % WORKOUTS.length;
  const [phase, setPhase] = useState<"idle" | "sending" | "sent">("idle");
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const w = WORKOUTS[i];

  const play = () => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setPhase("idle");
    timers.current.push(setTimeout(() => setPhase("sending"), reduce ? 0 : 1400));
    timers.current.push(setTimeout(() => setPhase("sent"), reduce ? 0 : 2300));
  };

  useEffect(() => {
    play();
    return () => timers.current.forEach(clearTimeout);
  }, [i]);

  return (
    <div className="relative grid grid-cols-[1fr_auto] gap-4 sm:gap-6 items-center">
      {/* trening w aplikacji */}
      <div key={`card${i}`} className="border-2 border-ink bg-card p-5 shadow-[10px_10px_0_rgb(var(--shadow))] pop-in min-w-0">
        <div className="flex items-center justify-between gap-2">
          <p className="label">{w.kind} · Twój plan</p>
          <p className="label text-go hidden sm:block">dopasowany do snu</p>
        </div>
        <p className="font-display text-3xl mt-2 leading-tight">{w.title}</p>
        <p className="text-sm text-muted">{w.sub}</p>
        <ol className="mt-4 flex flex-col gap-2 text-[15px]">
          {w.steps.map(([n, v]) => (
            <li key={n} className="flex justify-between gap-3 border-b border-line pb-1.5 last:border-0">
              <span className="truncate">{n}</span><span className="font-mono text-sm whitespace-nowrap">{v}</span>
            </li>
          ))}
        </ol>
        <button onClick={play}
                className={`btn btn-primary w-full mt-5 ${phase === "sending" ? "scale-95" : ""}`}>
          {phase === "sent" ? "Na zegarku ✓" : phase === "sending" ? "Wysyłam…" : "Wyślij na zegarek →"}
        </button>
      </div>

      {/* lecacy punkt */}
      {phase === "sending" && (
        <span aria-hidden="true" className="watch-fly absolute w-4 h-4 rounded-full bg-accent shadow-[0_0_0_6px_rgb(var(--accent)/0.25)]" />
      )}

      {/* zegarek */}
      <div className="relative w-[116px] sm:w-[156px] shrink-0" aria-label="Zegarek z treningiem">
        <div className="mx-auto w-[46%] h-6 bg-ink/80 rounded-t-lg" aria-hidden="true" />
        <div className={`relative aspect-square rounded-full bg-[#0b0c0f] border-[6px] border-ink flex flex-col items-center justify-center text-center p-3 transition-shadow duration-500 ${
          phase === "sent" ? "shadow-[0_0_0_4px_rgb(var(--accent))]" : ""}`}>
          {phase === "sent" ? (
            <div key={`w${i}`} className="pop-in text-[#F2EFE7]">
              <p className="font-mono text-[9px] sm:text-[10px] tracking-widest text-[#F06A34]">{w.kind}</p>
              <p className="font-display text-[15px] sm:text-[19px] leading-tight mt-0.5" style={{ fontStretch: "75%" }}>{w.title}</p>
              <p className="font-mono text-[9px] sm:text-[11px] mt-1 opacity-80">1/{w.steps.length} {w.steps[0][1]}</p>
            </div>
          ) : (
            <p className="font-mono text-[10px] text-[#F2EFE7]/50">{phase === "sending" ? "odbieram…" : "09:41"}</p>
          )}
        </div>
        <div className="mx-auto w-[46%] h-6 bg-ink/80 rounded-b-lg" aria-hidden="true" />
      </div>
    </div>
  );
}
