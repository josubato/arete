"use client";

/*
  Sylwetka anatomiczna z podświetleniem grup mięśniowych (przód + tył).

  Konwencja jak w Garmin Connect: cienki kontur ciała wypełniony ciemnym
  tonem, w środku kształty grup mięśniowych w kolorze zależnym od obciążenia.

  Geometria jest sterowana punktami orientacyjnymi (osobne tabele dla
  sylwetki męskiej i damskiej), wygładzanymi krzywą Catmulla-Roma do
  Beziera. Mięśnie kończyn są wycinane z tych samych konturów co obrys
  ciała, więc wypełniają kończyny bez szpar niezależnie od proporcji.

  Układ współrzędnych jednej sylwetki: x = 0 na osi ciała, y w dół.
  Czubek głowy ~8, podeszwa ~216 -> ~7,5 wysokości głowy (głowa = 28 j.).
  Wspólny viewBox obu widoków: 0 0 216 242.
*/

import type { CSSProperties } from "react";
import { C } from "./ui";

export type MuscleLoad = Record<string, number>;

// -- kolory ---------------------------------------------------------------

const IDLE = "rgb(var(--line))";    // partia niezaangażowana (ciemniejsza od wypełnienia,
                           // żeby odcinała się od sylwetki)
const BODY = "rgb(var(--track))";    // wypełnienie sylwetki
const OUTLINE = "rgb(var(--neutral))"; // kontur ciała
const SEP = "rgb(var(--card))";     // linie separujące mięśnie = kolor tła panelu

function tone(v: number | undefined): string {
  if (!v || v < 0.15) return IDLE;
  if (v < 0.55) return C.accent;
  return C.halt;
}

// -- geometria: pomocnicze ------------------------------------------------

type Pt = [number, number];        // [x, y]
type Contour = ReadonlyArray<Pt>;  // [y, x] posortowane po y (kontur pionowy)

const r1 = (n: number) => Math.round(n * 10) / 10;

/** interpolacja liniowa po konturze [y, x] */
function xAt(curve: Contour, y: number): number {
  if (y <= curve[0][0]) return curve[0][1];
  for (let i = 1; i < curve.length; i++) {
    if (y <= curve[i][0]) {
      const [y0, x0] = curve[i - 1];
      const [y1, x1] = curve[i];
      return x0 + ((x1 - x0) * (y - y0)) / (y1 - y0);
    }
  }
  return curve[curve.length - 1][1];
}

