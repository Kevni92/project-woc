export const MIN_ZOOM = 10;
export const MAX_ZOOM = 18;
export const TILE_CACHE_LIMIT = 32;
export const REQUEST_LAYERS = ["building", "road", "path", "water"] as const;

export interface TileCoordinate {
  z: number;
  x: number;
  y: number;
}

export function readLruCache<T>(cache: Map<string, T>, key: string): T | undefined {
  if (!cache.has(key)) return undefined;
  const value = cache.get(key);
  cache.delete(key);
  if (value !== undefined) cache.set(key, value);
  return value;
}

export function writeLruCache<T>(cache: Map<string, T>, key: string, value: T, limit = TILE_CACHE_LIMIT): void {
  if (!Number.isSafeInteger(limit) || limit < 1) throw new RangeError("LRU-Limit muss eine positive ganze Zahl sein.");
  cache.delete(key);
  cache.set(key, value);
  while (cache.size > limit) {
    const oldestKey = cache.keys().next().value;
    if (oldestKey === undefined) break;
    cache.delete(oldestKey);
  }
}

const MAX_MERCATOR_LATITUDE = 85.0511287798066;

export function clampTileZoom(zoom: number): number {
  if (!Number.isFinite(zoom)) {
    throw new RangeError("Zoom muss eine endliche Zahl sein.");
  }
  return Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, Math.floor(zoom)));
}

function wrapTileX(x: number, count: number): number {
  return ((x % count) + count) % count;
}

export function tileAt(longitude: number, latitude: number, zoom: number): TileCoordinate {
  if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
    throw new RangeError("Längen- und Breitengrad müssen endliche Zahlen sein.");
  }

  const z = clampTileZoom(zoom);
  const count = 2 ** z;
  const wrappedLongitude = ((longitude + 180) % 360 + 360) % 360 - 180;
  const boundedLatitude = Math.max(-MAX_MERCATOR_LATITUDE, Math.min(MAX_MERCATOR_LATITUDE, latitude));
  const latitudeRadians = (boundedLatitude * Math.PI) / 180;
  const x = Math.floor(((wrappedLongitude + 180) / 360) * count);
  const y = Math.floor(
    ((1 - Math.asinh(Math.tan(latitudeRadians)) / Math.PI) / 2) * count,
  );

  return {
    z,
    x: wrapTileX(x, count),
    y: Math.max(0, Math.min(count - 1, y)),
  };
}

export function tilesForView(longitude: number, latitude: number, zoom: number): TileCoordinate[] {
  const center = tileAt(longitude, latitude, zoom);
  const count = 2 ** center.z;
  const tiles = [center];

  for (let offsetY = -1; offsetY <= 1; offsetY += 1) {
    for (let offsetX = -1; offsetX <= 1; offsetX += 1) {
      if (offsetX === 0 && offsetY === 0) continue;
      const y = center.y + offsetY;
      if (y < 0 || y >= count) continue;
      tiles.push({ z: center.z, x: wrapTileX(center.x + offsetX, count), y });
    }
  }

  return tiles;
}

export function tileRequestKey(releaseId: string, tile: TileCoordinate): string {
  return `${releaseId}/${tile.z}/${tile.x}/${tile.y}/${REQUEST_LAYERS.join(",")}`;
}
