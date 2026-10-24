"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { confetti } from "@/components/Kudos";
import { CountUp, Reveal, useInView } from "@/components/motion";
import { Avatar } from "@/components/social";
import { ThemeToggle } from "@/components/ThemeToggle";
import { C } from "@/components/ui";

/* ================= dane pokazowe ================= */

const VERDICTS = ["Siłownia", "Spokojny bieg", "Interwały", "Regeneracja", "Długi bieg"];

const TICKER = [
  "HRV 82 ms", "RHR 48 bpm", "Sen 7:24 h", "VO2max 52,1", "Body Battery 86", "10 km 47:12",
  "Tempo 4:43 /km", "Kadencja 176", "Półmaraton 1:49:30", "Strefa 2 · 81%", "Obciążenie +4", "Kroki 12 480",
];

// HRV z 28 nocy: norma 63-100, jedna zarwana noc
const HRV = [78, 81, 76, 84, 88, 83, 79, 85, 90, 86, 82, 58, 71, 80, 84, 87, 91, 85, 83, 88, 92, 89, 84, 86, 90, 93, 88, 82];
const SLEEP = [7.1, 6.8, 7.4, 7.9, 3.1, 6.2, 7.3, 7.6, 7.0, 8.1, 7.2, 6.9, 7.5, 7.8];
const CTL = Array.from({ length: 42 }, (_, i) => 38 + i * 0.42 + Math.sin(i / 3) * 1.5);
const ATL = Array.from({ length: 42 }, (_, i) => 40 + i * 0.45 + Math.sin(i / 1.6) * 7);

// trasa pokazowa: petla po parku (wspolrzedne wzgledne)
const DEMO_ROUTE: [number, number][] = (() => {
  const pts: [number, number][] = [];
  for (let i = 0; i <= 120; i++) {
    const t = (i / 120) * Math.PI * 2;
    const r = 1 + 0.28 * Math.sin(3 * t) + 0.12 * Math.cos(5 * t);
    pts.push([Math.sin(t) * r * 0.62 + 0.05 * Math.sin(9 * t), Math.cos(t) * r]);
  }
  return pts;
})();

/* ================= drobne klocki ================= */

function useCycle(n: number, ms: number) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t = setInterval(() => setI((x) => (x + 1) % n), ms);
    return () => clearInterval(t);
  }, [n, ms]);
  return i;
}

function RangeBar({ label, value, unit, pos, lo, w, avg, note, tone = "rgb(var(--range))" }: {
  label: string; value: string; unit: string; pos: number; lo: number; w: number; avg: number; note: string; tone?: string;
}) {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex justify-between items-baseline gap-3">
        <span className="font-semibold">{label}</span>
        <span className="font-display text-[34px] leading-none" style={{ fontStretch: "75%" }}>
          {value} <span className="text-base font-medium">{unit}</span>
        </span>
      </div>
      <div className="relative h-2.5 bg-track rounded-sm">
        <div className="absolute top-0 bottom-0 fill-x rounded-sm" style={{ left: `${lo}%`, width: `${w}%`, background: tone }} />
        <div className="absolute -top-[3px] w-0.5 h-4 bg-muted" style={{ left: `${avg}%` }} />
        <div className="absolute -top-0.5 w-3.5 h-3.5 rounded-full bg-ink border-2 border-paper transition-[left] duration-1000 ease-out"
             style={{ left: `calc(${pos}% - 7px)` }} />
      </div>
      <p className="text-[13px] text-muted">{note}</p>
    </div>
  );
}

function linePath(vs: number[], w: number, h: number, min: number, max: number) {
  return vs.map((v, i) => `${i ? "L" : "M"}${((i / (vs.length - 1)) * w).toFixed(1)},${(h - ((v - min) / (max - min)) * h).toFixed(1)}`).join("");
}

/* ================= sekcje ================= */

function Header() {
  return (
    <header className="sticky top-0 z-40 bg-paper/90 backdrop-blur-md border-b-2 border-ink">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center gap-6">
        <Link href="/" className="display-xl text-[30px] tracking-[0.04em]" style={{ fontStretch: "70%" }}>
          Arete<span className="text-accent">.</span>
        </Link>
        <nav className="hidden md:flex gap-6 text-[15px] flex-1" aria-label="Sekcje">
          <a href="#jak" className="hover:underline">Jak to działa</a>
          <a href="#metryki" className="hover:underline">Metryki</a>
          <a href="#znajomi" className="hover:underline">Znajomi</a>
          <a href="#prywatnosc" className="hover:underline">Prywatność</a>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <Link href="/logowanie" className="btn btn-ghost !min-h-[40px] !px-4">Zaloguj</Link>
          <Link href="/rejestracja" className="btn btn-primary !min-h-[40px] !px-4 hidden sm:inline-flex">Załóż konto</Link>
        </div>
      </div>
    </header>
  );
}

