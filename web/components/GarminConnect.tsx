"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Me } from "./session";

/*
  Podpinanie Garmina, wspolne dla onboardingu i ustawien. Dwa tryby:
   - personal: klucz oficjalnego Garmin Personal API (bez hasla, tylko odczyt),
   - full: login do Garmin Connect, jak aplikacja na telefonie (wiecej danych,
     wysylka treningow na zegarek; czasem kod MFA z maila).
  Po podpieciu worker od razu pobiera wybrany zakres historii.
*/

type Mode = "personal" | "full";
type LinkState = { id: string; state: "pending" | "working" | "mfa" | "linked" | "failed"; message: string | null };

const KEY_URL = "https://connect.garmin.com/app/settings/personalApiToken";

const BOTH = ["Sen i ocena snu", "HRV", "Tętno spoczynkowe", "Body Battery i stres", "Kroki i kalorie",
              "Aktywności z mapą trasy", "Waga (jeśli ważysz się z Garminem)"];
const FULL_ONLY = ["VO2max i status treningowy", "Prognozy czasów 5 km – maraton",
                   "Wysyłanie treningów z planu na zegarek"];

const RANGES = [30, 90, 180, 365];

function Check({ on }: { on: boolean }) {
  return (
    <span aria-hidden="true" className={`inline-flex w-5 h-5 shrink-0 items-center justify-center text-xs font-bold ${
      on ? "bg-go text-white" : "bg-track text-muted"}`}>{on ? "✓" : "–"}</span>
  );
}

