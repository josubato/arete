"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { hashParam } from "@/lib/safe";

export default function VerifyPage() {
  const [state, setState] = useState<"working" | "ok" | "error">("working");
  const [msg, setMsg] = useState("");
  const once = useRef(false);

  useEffect(() => {
    if (once.current) return;
    once.current = true;
    const t = hashParam("t");
    // usuwamy token z paska adresu (historia przegladarki)
    history.replaceState(null, "", window.location.pathname);
    if (!t) {
      setState("error");
      setMsg("W linku brakuje kodu. Otwórz go jeszcze raz z maila.");
      return;
    }
    api("/api/auth/verify", { method: "POST", json: { token: t } })
      .then(() => {
        setState("ok");
        setTimeout(() => { window.location.href = "/ustawienia#garmin"; }, 1800);
      })
      .catch((e: ApiError) => { setState("error"); setMsg(e.message); });
  }, []);

  return (
    <>
      {state === "working" && <p className="display-xl text-[64px]">Sprawdzam…</p>}
      {state === "ok" && (
        <div className="pop-in">
          <p className="label">Adres potwierdzony</p>
          <h1 className="display-xl text-[80px] sm:text-[104px] mt-2 verdict-in">Jesteś<br />w grze</h1>
          <p className="mt-6 text-lg">Za chwilę przeniesiemy Cię do podpięcia Garmina.</p>
        </div>
      )}
      {state === "error" && (
        <div className="pop-in">
          <h1 className="display-xl text-[64px] mt-2">Ups</h1>
          <p className="mt-4 text-lg">{msg}</p>
          <Link href="/logowanie" className="btn btn-ghost mt-8">Do logowania</Link>
        </div>
      )}
    </>
  );
}
