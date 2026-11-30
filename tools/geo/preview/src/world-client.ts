import type { FeatureCollection } from "geojson";
import { REQUEST_LAYERS, type TileCoordinate } from "./tiles";

export interface Attribution {
  text: string;
  url: string;
}

export interface WorldDiscovery {
  releaseId: string;
  dataAsOf: string | null;
  attribution: Attribution[];
}

export class TileRequestError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "TileRequestError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export async function fetchWorld(signal?: AbortSignal): Promise<WorldDiscovery> {
  const response = await fetch("/v1/world", { signal, headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`Discovery fehlgeschlagen (HTTP ${response.status}).`);
  const payload: unknown = await response.json();
  if (
    !isRecord(payload) ||
    typeof payload.releaseId !== "string" ||
    !/^[0-9a-f]{64}$/.test(payload.releaseId) ||
    !(payload.dataAsOf === null || typeof payload.dataAsOf === "string") ||
    !Array.isArray(payload.attribution)
  ) {
    throw new Error("World Service lieferte ungültige Discovery-Metadaten.");
  }

  const attribution = payload.attribution.map((entry): Attribution => {
    if (!isRecord(entry) || typeof entry.text !== "string" || typeof entry.url !== "string") {
      throw new Error("World Service lieferte ungültige Quellenangaben.");
    }
    return { text: entry.text, url: entry.url };
  });

  return {
    releaseId: payload.releaseId,
    dataAsOf: payload.dataAsOf,
    attribution,
  };
}

export async function fetchTile(
  releaseId: string,
  tile: TileCoordinate,
  signal: AbortSignal,
): Promise<FeatureCollection> {
  const layers = REQUEST_LAYERS.join(",");
  const path = `/v1/world/${releaseId}/tiles/${tile.z}/${tile.x}/${tile.y}?layers=${layers}`;
  const response = await fetch(path, {
    signal,
    headers: { Accept: "application/geo+json, application/json" },
  });

  if (!response.ok) {
    let code = "WORLD_UNAVAILABLE";
    try {
      const body: unknown = await response.json();
      if (isRecord(body) && isRecord(body.error) && typeof body.error.code === "string") {
        code = body.error.code;
      }
    } catch {
      // Keep the HTTP error useful even if the response body is not JSON.
    }
    throw new TileRequestError(`Kachelabruf fehlgeschlagen (HTTP ${response.status}, ${code}).`, code, response.status);
  }

  const payload: unknown = await response.json();
  if (!isRecord(payload) || payload.type !== "FeatureCollection" || !Array.isArray(payload.features)) {
    throw new Error("World Service lieferte keine GeoJSON-FeatureCollection.");
  }
  return payload as unknown as FeatureCollection;
}
