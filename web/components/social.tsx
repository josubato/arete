"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import { C } from "./ui";

export type PublicUser = { username: string; display_name: string };

export type Activity = {
  id: string;
  user: PublicUser;
  mine: boolean;
  // skrot (nie obserwujesz): tylko sport, czas, dystans, kalorie
  limited: boolean;
  title: string | null;
  type: string;
  activity_type: string | null;
  date: string;
  start_time: string | null;
  duration_min: number | null;
  distance_km: number | null;
  avg_pace_min_per_km: number | null;
  avg_hr: number | null;
  elevation_gain_m: number | null;
  calories: number | null;
  aerobic_te: number | null;
  visibility: "followers" | "private";
  kudos: number;
  kudoed: boolean;
  comments: number;
  route: [number, number][];
};

/* ---------- awatar: inicjaly na kolorze z nazwy ---------- */

const AVATAR_COLORS = ["#C2410C", "#2457C5", "#1F6B3A", "#15171C", "#7C3AED", "#B45309", "#0F766E"];

export function Avatar({ user, size = 36 }: { user: PublicUser; size?: number }) {
  let h = 0;
  for (const ch of user.username) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const bg = AVATAR_COLORS[h % AVATAR_COLORS.length];
  const parts = (user.display_name || user.username).trim().split(/\s+/);
  const initials = ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "?";
  return (
    <span aria-hidden="true"
          className="inline-flex items-center justify-center rounded-full text-white shrink-0 font-display select-none"
          style={{ width: size, height: size, background: bg, fontSize: size * 0.42, fontStretch: "80%" }}>
      {initials}
    </span>
  );
}

/* ---------- opisy aktywnosci ---------- */

const SPORT: Record<string, string> = {
  running: "Bieg", trail_running: "Bieg w terenie", treadmill_running: "Bieżnia",
  track_running: "Bieżnia lekkoatletyczna", indoor_running: "Bieg w hali",
  cycling: "Rower", road_biking: "Rower szosowy", mountain_biking: "MTB", gravel_cycling: "Gravel",
  indoor_cycling: "Rower stacjonarny", virtual_ride: "Rower wirtualny",
  walking: "Marsz", hiking: "Wędrówka", strength_training: "Siłownia",
  swimming: "Pływanie", lap_swimming: "Basen", open_water_swimming: "Wody otwarte",
  yoga: "Joga", indoor_cardio: "Cardio", elliptical: "Orbitrek", rowing: "Wioślarstwo",
  meditation: "Medytacja", breathwork: "Oddech", pilates: "Pilates", stair_climbing: "Schody",
  inline_skating: "Rolki", bouldering: "Bouldering", tennis: "Tenis", soccer: "Piłka nożna",
};

export function sportLabel(a: Pick<Activity, "activity_type" | "type">): string {
  if (a.activity_type && SPORT[a.activity_type]) return SPORT[a.activity_type];
  return { run: "Bieg", strength: "Siłownia", mobility: "Mobility" }[a.type] ?? "Aktywność";
}

export function fmtDuration(min: number | null): string {
  if (!min) return "—";
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  return h ? `${h}:${String(m).padStart(2, "0")} h` : `${m} min`;
}

export function fmtPace(p: number | null): string {
  if (!p) return "—";
  const m = Math.floor(p);
  const s = Math.round((p - m) * 60);
  return `${m}:${String(s === 60 ? 0 : s).padStart(2, "0")}`;
}

export function whenLabel(a: Pick<Activity, "start_time" | "date">): string {
  const d = a.start_time ? new Date(a.start_time) : new Date(a.date + "T12:00:00");
  const today = new Date();
  const yest = new Date(Date.now() - 864e5);
  const same = (x: Date, y: Date) => x.toDateString() === y.toDateString();
  const time = a.start_time ? d.toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" }) : "";
  if (same(d, today)) return `Dziś${time ? `, ${time}` : ""}`;
  if (same(d, yest)) return `Wczoraj${time ? `, ${time}` : ""}`;
  return d.toLocaleDateString("pl-PL", { weekday: "short", day: "numeric", month: "long" }) + (time ? `, ${time}` : "");
}

/** Trzy najwazniejsze liczby zaleznie od sportu */
export function keyStats(a: Activity): { label: string; value: string; unit?: string }[] {
  const out: { label: string; value: string; unit?: string }[] = [];
  if (a.limited) {
    if (a.distance_km) out.push({ label: "Dystans", value: a.distance_km.toFixed(2).replace(".", ","), unit: "km" });
    out.push({ label: "Czas", value: fmtDuration(a.duration_min) });
    if (a.calories) out.push({ label: "Kalorie", value: String(a.calories), unit: "kcal" });
    return out;
  }
  const cycling = (a.activity_type ?? "").includes("cycl") || (a.activity_type ?? "").includes("bik") || a.activity_type === "virtual_ride";
  if (a.distance_km) out.push({ label: "Dystans", value: a.distance_km.toFixed(2).replace(".", ","), unit: "km" });
  if (a.distance_km && a.duration_min && cycling) {
    out.push({ label: "Prędkość", value: (a.distance_km / (a.duration_min / 60)).toFixed(1).replace(".", ","), unit: "km/h" });
  } else if (a.avg_pace_min_per_km && a.distance_km) {
    out.push({ label: "Tempo", value: fmtPace(a.avg_pace_min_per_km), unit: "/km" });
  }
  out.push({ label: "Czas", value: fmtDuration(a.duration_min) });
  if (out.length < 3 && a.avg_hr) out.push({ label: "Tętno", value: String(a.avg_hr), unit: "bpm" });
  if (out.length < 3 && a.calories) out.push({ label: "Kalorie", value: String(a.calories), unit: "kcal" });
  return out.slice(0, 3);
}

