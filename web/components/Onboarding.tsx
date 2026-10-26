"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { GarminConnect } from "./GarminConnect";
import { Survey } from "./Survey";
import { type Me, useSession } from "./session";

/*
  Pierwsze logowanie: z jakiego zegarka korzystasz -> podpiecie danych.
  Dzis dziala tylko Garmin; reszta jest widoczna, ale zablokowana ("wkrotce").
  Trzeci krok to ankieta (cele, dni, czego unikac) - z niej plan i kalorie.
  Konta sprzed ankiety dostaja ja raz na sesje przegladarki, az ja wypelnia.
*/

const WATCHES: { id: string; name: string; ready: boolean }[] = [
  { id: "garmin", name: "Garmin", ready: true },
  { id: "apple", name: "Apple Watch", ready: false },
  { id: "polar", name: "Polar", ready: false },
  { id: "suunto", name: "Suunto", ready: false },
  { id: "coros", name: "Coros", ready: false },
  { id: "fitbit", name: "Fitbit / Pixel Watch", ready: false },
  { id: "samsung", name: "Samsung Galaxy Watch", ready: false },
];

export function Onboarding() {
  const { me, setMe, reload } = useSession();
  const [step, setStep] = useState<"watch" | "connect" | "survey">("watch");
  const [later, setLater] = useState(true);

  useEffect(() => {
    try { setLater(sessionStorage.getItem(LATER_KEY) === "1"); } catch { setLater(false); }
  }, []);

  const surveyOnly = !!me && me.onboarded && !me.survey_done && !later;
  const open = !!me && (!me.onboarded || surveyOnly);

  useEffect(() => {
    if (open) document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, [open]);

  if (!me || !open) return null;

  const patch = async (body: Record<string, unknown>) => setMe(await api<Me>("/api/auth/me", { method: "PATCH", json: body }));
  const pick = async (id: string) => {
    await patch({ watch: id });
    setStep("connect");
  };
  const finish = () => patch({ onboarded: true });
  const surveyLater = () => {
    try { sessionStorage.setItem(LATER_KEY, "1"); } catch { /* prywatne okno */ }
    setLater(true);
  };

  if (surveyOnly) {
    return (
      <Modal>
        <div className="px-5 sm:px-8 pt-6 pb-8">
          <p className="label">Nowość · 2 minuty</p>
          <h2 id="onb-title" className="display-xl text-[44px] sm:text-[56px] mt-2">Ułożymy Ci plan</h2>
          <p className="mt-2 mb-6">Powiedz, czego chcesz i ile masz czasu - Arete dobierze treningi i kalorie pod Ciebie.</p>
          <Survey onSaved={() => reload()} onSkip={surveyLater} />
        </div>
      </Modal>
    );
  }

  return (
    <Modal>
        <div className="flex items-center justify-between px-5 sm:px-8 pt-5">
          <p className="label">Krok {step === "watch" ? 1 : step === "connect" ? 2 : 3} z 3</p>
          <button className="label hover:text-ink" onClick={finish}>Pomiń na razie</button>
        </div>

        {step === "watch" && (
          <div className="px-5 sm:px-8 pb-8">
            <h2 id="onb-title" className="display-xl text-[48px] sm:text-[64px] mt-2">Witaj, {me.display_name ?? me.username}!</h2>
            <p className="mt-3 text-lg">Z jakiego zegarka korzystasz? Od tego zależy, skąd Arete weźmie Twoje dane.</p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6">
              {WATCHES.map((w) => (
                <button key={w.id} onClick={() => w.ready && pick(w.id)} disabled={!w.ready}
                        aria-disabled={!w.ready}
                        className={`relative text-left p-4 min-h-[96px] border-2 transition-all ${w.ready
                          ? "border-ink bg-card hover:shadow-[4px_4px_0_rgb(var(--accent))] hover:-translate-y-0.5"
                          : "border-line bg-track/40 text-muted cursor-not-allowed"}`}>
                  <b className="font-display text-xl leading-tight block">{w.name}</b>
                  <span className={`label mt-2 block ${w.ready ? "text-go" : ""}`}>{w.ready ? "działa" : "wkrótce"}</span>
                </button>
              ))}
            </div>
            <p className="mt-5 text-sm text-muted">
              Masz inny zegarek? Pracujemy nad nim. Do tego czasu możesz obserwować znajomych,
              dawać brawa i układać treningi - kliknij „Pomiń na razie”.
            </p>
          </div>
        )}

        {step === "connect" && (
          <div className="px-5 sm:px-8 pb-8">
            <h2 id="onb-title" className="display-xl text-[44px] sm:text-[56px] mt-2">Podepnij Garmina</h2>
            <p className="mt-2 mb-6">Wybierz sposób - zmienisz go później w ustawieniach.</p>
            <GarminConnect me={me} onLinked={() => { reload(); }} />
            <div className="flex justify-between items-center mt-8 border-t border-line pt-5">
              <button className="label hover:text-ink" onClick={() => setStep("watch")}>← zmień zegarek</button>
              <button className="btn btn-ghost" onClick={() => setStep("survey")}>{me.garmin ? "Dalej →" : "Później"}</button>
            </div>
          </div>
        )}

        {step === "survey" && (
          <div className="px-5 sm:px-8 pb-8">
            <h2 id="onb-title" className="display-xl text-[44px] sm:text-[56px] mt-2">Twój cel</h2>
            <p className="mt-2 mb-6">Dwie minuty - z tego Arete ułoży treningi i policzy kalorie.</p>
            <Survey onSaved={async () => { await finish(); reload(); }} onSkip={finish} />
          </div>
        )}
    </Modal>
  );
}

const LATER_KEY = "arete:survey-later";

function Modal({ children }: { children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-[60] bg-black/60 backdrop-blur-sm flex items-start sm:items-center justify-center p-3 sm:p-6 overflow-y-auto"
         role="dialog" aria-modal="true" aria-labelledby="onb-title">
      <div className="w-full max-w-2xl bg-paper border-2 border-ink shadow-[10px_10px_0_rgb(var(--shadow))] pop-in my-auto">
        {children}
      </div>
    </div>
  );
}
