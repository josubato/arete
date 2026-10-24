"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    await api("/api/auth/forgot", { method: "POST", json: { email } }).catch(() => {});
    setSent(true);
    setBusy(false);
  };

  return (
    <>
      <p className="label">Bez paniki</p>
      <h1 className="display-xl text-[64px] sm:text-[80px] mt-2">Nowe hasło</h1>
      {sent ? (
        <p className="mt-8 text-lg pop-in">
          Jeśli <b>{email}</b> ma konto w Arete, za chwilę dostanie link do ustawienia nowego hasła. Link działa godzinę.
        </p>
      ) : (
        <form onSubmit={submit} className="mt-8 flex flex-col gap-5">
          <div>
            <label htmlFor="email" className="label">E-mail konta</label>
            <input id="email" type="email" className="field mt-2" required autoComplete="email" autoFocus
                   value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <button className="btn btn-primary" disabled={busy}>Wyślij link</button>
        </form>
      )}
      <p className="mt-10 text-sm"><Link href="/logowanie" className="underline">← logowanie</Link></p>
    </>
  );
}
