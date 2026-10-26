"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { CodeEntry, type Verified } from "@/components/CodeEntry";
import { revealBib } from "@/lib/bib";
import { api, ApiError } from "@/lib/api";
import { hashParam } from "@/lib/safe";

// Potwierdzenie adresu: link z maila (#t=...) albo 6-cyfrowy kod.
export default function VerifyPage() {
  const [state, setState] = useState<"working" | "ok" | "error" | "code">("working");
  const [msg, setMsg] = useState("");
  const [email, setEmail] = useState("");
  const [emailSet, setEmailSet] = useState(false);
  const once = useRef(false);

  const done = (r: Verified) => {
    setState("ok");
    revealBib(r.member_no, "welcome", "/dzis");
  };

  useEffect(() => {
    if (once.current) return;
    once.current = true;
    const t = hashParam("t");
    const e = new URLSearchParams(window.location.search).get("email") ?? "";
    // token znika z paska adresu (historia przegladarki)
    history.replaceState(null, "", window.location.pathname);
    if (!t) {
      setEmail(e);
      setEmailSet(!!e);
      setState("code");
      return;
    }
    api<Verified>("/api/auth/verify", { method: "POST", json: { token: t } })
      .then(done)
      .catch((err: ApiError) => { setState("error"); setMsg(err.message); });
  }, []);

  return (
    <>
      {state === "working" && <p className="display-xl text-[64px]">Sprawdzam…</p>}
      {state === "ok" && (
        <div className="pop-in">
          <p className="label">Adres potwierdzony</p>
          <h1 className="display-xl text-[80px] sm:text-[104px] mt-2 verdict-in">Jesteś<br />w grze</h1>
        </div>
      )}
      {state === "code" && (
        <div className="pop-in">
          <p className="label">Ostatni krok</p>
          <h1 className="display-xl text-[64px] sm:text-[80px] mt-2">Wpisz kod</h1>
          {!emailSet ? (
            <form className="mt-8 flex flex-col gap-4"
                  onSubmit={(e) => { e.preventDefault(); if (email.includes("@")) setEmailSet(true); }}>
              <label htmlFor="email" className="label">E-mail, na który przyszedł kod</label>
              <input id="email" type="email" className="field" required autoComplete="email" value={email}
                     onChange={(e) => setEmail(e.target.value)} />
              <button className="btn btn-primary self-start">Dalej</button>
            </form>
          ) : (
            <div className="mt-8">
              <p className="mb-5">Kod wysłaliśmy na <b>{email}</b>.</p>
              <CodeEntry email={email} onDone={done} />
            </div>
          )}
        </div>
      )}
      {state === "error" && (
        <div className="pop-in">
          <h1 className="display-xl text-[64px] mt-2">Ups</h1>
          <p className="mt-4 text-lg">{msg}</p>
          <p className="mt-4">Możesz też <button className="underline" onClick={() => setState("code")}>wpisać kod z maila</button>.</p>
          <Link href="/logowanie" className="btn btn-ghost mt-8">Do logowania</Link>
        </div>
      )}
    </>
  );
}
