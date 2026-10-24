"use client";

import { useEffect, useRef, useState } from "react";

/** Dodaje klase `in`, gdy element wjedzie na ekran (raz). Animacje w globals.css. */
export function useInView<T extends HTMLElement>(threshold = 0.2) {
  const ref = useRef<T>(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setInView(true);
      return;
    }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) {
        setInView(true);
        io.disconnect();
      }
    }, { threshold });
    io.observe(el);
    return () => io.disconnect();
  }, [threshold]);
  return [ref, inView] as const;
}

export function Reveal({ children, className = "", delay = 0, as: Tag = "div" }: {
  children: React.ReactNode; className?: string; delay?: number; as?: "div" | "section" | "li" | "article";
}) {
  const [ref, inView] = useInView<HTMLDivElement>(0.15);
  return (
    <Tag ref={ref as never} className={`reveal ${inView ? "in" : ""} ${className}`}
         style={{ transitionDelay: `${delay}ms` }}>
      {children}
    </Tag>
  );
}

/** Liczba odliczajaca od zera do wartosci, gdy pojawi sie na ekranie. */
export function CountUp({ value, decimals = 0, duration = 1400, format }: {
  value: number; decimals?: number; duration?: number; format?: (v: number) => string;
}) {
  const [ref, inView] = useInView<HTMLSpanElement>(0.4);
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (!inView) return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / duration);
      const eased = 1 - Math.pow(1 - k, 4);
      setShown(value * eased);
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView, value, duration]);
  const text = format ? format(shown) : shown.toFixed(decimals).replace(".", ",");
  return <span ref={ref}>{text}</span>;
}
