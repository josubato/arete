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
  title: "Arete - trener z Twojego zegarka",
  description: "HRV, sen, obciążenie i plan na dziś. Arete czyta dane z Garmina i mówi, co z nimi zrobić.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F2EFE7" },
    { media: "(prefers-color-scheme: dark)", color: "#111317" },
  ],
};

// motyw przed pierwszym malowaniem: zapamietany wybor albo ustawienie systemu
const THEME_SCRIPT = `try{var t=localStorage.getItem("arete.theme");if(t==="dark"||(!t&&matchMedia("(prefers-color-scheme: dark)").matches))document.documentElement.dataset.theme="dark"}catch(e){}`;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // odczyt naglowkow = render przy kazdym zadaniu, wiec Next dokleja do
  // skryptow nonce z Content-Security-Policy (middleware.ts)
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="pl" className={`${display.variable} ${body.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script nonce={nonce} dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="bg-paper text-ink font-body antialiased min-h-screen">
        {children}
      </body>
    </html>
  );
}
