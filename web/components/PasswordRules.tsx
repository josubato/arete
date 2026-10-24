"use client";

/*
  Te same zasady co w API (app/security.py). Formularz pokazuje je na zywo,
  ale decyduje serwer - dodatkowo sprawdza hasla z wyciekow (Have I Been Pwned).
*/

export const RULES: { id: string; label: string; test: (p: string) => boolean }[] = [
  { id: "len", label: "co najmniej 8 znaków", test: (p) => p.length >= 8 },
  { id: "letter", label: "litera", test: (p) => /[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]/.test(p) },
  { id: "digit", label: "cyfra", test: (p) => /\d/.test(p) },
  { id: "special", label: "znak specjalny (! ? # @ % …)", test: (p) => /[^\p{L}\p{N}\s]|_/u.test(p) },
];

export const passwordOk = (p: string) => RULES.every((r) => r.test(p)) && p.length <= 128;

function strength(p: string): number {
  if (!p) return 0;
  let s = RULES.filter((r) => r.test(p)).length;
  if (p.length >= 12) s += 1;
  if (p.length >= 16) s += 1;
  return Math.min(s, 6);
}

export function PasswordRules({ password }: { password: string }) {
  const s = strength(password);
  const labels = ["", "bardzo słabe", "słabe", "takie sobie", "dobre", "mocne", "bardzo mocne"];
  const color = s <= 2 ? "rgb(var(--halt))" : s <= 4 ? "rgb(var(--accent))" : "rgb(var(--go))";
  return (
    <div className="mt-2">
      <div className="flex gap-1 h-1.5" aria-hidden="true">
        {Array.from({ length: 6 }).map((_, i) => (
          <span key={i} className="flex-1 transition-colors duration-300"
                style={{ background: i < s ? color : "rgb(var(--track))" }} />
        ))}
      </div>
      <p className="label mt-1.5 normal-case" aria-live="polite">{password ? labels[s] : " "}</p>
      <ul className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
        {RULES.map((r) => {
          const ok = r.test(password);
          return (
            <li key={r.id} className={`flex items-center gap-2 transition-colors ${ok ? "text-go" : "text-muted"}`}>
              <span aria-hidden="true" className={`inline-flex w-4 h-4 items-center justify-center border-2 text-[10px] leading-none
                ${ok ? "bg-go border-go text-white" : "border-line"}`}>{ok ? "✓" : ""}</span>
              {r.label}
              <span className="sr-only">{ok ? "spełnione" : "niespełnione"}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
