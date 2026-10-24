/*
  Komunikacja z API.

  Strona i API sa pod jednym adresem: w chmurze load balancer kieruje /api/*
  do API, lokalnie robi to Next.js (rewrites w next.config.mjs). Dzieki temu
  ciasteczko sesji (HttpOnly) idzie samo, a przegladarka nie potrzebuje CORS.

  NEXT_PUBLIC_API_URL nadal ma pierwszenstwo, jesli ktos ustawi go przy
  budowaniu - przydatne, gdy API stoi pod inna domena.
*/

export function apiUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? "";
}

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(typeof detail === "string" ? detail : (detail as { message?: string })?.message ?? `HTTP ${status}`);
  }
  /** lista problemow z hasla albo pojedynczy komunikat */
  get problems(): string[] {
    const d = this.detail as { problems?: string[] } | undefined;
    return d?.problems ?? [this.message];
  }
  get code(): string | undefined {
    return (this.detail as { code?: string })?.code;
  }
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const r = await fetch(`${apiUrl()}${path}`, {
    credentials: "same-origin",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (r.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
    const next = window.location.pathname + window.location.search;
    window.location.href = `/logowanie?next=${encodeURIComponent(next)}`;
  }
  const text = await r.text();
  const data = text ? JSON.parse(text) : null;
  if (!r.ok) throw new ApiError(r.status, data?.detail ?? data);
  return data as T;
}
