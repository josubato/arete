"use client";

import { forwardRef, useImperativeHandle, useRef, useState } from "react";
import { api } from "@/lib/api";

/*
  Brawo (odpowiednik "kudos"). Po kliknieciu:
   - guzik robi "squash & stretch",
   - fala uderzeniowa i ~22 skrawki numeru startowego (prostokaty w kolorach
     strony + kilka znakow "!") rozlatuja sie z grawitacja i obrotem
     (Web Animations API - bez bibliotek),
   - licznik przewija sie jak w automacie, nad guzikiem wylatuje "+1".
  Podwojne klikniecie w mape/karte robi to samo (burst() przez ref).
  prefers-reduced-motion: tylko zmiana stanu, bez fajerwerkow.
*/

const COLORS = ["#C2410C", "#2457C5", "#15171C", "#1F6B3A", "#F2B705", "#C2410C"];

export function confetti(origin: HTMLElement, big = false) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const r = origin.getBoundingClientRect();
  const cx = r.left + r.width / 2;
  const cy = r.top + r.height / 2;
  const layer = document.createElement("div");
  layer.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:9999;overflow:hidden";
  document.body.appendChild(layer);
  const n = big ? 46 : 22;
  for (let i = 0; i < n; i++) {
    const el = document.createElement("span");
    const bang = i % 7 === 0;
    const w = bang ? 0 : 5 + Math.random() * 7;
    const h = bang ? 0 : 8 + Math.random() * 10;
    el.textContent = bang ? "!" : "";
    el.style.cssText = `position:absolute;left:${cx}px;top:${cy}px;width:${w}px;height:${h}px;` +
      `background:${bang ? "transparent" : COLORS[i % COLORS.length]};color:${COLORS[i % COLORS.length]};` +
      `font:800 ${big ? 26 : 18}px/1 var(--font-display),sans-serif;font-stretch:62%;` +
      `border-radius:1px;will-change:transform,opacity`;
    layer.appendChild(el);
    const angle = (Math.PI * 2 * i) / n + (Math.random() - 0.5) * 0.6;
    const dist = (big ? 140 : 70) + Math.random() * (big ? 160 : 70);
    const dx = Math.cos(angle) * dist;
    const dy = Math.sin(angle) * dist - (big ? 60 : 30);
    const spin = (Math.random() - 0.5) * 900;
    el.animate(
      [
        { transform: "translate(-50%,-50%) scale(0.2) rotate(0deg)", opacity: 1 },
        { transform: `translate(calc(-50% + ${dx * 0.75}px), calc(-50% + ${dy * 0.75}px)) scale(1.1) rotate(${spin * 0.6}deg)`,
          opacity: 1, offset: 0.55 },
        { transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy + (big ? 220 : 120)}px)) scale(0.8) rotate(${spin}deg)`,
          opacity: 0 },
      ],
      { duration: (big ? 1300 : 950) + Math.random() * 400, easing: "cubic-bezier(.2,.8,.3,1)", fill: "forwards" },
    );
  }
  setTimeout(() => layer.remove(), 1900);
  navigator.vibrate?.(big ? [12, 40, 18] : 12);
}

export type KudosHandle = { burst: () => void };

type Props = { activityId: string; initial: number; kudoed: boolean; disabled?: boolean; size?: "sm" | "lg" };

export const Kudos = forwardRef<KudosHandle, Props>(function Kudos(
  { activityId, initial, kudoed: initialKudoed, disabled = false, size = "sm" }, ref,
) {
  const [count, setCount] = useState(initial);
  const [kudoed, setKudoed] = useState(initialKudoed);
  const [anim, setAnim] = useState(0);
  const [busy, setBusy] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);

  const give = async (big = false) => {
    if (disabled || busy) return;
    const next = !kudoed;
    if (next && btn.current) confetti(btn.current, big);
    setKudoed(next);
    setCount((c) => c + (next ? 1 : -1));
    setAnim((a) => a + 1);
    setBusy(true);
    try {
      const r = await api<{ kudos: number; kudoed: boolean }>(`/api/activities/${activityId}/kudos`,
        { method: next ? "POST" : "DELETE" });
      setCount(r.kudos);
      setKudoed(r.kudoed);
    } catch {
      setKudoed(!next);
      setCount((c) => c + (next ? -1 : 1));
    } finally {
      setBusy(false);
    }
  };

  useImperativeHandle(ref, () => ({ burst: () => { if (!kudoed) give(true); } }));

  const lg = size === "lg";
  return (
    <div className="relative inline-flex items-center gap-2">
      <button ref={btn} onClick={() => give(false)} disabled={disabled}
              aria-pressed={kudoed}
              aria-label={disabled ? `${count} braw` : kudoed ? "Cofnij brawo" : "Daj brawo"}
              className={`kudos-btn relative inline-flex items-center justify-center rounded-full border-2 ${
                lg ? "w-14 h-14" : "w-11 h-11"} ${
                kudoed ? "bg-accent border-accent text-white" : "border-ink text-ink hover:bg-track"} ${
                disabled ? "opacity-60 cursor-default hover:transform-none" : ""}`}>
        <span key={`p${anim}`} className={anim ? "kudos-pop inline-flex" : "inline-flex"}>
          <svg width={lg ? 26 : 20} height={lg ? 26 : 20} viewBox="0 0 24 24" aria-hidden="true">
            {/* dlonie przybijajace piatke */}
            <path d="M7 11.5V6.8a1.4 1.4 0 0 1 2.8 0v3.4M9.8 9.6V5.2a1.4 1.4 0 0 1 2.8 0v4.4M12.6 9.2V6a1.4 1.4 0 0 1 2.8 0v4.6M15.4 9.8a1.4 1.4 0 0 1 2.8 0v3.7c0 4-2.6 6.5-6.1 6.5-2.4 0-3.9-1-5.2-2.7l-2.4-3.3a1.45 1.45 0 0 1 2.2-1.9L7 13.3"
                  fill={kudoed ? "currentColor" : "none"} fillOpacity={kudoed ? 0.25 : 0}
                  stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M4 4.5 5.2 6M2.8 8.2h1.8M8 2.2l.4 1.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </span>
        {anim > 0 && kudoed && (
          <span key={`r${anim}`} className="kudos-ring absolute inset-0 rounded-full border-accent border-solid pointer-events-none" />
        )}
        {anim > 0 && kudoed && (
          <span key={`f${anim}`} className="float-up absolute left-1/2 -top-2 font-display text-accent text-lg pointer-events-none"
                style={{ fontStretch: "70%" }}>+1</span>
        )}
      </button>
      <span className="overflow-hidden h-6 inline-flex items-center font-mono text-sm min-w-[2ch]" aria-live="polite">
        <span key={`c${count}`} className={anim ? "count-roll" : ""}>{count}</span>
      </span>
    </div>
  );
});
