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
        // wartosci w app/globals.css (:root i [data-theme="dark"])
        paper: "rgb(var(--paper) / <alpha-value>)",
        card: "rgb(var(--card) / <alpha-value>)",
        track: "rgb(var(--track) / <alpha-value>)",
        line: "rgb(var(--line) / <alpha-value>)",
        ink: "rgb(var(--ink) / <alpha-value>)",
        muted: "rgb(var(--muted) / <alpha-value>)",
        accent: "rgb(var(--accent) / <alpha-value>)",
        "accent-dark": "rgb(var(--accent-dark) / <alpha-value>)",
        sky: "rgb(var(--sky) / <alpha-value>)",
        go: "rgb(var(--go) / <alpha-value>)",
        halt: "rgb(var(--halt) / <alpha-value>)",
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
