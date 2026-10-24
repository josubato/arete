/** Docelowa strona po zalogowaniu - tylko sciezka w obrebie Arete (bez open redirect). */
export function safeNext(raw: string | null | undefined, fallback = "/dzis"): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) return fallback;
  return raw;
}

/** Parametr z fragmentu adresu (#t=..., #kod=...) - fragment nie trafia do logow serwera. */
export function hashParam(name: string): string {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.hash.slice(1)).get(name) ?? "";
}