function Hero() {
  const i = useCycle(VERDICTS.length, 2400);
  const [ref, inView] = useInView<HTMLDivElement>(0.1);
  const tick = useCycle(4, 2400);
  const hrv = [82, 79, 85, 88][tick];
  const rhr = [48, 49, 47, 48][tick];
  return (
    <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-12 sm:pt-20 pb-16 grid lg:grid-cols-[1.4fr_1fr] gap-12 items-end">
      <div>
        <p className="label">Trener z Twojego zegarka · Garmin</p>
        <h1 className="display-xl mt-4 text-[clamp(64px,11vw,156px)]">
          Dziś:<br />
          <span className="text-accent inline-block min-h-[1em]" aria-live="polite">
            <span key={i} className="flap">{VERDICTS[i]}</span>
          </span>
        </h1>
        <p className="mt-8 text-xl sm:text-2xl max-w-[34ch] leading-snug">
          Zegarek mierzy całą noc. Arete czyta HRV, sen i tętno, porównuje z <b>Twoją</b> normą
          i rano mówi jedno: co dziś trenować.
        </p>
        <div className="mt-10 flex flex-wrap gap-3">
          <Link href="/rejestracja" className="btn btn-primary text-lg !min-h-[56px] !px-7">Załóż konto →</Link>
          <a href="#metryki" className="btn btn-ghost text-lg !min-h-[56px] !px-7">Zobacz metryki</a>
        </div>
      </div>

      <div ref={ref} className={`border-2 border-ink bg-card p-6 shadow-[10px_10px_0_rgb(var(--shadow))] ${inView ? "in" : ""}`}>
        <div className="flex justify-between">
          <p className="label">Dlaczego</p>
          <p className="label flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-go animate-pulse" />na żywo</p>
        </div>
        <div className="mt-6 flex flex-col gap-7">
          <RangeBar label="HRV nocne" value={String(hrv)} unit="ms" pos={((hrv - 50) / 60) * 100} lo={22} w={62} avg={55}
                    note="Norma 63–100 · średnia 7 dni 83" />
          <RangeBar label="Tętno spoczynkowe" value={String(rhr)} unit="bpm" pos={((rhr - 40) / 20) * 100} lo={75} w={25} avg={38}
                    note="Flaga od +7 względem średniej" tone="rgb(var(--range-warn))" />
          <RangeBar label="Sen" value="7:24" unit="h · 86 pkt" pos={82} lo={0} w={55} avg={78}
                    note="Cel 7 h · Body Battery rano 86" tone="rgb(var(--range-warn))" />
        </div>
      </div>
    </section>
  );
}

function Ticker() {
  const items = [...TICKER, ...TICKER];
  return (
    <div className="bg-ink text-paper border-y-2 border-ink overflow-hidden py-4" aria-hidden="true">
      <div className="marquee">
        {items.map((t, i) => (
          <span key={i} className="display-xl text-[34px] sm:text-[44px] px-6 whitespace-nowrap" style={{ fontStretch: "70%" }}>
            {t}<span className="text-accent ml-12">●</span>
          </span>
        ))}
      </div>
    </div>
  );
}

