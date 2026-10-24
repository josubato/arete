// Web Worker MapLibre jako plik z naszej domeny (/maplibre/...). Biblioteka szuka
// go obok swojej paczki, a tej po bundlowaniu nie ma - wskazujemy go w setWorkerUrl.
import { copyFileSync, mkdirSync } from "node:fs";

mkdirSync("public/maplibre", { recursive: true });
copyFileSync("node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs", "public/maplibre/maplibre-gl-worker.mjs");
