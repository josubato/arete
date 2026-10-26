/*
  Numer startowy konta po zalogowaniu / potwierdzeniu maila. Strona logowania
  wola revealBib, lewy panel (BibPanel) odlicza do numeru, a potem nastepuje
  przejscie dalej. Numer przychodzi dopiero po poprawnym hasle albo kodzie -
  samo wpisanie nazwy uzytkownika niczego nie zdradza.
*/
export const BIB_EVENT = "arete:bib";
export const BIB_MS = 1900;     // tyle trwa pokaz przed przejsciem dalej

export type BibReveal = { no: number; kind: "login" | "welcome" };

export const bibLabel = (no: number) => `#${String(no).padStart(4, "0")}`;

/** Pokazuje numer i po chwili przechodzi pod `href`. Bez numeru - od razu. */
export function revealBib(no: number | null | undefined, kind: BibReveal["kind"], href: string) {
  if (!no) {
    window.location.href = href;
    return;
  }
  window.dispatchEvent(new CustomEvent<BibReveal>(BIB_EVENT, { detail: { no, kind } }));
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  setTimeout(() => { window.location.href = href; }, reduce ? 900 : BIB_MS);
}