export function Comparison() {
  return (
    <table className="w-full text-sm border-collapse">
      <thead>
        <tr className="border-b-2 border-ink text-left">
          <th className="py-2 pr-3 font-normal label">Dane</th>
          <th className="py-2 px-2 font-normal label text-center">Oficjalny klucz</th>
          <th className="py-2 pl-2 font-normal label text-center">Pełny login</th>
        </tr>
      </thead>
      <tbody>
        {BOTH.map((r) => (
          <tr key={r} className="border-b border-line">
            <td className="py-1.5 pr-3">{r}</td>
            <td className="text-center"><span className="inline-flex"><Check on /></span></td>
            <td className="text-center"><span className="inline-flex"><Check on /></span></td>
          </tr>
        ))}
        {FULL_ONLY.map((r) => (
          <tr key={r} className="border-b border-line">
            <td className="py-1.5 pr-3">{r}</td>
            <td className="text-center"><span className="inline-flex"><Check on={false} /></span></td>
            <td className="text-center"><span className="inline-flex"><Check on /></span></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function GarminConnect({ me, onLinked }: { me: Me; onLinked: () => void }) {
  const [mode, setMode] = useState<Mode | null>(null);
  const [key, setKey] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [days, setDays] = useState(90);
  const [code, setCode] = useState("");
  const [link, setLink] = useState<LinkState | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  const poll = (id: string) => {
    if (timer.current) clearInterval(timer.current);
    timer.current = setInterval(async () => {
      try {
        const s = await api<LinkState>(`/api/garmin/link/${id}`);
        setLink(s);
        if (s.state === "linked" || s.state === "failed") {
          clearInterval(timer.current!);
          if (s.state === "linked") onLinked();
        }
      } catch { /* nastepna proba za chwile */ }
    }, 2000);
  };

  const start = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      const body = mode === "personal" ? { mode, api_key: key, sync_days: days } : { mode, email, password, sync_days: days };
      const s = await api<LinkState>("/api/garmin/link", { method: "POST", json: body });
      setPassword("");
      setKey("");
      setLink({ ...s, message: null });
      poll(s.id);
    } catch (e) {
      setErr((e as ApiError).message);
    }
  };

  const sendCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!link) return;
    setErr(null);
    try {
      await api(`/api/garmin/link/${link.id}/mfa`, { method: "POST", json: { code } });
      setCode("");
      setLink({ ...link, state: "working", message: null });
    } catch (e) {
      setErr((e as ApiError).message);
    }
  };

  const working = link && (link.state === "pending" || link.state === "working");

  if (link?.state === "linked") {
    return (
      <div className="pop-in border-2 border-go p-5 bg-card">
        <p className="font-display text-3xl text-go">Podpięte!</p>
        <p className="mt-2">Pobieram dane z ostatnich {days} dni. Pierwsze pojawią się za kilka minut,
          cała historia - do pół godziny. Możesz już korzystać z aplikacji.</p>
      </div>
    );
  }
  if (working) {
    return (
      <p className="flex items-center gap-3 font-semibold py-4">
        <span className="w-5 h-5 border-[3px] border-ink border-t-accent rounded-full animate-spin" />
        Łączę z Garminem…
      </p>
    );
  }
  if (link?.state === "mfa") {
    return (
      <form onSubmit={sendCode} className="flex flex-col gap-4 pop-in max-w-md">
        <p className="font-semibold">{link.message}</p>
        <div>
          <label htmlFor="g-code" className="label">Kod z maila od Garmina</label>
          <input id="g-code" inputMode="numeric" pattern="\d{4,12}" required autoFocus autoComplete="one-time-code"
                 className="field mt-2 text-2xl tracking-[0.4em] font-mono" value={code}
                 onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
        </div>
        <button className="btn btn-primary self-start">Potwierdź kod</button>
        {err && <p className="text-halt text-sm">{err}</p>}
      </form>
    );
  }

  return (
    <div>
      {me.garmin?.status === "error" && (
        <p className="border-2 border-halt text-halt p-3 mb-5 text-sm">
          {me.garmin.error ?? "Garmin wylogował Arete."} Podepnij go ponownie.
        </p>
      )}
      {link?.state === "failed" && <p className="text-halt mb-4 pop-in" role="alert">{link.message ?? "Nie udało się."}</p>}

      <div className="grid sm:grid-cols-2 gap-3" role="radiogroup" aria-label="Sposób podpięcia">
        {([
          ["personal", "Oficjalny klucz Garmina", "Bez hasła. Klucz tylko do odczytu z Twojego konta Garmin Connect - odwołasz go jednym kliknięciem.", "zalecane"],
          ["full", "Pełny login", "Login i hasło jak w aplikacji na telefon. Więcej danych i wysyłanie treningów na zegarek. Hasła nie zapisujemy.", ""],
        ] as const).map(([id, title, desc, badge]) => (
          <button key={id} type="button" role="radio" aria-checked={mode === id} onClick={() => setMode(id)}
                  className={`text-left p-4 border-2 transition-all ${mode === id
                    ? "border-ink bg-card shadow-[4px_4px_0_rgb(var(--accent))]" : "border-line hover:border-ink"}`}>
            <span className="flex items-center justify-between gap-2">
              <b className="font-display text-2xl">{title}</b>
              {badge && <span className="label text-go">{badge}</span>}
            </span>
            <span className="block text-sm text-muted mt-1">{desc}</span>
          </button>
        ))}
      </div>

      <details className="mt-4 text-sm">
        <summary className="cursor-pointer underline">Co daje który sposób?</summary>
        <div className="mt-3"><Comparison /></div>
      </details>

      {mode && (
        <form onSubmit={start} className="mt-6 flex flex-col gap-5 pop-in max-w-lg">
          {mode === "personal" ? (
            <>
              <ol className="list-decimal pl-5 space-y-1.5 text-[15px]">
                <li>Otwórz <a href={KEY_URL} target="_blank" rel="noopener noreferrer" className="underline font-semibold">
                  Garmin Connect → Ustawienia → Personal API</a> i zaloguj się swoim kontem Garmin.</li>
                <li>Utwórz nowy klucz (nazwij go np. „Arete”).</li>
                <li>Skopiuj klucz w całości i wklej poniżej.</li>
              </ol>
              <div>
                <label htmlFor="g-key" className="label">Klucz Personal API</label>
                <input id="g-key" className="field mt-2 font-mono text-sm" required autoComplete="off" spellCheck={false}
                       value={key} onChange={(e) => setKey(e.target.value.trim())} />
                <p className="text-sm text-muted mt-1.5">Zapisujemy go zaszyfrowanego. Usunięcie klucza w Garmin Connect od razu odcina Arete.</p>
              </div>
            </>
          ) : (
            <>
              <div>
                <label htmlFor="g-email" className="label">E-mail w Garmin Connect</label>
                <input id="g-email" type="email" className="field mt-2" required autoComplete="off"
                       value={email} onChange={(e) => setEmail(e.target.value)} />
              </div>
              <div>
                <label htmlFor="g-pass" className="label">Hasło do Garmina</label>
                <input id="g-pass" type="password" className="field mt-2" required autoComplete="off"
                       value={password} onChange={(e) => setPassword(e.target.value)} />
                <p className="text-sm text-muted mt-1.5">Hasło idzie szyfrowanym połączeniem do naszego workera, który
                  wymienia je na tokeny i od razu zapomina. Garmin może przysłać kod na maila - zapytamy o niego.</p>
              </div>
            </>
          )}
          <fieldset>
            <legend className="label">Pobierz historię z ostatnich</legend>
            <div className="flex flex-wrap gap-2 mt-2">
              {RANGES.map((r) => (
                <button key={r} type="button" onClick={() => setDays(r)} aria-pressed={days === r}
                        className={`btn !min-h-[40px] !px-4 ${days === r ? "bg-ink text-paper" : "btn-ghost"}`}>
                  {r === 365 ? "roku" : `${r} dni`}
                </button>
              ))}
            </div>
          </fieldset>
          <button className="btn btn-primary self-start">Podepnij i pobierz dane</button>
          {err && <p className="text-halt text-sm">{err}</p>}
        </form>
      )}
    </div>
  );
}