function HowItWorks() {
  const steps = [
    ["01", "Podepnij Garmina", "Raz, w ustawieniach konta. Hasło wymieniamy na tokeny i zapominamy. Dane spływają rano i wieczorem."],
    ["02", "Arete poznaje Twoją normę", "Z 60 nocy liczy, jakie HRV, tętno i sen są normalne dla Ciebie - nie dla „przeciętnego biegacza”."],
    ["03", "Rano jedna decyzja", "Werdykt na dziś, kalorie i makro, a trening leci od razu na zegarek. Zła noc? Plan schodzi o poziom niżej."],
  ];
  return (
    <section id="jak" className="max-w-6xl mx-auto px-4 sm:px-6 py-20 sm:py-28 scroll-mt-16">
      <Reveal><p className="label">Jak to działa</p></Reveal>
      <Reveal><h2 className="display-xl text-[clamp(48px,7vw,96px)] mt-3 max-w-4xl">Mniej wykresów. Więcej decyzji.</h2></Reveal>
      <div className="grid md:grid-cols-3 gap-10 mt-14">
        {steps.map(([n, t, d], i) => (
          <Reveal key={n} delay={i * 140} className="border-t-[3px] border-ink pt-5">
            <p className="display-xl text-[96px] text-accent leading-none">{n}</p>
            <h3 className="font-display text-3xl mt-4">{t}</h3>
            <p className="mt-3 text-[17px] text-muted leading-relaxed">{d}</p>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

/* ---------- metryki: zakladki z animowanymi wykresami ---------- */

function HrvChart() {
  const w = 560, h = 200, min = 50, max = 105;
  const y = (v: number) => h - ((v - min) / (max - min)) * h;
  const dip = HRV.indexOf(58);
  return (
    <svg viewBox={`0 0 ${w} ${h + 24}`} className="w-full h-auto" role="img" aria-label="HRV z 28 nocy na tle osobistej normy">
      <rect x="0" y={y(100)} width={w} height={y(63) - y(100)} fill="rgb(var(--range))" opacity="0.45" className="fill-x" />
      <text x="6" y={y(100) + 14} className="font-mono" fontSize="11" fill={C.muted}>NORMA 63–100</text>
      <path d={linePath(HRV, w, h, min, max)} pathLength={1} className="draw" fill="none" stroke={C.sky} strokeWidth="3" strokeLinejoin="round" />
      <circle cx={(dip / (HRV.length - 1)) * w} cy={y(58)} r="7" fill={C.accent} stroke={C.paper} strokeWidth="3" />
      <text x={(dip / (HRV.length - 1)) * w + 12} y={y(58) + 4} fontSize="13" fontWeight="600" fill={C.accent}>−31% → regeneracja</text>
    </svg>
  );
}

function SleepChart() {
  return (
    <div className="h-[220px] flex items-end gap-2 border-b-2 border-ink" role="img" aria-label="Sen z 14 nocy, jedna nocka po zmianie">
      {SLEEP.map((s, i) => (
        <div key={i} className="flex-1 flex flex-col items-center gap-1 h-full justify-end">
          <span className="font-mono text-[10px] text-muted hidden sm:block">{s.toFixed(1).replace(".", ",")}</span>
          <div className="w-full grow" style={{ height: `${(s / 9) * 100}%`, background: s < 5 ? C.accent : C.neutral,
                                                    animationDelay: `${i * 45}ms` }} />
        </div>
      ))}
    </div>
  );
}

function LoadChart() {
  const w = 560, h = 200, min = 30, max = 70;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto" role="img" aria-label="Forma: obciążenie długoterminowe rośnie, krótkoterminowe faluje">
      <path d={`${linePath(CTL, w, h, min, max)}L${w},${h}L0,${h}Z`} fill={C.ink} opacity="0.06" />
      <path d={linePath(ATL, w, h, min, max)} pathLength={1} className="draw" fill="none" stroke={C.accent} strokeWidth="2.5" />
      <path d={linePath(CTL, w, h, min, max)} pathLength={1} className="draw" fill="none" stroke={C.ink} strokeWidth="3.5" />
      <text x={w - 6} y="18" textAnchor="end" fontSize="12" className="font-mono" fill={C.ink}>KONDYCJA (CTL)</text>
      <text x={w - 6} y="36" textAnchor="end" fontSize="12" className="font-mono" fill={C.accent}>ZMĘCZENIE (ATL)</text>
    </svg>
  );
}

function RaceChart() {
  return (
    <div className="h-[220px] flex flex-col justify-center">
      <p className="label">Prognoza półmaratonu</p>
      <p className="display-xl text-[clamp(72px,12vw,132px)] mt-2">
        <CountUp value={6570} duration={2200} format={(v) => {
          // od 2:05:00 w dol do 1:49:30
          const s = Math.round(7500 - (v / 6570) * (7500 - 6570));
          return `${Math.floor(s / 3600)}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
        }} />
      </p>
      <div className="h-3 bg-track mt-4 relative">
        <div className="absolute inset-y-0 left-0 bg-accent fill-x" style={{ width: "72%" }} />
      </div>
      <p className="mt-2 font-mono text-xs text-muted flex justify-between"><span>START 2:05:00</span><span>CEL 1:45:00</span></p>
    </div>
  );
}

const TABS = [
  { id: "hrv", label: "HRV", title: "Zmienność rytmu serca", says: "Jak bardzo odpoczął układ nerwowy. Liczy się Twoja norma, nie cudza.",
    does: "Spadek o ponad 25% od średniej z 7 dni zamienia interwały w spokojny bieg albo regenerację.", Chart: HrvChart },
  { id: "sen", label: "Sen", title: "Sen i nocki", says: "Długość, fazy, ocena - i to, czy poprzedniego dnia była nocna zmiana.",
    does: "Po nocce mniej niż 5 h snu nie ma mocnego treningu. Nawet jeśli plan mówi co innego.", Chart: SleepChart },
  { id: "forma", label: "Forma", title: "Kondycja kontra zmęczenie", says: "Obciążenie z 42 dni (kondycja) i z 7 dni (zmęczenie) - jak w pro peletonie.",
    does: "Pilnuje, żeby tydzień nie rósł za szybko i podpowiada, kiedy odpuścić przed startem.", Chart: LoadChart },
  { id: "prognoza", label: "Prognoza", title: "Na ile Cię stać", says: "Czas na 5 km, 10 km, półmaraton i maraton z Twoich biegów i tętna.",
    does: "Pokazuje, czy cel jest realny i jakie tempo trzymać w dniu startu.", Chart: RaceChart },
];

function Metrics() {
  const [tab, setTab] = useState(0);
  const [ref, inView] = useInView<HTMLDivElement>(0.25);
  const T = TABS[tab];
  return (
    <section id="metryki" className="bg-card border-y-2 border-ink scroll-mt-16">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-20 sm:py-28">
        <Reveal><p className="label">Metryki</p></Reveal>
        <Reveal><h2 className="display-xl text-[clamp(48px,7vw,96px)] mt-3 max-w-4xl">Twój zegarek wie więcej, niż pokazuje.</h2></Reveal>

        <div role="tablist" aria-label="Metryki" className="flex flex-wrap gap-2 mt-12">
          {TABS.map((t, i) => (
            <button key={t.id} role="tab" aria-selected={tab === i} onClick={() => setTab(i)}
                    className={`btn !min-h-[44px] ${tab === i ? "bg-ink text-paper" : "btn-ghost"}`}>
              {t.label}
            </button>
          ))}
        </div>

        <div ref={ref} role="tabpanel" className={`grid lg:grid-cols-[1.5fr_1fr] gap-10 mt-10 items-center ${inView ? "in" : ""}`}>
          <div key={T.id} className="pop-in in">
            <T.Chart />
          </div>
          <div key={`${T.id}-t`} className="pop-in">
            <h3 className="font-display text-4xl">{T.title}</h3>
            <p className="label mt-6">Co to mówi</p>
            <p className="text-lg mt-1">{T.says}</p>
            <p className="label mt-5 text-accent">Co z tym robi Arete</p>
            <p className="text-lg mt-1">{T.does}</p>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ---------- znajomi: karta z trasa i dzialajacym brawem ---------- */

function DemoRoute() {
  const w = 400, h = 240;
  const lats = DEMO_ROUTE.map((p) => p[0]), lons = DEMO_ROUTE.map((p) => p[1]);
  const sx = (v: number) => 30 + ((v - Math.min(...lons)) / (Math.max(...lons) - Math.min(...lons))) * (w - 60);
  const sy = (v: number) => 20 + ((v - Math.min(...lats)) / (Math.max(...lats) - Math.min(...lats))) * (h - 40);
  const d = DEMO_ROUTE.map((p, i) => `${i ? "L" : "M"}${sx(p[1]).toFixed(1)},${sy(p[0]).toFixed(1)}`).join("");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-full" aria-hidden="true">
      <defs>
        <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M24 0H0V24" fill="none" stroke={C.line} strokeWidth="1" />
        </pattern>
      </defs>
      <rect width={w} height={h} fill="url(#grid)" />
      <path d="M0 170 C 90 150, 140 200, 230 180 S 360 120, 400 140" fill="none" stroke="rgb(var(--range))" strokeWidth="14" />
      <path d={d} fill="none" stroke={C.ink} strokeOpacity="0.15" strokeWidth="10" strokeLinejoin="round" />
      <path d={d} pathLength={1} className="draw" fill="none" stroke={C.accent} strokeWidth="4" strokeLinejoin="round" />
    </svg>
  );
}

function DemoKudos() {
  const [n, setN] = useState(7);
  const [on, setOn] = useState(false);
  const [k, setK] = useState(0);
  const btn = useRef<HTMLButtonElement>(null);
  const click = () => {
    if (!on && btn.current) confetti(btn.current, true);
    setOn(!on);
    setN((x) => x + (on ? -1 : 1));
    setK((x) => x + 1);
  };
  return (
    <div className="flex items-center gap-3">
      <button ref={btn} onClick={click} aria-pressed={on} aria-label="Daj brawo (pokaz)"
              className={`kudos-btn relative w-14 h-14 rounded-full border-2 inline-flex items-center justify-center ${
                on ? "bg-accent border-accent text-white" : "border-ink hover:bg-track"}`}>
        <span key={k} className={k ? "kudos-pop inline-flex" : "inline-flex"}>
          <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M7 11.5V6.8a1.4 1.4 0 0 1 2.8 0v3.4M9.8 9.6V5.2a1.4 1.4 0 0 1 2.8 0v4.4M12.6 9.2V6a1.4 1.4 0 0 1 2.8 0v4.6M15.4 9.8a1.4 1.4 0 0 1 2.8 0v3.7c0 4-2.6 6.5-6.1 6.5-2.4 0-3.9-1-5.2-2.7l-2.4-3.3a1.45 1.45 0 0 1 2.2-1.9L7 13.3"
                  fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M4 4.5 5.2 6M2.8 8.2h1.8M8 2.2l.4 1.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </span>
        {k > 0 && on && <span key={`r${k}`} className="kudos-ring absolute inset-0 rounded-full border-accent border-solid" />}
        {k > 0 && on && <span key={`f${k}`} className="float-up absolute left-1/2 -top-2 font-display text-accent text-lg" style={{ fontStretch: "70%" }}>+1</span>}
      </button>
      <span className="font-mono overflow-hidden h-6 inline-flex items-center"><span key={n} className={k ? "count-roll" : ""}>{n}</span></span>
      <span className="text-sm text-muted">{on ? "Ola dostała Twoje brawo!" : "← kliknij, serio"}</span>
    </div>
  );
}

function Friends() {
  const [ref, inView] = useInView<HTMLDivElement>(0.3);
  return (
    <section id="znajomi" className="max-w-6xl mx-auto px-4 sm:px-6 py-20 sm:py-28 grid lg:grid-cols-2 gap-14 items-center scroll-mt-16">
      <div>
        <Reveal><p className="label">Znajomi</p></Reveal>
        <Reveal><h2 className="display-xl text-[clamp(48px,7vw,96px)] mt-3">Trenuj sam. Ciesz się razem.</h2></Reveal>
        <Reveal delay={100}>
          <ul className="mt-8 flex flex-col gap-4 text-lg">
            <li className="flex gap-3"><span className="text-accent font-bold">→</span>Wszyscy widzą tylko skrót: sport, czas, dystans, kalorie.</li>
            <li className="flex gap-3"><span className="text-accent font-bold">→</span>Mapy, tętno i metryki - dopiero obserwującym, których zaakceptujesz.</li>
            <li className="flex gap-3"><span className="text-accent font-bold">→</span>Tygodniowy ranking: kroki, kalorie i kilometry na nogach.</li>
            <li className="flex gap-3"><span className="text-accent font-bold">→</span>Mapa trasy bez początku i końca - nikt nie trafi pod Twój dom.</li>
            <li className="flex gap-3"><span className="text-accent font-bold">→</span>Brawa i komentarze pod biegiem, rowerem, spacerem.</li>
          </ul>
        </Reveal>
      </div>

      <div ref={ref} className={`border-2 border-ink bg-card shadow-[10px_10px_0_rgb(var(--shadow))] ${inView ? "in" : ""}`}>
        <div className="flex items-center gap-3 px-5 pt-4">
          <Avatar user={{ username: "ola.biega", display_name: "Ola Nowak" }} size={42} />
          <div>
            <b>Ola Nowak</b>
            <p className="label">Bieg · Dziś, 6:42</p>
          </div>
        </div>
        <h3 className="font-display text-3xl px-5 pt-3">Poranna pętla przez park</h3>
        <dl className="grid grid-cols-3 gap-3 px-5 py-4">
          {[["Dystans", "10,4", "km"], ["Tempo", "4:52", "/km"], ["Czas", "50:41", ""]].map(([l, v, u]) => (
            <div key={l}><dt className="label">{l}</dt>
              <dd className="font-display text-[28px] leading-none mt-1" style={{ fontStretch: "72%" }}>{v}<span className="text-base text-muted ml-1">{u}</span></dd></div>
          ))}
        </dl>
        <div className="h-56 border-y-2 border-ink bg-track"><DemoRoute /></div>
        <div className="px-5 py-4 flex flex-col gap-3">
          <DemoKudos />
          <div className={`flex gap-2 items-start transition-all duration-700 delay-700 ${inView ? "opacity-100 translate-y-0" : "opacity-0 translate-y-3"}`}>
            <Avatar user={{ username: "kuba", display_name: "Kuba" }} size={28} />
            <p className="bg-paper border border-line px-3 py-1.5 text-sm">Równiutko! Jutro dokładam się na długie 🔥</p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Privacy() {
  const items = [
    ["TLS + HSTS", "Każde zapytanie szyfrowane. Przeglądarka nie zgodzi się na wersję bez kłódki."],
    ["Argon2id", "Z hasła zostaje tylko skrót. Nikt go nie odczyta - nawet my."],
    ["AES-256-GCM", "E-mail i tokeny Garmina szyfrowane, zanim dotkną bazy."],
    ["Zero haseł Garmina", "Wymieniamy je na tokeny i zapominamy w tej samej sekundzie."],
    ["Izolacja w bazie", "PostgreSQL sam odcina cudze wiersze. Błąd w kodzie nie pokaże Ci cudzego snu."],
    ["Jeden przycisk", "Usuń konto i wszystko znika. Od razu, na zawsze."],
  ];
  return (
    <section id="prywatnosc" className="bg-ink text-paper scroll-mt-16">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-20 sm:py-28">
        <Reveal><p className="label !text-paper/60">Prywatność</p></Reveal>
        <Reveal><h2 className="display-xl text-[clamp(48px,7vw,96px)] mt-3 max-w-4xl">Twoje tętno to nie nasz towar.</h2></Reveal>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-x-10 gap-y-10 mt-14">
          {items.map(([t, d], i) => (
            <Reveal key={t} delay={(i % 3) * 120} className="border-t-2 border-paper/30 pt-4">
              <p className="font-display text-3xl text-accent" style={{ fontStretch: "70%" }}>{t}</p>
              <p className="mt-2 text-paper/80 text-[17px] leading-relaxed">{d}</p>
            </Reveal>
          ))}
        </div>
        <Reveal><Link href="/prywatnosc" className="inline-block mt-12 underline">Szczegóły: jak chronimy dane →</Link></Reveal>
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section className="max-w-6xl mx-auto px-4 sm:px-6 py-24 sm:py-32 text-center">
      <Reveal>
        <p className="display-xl text-[clamp(72px,14vw,200px)]">Na start<span className="text-accent">.</span></p>
      </Reveal>
      <Reveal delay={120}>
        <p className="mt-6 text-xl max-w-xl mx-auto">Konto założysz w minutę. Podepnij zegarek i zobacz, co mówią Twoje noce.</p>
        <div className="mt-10 flex flex-wrap justify-center gap-3">
          <Link href="/rejestracja" className="btn btn-primary text-lg !min-h-[56px] !px-8">Załóż konto →</Link>
          <Link href="/logowanie" className="btn btn-ghost text-lg !min-h-[56px] !px-8">Mam konto</Link>
        </div>
      </Reveal>
    </section>
  );
}

export function Landing() {
  return (
    <>
      <Header />
      <main>
        <Hero />
        <Ticker />
        <HowItWorks />
        <Metrics />
        <Friends />
        <Privacy />
        <FinalCta />
      </main>
      <footer className="border-t-2 border-ink">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 flex flex-wrap gap-4 justify-between label normal-case">
          <span>Arete<span className="text-accent">.</span> v2.10 · ἀρετή - doskonałość</span>
          <span className="flex gap-4"><Link href="/prywatnosc" className="underline">Prywatność</Link><Link href="/logowanie" className="underline">Logowanie</Link></span>
        </div>
      </footer>
    </>
  );
}
