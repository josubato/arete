"use client";

import { useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";

/*
  6-cyfrowy kod z maila - alternatywa dla klikania w link (np. mail otwarty
  na telefonie, a rejestracja na komputerze). Wklejenie calego kodu dziala
  w kazdym polu. Po dobrym kodzie konto jest potwierdzone i zalogowane.
*/
export type Verified = { ok: boolean; username: string; member_no: number | null };

export function CodeEntry({ email, onDone }: { email: string; onDone: (r: Verified) => void }) {
  const [digits, setDigits] = useState(["", "", "", "", "", ""]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [resent, setResent] = useState(false);
  const boxes = useRef<(HTMLInputElement | null)[]>([]);

  const submit = async (code: string) => {
    setBusy(true);
    setErr(null);
    try {
      onDone(await api<Verified>("/api/auth/verify-code", { method: "POST", json: { email, code } }));
    } catch (e) {
      setErr((e as ApiError).message);
      setDigits(["", "", "", "", "", ""]);
      boxes.current[0]?.focus();
    } finally {
      setBusy(false);
    }
  };

  const put = (i: number, raw: string) => {
    const v = raw.replace(/\D/g, "");
    if (v.length > 1) {                       // wklejony caly kod
      const all = v.slice(0, 6).split("");
      const next = [...all, ...Array(6 - all.length).fill("")];
      setDigits(next);
      if (all.length === 6) submit(all.join(""));
      else boxes.current[all.length]?.focus();
      return;
    }
    const next = [...digits];
    next[i] = v;
    setDigits(next);
    if (v && i < 5) boxes.current[i + 1]?.focus();
    if (next.every((d) => d)) submit(next.join(""));
  };

  return (
    <div>
      <p className="label">Kod z maila</p>
      <div className="flex gap-2 mt-2" role="group" aria-label="Sześciocyfrowy kod">
        {digits.map((d, i) => (
          <input key={i} ref={(el) => { boxes.current[i] = el; }} value={d} disabled={busy}
                 inputMode="numeric" autoComplete={i === 0 ? "one-time-code" : "off"} maxLength={6}
                 aria-label={`Cyfra ${i + 1}`}
                 onChange={(e) => put(i, e.target.value)}
                 onKeyDown={(e) => { if (e.key === "Backspace" && !d && i > 0) boxes.current[i - 1]?.focus(); }}
                 className="field !w-12 sm:!w-14 !px-0 text-center font-mono text-2xl" />
        ))}
      </div>
      {err && <p className="text-halt text-sm mt-3 pop-in" role="alert">{err}</p>}
      {busy && <p className="label mt-3">Sprawdzam…</p>}
      <p className="text-sm text-muted mt-5">
        Nie ma maila? Zajrzyj do spamu albo{" "}
        {resent ? <span className="text-go">wysłaliśmy nowy kod.</span> : (
          <button type="button" className="underline text-ink" onClick={async () => {
            await api("/api/auth/resend", { method: "POST", json: { email } }).catch(() => {});
            setResent(true);
          }}>wyślij nowy kod</button>
        )}
      </p>
    </div>
  );
}
