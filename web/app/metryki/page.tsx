"use client";

import { useEffect, useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart,
  ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip,
  XAxis, YAxis,
} from "recharts";
import { C, Footer, Panel, Tile } from "@/components/ui";
import { apiUrl } from "@/lib/api";

const API = apiUrl();
const short = (d: string) => d.slice(5).replace("-", ".");
const paceStr = (p: number | null) =>
  p == null ? "—" : `${Math.floor(p)}:${String(Math.round((p % 1) * 60)).padStart(2, "0")}`;

const axis = { stroke: C.muted, fontSize: 11 };
const tip = {
  contentStyle: { background: C.panel, border: `1px solid ${C.line}`, borderRadius: 8, fontSize: 12 },
  labelStyle: { color: C.muted },
};

type Report = {
  range: { start: string; end: string; days: number };
  load: {
    series: { date: string; daily: number; ctl: number; atl: number; tsb: number; acwr: number }[];
    current: { ctl: number; atl: number; tsb: number; acwr: number } | null;
  };
  efficiency: { date: string; ef: number; distance_km: number; avg_hr: number; pace: number | null }[];
  hrv: { date: string; hrv: number; baseline: number; lower: number; upper: number }[];
  intensity: {
    percent: Record<string, number>; minutes: Record<string, number>;
    total_min: number; easy_pct: number; gray_zone_pct: number; hard_pct: number;
    runs_with_zones: number; runs_estimated: number;
  };
  weight: { series: { date: string; weight: number; trend: number }[]; kg_per_week: number | null; points: number };
  volume: { week: string; km: number; minutes: number; runs: number }[];
  top_loads: { date: string; title: string; type: string; duration_min: number; avg_hr: number; trimp: number }[];
  correlations: { name: string; r: number; n: number; description: string }[];
  form: {
    available: boolean;
    series: Record<string, number | string | null>[];
    summary: { key: string; label: string; unit: string; current: number | null;
               baseline: number; target: number; status: string; n: number;
               delta_vs_baseline: number | null; higher_better: boolean }[];
    note: string;
  };
  vo2max: {
    available: boolean;
    series: { date: string; vo2max: number }[];
    current?: number; min?: number; max?: number;
    change?: number; change_pct?: number | null; n?: number;
  };
  progress: {
    window_days: number;
    previous_period: { from: string; to: string; runs: number };
    current_period: { from: string; to: string; runs: number };
    fields: { key: string; label: string; previous: number | null; current: number | null;
              change_pct: number | null; improved: boolean | null }[];
    note: string;
  };
  prediction_history: {
    series: Record<string, unknown>[];
    garmin: Record<string, unknown>[];
    garmin_available: boolean;
    window_days: number;
    distances: string[];
    source: string;
    note: string;
  };
  races: {
    available: boolean;
    reference: { distance_km: number; date: string; pace: number; avg_hr: number; duration_min: number } | null;
    predictions: { name: string; distance_km: number; minutes: number; time: string;
                   pace_min_per_km: number; extrapolation: number; confidence: string }[];
    all_efforts: { bucket: string; date: string; distance_km: number; duration_min: number;
                   pace: number; avg_hr: number }[];
  };
};

