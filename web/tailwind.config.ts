import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0C0E12",
        panel: "#14171E",
        line: "#232833",
        ivory: "#EDEAE2",
        muted: "#8B909C",
        laurel: "#C8A45D",
        go: "#5DB88A",
        halt: "#C25B4E",
      },
      fontFamily: {
        display: ["var(--font-display)", "serif"],
        body: ["var(--font-body)", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
