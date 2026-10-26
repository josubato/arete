"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { C, Footer, HelpTip, Meander, Tile } from "@/components/ui";
import { SyncStatus, useOnSynced } from "@/components/SyncStatus";
import { useSession } from "@/components/session";
import { apiUrl } from "@/lib/api";

const API = apiUrl();

type Recommendation = {
  date: string;
  rest_day: boolean;
  workout_label: string;
  red_flags: string[];
  degraded_from: string | null;
  targets: { kcal: number; protein_g: number; fat_g: number; carbs_g: number } | null;
  needs_survey: boolean;
};

type Metrics = {
  date: string;
  sleep_score: number | null;
  sleep_hours: number | null;
  hrv_overnight_ms: number | null;
  body_battery_morning: number | null;
  rhr: number | null;
  weight_kg: number | null;
  steps: number | null;
};

export default function Dzis() {
  const [rec, setRec] = useState<Recommendation | null>(null);
  const [m, setM] = useState<Metrics | null>(null);
  const [apiDown, setApiDown] = useState(false);
  const admin = useSession().me?.role === "owner";

  const load = () => {
    fetch(`${API}/api/recommendation/today`)
      .then((r) => r.json()).then(setRec).catch(() => setApiDown(true));
    fetch(`${API}/api/metrics?limit=1`)
      .then((r) => r.json())
      .then((rows: Metrics[]) => rows.length && setM(rows[rows.length - 1]))
      .catch(() => {});
  };

  useEffect(load, []);
  // po synchronizacji (z przycisku albo z harmonogramu) swieze metryki i werdykt
  useOnSynced(load);

  const dash = (v: number | null | undefined, digits = 0) =>
    v == null ? "—" : v.toFixed(digits);

  const dateLong = new Date().toLocaleDateString("pl-PL", {
    weekday: "long", day: "numeric", month: "long",
  });

  return (
    <main className="max-w-3xl mx-auto px-5 py-8">
      <SyncStatus />

      {apiDown && (
        <div className="border border-halt/50 text-halt rounded-lg p-4 mb-6 text-sm">
          {admin
            ? <>API nie odpowiada. Lokalnie: <code className="text-ink">docker compose up</code>, w chmurze: grupa arete-prod-api.</>
            : "Nie możemy teraz połączyć się z serwerem. Spróbuj za chwilę."}
        </div>
      )}

      {/* karta planu */}
      <section className="mb-8">
        <Meander />
        <div className="bg-card border border-line border-t-0 rounded-b-lg p-6">
          <div className="flex items-start justify-between gap-3 mb-3">
            <div>
              <p className="text-muted text-sm">Plan na dziś</p>
              <p className="text-muted text-xs mt-0.5">{dateLong}</p>
            </div>
            <HelpTip title="Skąd bierze się plan na dziś">
              <p>
                Plan powstaje w dwóch warstwach. Tygodniowa to koszyk treningów
                do wykonania: długi bieg, jednostka intensywna, biegi spokojne,
                siłownia, mobility. Dzienna wybiera z tego koszyka konkretną
                pozycję na dziś.
              </p>
              <p>
                Wybór jest deterministyczny — te same dane zawsze dają tę samą
                decyzję. Najpierw sprawdzane są sygnały ostrzegawcze: spadek HRV
                powyżej 25% względem średniej z 7 dni, tętno spoczynkowe wyższe
                o ponad 7 uderzeń, sen krótszy niż 5 godzin lub ocena snu poniżej
                50, nocka poprzedniego dnia. Każdy z nich zamienia dzień w
                regeneracyjny.
              </p>
              <p>
                Jeśli nic nie zapaliło się na czerwono, brany jest trening o
                najwyższym priorytecie, który spełnia minima dla swojego typu.
                Interwały wymagają lepszego stanu niż spokojne wybieganie, więc
                przy gorszej nocy plan schodzi o poziom niżej zamiast kasować
                trening.
              </p>
            </HelpTip>
          </div>

          {rec ? (
            <div className="verdict-in">
              <h1 className="font-display text-4xl mb-4 leading-tight">
                {rec.workout_label}
              </h1>

              {rec.degraded_from && (
                <p className="text-sm mb-3" style={{ color: C.accent }}>
                  Zejście z planowanego treningu — dane z dziś nie pozwalają na
                  większe obciążenie.
                </p>
              )}

              {rec.red_flags.length > 0 && (
                <ul className="space-y-1 mb-4">
                  {rec.red_flags.map((f) => (
                    <li key={f} className="text-sm" style={{ color: C.halt }}>{f}</li>
                  ))}
                </ul>
              )}

              {rec.targets ? (
                <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted border-t border-line pt-4">
                  <span>Kalorie <b className="text-ink">{rec.targets.kcal}</b></span>
                  <span>Białko <b className="text-ink">{rec.targets.protein_g} g</b></span>
                  <span>Węglowodany <b className="text-ink">{rec.targets.carbs_g} g</b></span>
                  <span>Tłuszcz <b className="text-ink">{rec.targets.fat_g} g</b></span>
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-3 text-sm border-t border-line pt-4">
                  <span className="text-muted">
                    {rec.needs_survey
                      ? "To plan ogólny. Wypełnij ankietę, a dobierzemy treningi i kalorie pod Ciebie."
                      : "Dopisz w ankiecie wagę, wzrost i rok urodzenia, a policzymy kalorie."}
                  </span>
                  <Link href="/ustawienia#cele" className="btn btn-primary !min-h-[40px]">
                    {rec.needs_survey ? "Wypełnij ankietę →" : "Uzupełnij →"}
                  </Link>
                </div>
              )}
            </div>
          ) : (
            <p className="text-muted">Wczytuję plan…</p>
          )}
        </div>
      </section>

      {/* metryki poranne */}
      <section>
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-display text-xl">Dane z dzisiejszej nocy</h2>
          <HelpTip title="Co znaczą te liczby">
            <p>
              <b className="text-ink">HRV</b> to zmienność rytmu zatokowego
              mierzona podczas snu. Wyższe wartości zwykle idą w parze z lepszą
              regeneracją. Liczy się odchylenie od własnej średniej, nie
              porównanie z innymi ludźmi.
            </p>
            <p>
              <b className="text-ink">Tętno spoczynkowe</b> rośnie przy
              przemęczeniu, infekcji, odwodnieniu i po alkoholu. Skok o kilka
              uderzeń względem typowej wartości to sygnał.
            </p>
            <p>
              <b className="text-ink">Body Battery</b> to autorski wskaźnik
              Garmina łączący HRV, aktywność i stres w skalę 0–100.
            </p>
            <p>
              <b className="text-ink">Ocena snu</b> uwzględnia długość, fazy
              głębokie i REM oraz przerwy w śnie.
            </p>
          </HelpTip>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          <Tile label="Sen" value={dash(m?.sleep_hours, 1)} unit="h" delay={0} />
          <Tile label="Ocena snu" value={dash(m?.sleep_score)} delay={40} />
          <Tile label="HRV" value={dash(m?.hrv_overnight_ms)} unit="ms" delay={80} />
          <Tile label="Body Battery" value={dash(m?.body_battery_morning)} delay={120} />
          <Tile label="Tętno spoczynkowe" value={dash(m?.rhr)} unit="bpm" delay={160} />
          <Tile label="Waga" value={dash(m?.weight_kg, 1)} unit="kg" delay={200} />
        </div>
      </section>

      <Footer />
    </main>
  );
}