/** Catmull-Rom przez punkty [x, y] -> ścieżka z segmentami C */
function crPath(pts: Pt[], closed = false): string {
  const n = pts.length;
  if (n < 2) return "";
  const wrap = (i: number) => pts[((i % n) + n) % n];
  const clamp = (i: number) => pts[Math.max(0, Math.min(n - 1, i))];
  const get = closed ? wrap : clamp;
  let d = `M ${r1(pts[0][0])} ${r1(pts[0][1])}`;
  const segs = closed ? n : n - 1;
  for (let i = 0; i < segs; i++) {
    const p0 = get(i - 1), p1 = get(i), p2 = get(i + 1), p3 = get(i + 2);
    const c1: Pt = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2: Pt = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C ${r1(c1[0])} ${r1(c1[1])} ${r1(c2[0])} ${r1(c2[1])} ${r1(p2[0])} ${r1(p2[1])}`;
  }
  return d + (closed ? " Z" : "");
}

const flip = (pts: Pt[]): Pt[] => pts.map(([x, y]) => [-x, y]);

/** prawa połowa łańcucha -> pełny symetryczny obrys zamknięty */
function sym(rightPts: Pt[]): Pt[] {
  const left = flip(rightPts).reverse();
  const a = rightPts[rightPts.length - 1][0] === 0 ? left.slice(1) : left;
  const b = rightPts[0][0] === 0 ? a.slice(0, -1) : a;
  return rightPts.concat(b);
}

/** obcina "M x y" z początku ścieżki (do sklejania fragmentów) */
const tail = (p: string) => p.slice(p.indexOf(" C") + 1);

// -- tabele punktów orientacyjnych (połówkowe szerokości od osi) ----------

type Dims = {
  head: { cy: number; rx: number; ry: number };
  neckW: number;
  shoulder: number; // narożnik tułowia pod naramiennym
  torsoSide: Contour;
  legOuter: Contour;
  legInner: Contour;
  armOuter: Contour;
  armInner: Contour;
  bust: number; // 0/1 — delikatne obniżenie dolnej krawędzi klatki
  absW: number; // mnożnik szerokości prostego brzucha
};

const MALE: Dims = {
  head: { cy: 21.5, rx: 10.0, ry: 13.2 },
  neckW: 5.6,
  shoulder: 24.6,
  torsoSide: [
    [44.5, 22.6], [50, 20.2], [60, 17.6], [72, 16.4], [84, 15.6],
    [92, 16.8], [98, 18.4], [104, 19.2],
  ],
  legOuter: [
    [104, 19.2], [116, 18.6], [130, 17.2], [146, 15.3], [162, 13.2],
    [168, 13.5], [176, 15.0], [190, 12.8], [202, 11.2],
  ],
  legInner: [
    [117, 1.8], [126, 3.6], [146, 4.6], [162, 5.0], [170, 5.1],
    [178, 4.5], [190, 5.2], [202, 5.8],
  ],
  armOuter: [
    [44.8, 20.2], [48, 27.4], [53, 29.7], [62, 30.0], [72, 30.8],
    [84, 31.1], [90, 31.2], [100, 29.9], [110, 28.0], [118, 26.6],
  ],
  armInner: [
    [58, 18.4], [66, 19.6], [76, 20.5], [84, 20.9], [92, 21.3],
    [104, 21.6], [112, 21.5], [118, 21.4],
  ],
  bust: 0,
  absW: 1.0,
};

const FEMALE: Dims = {
  head: { cy: 21.5, rx: 9.4, ry: 12.9 },
  neckW: 4.8,
  shoulder: 20.6,
  torsoSide: [
    [44.5, 18.8], [50, 17.2], [58, 15.6], [66, 14.5], [76, 13.3], [84, 12.6],
    [92, 15.6], [98, 18.8], [104, 20.4],
  ],
  legOuter: [
    [104, 20.4], [116, 18.9], [130, 16.7], [146, 14.5], [162, 12.4],
    [168, 12.7], [176, 14.1], [190, 12.0], [202, 10.4],
  ],
  legInner: [
    [117, 1.8], [126, 3.7], [146, 4.7], [162, 5.1], [170, 5.2],
    [178, 4.7], [190, 5.3], [202, 5.9],
  ],
  armOuter: [
    [44.8, 16.6], [48, 22.8], [53, 24.9], [62, 25.2], [72, 25.9],
    [84, 26.2], [90, 26.3], [100, 25.2], [110, 23.8], [118, 22.8],
  ],
  armInner: [
    [58, 15.4], [66, 16.6], [76, 17.4], [84, 17.8], [92, 18.2],
    [104, 18.6], [112, 18.6], [118, 18.5],
  ],
  bust: 1,
  absW: 0.88,
};

// -- obrys ciała ----------------------------------------------------------

function torsoLegsPath(d: Dims): string {
  const LO = (y: number) => xAt(d.legOuter, y);
  const LI = (y: number) => xAt(d.legInner, y);
  const TS = (y: number) => xAt(d.torsoSide, y);
  const right: Pt[] = [
    [d.neckW - 0.4, 30.5],           // góra szyi (schowana pod głową)
    [d.neckW, 36.5],
    [d.neckW + 0.6, 39.5],           // podstawa szyi
    [d.shoulder * 0.55, 42.4],       // stok czworobocznego
    [d.shoulder, 44.6],              // narożnik barku (pod naramiennym)
    [TS(50), 50], [TS(60), 60], [TS(72), 72], [TS(84), 84],
    [TS(92), 92], [TS(98), 98], [TS(104), 104],
    [LO(116), 116], [LO(130), 130], [LO(146), 146], [LO(162), 162],
    [LO(168), 168], [LO(176), 176], [LO(190), 190], [LO(202), 202],
    // stopa
    [12.4, 207], [13.6, 212.5], [12.8, 215.6], [7.0, 215.8], [5.9, 211],
    [LI(202), 202], [LI(190), 190], [LI(178), 178], [LI(170), 170],
    [LI(162), 162], [LI(146), 146], [LI(126), 126], [LI(117), 117],
    [0, 114.6],                      // krocze
  ];
  return crPath(sym(right), true);
}

function headPath(d: Dims): string {
  const { cy, rx, ry } = d.head;
  const pts: Pt[] = [
    [0, cy - ry],
    [rx * 0.72, cy - ry * 0.72],
    [rx, cy - ry * 0.12],
    [rx * 0.86, cy + ry * 0.5],
    [rx * 0.44, cy + ry * 0.92],
    [0, cy + ry],
  ];
  return crPath(sym(pts), true);
}

function armPath(d: Dims): { right: string; left: string } {
  const AO = (y: number) => xAt(d.armOuter, y);
  const AI = (y: number) => xAt(d.armInner, y);
  const pts: Pt[] = [
    [d.shoulder - 6, 44.6],          // start na barku, pod naramiennym
    [AO(46.5), 46.5], [AO(50), 50], [AO(56), 56], [AO(64), 64],
    [AO(74), 74], [AO(84), 84], [AO(90), 90], [AO(100), 100],
    [AO(110), 110], [AO(118), 118],
    // dłoń
    [AO(118) + 0.6, 124], [AO(118) - 0.2, 131.5], [AO(118) - 2.6, 138.6],
    [AI(118) + 0.6, 133], [AI(118) - 0.2, 124],
    [AI(118), 118], [AI(110), 110], [AI(100), 100], [AI(92), 92],
    [AI(84), 84], [AI(76), 76], [AI(66), 66], [AI(58), 58.5],
    [d.shoulder - 7.5, 47],
  ];
  return { right: crPath(pts, true), left: crPath(flip(pts), true) };
}

// -- kształty mięśni ------------------------------------------------------
// Zwracane ścieżki opisują PRAWĄ stronę ciała (lustrzenie transformacją)
// albo pojedynczy kształt symetryczny.

const G = 0.9; // odstęp mięśnia od konturu

type BandOpts = {
  topBulge?: number;
  botBulge?: number;
  taper?: number;
  samples?: number;
};

/** pas mięśnia rozpięty między dwoma konturami kończyny */
function band(outerC: Contour, innerC: Contour, y0: number, y1: number, opts: BandOpts = {}): string {
  const { topBulge = -2.2, botBulge = 2.4, taper = 0.6, samples = 4 } = opts;
  const O = (y: number) => xAt(outerC, y);
  const I = (y: number) => xAt(innerC, y);
  const ease = (t: number) => 1 - (1 - t) * (1 - t);
  const inset = (y: number) => {
    const t = Math.min((y - y0) / (y1 - y0), (y1 - y) / (y1 - y0)) * 2;
    return G + taper * (1 - ease(Math.min(1, t * 1.6)));
  };
  const ys: number[] = [];
  for (let i = 0; i <= samples; i++) ys.push(y0 + ((y1 - y0) * i) / samples);
  const outer: Pt[] = ys.map((y) => [O(y) - inset(y), y]);
  const inner: Pt[] = ys.slice().reverse().map((y) => [I(y) + inset(y), y]);
  const midX = (O((y0 + y1) / 2) + I((y0 + y1) / 2)) / 2;
  let p = crPath(outer, false);
  p += ` Q ${r1(midX)} ${r1(y1 + botBulge)} ${r1(inner[0][0])} ${r1(inner[0][1])}`;
  p += ` ${tail(crPath(inner, false))}`;
  p += ` Q ${r1(midX)} ${r1(y0 + topBulge)} ${r1(outer[0][0])} ${r1(outer[0][1])} Z`;
  return p;
}

type MusclePaths = {
  upperArmFront: string; upperArmBack: string; forearm: string; delt: string;
  trapsFront: string; chest: string; abs: string;
  absRows: number[]; absHalf: (y: number) => number;
  obliques: string; hipFlexors: string; quads: string; adductors: string;
  calfFront: string; shinLine: string;
  trapsBack: string; lats: string; lowerBack: string; glutes: string;
  hamstrings: string; hamLine: string; calfBack: string; calfLine: string;
  triLine: string;
};

function muscles(d: Dims): MusclePaths {
  const AO = d.armOuter, AI = d.armInner;
  const LO = d.legOuter, LI = d.legInner;
  const TS = (y: number) => xAt(d.torsoSide, y);
  const s = d.shoulder;

  // pasy na kończynach
  const upperArmFront = band(AO, AI, 59.6, 82.5, { topBulge: -2.4, botBulge: 2.8 });
  const upperArmBack = band(AO, AI, 59.4, 83.5, { topBulge: -2.2, botBulge: 3.0 });
  const forearm = band(AO, AI, 88.5, 113.5, { topBulge: -2.6, botBulge: 1.0, taper: 0.5 });
  const calfFront = band(LO, LI, 167, 199, { topBulge: -2.4, botBulge: 1.4, taper: 0.7 });
  const hamstrings = band(LO, LI, 123.5, 156.5, { topBulge: -2.4, botBulge: 2.6, taper: 0.5 });
  const calfBack = band(LO, LI, 162.5, 192, { topBulge: -2.2, botBulge: 3.2, taper: 0.6 });

  // naramienny: czapka owinięta przez bark, przykrywa styk ramienia z tułowiem
  const delt = crPath([
    [s - 5.0, 45.2],
    [(s + xAt(AO, 47)) / 2 + 0.4, 44.4],
    [xAt(AO, 47.5) - 0.5, 47.5],
    [xAt(AO, 51) - 0.4, 51],
    [xAt(AO, 55) - 0.6, 55.2],
    [xAt(AI, 58) + 3.2, 58.6],
    [xAt(AI, 58) + 0.6, 55.4],
    [s - 6.6, 50.2],
  ], true);

  const trapsFront = crPath([
    [d.neckW + 1.1, 39.8], [s * 0.6, 42.5], [s - 7.6, 44.6],
    [s - 9.2, 46.2], [s * 0.48, 44.6], [d.neckW + 1.4, 42.8],
  ], true);

  // piersiowy: wachlarz od mostka, z rowkiem oddzielającym od naramiennego
  const chest = `M 1.1 49.4`
    + ` C 6.0 48.6 12.0 49.0 ${r1(s - 8.0)} 50.8`
    + ` C ${r1(s - 8.2)} 53.4 ${r1(TS(58) - 0.7)} 56.5 ${r1(TS(62) - 1.1)} 61.5`
    + ` C ${r1(TS(64) - 2)} 65.3 ${r1(9)} ${r1(67.6 + d.bust * 1.6)} 3.8 ${r1(66.8 + d.bust * 1.4)}`
    + ` C 2.2 ${r1(66.5 + d.bust * 1.2)} 1.1 66.2 1.1 65.2 Z`;

  const aw = d.absW;
  const abs = crPath(sym([
    [1.1 * aw, 65.9], [5.4 * aw, 66.6], [5.7 * aw, 74], [5.4 * aw, 84],
    [5.0 * aw, 94], [4.4 * aw, 101], [2.4 * aw, 105.5], [0, 107.2],
  ]), true);
  const absRows = [73.5, 81, 88.5];
  const absHalf = (y: number) => (5.6 - (y - 66) * 0.03) * aw;

  const obliques = crPath([
    [6.9, 68.5], [7.0, 76], [6.8, 86], [7.6, 94.5], [9.5, 98.5],
    [12.9, 100.2], [TS(97) - 1.2, 97], [TS(90) - 1.2, 90], [TS(84) - 1.1, 84],
    [TS(76) - 1.1, 76], [TS(70) - 1.2, 70], [11.5, 66.2], [8.2, 66.8],
  ], true);

  const hipFlexors = crPath([
    [TS(100) - 1.2, 100.6], [10.5, 105.3], [4.6, 110.8], [2.2, 114.8],
    [2.0, 117.6], [4.9, 114.4], [10.4, 108.9], [14.6, 104.4],
  ], true);

  const qo = (y: number) => xAt(LO, y) - 1.45;
  const qi = (y: number) => xAt(LI, y) + 1.25;
  const quads = `M ${r1(qo(105))} 105.2`
    + ` C ${r1(qo(114))} 114 ${r1(qo(124))} 124 ${r1(qo(134))} 134`
    + ` C ${r1(qo(144) - 0.1)} 144 ${r1(qo(151) - 0.2)} 151 ${r1(qo(156) - 0.4)} 155.6`
    + ` Q ${r1((qo(156) + qi(156)) / 2)} 158.6 ${r1(qi(154) + 0.3)} 156.6`
    + ` C ${r1(qi(148))} 152 ${r1(qi(140))} 143 ${r1(qi(134))} 134`
    + ` C 7.2 126 7 118 7.3 111.5`
    + ` Q ${r1((qo(105) + 6.5) / 2)} 106.2 ${r1(qo(105))} 105.2 Z`;

  const adductors = crPath([
    [3.2, 118.6], [6.8, 120.2], [6.8, 127], [6.2, 133], [5.4, 139],
    [4.7, 134], [4.3, 127], [3.5, 122],
  ], true);

  const legMid = (y: number) => (xAt(LO, y) + xAt(LI, y)) / 2;
  const shinLine = `M ${r1(legMid(170) - 1.4)} 170`
    + ` C ${r1(legMid(178) - 2.0)} 178 ${r1(legMid(188) - 1.8)} 188 ${r1(legMid(197) - 1.4)} 197`;

  const trapsBack = crPath(sym([
    [0, 37.2], [6.5, 38.8], [12.5, 41.4], [s - 6.4, 44.9], [s - 8.4, 47.6],
    [8.2, 53], [3.9, 60.5], [1.4, 70], [0, 77.5],
  ]), true);

  const lats = crPath([
    [s - 7.4, 50.4], [TS(58) - 1.0, 57], [TS(66) - 1.0, 66], [TS(76) - 1.1, 76],
    [TS(84) - 1.2, 84], [10.0, 89.5], [5.6, 91.2], [4.4, 84], [4.6, 76],
    [6.4, 66], [10.0, 57],
  ], true);

  const lowerBack = crPath(sym([
    [0, 80.2], [3.0, 77.0], [4.4, 80], [4.6, 88], [3.8, 95],
    [2.2, 99.6], [0, 101.8],
  ]), true);

  const glutes = crPath([
    [1.4, 99.8], [7.5, 97.8], [13.8, 99.2], [xAt(LO, 106) - 1.3, 105],
    [xAt(LO, 112) - 1.5, 111.5], [13.6, 118.2], [7.2, 120.4], [2.4, 118.6],
    [1.3, 110],
  ], true);

  const hamLine = `M ${r1(legMid(128))} 128 C ${r1(legMid(138))} 138 ${r1(legMid(144))} 144 ${r1(legMid(150))} 150`;
  const calfLine = `M ${r1(legMid(167))} 167 C ${r1(legMid(172))} 172 ${r1(legMid(177))} 177 ${r1(legMid(180))} 180`;
  const armMid = (y: number) => (xAt(AO, y) + xAt(AI, y)) / 2;
  const triLine = `M ${r1(armMid(64))} 64 C ${r1(armMid(70) + 1.2)} 70 ${r1(armMid(76) + 1.2)} 76 ${r1(armMid(80))} 80.5`;

  return {
    upperArmFront, upperArmBack, forearm, delt, trapsFront, chest,
    abs, absRows, absHalf, obliques, hipFlexors, quads, adductors,
    calfFront, shinLine, trapsBack, lats, lowerBack, glutes,
    hamstrings, hamLine, calfBack, calfLine, triLine,
  };
}

// geometria nie zależy od obciążeń — liczona raz na moduł, dla obu płci
type Figure = {
  body: string; head: string; armR: string; armL: string; m: MusclePaths;
};
function buildFigure(d: Dims): Figure {
  const arms = armPath(d);
  return { body: torsoLegsPath(d), head: headPath(d), armR: arms.right, armL: arms.left, m: muscles(d) };
}
const FIGURES: Record<"male" | "female", Figure> = {
  male: buildFigure(MALE),
  female: buildFigure(FEMALE),
};

// -- elementy JSX ---------------------------------------------------------

const MUSCLE_STYLE: CSSProperties = { transition: "fill 200ms ease" };

function BodyShell({ f }: { f: Figure }) {
  const common = {
    fill: BODY, stroke: OUTLINE, strokeWidth: 1.1, strokeLinejoin: "round" as const,
  };
  return (
    <>
      <path d={f.body} {...common} />
      <path d={f.armR} {...common} />
      <path d={f.armL} {...common} />
      <path d={f.head} {...common} />
    </>
  );
}

/** pojedynczy kształt mięśnia */
function Muscle({ d, fill }: { d: string; fill: string }) {
  return (
    <path d={d} fill={fill} stroke={SEP} strokeWidth={1}
          strokeLinejoin="round" style={MUSCLE_STYLE} />
  );
}

/** para lustrzana — obie połowy w kolorze tego samego identyfikatora */
function Pair({ d, fill }: { d: string; fill: string }) {
  return (
    <>
      <Muscle d={d} fill={fill} />
      <g transform="scale(-1,1)"><Muscle d={d} fill={fill} /></g>
    </>
  );
}

/** ozdobna linia separująca (np. rozdział głów mięśnia), lustrzana */
function SplitLine({ d }: { d: string }) {
  const el = (
    <path d={d} fill="none" stroke={SEP} strokeWidth={1}
          strokeLinecap="round" opacity={0.85} />
  );
  return (<>{el}<g transform="scale(-1,1)">{el}</g></>);
}

function FrontView({ f, load }: { f: Figure; load: MuscleLoad }) {
  const m = f.m;
  return (
    <g>
      <BodyShell f={f} />
      <Pair d={m.trapsFront} fill={tone(load["traps"])} />
      <Pair d={m.chest} fill={tone(load["chest"])} />
      <Pair d={m.upperArmFront} fill={tone(load["biceps"])} />
      <Pair d={m.forearm} fill={tone(load["forearms"])} />
      <Pair d={m.delt} fill={tone(load["front_delts"])} />
      <Muscle d={m.abs} fill={tone(load["abs"])} />
      {m.absRows.map((y) => {
        const h = m.absHalf(y) - 0.4;
        return (
          <path key={y} d={`M ${-r1(h)} ${y} Q 0 ${y + 0.8} ${r1(h)} ${y}`}
                fill="none" stroke={SEP} strokeWidth={1} opacity={0.9} />
        );
      })}
      <line x1={0} y1={66.5} x2={0} y2={102} stroke={SEP} strokeWidth={1} opacity={0.9} />
      <Pair d={m.obliques} fill={tone(load["obliques"])} />
      <Pair d={m.hipFlexors} fill={tone(load["hip_flexors"])} />
      <Pair d={m.quads} fill={tone(load["quads"])} />
      <Pair d={m.adductors} fill={tone(load["adductors"])} />
      <Pair d={m.calfFront} fill={tone(load["calves"])} />
      <SplitLine d={m.shinLine} />
    </g>
  );
}

function BackView({ f, load }: { f: Figure; load: MuscleLoad }) {
  const m = f.m;
  return (
    <g>
      <BodyShell f={f} />
      <Muscle d={m.trapsBack} fill={tone(load["traps"])} />
      <line x1={0} y1={40} x2={0} y2={76} stroke={SEP} strokeWidth={1} opacity={0.9} />
      <Pair d={m.lats} fill={tone(load["lats"])} />
      <Pair d={m.upperArmBack} fill={tone(load["triceps"])} />
      <SplitLine d={m.triLine} />
      <Pair d={m.forearm} fill={tone(load["forearms"])} />
      <Pair d={m.delt} fill={tone(load["rear_delts"])} />
      <Muscle d={m.lowerBack} fill={tone(load["lower_back"])} />
      <line x1={0} y1={82} x2={0} y2={100} stroke={SEP} strokeWidth={1} opacity={0.9} />
      <Pair d={m.glutes} fill={tone(load["glutes"])} />
      <Pair d={m.hamstrings} fill={tone(load["hamstrings"])} />
      <SplitLine d={m.hamLine} />
      <Pair d={m.calfBack} fill={tone(load["calves"])} />
      <SplitLine d={m.calfLine} />
    </g>
  );
}

// -- komponenty publiczne -------------------------------------------------

type Props = {
  load: MuscleLoad;
  sex?: "male" | "female";
  className?: string;
};

export function Anatomy({ load, sex = "male", className = "" }: Props) {
  const f = FIGURES[sex];
  return (
    <svg viewBox="0 0 216 242" className={className} role="img"
         aria-label="Sylwetka od przodu i od tyłu z zaznaczonym obciążeniem grup mięśniowych">
      <g transform="translate(54,2)">
        <FrontView f={f} load={load} />
        <text x={0} y={234} textAnchor="middle" fill={C.muted} fontSize={9}>przód</text>
      </g>
      <g transform="translate(162,2)">
        <BackView f={f} load={load} />
        <text x={0} y={234} textAnchor="middle" fill={C.muted} fontSize={9}>tył</text>
      </g>
    </svg>
  );
}

export function AnatomyLegend() {
  const item = (color: string, label: string) => (
    <span className="flex items-center gap-1.5">
      <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: color }} />
      {label}
    </span>
  );
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs justify-center"
         style={{ color: C.muted }}>
      {item(C.halt, "główne")}
      {item(C.accent, "pomocnicze")}
      {item(IDLE, "niezaangażowane")}
    </div>
  );
}
