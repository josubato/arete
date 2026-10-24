"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PasswordRules, passwordOk } from "@/components/PasswordRules";
import { api, ApiError } from "@/lib/api";
import { hashParam } from "@/lib/safe";

export default function ResetPage() {
  const [token, setToken] = useState("");
  const [p1, setP1] = useState("");
  const [p2, setP2] = useState("");
  const [err, setErr] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setToken(hashParam("t"));
    history.replaceState(null, "", window.location.pathname);
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      await api("/api/auth/reset", { method: "POST", json: { token, password: p1 } });
      window.location.href = "/dzis";
    } catch (e) {
      setErr((e as ApiError).problems);
      setBusy(false);
    }
  };

  return (
    <>
      <p className="label">Ostatni krok</p>
      <h1 className="display-xl text-[64px] sm:text-[80px] mt-2">Ustaw hasło</h1>
      {!token ? (
        <p className="mt-8">Link jest niepełny. <Link href="/reset-hasla" className="underline">Poproś o nowy</Link>.</p>
      ) : (
        <form onSubmit={submit} className="mt-8 flex flex-col gap-5">
          <div>
            <label htmlFor="p1" className="label">Nowe hasło</label>
            <input id="p1" type="password" className="field mt-2" required autoComplete="new-password" autoFocus
                   value={p1} onChange={(e) => setP1(e.target.value)} />
            <PasswordRules password={p1} />
          </div>
          <div>
            <label htmlFor="p2" className="label">Powtórz</label>
            <input id="p2" type="password" className="field mt-2" required autoComplete="new-password"
                   value={p2} onChange={(e) => setP2(e.target.value)} />
            {p2 && p1 !== p2 && <p className="text-halt text-sm mt-1.5">Hasła się różnią.</p>}
          </div>
          {err && <ul className="text-halt text-sm" role="alert">{err.map((e) => <li key={e}>• {e}</li>)}</ul>}
          <button className="btn btn-primary" disabled={busy || !passwordOk(p1) || p1 !== p2}>Zapisz i zaloguj</button>
          <p className="text-sm text-muted">Po zmianie wylogujemy Cię ze wszystkich innych urządzeń.</p>
        </form>
      )}
    </>
  );
}
