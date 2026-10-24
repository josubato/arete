import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import { Archivo, IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import "./globals.css";

// fonty serwowane z naszej domeny (next/font pobiera je przy budowaniu) -
// zadnych zapytan do Google z przegladarki, CSP: font-src 'self'
const display = Archivo({
  subsets: ["latin", "latin-ext"],
  axes: ["wdth"],
  variable: "--font-display",
});
const body = IBM_Plex_Sans({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-body",
});
const mono = IBM_Plex_Mono({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500"],
  variable: "--font-mono",
});

export const metadata: Metadata = {
  title: "Arete — trener z Twojego zegarka",
  description: "HRV, sen, obciążenie i plan na dziś. Arete czyta dane z Garmina i mówi, co z nimi zrobić.",
};

export const viewport: Viewport = { themeColor: "#F2EFE7" };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // odczyt naglowkow = render przy kazdym zadaniu, wiec Next dokleja do
  // skryptow nonce z Content-Security-Policy (middleware.ts)
  await headers();
  return (
    <html lang="pl" className={`${display.variable} ${body.variable} ${mono.variable}`}>
      <body className="bg-paper text-ink font-body antialiased min-h-screen">
        {children}
      </body>
    </html>
  );
}
