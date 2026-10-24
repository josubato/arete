"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PasswordRules, passwordOk } from "@/components/PasswordRules";
import { api, ApiError } from "@/lib/api";
import { hashParam } from "@/lib/safe";

const USERNAME = /^[a-z0-9][a-z0-9._]{1,22}[a-z0-9]$/;

export default function RegisterPage() {
  const [f, setF] = useState({ invite: "", username: "", email: "", password: "", password2: "" });
  const [consent, setConsent] = useState(false);
  const [err, setErr] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [resent, setResent] = useState(false);

  useEffect(() => {
    const kod = hashParam("kod");
    if (kod) setF((x) => ({ ...x, invite: kod }));
  }, []);

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setF({ ...f, [k]: k === "username" ? e.target.value.toLowerCase().replace(/\s/g, "") : e.target.value });

  const userOk = USERNAME.test(f.username);
  const same = f.password === f.password2;
  const ready = f.invite.length >= 6 && userOk && f.email.includes("@") && passwordOk(f.password) && same && consent;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    setErr(null);
    setBusy(true);
    try {
      await api("/api/auth/register", { method: "POST",
        json: { invite: f.invite.trim(), username: f.username, email: f.email, password: f.password } });
      setDone(true);
    } catch (e) {
      setErr((e as ApiError).problems);
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <div className="pop-in">
        <p className="label">Prawie gotowe</p>
        <h1 className="display-xl text-[64px] sm:text-[80px] mt-2">Sprawdź skrzynkę</h1>
        <p className="mt-6 text-lg">
          Wysłaliśmy link na <b>{f.email}</b>. Kliknij go w ciągu 24 godzin - dopiero wtedy konto powstanie na dobre.
        </p>
        <p className="mt-4 text-muted text-sm">Nie widzisz maila? Zajrzyj do spamu albo:</p>
        {!resent ? (
          <button className="btn btn-ghost mt-3" onClick={async () => {
            await api("/api/auth/resend", { method: "POST", json: { email: f.email } }).catch(() => {});
            setResent(true);
          }}>Wyślij jeszcze raz</button>
        ) : <p className="text-go text-sm mt-3">Wysłane ponownie.</p>}
      </div>
    );
  }

  return (
    <>
      <p className="label">Z zaproszeniem</p>
      <h1 className="display-xl text-[64px] sm:text-[80px] mt-2">Załóż konto</h1>
      <form onSubmit={submit} className="mt-8 flex flex-col gap-5" noValidate>
        <div>
          <label htmlFor="invite" className="label">Kod zaproszenia</label>
          <input id="invite" className="field mt-2 font-mono" required autoComplete="off" value={f.invite} onChange={set("invite")} />
        </div>
        <div>
          <label htmlFor="username" className="label">Nazwa użytkownika</label>
          <div className="relative mt-2">
            <span className="absolute left-4 top-1/2 -translate-y-1/2 text-muted">@</span>
            <input id="username" className="field !pl-9" required autoComplete="username" maxLength={24}
                   value={f.username} onChange={set("username")} aria-describedby="username-hint" />
          </div>
          <p id="username-hint" className={`text-sm mt-1.5 ${f.username && !userOk ? "text-halt" : "text-muted"}`}>
            3–24 znaki: małe litery, cyfry, kropka, podkreślnik. Po niej znajdą Cię znajomi.
          </p>
        </div>
        <div>
          <label htmlFor="email" className="label">E-mail</label>
          <input id="email" type="email" className="field mt-2" required autoComplete="email" value={f.email} onChange={set("email")} />
          <p className="text-sm mt-1.5 text-muted">Zapisany zaszyfrowany. Nie pokazujemy go nikomu.</p>
        </div>
        <div>
          <label htmlFor="password" className="label">Hasło</label>
          <input id="password" type="password" className="field mt-2" required autoComplete="new-password"
                 value={f.password} onChange={set("password")} />
          <PasswordRules password={f.password} />
        </div>
        <div>
          <label htmlFor="password2" className="label">Powtórz hasło</label>
          <input id="password2" type="password" className="field mt-2" required autoComplete="new-password"
                 value={f.password2} onChange={set("password2")} />
          {f.password2 && !same && <p className="text-halt text-sm mt-1.5">Hasła się różnią.</p>}
        </div>
        <label className="flex items-start gap-3 text-sm cursor-pointer">
          <input type="checkbox" className="mt-0.5 w-5 h-5 accent-[#C2410C] shrink-0" checked={consent}
                 onChange={(e) => setConsent(e.target.checked)} />
          <span>
            Zgadzam się na przetwarzanie moich danych o zdrowiu i aktywności (sen, tętno, HRV, treningi)
            w celu działania Arete. Mogę w każdej chwili usunąć konto razem z danymi.{" "}
            <Link href="/prywatnosc" className="underline" target="_blank">Jak chronimy dane</Link>
          </span>
        </label>
        {err && (
          <ul className="text-halt text-sm pop-in" role="alert">
            {err.map((e) => <li key={e}>• {e}</li>)}
          </ul>
        )}
        <button className="btn btn-primary mt-2" disabled={!ready || busy}>{busy ? "Zakładam…" : "Załóż konto"}</button>
      </form>
      <p className="mt-8 text-sm text-muted">Masz już konto? <Link href="/logowanie" className="underline text-ink">Zaloguj się</Link></p>
    </>
  );
}
