"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { GarminConnect } from "./GarminConnect";
import { type Me, useSession } from "./session";

/*
  Pierwsze logowanie: z jakiego zegarka korzystasz -> podpiecie danych.
  Dzis dziala Garmin; reszta to zapis wyboru (wiemy, co dodac najpierw).
*/

const WATCHES: { id: string; name: string; ready: boolean; note?: string }[] = [
  { id: "garmin", name: "Garmin", ready: true },
  { id: "apple", name: "Apple Watch", ready: false,
    note: "Apple nie udostępnia danych zdrowia przez internet - potrzebna będzie mała aplikacja na iPhone'a, która prześle je z aplikacji Zdrowie. Pracujemy nad tym." },
  { id: "polar", name: "Polar", ready: false },
  { id: "suunto", name: "Suunto", ready: false },
  { id: "coros", name: "Coros", ready: false },
  { id: "fitbit", name: "Fitbit / Pixel Watch", ready: false },
  { id: "samsung", name: "Samsung Galaxy Watch", ready: false },
  { id: "other", name: "Inny / bez zegarka", ready: false },
];

export function Onboarding() {
  const { me, setMe, reload } = useSession();
  const [step, setStep] = useState<"watch" | "connect" | "later">("watch");
  const [watch, setWatch] = useState<string | null>(null);

  useEffect(() => {
    if (me && !me.onboarded) document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, [me]);

  if (!me || me.onboarded) return null;

  const patch = async (body: Record<string, unknown>) => setMe(await api<Me>("/api/auth/me", { method: "PATCH", json: body }));
  const pick = async (id: string) => {
    setWatch(id);
    await patch({ watch: id });
    setStep(id === "garmin" ? "connect" : "later");
  };
  const finish = () => patch({ onboarded: true });
  const chosen = WATCHES.find((w) => w.id === watch);

  return (
    <div className="fixed inset-0 z-[60] bg-black/60 backdrop-blur-sm flex items-start sm:items-center justify-center p-3 sm:p-6 overflow-y-auto"
         role="dialog" aria-modal="true" aria-labelledby="onb-title">
      <div className="w-full max-w-2xl bg-paper border-2 border-ink shadow-[10px_10px_0_rgb(var(--shadow))] pop-in my-auto">
        <div className="flex items-center justify-between px-5 sm:px-8 pt-5">
          <p className="label">Krok {step === "watch" ? 1 : 2} z 2</p>
          <button className="label hover:text-ink" onClick={finish}>Pomiń na razie</button>
        </div>

        {step === "watch" && (
          <div className="px-5 sm:px-8 pb-8">
            <h2 id="onb-title" className="display-xl text-[48px] sm:text-[64px] mt-2">Witaj, {me.display_name ?? me.username}!</h2>
            <p className="mt-3 text-lg">Z jakiego zegarka korzystasz? Od tego zależy, skąd Arete weźmie Twoje dane.</p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6">
              {WATCHES.map((w) => (
                <button key={w.id} onClick={() => pick(w.id)}
                        className="relative text-left p-4 min-h-[96px] border-2 border-ink bg-card hover:shadow-[4px_4px_0_rgb(var(--accent))] hover:-translate-y-0.5 transition-all">
                  <b className="font-display text-xl leading-tight block">{w.name}</b>
                  <span className={`label mt-2 block ${w.ready ? "text-go" : ""}`}>{w.ready ? "działa" : "wkrótce"}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {step === "connect" && (
          <div className="px-5 sm:px-8 pb-8">
            <h2 id="onb-title" className="display-xl text-[44px] sm:text-[56px] mt-2">Podepnij Garmina</h2>
            <p className="mt-2 mb-6">Wybierz sposób - zmienisz go później w ustawieniach.</p>
            <GarminConnect me={me} onLinked={() => { reload(); }} />
            <div className="flex justify-between items-center mt-8 border-t border-line pt-5">
              <button className="label hover:text-ink" onClick={() => setStep("watch")}>← zmień zegarek</button>
              <button className="btn btn-ghost" onClick={finish}>{me.garmin ? "Gotowe →" : "Później"}</button>
            </div>
          </div>
        )}

        {step === "later" && chosen && (
          <div className="px-5 sm:px-8 pb-8">
            <h2 id="onb-title" className="display-xl text-[44px] sm:text-[56px] mt-2">{chosen.name} - wkrótce</h2>
            <p className="mt-4 text-lg">{chosen.note ?? "Jeszcze nie pobieramy danych z tego zegarka. Zapisaliśmy Twój wybór - to podpowiada nam, co dodać najpierw."}</p>
            <p className="mt-3 text-muted">W międzyczasie możesz obserwować znajomych, dawać brawa i walczyć w rankingu - a jeśli masz też Garmina, podepnij go.</p>
            <div className="flex flex-wrap gap-3 mt-8">
              <button className="btn btn-primary" onClick={finish}>Wchodzę do Arete →</button>
              <button className="btn btn-ghost" onClick={() => setStep("watch")}>Wybierz inny</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
