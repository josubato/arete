"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { revealBib } from "@/lib/bib";
import { safeNext } from "@/lib/safe";

export default function LoginPage() {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [unverified, setUnverified] = useState(false);
  const [resent, setResent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [next, setNext] = useState("/dzis");

  useEffect(() => {
    setNext(safeNext(new URLSearchParams(window.location.search).get("next")));
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      const r = await api<{ member_no: number | null }>("/api/auth/login", { method: "POST", json: { login, password } });
      revealBib(r.member_no, "login", next);
    } catch (e) {
      const ae = e as ApiError;
      setUnverified(ae.code === "unverified");
      setErr(ae.message);
      setBusy(false);
    }
  };

  const resend = async () => {
    if (!login.includes("@")) {
      setErr("Wpisz adres e-mail (nie nazwę), żeby wysłać link jeszcze raz.");
      return;
    }
    await api("/api/auth/resend", { method: "POST", json: { email: login } }).catch(() => {});
    setResent(true);
  };

  return (
    <>
      <p className="label">Witaj z powrotem</p>
      <h1 className="display-xl text-[72px] sm:text-[88px] mt-2">Zaloguj</h1>
      <form onSubmit={submit} className="mt-8 flex flex-col gap-5">
        <div>
          <label htmlFor="login" className="label">Nazwa użytkownika albo e-mail</label>
          <input id="login" className="field mt-2" autoComplete="username" required autoFocus
                 value={login} onChange={(e) => setLogin(e.target.value)} />
        </div>
        <div>
          <div className="flex justify-between items-baseline">
            <label htmlFor="password" className="label">Hasło</label>
            <Link href="/reset-hasla" className="text-sm underline">Nie pamiętam</Link>
          </div>
          <input id="password" type="password" className="field mt-2" autoComplete="current-password" required
                 value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        {err && <p className="text-halt text-sm pop-in" role="alert">{err}</p>}
        {unverified && !resent && (
          <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
            <Link href={`/potwierdz${login.includes("@") ? `?email=${encodeURIComponent(login)}` : ""}`} className="underline">
              Mam kod z maila
            </Link>
            <button type="button" onClick={resend} className="underline">Wyślij nowy mail</button>
          </div>
        )}
        {resent && <p className="text-go text-sm">Jeśli konto czeka na potwierdzenie, nowy link jest w drodze.</p>}
        <button className="btn btn-primary mt-2" disabled={busy}>{busy ? "Loguję…" : "Zaloguj się"}</button>
      </form>
      <p className="mt-10 text-sm text-muted">
        Nie masz konta? <Link href="/rejestracja" className="underline text-ink">Załóż je w minutę</Link>.
      </p>
    </>
  );
}