export default function Metryki() {
  const [d, setD] = useState<Report | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [days, setDays] = useState(180);
  const [race, setRace] = useState("Półmaraton");
  const [histDist, setHistDist] = useState("Półmaraton");
  const [predSource, setPredSource] = useState<"runs" | "all">("runs");

  useEffect(() => {
    setD(null);
    fetch(`${API}/api/analytics?days=${days}&pred_source=${predSource}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.statusText)))
      .then(setD).catch((e) => setErr(String(e)));
  }, [days, predSource]);

  if (err) return <main className="max-w-5xl mx-auto p-6" style={{ color: C.halt }}>Błąd: {err}</main>;
  if (!d) return <main className="max-w-5xl mx-auto p-6 text-muted">Liczę metryki…</main>;

  const cur = d.load.current;
  const tsbTone = cur ? (cur.tsb > 5 ? C.go : cur.tsb < -20 ? C.halt : C.laurel) : C.ivory;
  const acwrTone = cur ? (cur.acwr > 1.5 ? C.halt : cur.acwr < 0.8 ? C.sky : C.go) : C.ivory;

  const zoneData = ["z1", "z2", "z3", "z4", "z5"].map((z) => ({
    zone: z.toUpperCase(), pct: d.intensity.percent[z] ?? 0, min: d.intensity.minutes[z] ?? 0,
  }));

  const efTrend = d.efficiency.length > 5
    ? ((d.efficiency.slice(-3).reduce((s, x) => s + x.ef, 0) / 3) /
       (d.efficiency.slice(0, 3).reduce((s, x) => s + x.ef, 0) / 3) - 1) * 100
    : null;

  const sel = d.races?.predictions?.find((p) => p.name === race);

  return (
    <main className="max-w-5xl mx-auto px-5 py-8">
      <header className="flex items-end justify-between mb-6">
        <div>
          <h1 className="font-display text-3xl">Metryki</h1>
          <p className="text-muted text-sm mt-1">{d.range.start} — {d.range.end}</p>
        </div>
        <div className="flex gap-2">
          {[30, 90, 180, 365].map((n) => (
            <button key={n} onClick={() => setDays(n)}
              className={`px-3 py-1 rounded text-sm border transition-colors ${
                days === n ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
              }`}>{n === 365 ? "rok" : `${n} dni`}</button>
          ))}
        </div>
      </header>

      {cur && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
          <Tile label="Forma (CTL)" value={String(cur.ctl)} hint="średnia obciążenia z 42 dni" delay={0} />
          <Tile label="Zmęczenie (ATL)" value={String(cur.atl)} hint="średnia z 7 dni" delay={40} />
          <Tile label="Świeżość (TSB)" value={String(cur.tsb)} tone={tsbTone} delay={80}
                hint={cur.tsb > 5 ? "wypoczęty" : cur.tsb < -20 ? "głębokie zmęczenie" : "w treningu"} />
          <Tile label="ACWR" value={cur.acwr.toFixed(2)} tone={acwrTone} delay={120}
                hint={cur.acwr > 1.5 ? "skok obciążenia" : "w normie"} />
        </div>
      )}

      <Panel
        title="Obciążenie treningowe"
        subtitle="Forma budowana przez tygodnie, zmęczenie z ostatnich dni i różnica między nimi."
        helpTitle="CTL, ATL, TSB i ACWR"
        help={
          <>
            <p>
              Model impulse-response opisany przez Banistera, spopularyzowany
              przez Andrew Coggana. Każdy trening dostaje punktację obciążenia
              (TRIMP), liczoną z czasu trwania i średniego tętna względem Twojej
              rezerwy tętna. Dłuższy i cięższy trening daje więcej punktów,
              wykładniczo.
            </p>
            <p>
              <b className="text-ivory">CTL</b> to wykładnicza średnia krocząca
              obciążenia z 42 dni. Odpowiada zbudowanej wytrzymałości — rośnie
              powoli i powoli spada. <b className="text-ivory">ATL</b> to ta sama
              średnia, ale z 7 dni: reaguje szybko, odpowiada bieżącemu zmęczeniu.
            </p>
            <p>
              <b className="text-ivory">TSB</b> to CTL minus ATL. Dodatni oznacza,
              że jesteś wypoczęty względem swojej formy — tak wygląda tydzień
              startowy. Mocno ujemny to okres ciężkiego budowania, akceptowalny
              przez pewien czas, ale nie w nieskończoność.
            </p>
            <p>
              <b className="text-ivory">ACWR</b> to stosunek ATL do CTL, opisywany
              jako wskaźnik ryzyka kontuzji przy wartościach powyżej 1,5. Warto
              wiedzieć, że nowsze prace podważają tę interpretację i krytykują
              metodologię pierwotnych badań. Traktuj jako sygnał do sprawdzenia,
              co się wydarzyło, nie jako diagnozę.
            </p>
            <p>
              Pojedyncza długa aktywność potrafi wywindować ATL i ACWR — sprawdź
              wtedy tabelę największych obciążeń niżej.
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={260}>
          <AreaChart data={d.load.series}>
            <defs>
              <linearGradient id="ctlFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={C.laurel} stopOpacity={0.35} />
                <stop offset="100%" stopColor={C.laurel} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
            <YAxis {...axis} />
            <Tooltip {...tip} />
            <Area type="monotone" dataKey="ctl" stroke={C.laurel} fill="url(#ctlFill)"
                  strokeWidth={2} name="Forma" />
            <Line type="monotone" dataKey="atl" stroke={C.halt} dot={false} strokeWidth={1.5} name="Zmęczenie" />
            <Line type="monotone" dataKey="tsb" stroke={C.sky} dot={false} strokeWidth={1}
                  strokeDasharray="4 3" name="Świeżość" />
            <ReferenceLine y={0} stroke={C.muted} strokeOpacity={0.3} />
          </AreaChart>
        </ResponsiveContainer>
      </Panel>

      <Panel
        title="Objętość tygodniowa"
        subtitle="Kilometry biegania tydzień po tygodniu."
        helpTitle="Dlaczego objętość jest najważniejsza"
        help={
          <>
            <p>
              Adaptacja wytrzymałościowa wymaga powtarzalnego bodźca. Pojedynczy
              mocny trening nie buduje formy — buduje ją suma tygodni, w których
              coś się działo.
            </p>
            <p>
              Przerwa dwutygodniowa zaczyna cofać adaptacje krążeniowe, a po
              czterech tygodniach bez biegania traci się ich znaczącą część.
              Odbudowa trwa dłużej niż utrata.
            </p>
            <p>
              Kolory: czerwony poniżej 15 km, złoty do 30 km, zielony powyżej.
              Szare pole to tydzień bez biegania.
            </p>
            <p>
              Zasada stopniowego zwiększania objętości mniej więcej o dziesięć
              procent tygodniowo jest praktyczną heurystyką, a nie regułą
              popartą mocnymi dowodami — ale chroni przed pokusą nadrabiania
              zaległości w jeden weekend.
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={d.volume}>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="week" tickFormatter={short} {...axis} minTickGap={20} />
            <YAxis {...axis} unit=" km" />
            <Tooltip {...tip}
              formatter={(v: number, n, p) => [`${v} km w ${p.payload.runs} biegach`, "Tydzień"]} />
            <Bar dataKey="km" radius={[4, 4, 0, 0]}>
              {d.volume.map((w, i) => (
                <Cell key={i} fill={w.km === 0 ? C.line : w.km < 15 ? C.halt : w.km < 30 ? C.laurel : C.go} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm mt-3 text-muted">
          <span>Tygodni bez biegania: <b style={{ color: C.halt }}>
            {d.volume.filter((w) => w.km === 0).length}</b> z {d.volume.length}</span>
          <span>Średnio: <b className="text-ivory">
            {(d.volume.reduce((s, w) => s + w.km, 0) / Math.max(1, d.volume.length)).toFixed(1)} km/tydz</b></span>
          <span>Najwięcej: <b className="text-ivory">
            {Math.max(...d.volume.map((w) => w.km)).toFixed(1)} km</b></span>
        </div>
      </Panel>

      <Panel
        title="Rozkład intensywności"
        subtitle={`${d.intensity.total_min.toFixed(0)} min biegania, z czego ${d.intensity.runs_with_zones} biegów ma zapisany rozkład stref.`}
        helpTitle="Strefy tętna i model polaryzacyjny"
        help={
          <>
            <p>
              Strefy liczone są metodą Karvonena, czyli jako procent rezerwy
              tętna: różnicy między tętnem maksymalnym a spoczynkowym. Garmin
              domyślnie używa procentu tętna maksymalnego, przez co te same biegi
              lądują u niego o strefę wyżej.
            </p>
            <p>
              Rozkłady stref z Garmina są przeliczane proporcjonalnie do części
              wspólnej przedziałów tętna. To przybliżenie zakładające równomierny
              rozkład czasu wewnątrz każdego przedziału.
            </p>
            <p>
              Model polaryzacyjny zakłada mniej więcej 80 procent objętości nisko
              i 20 procent wysoko, z minimalnym udziałem strefy pośredniej. Duży
              udział Z3 bywa wiązany ze stagnacją: za ciężko na pełną regenerację,
              za lekko na silny bodziec.
            </p>
            <p>
              Dowody na przewagę polaryzacji nad innymi rozkładami są
              niejednoznaczne, a część badaczy wskazuje na model piramidalny jako
              równie skuteczny. Traktuj jako wskazówkę, nie regułę.
            </p>
          </>
        }>
        <div className="grid sm:grid-cols-2 gap-6">
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={zoneData}>
              <CartesianGrid stroke={C.line} vertical={false} />
              <XAxis dataKey="zone" {...axis} />
              <YAxis {...axis} unit="%" />
              <Tooltip {...tip}
                formatter={(v: number, n, p) => [`${v}% (${p.payload.min} min)`, "Udział"]} />
              <Bar dataKey="pct" radius={[4, 4, 0, 0]}>
                {zoneData.map((z, i) => (
                  <Cell key={i} fill={i < 2 ? C.go : i === 2 ? C.laurel : C.halt} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <div className="space-y-3 text-sm">
            {[["Łatwo (Z1–Z2)", d.intensity.easy_pct, C.go],
              ["Pośrednia (Z3)", d.intensity.gray_zone_pct, C.laurel],
              ["Mocno (Z4–Z5)", d.intensity.hard_pct, C.halt]].map(([label, val, col]) => (
              <div key={String(label)} className="flex justify-between border-b border-line pb-2">
                <span className="text-muted">{label}</span>
                <b style={{ color: col as string }}>{val}%</b>
              </div>
            ))}
          </div>
        </div>
      </Panel>

      <Panel
        title="Efektywność tlenowa"
        subtitle="Prędkość na jedno uderzenie serca. Liczona tylko z biegów od 6 km przy tętnie do 160."
        helpTitle="Czym jest EF i po co go liczyć"
        help={
          <>
            <p>
              Efficiency Factor to prędkość w metrach na minutę podzielona przez
              średnie tętno. Rosnąca wartość znaczy, że przy tym samym koszcie
              tętniczym pokonujesz większy dystans — czyli poprawia się ekonomia
              biegu i wydolność tlenowa.
            </p>
            <p>
              To metryka, która wychwytuje postęp niewidoczny w szacowanym VO2max
              Garmina. Szacunek VO2max mocno reaguje na szybkie biegi i na wagę
              ciała, a słabo na budowanie bazy tlenowej.
            </p>
            <p>
              Porównywać można tylko biegi o zbliżonym charakterze, dlatego
              odfiltrowane są krótkie odcinki i wszystko powyżej 160 uderzeń.
              Na wynik wpływa też teren, temperatura i nawierzchnia — przy
              pojedynczych punktach nie wyciągaj wniosków.
            </p>
          </>
        }>
        {d.efficiency.length < 3 ? (
          <p className="text-muted text-sm">
            Za mało biegów tlenowych w tym zakresie, żeby pokazać trend.
          </p>
        ) : (
          <>
            <ResponsiveContainer width="100%" height={230}>
              <ScatterChart>
                <CartesianGrid stroke={C.line} />
                <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
                <YAxis dataKey="ef" {...axis} domain={["auto", "auto"]} />
                <Tooltip {...tip}
                  formatter={(v: number, n) => (n === "ef" ? [v.toFixed(3), "EF"] : [v, n])} />
                <Scatter data={d.efficiency} fill={C.go} />
              </ScatterChart>
            </ResponsiveContainer>
            {efTrend !== null && (
              <p className="text-sm mt-3">
                Zmiana między pierwszymi a ostatnimi trzema biegami:{" "}
                <b style={{ color: efTrend > 0 ? C.go : C.halt }}>
                  {efTrend > 0 ? "+" : ""}{efTrend.toFixed(1)}%
                </b>
                <span className="text-muted"> — przy trzech punktach z każdej strony to sygnał, nie dowód.</span>
              </p>
            )}
          </>
        )}
      </Panel>

      <Panel
        title="HRV względem własnego pasma"
        subtitle="Linia przerywana to średnia z 60 dni, jasne linie to odchylenie standardowe."
        helpTitle="Jak interpretować HRV"
        help={
          <>
            <p>
              HRV to zmienność odstępów między uderzeniami serca, mierzona
              w nocy. Odzwierciedla równowagę między częścią współczulną
              a przywspółczulną układu nerwowego. Wyższe wartości zwykle
              towarzyszą lepszej regeneracji.
            </p>
            <p>
              Wartości bezwzględne są mocno indywidualne i zależą od wieku,
              genetyki oraz metody pomiaru, więc porównywanie się z innymi nie
              ma sensu. Znaczenie ma odchylenie od własnej średniej.
            </p>
            <p>
              Dlatego zamiast sztywnego progu procentowego liczone jest pasmo:
              średnia krocząca z 60 dni plus minus odchylenie standardowe.
              Wyjście poniżej pasma to sygnał, pojedynczy niski odczyt w paśmie
              to normalna zmienność.
            </p>
            <p>
              HRV obniżają: alkohol, niedobór snu, infekcja, odwodnienie,
              ciężki trening dnia poprzedniego i stres psychiczny. Wskaźnik nie
              rozróżnia przyczyn.
            </p>
          </>
        }>
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={d.hrv}>
            <CartesianGrid stroke={C.line} vertical={false} />
            <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
            <YAxis {...axis} unit=" ms" domain={["auto", "auto"]} />
            <Tooltip {...tip} />
            <Line type="monotone" dataKey="upper" stroke={C.line} dot={false} strokeWidth={1} name="górna" />
            <Line type="monotone" dataKey="lower" stroke={C.line} dot={false} strokeWidth={1} name="dolna" />
            <Line type="monotone" dataKey="baseline" stroke={C.muted} dot={false}
                  strokeDasharray="4 3" name="średnia 60 dni" />
            <Line type="monotone" dataKey="hrv" stroke={C.sky} dot={false} strokeWidth={2} name="HRV" />
          </LineChart>
        </ResponsiveContainer>
      </Panel>

      {d.weight.points > 1 && (
        <Panel
          title="Waga"
          subtitle="Punkty to pojedyncze ważenia, linia to średnia z 7 dni."
          helpTitle="Dlaczego liczy się trend, nie pomiar"
          help={
            <>
              <p>
                Masa ciała waha się z dnia na dzień o kilogram lub więcej,
                niezależnie od bilansu energetycznego. Wpływa na to zawartość
                wody, poziom glikogenu (każdy gram wiąże około trzech gramów
                wody), zawartość przewodu pokarmowego i poziom sodu.
              </p>
              <p>
                Dlatego pojedynczy pomiar nic nie mówi. Kierunek pokazuje dopiero
                średnia krocząca. Tempo zmiany liczone jest regresją liniową
                z wszystkich pomiarów w zakresie.
              </p>
              <p>
                Przy redukcji z jednoczesnym treningiem tempo w okolicach
                pół kilograma tygodniowo pozwala ograniczyć utratę masy
                mięśniowej. Szybsze tempo zwykle oznacza, że tracisz też mięśnie.
              </p>
              <p>
                Ważenie najlepiej robić rano, po skorzystaniu z toalety, przed
                jedzeniem i piciem — wtedy zmienność jest najmniejsza.
              </p>
            </>
          }>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={d.weight.series}>
              <CartesianGrid stroke={C.line} vertical={false} />
              <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
              <YAxis {...axis} unit=" kg" domain={["auto", "auto"]} />
              <Tooltip {...tip} />
              <Line type="monotone" dataKey="weight" stroke={C.muted} dot={{ r: 2 }}
                    strokeWidth={0} name="pomiar" />
              <Line type="monotone" dataKey="trend" stroke={C.laurel} dot={false}
                    strokeWidth={2} name="trend 7 dni" />
            </LineChart>
          </ResponsiveContainer>
          {d.weight.kg_per_week !== null && (
            <p className="text-sm mt-3">
              Tempo zmiany: <b style={{ color: d.weight.kg_per_week < 0 ? C.go : C.laurel }}>
                {d.weight.kg_per_week > 0 ? "+" : ""}{d.weight.kg_per_week} kg/tydzień
              </b>
            </p>
          )}
        </Panel>
      )}

      {/* forma biegowa */}
      {d.form?.available && (
        <Panel
          title="Forma biegowa"
          subtitle="Metryki z czujnika w zegarku, zestawione z wartościami bazowymi z analizy eksportu Garmina."
          helpTitle="Dlaczego kadencja jest najważniejsza"
          help={
            <>
              <p>
                Z całej analizy formy biegowej kadencja jest metryką, którą
                najłatwiej poprawić świadomie. Reszta zwykle podąża za nią:
                krótszy i częstszy krok skraca czas kontaktu z podłożem
                i zmniejsza oscylację pionową.
              </p>
              <p>
                <b className="text-ivory">Stosunek pionowy</b> to oscylacja
                podzielona przez długość kroku. Pokazuje, ile energii idzie
                w górę zamiast do przodu. Wartość dziewięć procent oznacza,
                że na każdy metr do przodu podskakujesz prawie dziewięć
                centymetrów w górę.
              </p>
              <p>
                <b className="text-ivory">Czas kontaktu z podłożem</b> rośnie
                przy nadkroczności, czyli lądowaniu stopą przed środkiem
                ciężkości. Każdy taki krok generuje siłę hamującą, którą
                trzeba pokonać.
              </p>
              <p>
                Praktyczna interwencja: metronom ustawiony na 170–172 uderzeń
                w słuchawkach przez wszystkie spokojne biegi, plus drillsy
                dwa razy w tygodniu. Tempo na początku będzie wolniejsze,
                to normalne.
              </p>
              <p>
                Wartości docelowe są orientacyjne dla amatora i zależą od
                tempa oraz wzrostu. Traktuj je jako kierunek, nie normę.
              </p>
            </>
          }>
          <div className="space-y-4">
            {d.form.summary.filter((f) => f.current !== null).map((f) => {
              const tone = f.status === "dobrze" ? C.go
                         : f.status === "slabo" ? C.halt : C.laurel;
              const improved = f.delta_vs_baseline !== null &&
                (f.higher_better ? f.delta_vs_baseline > 0 : f.delta_vs_baseline < 0);
              return (
                <div key={f.key} className="border-b border-line pb-4 last:border-0">
                  <div className="flex items-baseline justify-between gap-3 mb-2">
                    <span className="text-sm">{f.label}</span>
                    <span className="font-display text-xl" style={{ color: tone }}>
                      {f.current}<span className="text-muted text-sm ml-1">{f.unit}</span>
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
                    <span>baza: {f.baseline} {f.unit}</span>
                    <span>cel: {f.target} {f.unit}</span>
                    {f.delta_vs_baseline !== null && (
                      <span style={{ color: improved ? C.go : C.muted }}>
                        zmiana: {f.delta_vs_baseline > 0 ? "+" : ""}{f.delta_vs_baseline}
                      </span>
                    )}
                    <span>z {f.n} biegów</span>
                  </div>
                </div>
              );
            })}
          </div>
          {d.form.summary.every((f) => f.current === null) && (
            <p className="text-muted text-sm">
              Brak danych formy biegowej. Uruchom ponownie synchronizację aktywności,
              żeby pobrać kadencję i pozostałe metryki z czujnika.
            </p>
          )}
          <p className="text-muted text-xs mt-4 leading-relaxed">{d.form.note}</p>
        </Panel>
      )}

      {/* prognozy startowe */}
      {d.races?.available && (
        <Panel
          title="Prognozy startowe"
          subtitle={d.races.reference
            ? `Odniesienie: ${d.races.reference.distance_km.toFixed(1)} km z ${d.races.reference.date}, tempo ${paceStr(d.races.reference.pace)} /km przy tętnie ${d.races.reference.avg_hr}.`
            : undefined}
          helpTitle="Formuła Riegela i jej granice"
          help={
            <>
              <p>
                Prognoza korzysta z formuły Petera Riegela z 1981 roku: czas na
                nowym dystansie to czas znany pomnożony przez stosunek dystansów
                podniesiony do potęgi 1,06. Wykładnik odzwierciedla fakt, że tempo
                spada wraz z wydłużaniem dystansu.
              </p>
              <p>
                Formuła sprawdza się rozsądnie przy niewielkich przeskokach
                dystansu i przy założeniu, że biegacz jest przygotowany
                objętościowo do dystansu docelowego.
              </p>
              <p>
                Prognoza maratonu z pięciokilometrówki to wartość teoretyczna.
                Bez regularnych długich wybiegań rzeczywisty czas będzie znacznie
                gorszy, bo o wyniku decyduje wtedy wyczerpanie glikogenu
                i przygotowanie mięśniowe, a nie wydolność tlenowa.
              </p>
              <p>
                Współczynnik ekstrapolacji pokazuje, ile razy dystans docelowy
                jest dłuższy od tego, z którego liczymy.
              </p>
            </>
          }>
          <div className="flex flex-wrap gap-2 mb-5">
            {d.races.predictions.map((p) => (
              <button key={p.name} onClick={() => setRace(p.name)}
                className={`px-4 py-2 rounded-md text-sm border transition-colors ${
                  race === p.name ? "text-laurel border-laurel bg-ink" : "text-muted border-line hover:text-ivory"
                }`}>{p.name}</button>
            ))}
          </div>

          <div className="grid sm:grid-cols-2 gap-6">
            {sel && (
              <div className="bg-ink border border-line rounded-lg p-5">
                <p className="text-muted text-sm mb-2">{sel.name} · {sel.distance_km} km</p>
                <p className="font-display text-5xl mb-3 verdict-in" style={{ color: C.laurel }}>
                  {sel.time}
                </p>
                <p className="text-sm text-muted mb-3">tempo {paceStr(sel.pace_min_per_km)} /km</p>
                <div className="flex items-center gap-2 text-xs border-t border-line pt-3">
                  <span className="text-muted">Wiarygodność prognozy:</span>
                  <span style={{
                    color: sel.confidence === "wysoka" ? C.go
                         : sel.confidence === "srednia" ? C.laurel : C.halt }}>
                    {sel.confidence === "srednia" ? "średnia" : sel.confidence}
                  </span>
                  <span className="text-muted">· ekstrapolacja ×{sel.extrapolation}</span>
                </div>
              </div>
            )}

            <div>
              <p className="text-muted text-sm mb-3">Najlepsze wysiłki w zakresie</p>
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-muted text-xs">
                    <th className="text-left pb-2 font-normal">Dystans</th>
                    <th className="text-right pb-2 font-normal">Tempo</th>
                    <th className="text-right pb-2 font-normal">Tętno</th>
                    <th className="text-right pb-2 font-normal">Data</th>
                  </tr>
                </thead>
                <tbody>
                  {d.races.all_efforts.map((b) => (
                    <tr key={b.bucket} className="border-t border-line">
                      <td className="py-2">{b.distance_km.toFixed(1)} km</td>
                      <td className="text-right">{paceStr(b.pace)}</td>
                      <td className="text-right text-muted">{b.avg_hr ?? "—"}</td>
                      <td className="text-right text-muted">{short(b.date)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Panel>
      )}

      {/* VO2max */}
      {d.vo2max?.available && (
        <Panel
          title="VO2max"
          subtitle={`Szacunek z zegarka. Zakres w tym okresie: ${d.vo2max.min}–${d.vo2max.max}.`}
          helpTitle="Co mówi, a czego nie mówi VO2max z zegarka"
          help={
            <>
              <p>
                Garmin szacuje pułap tlenowy z relacji tempa do tętna podczas
                biegów. To nie jest pomiar laboratoryjny, tylko model — a modele
                mają swoje uprzedzenia.
              </p>
              <p>
                Ten reaguje mocno na szybkie biegi i na masę ciała, bo wartość
                podawana jest w mililitrach na kilogram. Utrata kilograma
                poprawia wynik o mniej więcej procent bez żadnej zmiany
                w wydolności.
              </p>
              <p>
                Reaguje za to słabo na budowanie bazy tlenowej. Możesz przez
                miesiące poprawiać wytrzymałość i widzieć płaską linię. Dlatego
                warto czytać go razem z efektywnością tlenową wyżej, która łapie
                dokładnie tę część.
              </p>
            </>
          }>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={d.vo2max.series}>
              <CartesianGrid stroke={C.line} vertical={false} />
              <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
              <YAxis {...axis} domain={["dataMin - 1", "dataMax + 1"]} />
              <Tooltip {...tip} formatter={(v: number) => [v, "VO2max"]} />
              <Line type="monotone" dataKey="vo2max" stroke={C.sky} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
          <p className="text-sm mt-3">
            Obecnie <b>{d.vo2max.current}</b>
            {d.vo2max.change !== undefined && d.vo2max.change !== 0 && (
              <span style={{ color: (d.vo2max.change ?? 0) > 0 ? C.go : C.halt }} className="ml-2">
                {(d.vo2max.change ?? 0) > 0 ? "+" : ""}{d.vo2max.change} w tym okresie
              </span>
            )}
          </p>
        </Panel>
      )}

      {/* postep */}
      {d.progress?.fields?.length > 0 && (
        <Panel
          title="Postęp"
          subtitle={`Ostatnie ${d.progress.window_days} dni (${d.progress.current_period.runs} biegów) w porównaniu z poprzedzającym okresem tej samej długości (${d.progress.previous_period.runs} biegów).`}
          helpTitle="Jak czytać to porównanie"
          help={
            <>
              <p>
                Każda metryka porównywana jest z Twoim własnym wynikiem
                z poprzedniego okresu, nie z normami populacyjnymi. Zielony
                oznacza zmianę w pożądanym kierunku, co dla tętna spoczynkowego
                znaczy spadek, a dla HRV wzrost.
              </p>
              <p>
                Przy małej liczbie treningów w którymkolwiek okresie różnice
                bywają przypadkowe. Liczba biegów jest podana w podtytule
                właśnie po to, żebyś mógł to ocenić.
              </p>
              <p>
                Efektywność tlenowa liczona jest tylko z biegów od 5 kilometrów
                przy tętnie do 160, więc w okresach bez takich biegów może jej
                brakować.
              </p>
            </>
          }>
          <div className="space-y-3">
            {d.progress.fields.filter((f) => f.current !== null).map((f) => (
              <div key={f.key} className="flex items-baseline justify-between gap-3
                                          border-b border-line pb-2.5 last:border-0">
                <span className="text-sm">{f.label}</span>
                <div className="flex items-baseline gap-3 text-sm">
                  <span className="text-muted">{f.previous}</span>
                  <span className="text-muted">→</span>
                  <span className="font-display text-lg">{f.current}</span>
                  {f.change_pct !== null && (
                    <span className="w-16 text-right"
                          style={{ color: f.improved ? C.go : C.halt }}>
                      {f.change_pct > 0 ? "+" : ""}{f.change_pct}%
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
          <p className="text-muted text-xs mt-4 leading-relaxed">{d.progress.note}</p>
        </Panel>
      )}

      {/* historia prognoz */}
      {d.prediction_history?.series?.length > 0 && (
        <Panel
          title="Jak zmieniała się prognoza"
          subtitle={`Prognoza liczona wstecz z najlepszego wysiłku w oknie ${d.prediction_history.window_days} dni.`}
          helpTitle="Skąd te liczby i czego nie pokazują"
          help={
            <>
              <p>
                Dla każdego punktu na osi brany jest najlepszy bieg z
                poprzedzających {d.prediction_history.window_days} dni i
                przeliczany wzorem Riegela na wybrany dystans. Dzięki temu
                widać, jak zmieniałaby się prognoza, gdyby model działał od
                początku.
              </p>
              <p>
                To nie są prognozy, które widziałeś wtedy w zegarku. Garmin
                liczy je własnym modelem, uwzględniającym tętno, obciążenie
                treningowe i regenerację — nie tylko czasy biegów. Jeśli
                zostały zsynchronizowane, pojawiają się jako druga linia.
              </p>
              <p>
                Płaskie odcinki oznaczają, że przez kilka tygodni nie pojawił
                się lepszy wysiłek — prognoza opiera się wtedy wciąż na tym
                samym biegu. Skok w dół to nowy najlepszy rezultat, skok w górę
                to wypadnięcie starego wyniku poza okno.
              </p>
              <p>
                Linia przerywana to sam wzór Riegela: co wynika z najlepszego
                wyniku, gdyby forma się nie zmieniła. Widać na niej, że przez
                sześć tygodni przerwy nie drgnęła ani o sekundę — bo wzór nie
                wie o przerwach.
              </p>
              <p>
                Linia ciągła dokłada korektę o formę: stosunek bieżącego
                obciążenia biegowego do obciążenia z dnia, w którym padł wynik
                odniesienia, podniesiony do potęgi 0,15. Obciążenie liczone jest
                wyłącznie z biegów — marsze i wycieczki górskie zawyżałyby
                formę biegową, choć nie przekładają się na tempo.
              </p>
              <p>
                Wykładnik dobrany empirycznie tak, żeby model odtwarzał przebieg
                prognoz Garmina na tych danych. To kalibracja na jednym zestawie,
                nie stała fizjologiczna.
              </p>
            </>
          }>
          <div className="flex flex-wrap items-center gap-2 mb-4">
            <span className="text-muted text-xs mr-1">Forma liczona z:</span>
            {([["runs", "biegów"], ["all", "wszystkich aktywności"]] as const).map(([k, label]) => (
              <button key={k} onClick={() => setPredSource(k)}
                className={`px-3 py-1 rounded text-xs border transition-colors ${
                  predSource === k ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
                }`}>{label}</button>
            ))}
          </div>

          <div className="flex flex-wrap gap-2 mb-4">
            {d.prediction_history.distances.map((name) => (
              <button key={name} onClick={() => setHistDist(name)}
                className={`px-3 py-1 rounded text-sm border transition-colors ${
                  histDist === name ? "text-laurel border-laurel" : "text-muted border-line hover:text-ivory"
                }`}>{name}</button>
            ))}
          </div>

          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={d.prediction_history.series as never[]}>
              <CartesianGrid stroke={C.line} vertical={false} />
              <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
              <YAxis {...axis} domain={["auto", "auto"]}
                     tickFormatter={(v: number) => `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`} />
              <Tooltip {...tip}
                formatter={(v: number) => [
                  `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`,
                  "Prognoza"]} />
              <Line type="monotone" dataKey={`${histDist} (bez korekty)`} stroke={C.line}
                    strokeWidth={1.5} dot={false} connectNulls strokeDasharray="4 3"
                    name="sam wzór Riegela" />
              <Line type="monotone" dataKey={histDist} stroke={C.laurel}
                    strokeWidth={2} dot={false} connectNulls name="z korektą formy" />
            </LineChart>
          </ResponsiveContainer>

          <div className="flex flex-wrap gap-4 text-xs text-muted mt-2">
            <span className="flex items-center gap-1.5">
              <span className="w-4 h-0.5 inline-block" style={{ background: C.laurel }} />
              z korektą formy
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-4 h-0.5 inline-block border-t border-dashed"
                    style={{ borderColor: C.muted }} />
              sam wzór Riegela
            </span>
          </div>

          {(() => {
            const pts = (d.prediction_history.series as Record<string, number>[])
              .filter((x) => typeof x[histDist] === "number");
            if (pts.length < 2) return null;
            const first = pts[0][histDist];
            const last = pts[pts.length - 1][histDist];
            const diff = last - first;
            const f = (m: number) => `${Math.floor(m / 60)}:${String(Math.round(m % 60)).padStart(2, "0")}`;
            return (
              <p className="text-sm mt-3">
                {String(pts[0].date).slice(0, 10)}: <b>{f(first)}</b>
                <span className="text-muted"> → </span>
                {String(pts[pts.length - 1].date).slice(0, 10)}: <b>{f(last)}</b>
                <span style={{ color: diff < 0 ? C.go : C.halt }} className="ml-2">
                  {diff < 0 ? "−" : "+"}{f(Math.abs(diff))}
                </span>
              </p>
            );
          })()}

          {d.prediction_history.garmin_available && (() => {
            const g = d.prediction_history.garmin as Record<string, number | string>[];
            const vals = g.map((x) => x[histDist]).filter((v) => typeof v === "number") as number[];
            const flat = vals.length > 2 && new Set(vals).size === 1;
            return (
              <div className="mt-6 pt-5 border-t border-line">
                <p className="text-muted text-sm mb-3">Prognoza Garmina</p>
                {flat ? (
                  <p className="text-sm" style={{ color: C.laurel }}>
                    Wszystkie dni mają tę samą wartość, więc to nie jest historia —
                    Garmin zwrócił bieżącą prognozę i została zapisana wstecz.
                    Wyczyść ją przez <code className="text-ivory">POST /api/metrics/clear-predictions</code>,
                    a kolejne synchronizacje zapiszą już tylko wartości z właściwych dni.
                  </p>
                ) : (
                  <ResponsiveContainer width="100%" height={200}>
                    <LineChart data={g as never[]}>
                      <CartesianGrid stroke={C.line} vertical={false} />
                      <XAxis dataKey="date" tickFormatter={short} {...axis} minTickGap={40} />
                      <YAxis {...axis} domain={["auto", "auto"]}
                             tickFormatter={(v: number) => `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`} />
                      <Tooltip {...tip}
                        formatter={(v: number) => [
                          `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`,
                          "Garmin"]} />
                      <Line type="monotone" dataKey={histDist} stroke={C.sky}
                            strokeWidth={2} dot={false} connectNulls />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </div>
            );
          })()}

          {!d.prediction_history.garmin_available && (
            <p className="text-muted text-xs mt-3">
              Prognozy Garmina nie są jeszcze zsynchronizowane. Uruchom ponownie
              synchronizację metryk, żeby je pobrać i porównać z naszym modelem.
            </p>
          )}
          <p className="text-muted text-xs mt-3 leading-relaxed">{d.prediction_history.note}</p>
        </Panel>
      )}

      <Panel
        title="Największe pojedyncze obciążenia"
        subtitle="Punktacja TRIMP jednej aktywności."
        helpTitle="Czym jest TRIMP"
        help={
          <>
            <p>
              TRIMP (training impulse) to punktacja obciążenia zaproponowana
              przez Erica Banistera. Łączy czas trwania z intensywnością liczoną
              jako procent rezerwy tętna, przy czym intensywność wchodzi
              wykładniczo.
            </p>
            <p>
              Dzięki temu czterdziestominutowe interwały mogą dać podobną
              punktację co godzinne spokojne wybieganie. Ta sama punktacja
              zasila obliczenia formy i zmęczenia.
            </p>
            <p>
              Tabela służy do wychwytywania anomalii. Całodniowa wycieczka
              górska albo długi marsz potrafią wygenerować kilkaset punktów
              i wywindować zmęczenie oraz ACWR w sposób, który na wykresie
              wygląda jak błąd, choć jest policzony poprawnie.
            </p>
          </>
        }>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-muted text-xs">
              <th className="text-left pb-2 font-normal">Data</th>
              <th className="text-left pb-2 font-normal">Aktywność</th>
              <th className="text-right pb-2 font-normal">Czas</th>
              <th className="text-right pb-2 font-normal">Tętno</th>
              <th className="text-right pb-2 font-normal">TRIMP</th>
            </tr>
          </thead>
          <tbody>
            {d.top_loads.map((t, i) => (
              <tr key={i} className="border-t border-line">
                <td className="py-2 text-muted">{short(t.date)}</td>
                <td className="py-2">{t.title}</td>
                <td className="text-right text-muted">{t.duration_min} min</td>
                <td className="text-right text-muted">{t.avg_hr ?? "—"}</td>
                <td className="text-right font-display"
                    style={{ color: t.trimp > 400 ? C.halt : C.ivory }}>{t.trimp}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      <Panel
        title="Korelacje"
        subtitle="Współczynnik Pearsona między parami metryk."
        helpTitle="Jak czytać współczynnik korelacji"
        help={
          <>
            <p>
              Współczynnik Pearsona przyjmuje wartości od minus jeden do jeden.
              Zero oznacza brak zależności liniowej, wartości bliskie jedynce
              silny związek dodatni, bliskie minus jedynce silny ujemny.
            </p>
            <p>
              Orientacyjnie: poniżej 0,3 to związek słaby, 0,3–0,5 umiarkowany,
              powyżej 0,5 silny. Przy małej liczbie obserwacji wynik potrafi się
              mocno wahać.
            </p>
            <p>
              Korelacja nie oznacza przyczynowości. Jeśli krótki sen wiąże się
              z niższym HRV, może to znaczyć, że sen wpływa na regenerację, ale
              równie dobrze że oba wskaźniki są skutkiem stresu, alkoholu albo
              choroby.
            </p>
            <p>
              Ujemna korelacja HRV i tętna spoczynkowego jest oczekiwana
              fizjologicznie i służy jako kontrola poprawności danych.
            </p>
          </>
        }>
        <div className="space-y-3">
          {d.correlations.map((c) => (
            <div key={c.name} className="border-b border-line pb-3 last:border-0">
              <div className="flex justify-between items-baseline">
                <span className="text-sm">{c.name}</span>
                <span className="font-display text-lg"
                      style={{ color: Math.abs(c.r) > 0.4 ? C.laurel : C.muted }}>
                  {c.r > 0 ? "+" : ""}{c.r}
                </span>
              </div>
              <div className="flex justify-between text-xs text-muted mt-1">
                <span>{c.description}</span>
                <span>n = {c.n}</span>
              </div>
            </div>
          ))}
          {d.correlations.length === 0 && (
            <p className="text-muted text-sm">Za mało dni z kompletem danych.</p>
          )}
        </div>
      </Panel>

      <Footer />
    </main>
  );
}
