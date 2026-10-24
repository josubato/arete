import { NextResponse, type NextRequest } from "next/server";

/*
  Dla kazdego zadania:
   - Content-Security-Policy z jednorazowym nonce: wykona sie tylko skrypt
     z naszym nonce (Next dokleja go do swoich skryptow), wiec wstrzykniety
     <script> nic nie zrobi,
   - bez ciasteczka sesji strony aplikacji przekierowuja do logowania
     (to tylko wygoda - o dostepie do danych decyduje API),
   - zalogowany na stronie startowej trafia od razu do /dzis.
*/

const PUBLIC = new Set([
  "/", "/logowanie", "/rejestracja", "/potwierdz", "/reset-hasla", "/nowe-haslo", "/prywatnosc",
]);
const SESSION_COOKIES = ["__Host-arete_session", "arete_session"];
const MAP_TILES = "https://tiles.openfreemap.org";

function csp(nonce: string, https: boolean): string {
  const dev = process.env.NODE_ENV === "development";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    // atrybuty style (wykresy, animacje) - bez skryptow, wiec ryzyko male
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self' ${MAP_TILES}${dev ? " ws:" : ""}`,
    "worker-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
    // tylko po HTTPS - lokalnie (http, telefon w sieci domowej) zepsuloby ladowanie skryptow
    ...(https ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
}

export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const loggedIn = SESSION_COOKIES.some((c) => req.cookies.has(c));

  if (!PUBLIC.has(pathname) && !loggedIn) {
    const url = req.nextUrl.clone();
    url.pathname = "/logowanie";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }
  if (pathname === "/" && loggedIn) {
    const url = req.nextUrl.clone();
    url.pathname = "/dzis";
    return NextResponse.redirect(url);
  }

  const nonce = btoa(crypto.randomUUID());
  const https = req.headers.get("x-forwarded-proto") === "https" || req.nextUrl.protocol === "https:";
  const policy = csp(nonce, https);
  const headers = new Headers(req.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", policy);
  const res = NextResponse.next({ request: { headers } });
  res.headers.set("Content-Security-Policy", policy);
  return res;
}

export const config = {
  matcher: [
    { source: "/((?!api/|_next/static|_next/image|favicon|icon|robots.txt).*)" },
  ],
};
