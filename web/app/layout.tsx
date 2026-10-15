import type { Metadata } from "next";
import { Fraunces, Inter_Tight } from "next/font/google";
import "./globals.css";
import { Nav } from "@/components/ui";

const display = Fraunces({
  subsets: ["latin"],
  variable: "--font-display",
  weight: ["400", "600"],
});
const body = Inter_Tight({
  subsets: ["latin", "latin-ext"],
  variable: "--font-body",
});

export const metadata: Metadata = {
  title: "Arete",
  description: "Codzienna decyzja treningowa oparta na danych",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pl" className={`${display.variable} ${body.variable}`}>
      <body className="bg-ink text-ivory font-body antialiased min-h-screen">
        <Nav />
        {children}
      </body>
    </html>
  );
}
