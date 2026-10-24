import type { Config } from "tailwindcss";

/*
  Kierunek "Numer startowy": jasny papier, czarny druk, jeden akcent.
  Ten sam zestaw w JS (wykresy) - C w components/ui.tsx.
*/
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F2EFE7",     // tlo
        card: "#FBFAF6",      // wyroznione pola
        track: "#E2DDD0",     // tor paskow, tlo pol formularza
        line: "#CFC9BA",      // linie podzialu
        ink: "#15171C",       // tekst, ramki
        muted: "#55585F",     // tekst drugorzedny
        accent: "#C2410C",    // jedyny akcent: CTA, aktywne, wazne
        "accent-dark": "#9A3412",
        sky: "#2457C5",       // regeneracja / HRV
        go: "#1F6B3A",
        halt: "#B3261E",
      },
      fontFamily: {
        display: ["var(--font-display)", "Arial Narrow", "sans-serif"],
        body: ["var(--font-body)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
} satisfies Config;
