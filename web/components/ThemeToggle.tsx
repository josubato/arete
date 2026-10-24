"use client";

import { useEffect, useState } from "react";

/*
  Jasny / ciemny motyw. Wybor zapamietany w przegladarce (localStorage);
  bez wyboru - ustawienie systemu. Poczatkowy motyw ustawia skrypt w
  app/layout.tsx, zanim strona sie narysuje (bez mrugniecia jasnym tlem).
*/

export const THEME_KEY = "arete.theme";

export function ThemeToggle({ className = "" }: { className?: string }) {
  const [dark, setDark] = useState(false);

  useEffect(() => { setDark(document.documentElement.dataset.theme === "dark"); }, []);

  const toggle = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.dataset.theme = next ? "dark" : "light";
    try { localStorage.setItem(THEME_KEY, next ? "dark" : "light"); } catch { /* prywatne okno */ }
  };

  return (
    <button onClick={toggle} role="switch" aria-checked={dark} aria-label="Ciemny motyw"
            title={dark ? "Jasny motyw" : "Ciemny motyw"}
            className={`relative inline-flex items-center w-[52px] h-7 rounded-full border-2 border-ink shrink-0 transition-colors ${
              dark ? "bg-ink" : "bg-card"} ${className}`}>
      <span className={`absolute top-0.5 w-5 h-5 rounded-full flex items-center justify-center transition-all duration-300 ${
        dark ? "left-[26px] bg-paper" : "left-0.5 bg-ink"}`} aria-hidden="true">
        {dark ? (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="rgb(var(--ink))"><path d="M20 15.5A8.5 8.5 0 0 1 8.5 4a8.5 8.5 0 1 0 11.5 11.5Z" /></svg>
        ) : (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="rgb(var(--paper))" strokeWidth="2.5" strokeLinecap="round">
            <circle cx="12" cy="12" r="4" fill="rgb(var(--paper))" />
            <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </svg>
        )}
      </span>
    </button>
  );
}