/* ---------- szkic trasy (SVG, bez mapy) ---------- */

export function project(route: [number, number][], w: number, h: number, pad = 8) {
  const lats = route.map((p) => p[0]);
  const lons = route.map((p) => p[1]);
  const midLat = ((Math.min(...lats) + Math.max(...lats)) / 2) * Math.PI / 180;
  const xs = route.map((p) => p[1] * Math.cos(midLat));
  const ys = lats;
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const scale = Math.min((w - 2 * pad) / (maxX - minX || 1e-9), (h - 2 * pad) / (maxY - minY || 1e-9));
  const ox = (w - (maxX - minX) * scale) / 2, oy = (h - (maxY - minY) * scale) / 2;
  return route.map((_, i) => [ox + (xs[i] - minX) * scale, h - (oy + (ys[i] - minY) * scale)] as [number, number]);
}

export function RouteSketch({ route, className = "", animate = true }: {
  route: [number, number][]; className?: string; animate?: boolean;
}) {
  if (route.length < 2) return null;
  const pts = project(route, 400, 240, 16);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  const [sx, sy] = pts[0];
  const [ex, ey] = pts[pts.length - 1];
  return (
    <svg viewBox="0 0 400 240" className={className} role="img" aria-label="Szkic trasy">
      <path d={d} fill="none" stroke={C.ink} strokeOpacity="0.12" strokeWidth="9" strokeLinejoin="round" strokeLinecap="round" />
      <path d={d} pathLength={1} fill="none" stroke={C.accent} strokeWidth="3.5" strokeLinejoin="round"
            strokeLinecap="round" className={animate ? "draw in" : ""} />
      <circle cx={sx} cy={sy} r="5" fill={C.paper} stroke={C.ink} strokeWidth="2.5" />
      <circle cx={ex} cy={ey} r="5" fill={C.ink} />
    </svg>
  );
}

/* ---------- mapa (MapLibre + OpenFreeMap, ladowana dopiero na ekranie) ---------- */

const STYLE = "https://tiles.openfreemap.org/styles/positron";
const STYLE_DARK = "https://tiles.openfreemap.org/styles/dark";

/** Wartosc zmiennej koloru (np. --accent) jako rgb() - dla MapLibre, ktore nie zna var(). */
function cssColor(name: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();
  return v ? `rgb(${v.split(/\s+/).join(", ")})` : "#C2410C";
}
// kopiowany przy budowaniu (scripts/copy-maplibre-worker.mjs)
const WORKER = "/maplibre/maplibre-gl-worker.mjs";

export function RouteMap({ route, interactive = false, className = "", onDoubleClick }: {
  route: [number, number][]; interactive?: boolean; className?: string; onDoubleClick?: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { rootMargin: "300px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!visible || route.length < 2 || !box.current) return;
    let map: import("maplibre-gl").Map | null = null;
    let cancelled = false;
    (async () => {
      const maplibre = await import("maplibre-gl");
      maplibre.setWorkerUrl(WORKER);
      if (cancelled || !box.current) return;
      const lngLat = route.map((p) => [p[1], p[0]] as [number, number]);
      const bounds = lngLat.reduce((b, p) => b.extend(p), new maplibre.LngLatBounds(lngLat[0], lngLat[0]));
      const dark = document.documentElement.dataset.theme === "dark";
      const accent = cssColor("accent"), ink = cssColor("ink"), casing = cssColor("card");
      const m = new maplibre.Map({
        container: box.current,
        style: dark ? STYLE_DARK : STYLE,
        bounds,
        fitBoundsOptions: { padding: 36 },
        interactive,
        attributionControl: { compact: true },
        cooperativeGestures: interactive,
      });
      map = m;
      m.on("error", () => setFailed(true));
      m.on("load", () => {
        m.addSource("route", { type: "geojson", data: {
          type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: lngLat } } });
        m.addLayer({ id: "route-casing", type: "line", source: "route",
          layout: { "line-join": "round", "line-cap": "round" },
          paint: { "line-color": casing, "line-width": 8 } });
        m.addLayer({ id: "route", type: "line", source: "route",
          layout: { "line-join": "round", "line-cap": "round" },
          paint: { "line-color": accent, "line-width": 4 } });
        m.addSource("ends", { type: "geojson", data: { type: "FeatureCollection", features: [
          { type: "Feature", properties: { k: "start" }, geometry: { type: "Point", coordinates: lngLat[0] } },
          { type: "Feature", properties: { k: "end" }, geometry: { type: "Point", coordinates: lngLat[lngLat.length - 1] } },
        ] } });
        m.addLayer({ id: "ends", type: "circle", source: "ends", paint: {
          "circle-radius": 6, "circle-stroke-width": 3, "circle-stroke-color": ink,
          "circle-color": ["match", ["get", "k"], "start", casing, ink] } });
        setLoaded(true);
      });
    })().catch(() => setFailed(true));
    return () => { cancelled = true; map?.remove(); };
  }, [visible, route, interactive]);

  return (
    <div className={`relative overflow-hidden bg-track ${className}`} onDoubleClick={onDoubleClick}>
      <div ref={box} className="w-full h-full" />
      {(failed || !loaded) && (
        <div className="absolute inset-0 flex items-center justify-center p-4">
          <RouteSketch route={route} className="w-full h-full" animate={false} />
        </div>
      )}
    </div>
  );
}
