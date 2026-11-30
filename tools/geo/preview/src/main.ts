import {
  AttributionControl,
  Map as MapLibreMap,
  NavigationControl,
  type GeoJSONSource,
  type StyleSpecification,
  setWorkerUrl,
} from "maplibre-gl";
import mapWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import type { FeatureCollection } from "geojson";
import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";
import { TILE_CACHE_LIMIT, REQUEST_LAYERS, readLruCache, tileRequestKey, tilesForView, writeLruCache } from "./tiles";
import { fetchTile, fetchWorld, TileRequestError, type WorldDiscovery } from "./world-client";

const DEFAULT_VIEW = { longitude: 8.2711, latitude: 49.999, zoom: 15 };
const MAP_BACKGROUND = "#e4ebe7";
const EMPTY_FEATURES: FeatureCollection = { type: "FeatureCollection", features: [] };

function requiredElement<T extends HTMLElement>(selector: string): T {
  const element = document.querySelector<T>(selector);
  if (!element) throw new Error(`Kartenvorschau-Markup fehlt: ${selector}`);
  return element;
}

const mapElement = requiredElement<HTMLDivElement>("#map");
const statusElement = requiredElement<HTMLOutputElement>("#load-status");
const metadataElement = requiredElement<HTMLParagraphElement>("#world-meta");
const attributionElement = requiredElement<HTMLElement>("#source-attribution");

const cache = new Map<string, FeatureCollection>();
const controllers = new Set<AbortController>();
const visibleKeys: string[] = [];
let currentGeneration = 0;
let world: WorldDiscovery | null = null;
let serviceError = false;
let viewportReloadPending = false;

function readInitialView(): typeof DEFAULT_VIEW {
  const query = new URLSearchParams(window.location.search);
  const longitude = Number(query.get("lon"));
  const latitude = Number(query.get("lat"));
  const zoom = Number(query.get("zoom"));
  return {
    longitude: query.has("lon") && Number.isFinite(longitude) && longitude >= -180 && longitude <= 180
      ? longitude
      : DEFAULT_VIEW.longitude,
    latitude: query.has("lat") && Number.isFinite(latitude) && latitude >= -85.0511 && latitude <= 85.0511
      ? latitude
      : DEFAULT_VIEW.latitude,
    zoom: query.has("zoom") && Number.isFinite(zoom) && zoom >= 10 && zoom <= 18
      ? zoom
      : DEFAULT_VIEW.zoom,
  };
}

function makeStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      geography: { type: "geojson", data: EMPTY_FEATURES },
    },
    layers: [
      { id: "background", type: "background", paint: { "background-color": MAP_BACKGROUND } },
      {
        id: "water-fill",
        type: "fill",
        source: "geography",
        filter: ["all", ["==", ["get", "layer"], "water"], ["==", ["geometry-type"], "Polygon"]],
        paint: { "fill-color": "#86c4cf", "fill-opacity": 0.9 },
      },
      {
        id: "water-line",
        type: "line",
        source: "geography",
        filter: ["all", ["==", ["get", "layer"], "water"], ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString"]]]],
        paint: { "line-color": "#70b5c5", "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.7, 18, 3.2] },
      },
      {
        id: "road-casing",
        type: "line",
        source: "geography",
        filter: ["all", ["==", ["get", "layer"], "road"], ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString"]]]],
        paint: { "line-color": "#c6b8a8", "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.3, 18, 5.2], "line-opacity": 0.85 },
      },
      {
        id: "roads",
        type: "line",
        source: "geography",
        filter: ["all", ["==", ["get", "layer"], "road"], ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString"]]]],
        paint: { "line-color": "#faf7ef", "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.65, 18, 3.4], "line-opacity": 0.98 },
      },
      {
        id: "paths",
        type: "line",
        source: "geography",
        filter: ["all", ["==", ["get", "layer"], "path"], ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString"]]]],
        paint: { "line-color": "#788b72", "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.45, 18, 1.6], "line-dasharray": [2, 1.3], "line-opacity": 0.88 },
      },
      {
        id: "buildings",
        type: "fill",
        source: "geography",
        filter: ["all", ["==", ["get", "layer"], "building"], ["==", ["geometry-type"], "Polygon"]],
        paint: { "fill-color": "#cfc4b1", "fill-outline-color": "#a99d8c", "fill-opacity": 0.92 },
      },
    ],
  };
}

const initialView = readInitialView();
setWorkerUrl(mapWorkerUrl);
const worldMap = new MapLibreMap({
  container: mapElement,
  style: makeStyle(),
  center: [initialView.longitude, initialView.latitude],
  zoom: initialView.zoom,
  minZoom: 10,
  maxZoom: 18,
  maxPitch: 0,
  dragRotate: false,
  attributionControl: false,
  cooperativeGestures: false,
  renderWorldCopies: true,
  logoPosition: "bottom-left",
});
worldMap.addControl(new NavigationControl({ showCompass: false }), "top-right");
worldMap.addControl(new AttributionControl({ compact: true }), "bottom-left");

function renderAttribution(attributions: WorldDiscovery["attribution"], dataAsOf: string | null): void {
  attributionElement.replaceChildren();
  const sourceLabel = document.createElement("span");
  sourceLabel.textContent = "Datenquelle";
  attributionElement.append(sourceLabel);

  for (const attribution of attributions) {
    const link = document.createElement("a");
    link.textContent = attribution.text;
    link.href = attribution.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    attributionElement.append(link);
  }

  if (dataAsOf) {
    const date = document.createElement("span");
    date.textContent = `Datenstand ${new Intl.DateTimeFormat("de-DE", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(dataAsOf))}`;
    attributionElement.append(date);
  }
}

function touchCache(key: string): FeatureCollection | undefined {
  return readLruCache(cache, key);
}

function storeCache(key: string, value: FeatureCollection): void {
  writeLruCache(cache, key, value);
}

function updateMapSource(): void {
  const source = worldMap.getSource("geography") as GeoJSONSource | undefined;
  if (!source) return;

  const features = visibleKeys.flatMap((key) => cache.get(key)?.features ?? []);
  source.setData({ type: "FeatureCollection", features });
}

function setStatus(message: string, kind: "normal" | "warning" | "error" = "normal"): void {
  statusElement.textContent = message;
  statusElement.dataset.kind = kind;
}

function updateStatus(
  generation: number,
  total: number,
  completed: number,
  loaded: number,
  dense: number,
  failed: number,
): void {
  if (generation !== currentGeneration) return;
  if (completed < total) {
    setStatus(`Lade Kacheln · ${completed}/${total} · Cache ${cache.size}/${TILE_CACHE_LIMIT}`);
    return;
  }
  if (dense > 0 && failed > 0) {
    setStatus(`${loaded}/${total} Kacheln · ${dense} zu dicht (hineinzoomen) · ${failed} Fehler (Karte bewegen)`, "warning");
    return;
  }
  if (dense > 0) {
    setStatus(`${loaded}/${total} Kacheln · zu dicht – bitte hineinzoomen`, "warning");
    return;
  }
  if (failed > 0) {
    setStatus(`${loaded}/${total} Kacheln · Abruffehler – Bewegung versucht erneut`, "error");
    return;
  }
  setStatus(`${loaded} Kacheln geladen · Cache ${cache.size}/${TILE_CACHE_LIMIT}`);
}

async function loadViewport(): Promise<void> {
  const activeWorld = world;
  if (!activeWorld) return;
  if (!worldMap.isStyleLoaded()) {
    if (!viewportReloadPending) {
      viewportReloadPending = true;
      const scheduledGeneration = currentGeneration;
      worldMap.once("idle", () => {
        viewportReloadPending = false;
        if (currentGeneration === scheduledGeneration) void loadViewport();
      });
    }
    return;
  }

  currentGeneration += 1;
  const generation = currentGeneration;
  for (const controller of controllers) controller.abort();
  controllers.clear();

  const center = worldMap.getCenter();
  const tiles = tilesForView(center.lng, center.lat, worldMap.getZoom());
  const keys = tiles.map((tile) => tileRequestKey(activeWorld.releaseId, tile));
  const releaseId = activeWorld.releaseId;
  visibleKeys.splice(0, visibleKeys.length, ...keys);

  let loaded = 0;
  let completed = 0;
  let dense = 0;
  let failed = 0;
  for (const key of keys) {
    if (touchCache(key)) {
      loaded += 1;
      completed += 1;
    }
  }
  updateMapSource();
  updateStatus(generation, tiles.length, completed, loaded, dense, failed);

  await Promise.all(tiles.map(async (tile, index) => {
    const key = keys[index];
    if (!key || cache.has(key)) return;

    const controller = new AbortController();
    controllers.add(controller);
    try {
      const collection = await fetchTile(releaseId, tile, controller.signal);
      if (generation !== currentGeneration) return;
      storeCache(key, collection);
      loaded += 1;
      updateMapSource();
    } catch (error) {
      if (controller.signal.aborted || generation !== currentGeneration) return;
      if (error instanceof TileRequestError && error.code === "TILE_TOO_DENSE") {
        dense += 1;
      } else {
        failed += 1;
      }
    } finally {
      controllers.delete(controller);
      if (generation === currentGeneration && !controller.signal.aborted) {
        completed += 1;
        updateStatus(generation, tiles.length, completed, loaded, dense, failed);
      }
    }
  }));
}

function showServiceError(error: unknown): void {
  serviceError = true;
  const message = error instanceof Error ? error.message : "World Service nicht erreichbar.";
  metadataElement.textContent = "Keine aktive Geografie geladen";
  setStatus(`${message} · Dienst unter 127.0.0.1:8780 prüfen`, "error");
}

worldMap.on("load", () => {
  void loadViewport();
});
worldMap.on("moveend", () => {
  if (world && !serviceError) void loadViewport();
});

void fetchWorld()
  .then((discovery) => {
    world = discovery;
    metadataElement.textContent = `Release ${discovery.releaseId.slice(0, 12)} · ${discovery.dataAsOf ?? "ohne Datenstempel"}`;
    renderAttribution(discovery.attribution, discovery.dataAsOf);
    void loadViewport();
  })
  .catch(showServiceError);

interface PreviewTestSnapshot {
  releaseId: string | null;
  generation: number;
  visibleTileKeys: string[];
  visibleFeatureIds: Array<string | number | undefined>;
  cacheKeys: string[];
  cacheSize: number;
  center: [number, number];
  zoom: number;
  requestLayers: readonly string[];
}

interface PreviewTestApi {
  snapshot: () => PreviewTestSnapshot;
  setCenter: (center: [number, number]) => void;
}

declare global {
  interface Window {
    __wocPreviewTest?: PreviewTestApi;
  }
}

if (import.meta.env.DEV) {
  window.__wocPreviewTest = {
    setCenter: (center) => {
      const generationBeforeMove = currentGeneration;
      worldMap.jumpTo({ center });
      if (currentGeneration === generationBeforeMove) void loadViewport();
    },
    snapshot: () => ({
      releaseId: world?.releaseId ?? null,
      generation: currentGeneration,
      visibleTileKeys: [...visibleKeys],
      visibleFeatureIds: visibleKeys.flatMap((key) => cache.get(key)?.features.map((feature) => feature.id) ?? []),
      cacheKeys: [...cache.keys()],
      cacheSize: cache.size,
      center: [worldMap.getCenter().lng, worldMap.getCenter().lat],
      zoom: worldMap.getZoom(),
      requestLayers: REQUEST_LAYERS,
    }),
  };
}
