import { expect, test, type Page, type Route } from "@playwright/test";
import type { Feature, FeatureCollection, Geometry } from "geojson";

const RELEASE_ID = "a".repeat(64);
const ATTRIBUTION = {
  text: "© OpenStreetMap contributors",
  url: "https://www.openstreetmap.org/copyright",
};

interface FixtureOptions {
  dense?: boolean;
  mixedFailures?: boolean;
  delayFirstRequests?: boolean;
  unavailableFirstRequest?: boolean;
}

interface PreviewSnapshot {
  releaseId: string | null;
  generation: number;
  visibleTileKeys: string[];
  visibleFeatureIds: Array<string | number | undefined>;
  cacheKeys: string[];
  cacheSize: number;
  center: [number, number];
  zoom: number;
  requestLayers: string[];
}

interface FixtureControls {
  requests: string[];
  releaseNewRequests: () => void;
}

declare global {
  interface Window {
    __wocPreviewTest?: {
      snapshot: () => PreviewSnapshot;
      setCenter: (center: [number, number]) => void;
    };
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function tileKey(url: URL): string {
  return `${url.pathname}/${url.searchParams.get("layers") ?? ""}`;
}

function fixtureCollection(url: URL): FeatureCollection {
  const [z, x, y] = url.pathname.split("/").slice(-3);
  const prefix = `${z}/${x}/${y}`;
  const center: [number, number] = [8.2711, 49.999];
  const delta = 0.00035;
  const geometries: Record<string, Geometry> = {
    building: {
      type: "Polygon",
      coordinates: [[
        [center[0] - delta, center[1] - delta],
        [center[0] + delta, center[1] - delta],
        [center[0] + delta, center[1] + delta],
        [center[0] - delta, center[1] + delta],
        [center[0] - delta, center[1] - delta],
      ]],
    },
    road: {
      type: "LineString",
      coordinates: [[center[0] - delta * 4, center[1]], [center[0] + delta * 4, center[1]]],
    },
    path: {
      type: "LineString",
      coordinates: [[center[0], center[1] - delta * 4], [center[0], center[1] + delta * 4]],
    },
    water: {
      type: "Polygon",
      coordinates: [[
        [center[0] - delta * 2, center[1] - delta * 2],
        [center[0] - delta, center[1] - delta * 2],
        [center[0] - delta, center[1] + delta * 2],
        [center[0] - delta * 2, center[1] + delta * 2],
        [center[0] - delta * 2, center[1] - delta * 2],
      ]],
    },
  };
  const features = Object.entries(geometries).map(([layer, geometry]): Feature => ({
    type: "Feature",
    id: `${prefix}/${layer}`,
    properties: { layer, name: `fixture ${layer}` },
    geometry,
  }));
  return { type: "FeatureCollection", features };
}

async function installWorldServiceFixture(page: Page, options: FixtureOptions = {}): Promise<FixtureControls> {
  const requests: string[] = [];
  const seenRequests = new Map<string, number>();
  let delayNewRequests = Boolean(options.delayFirstRequests);

  await page.route("**/v1/world", async (route: Route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      headers: { "Cache-Control": "no-store" },
      body: JSON.stringify({ releaseId: RELEASE_ID, dataAsOf: "2026-11-29T21:21:19Z", attribution: [ATTRIBUTION] }),
    });
  });

  await page.route(/\/v1\/world\/[0-9a-f]{64}\/tiles\//, async (route: Route) => {
    const url = new URL(route.request().url());
    const key = tileKey(url);
    requests.push(key);
    const requestNumber = (seenRequests.get(key) ?? 0) + 1;
    seenRequests.set(key, requestNumber);

    if (delayNewRequests && requestNumber === 1) {
      await sleep(1800);
    }
    if (options.unavailableFirstRequest && requestNumber === 1 && url.pathname.endsWith("/15/17136/11113")) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "WORLD_UNAVAILABLE" } }),
      });
      return;
    }
    if (options.mixedFailures && url.pathname.endsWith("/15/17136/11113")) {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "WORLD_UNAVAILABLE" } }),
      });
      return;
    }
    if (options.mixedFailures && url.pathname.endsWith("/15/17135/11112")) {
      await route.fulfill({
        status: 422,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "TILE_TOO_DENSE" } }),
      });
      return;
    }
    if (options.dense) {
      await route.fulfill({
        status: 422,
        contentType: "application/json",
        body: JSON.stringify({ error: { code: "TILE_TOO_DENSE" } }),
      }).catch(() => undefined);
      return;
    }

    await route.fulfill({
      status: 200,
      contentType: "application/geo+json",
      headers: { "Cache-Control": "public, max-age=31536000, immutable" },
      body: JSON.stringify(fixtureCollection(url)),
    }).catch(() => undefined);
  });

  return { requests, releaseNewRequests: () => { delayNewRequests = false; } };
}

async function snapshot(page: Page): Promise<PreviewSnapshot> {
  return page.evaluate(() => {
    if (!window.__wocPreviewTest) throw new Error("Vorschau-Teststatus ist nicht verfügbar.");
    return window.__wocPreviewTest.snapshot();
  });
}

test("XYZ-Berechnung deckt Zentrum, Weltumbruch, Y-Grenzen, Zoom und Cache-Key ab", async ({ page }) => {
  await installWorldServiceFixture(page);
  await page.goto("/");
  await page.waitForFunction(() => Boolean(window.__wocPreviewTest));

  const values = await page.evaluate(async () => {
    const { tileAt, tilesForView, tileRequestKey, readLruCache, writeLruCache } = await import("/src/tiles.ts");
    const cache = new Map<string, number>();
    for (let index = 0; index < 40; index += 1) writeLruCache(cache, `tile-${index}`, index);
    const recentlyUsed = readLruCache(cache, "tile-8");
    writeLruCache(cache, "tile-40", 40);
    return {
      mainz: tileAt(8.2711, 49.999, 15),
      wrappedTiles: tilesForView(179.99, 0, 10),
      northTiles: tilesForView(0, 90, 10),
      southTiles: tilesForView(0, -90, 10),
      lowZoom: tileAt(0, 0, 1).z,
      highZoom: tileAt(0, 0, 99).z,
      fractionalZoom: tileAt(0, 0, 12.9).z,
      key: tileRequestKey("release-1", { z: 12, x: 345, y: 678 }),
      cacheSize: cache.size,
      retainedRecentEntry: cache.has("tile-8") && recentlyUsed === 8,
      evictedLeastRecentEntry: !cache.has("tile-9"),
      newestCacheKey: [...cache.keys()].at(-1),
    };
  });

  expect(values.mainz).toEqual({ z: 15, x: 17136, y: 11113 });
  expect(values.wrappedTiles.some((tile) => tile.x === 0)).toBe(true);
  expect(values.northTiles.every((tile) => tile.y >= 0 && tile.y < 2 ** tile.z)).toBe(true);
  expect(values.northTiles).toHaveLength(6);
  expect(values.southTiles.every((tile) => tile.y >= 0 && tile.y < 2 ** tile.z)).toBe(true);
  expect(values.southTiles).toHaveLength(6);
  expect(values.lowZoom).toBe(10);
  expect(values.highZoom).toBe(18);
  expect(values.fractionalZoom).toBe(12);
  expect(values.key).toBe("release-1/12/345/678/building,road,path,water");
  expect(values.cacheSize).toBe(32);
  expect(values.retainedRecentEntry).toBe(true);
  expect(values.evictedLeastRecentEntry).toBe(true);
  expect(values.newestCacheKey).toBe("tile-40");
});

test("Pan und Zoom fordern neue XYZ-Kacheln an und zeigen die Quellenangabe", async ({ page }) => {
  const { requests } = await installWorldServiceFixture(page);
  const origins = new Set<string>();
  page.on("request", (request) => origins.add(new URL(request.url()).origin));
  await page.goto("/");
  await expect(page.getByRole("link", { name: ATTRIBUTION.text })).toBeVisible();
  await expect(page.getByTestId("load-status")).toContainText("9 Kacheln geladen");
  expect(requests).toHaveLength(9);

  const mapBox = await page.locator("#map").boundingBox();
  expect(mapBox).not.toBeNull();
  const x = mapBox!.x + mapBox!.width * 0.55;
  const y = mapBox!.y + mapBox!.height * 0.56;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x - mapBox!.width * 0.48, y - 80, { steps: 8 });
  await page.mouse.up();
  await expect.poll(() => requests.length).toBeGreaterThan(9);
  await expect.poll(async () => (await snapshot(page)).generation).toBeGreaterThan(1);
  const afterPanCount = requests.length;
  const panZoom = await snapshot(page);
  expect(panZoom.center).not.toEqual([8.2711, 49.999]);

  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect.poll(async () => (await snapshot(page)).zoom).toBeGreaterThan(panZoom.zoom + 0.5);
  await expect.poll(() => requests.length).toBeGreaterThan(afterPanCount);
  expect(new Set(requests).size).toBeGreaterThan(9);
  expect([...origins]).toEqual(["http://127.0.0.1:5173"]);
});

test("TILE_TOO_DENSE fordert zum Hineinzoomen auf", async ({ page }) => {
  await installWorldServiceFixture(page, { dense: true });
  await page.goto("/?lon=8.2711&lat=49.999&zoom=10");
  await expect(page.getByTestId("load-status")).toContainText("zu dicht – bitte hineinzoomen");
});

test("gleichzeitige Dichte- und Dienstfehler werden gemeinsam gemeldet", async ({ page }) => {
  await installWorldServiceFixture(page, { mixedFailures: true });
  await page.goto("/");
  await expect(page.getByTestId("load-status")).toContainText("1 zu dicht (hineinzoomen) · 1 Fehler (Karte bewegen)");
});

test("andere Kachelfehler werden nach einer Kartenbewegung erneut angefragt", async ({ page }) => {
  const { requests } = await installWorldServiceFixture(page, { unavailableFirstRequest: true });
  await page.goto("/");
  await expect(page.getByTestId("load-status")).toContainText("Abruffehler");
  const failedTile = "/v1/world/" + RELEASE_ID + "/tiles/15/17136/11113/building,road,path,water";
  expect(requests.filter((key) => key === failedTile)).toHaveLength(1);

  const firstGeneration = (await snapshot(page)).generation;
  const mapBox = await page.locator("#map").boundingBox();
  expect(mapBox).not.toBeNull();
  const x = mapBox!.x + mapBox!.width * 0.55;
  const y = mapBox!.y + mapBox!.height * 0.55;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 80, y + 30, { steps: 5 });
  await page.mouse.up();
  await expect.poll(async () => (await snapshot(page)).generation).toBeGreaterThan(firstGeneration);
  await expect(page.getByTestId("load-status")).toContainText("9 Kacheln geladen");
  expect(requests.filter((key) => key === failedTile)).toHaveLength(2);
});

test("abgebrochene verspätete Antworten verändern den aktuellen Ausschnitt nicht", async ({ page }) => {
  const { requests, releaseNewRequests } = await installWorldServiceFixture(page, { delayFirstRequests: true });
  await page.goto("/");
  await expect.poll(() => requests.length).toBe(9);
  releaseNewRequests();
  await page.evaluate(() => window.__wocPreviewTest?.setCenter([8.5, 50.0]));

  await expect.poll(async () => (await snapshot(page)).generation).toBeGreaterThan(1);
  await expect(page.getByTestId("load-status")).toContainText("Kacheln geladen");
  await sleep(1900);
  const state = await snapshot(page);
  const visibleCoordinates = new Set(state.visibleTileKeys.map((key) => key.split("/").slice(1, 4).join("/")));
  for (const featureId of state.visibleFeatureIds) {
    expect(visibleCoordinates.has(String(featureId).split("/").slice(0, 3).join("/"))).toBe(true);
  }
  expect(state.cacheSize).toBeLessThanOrEqual(32);
  expect(state.cacheKeys.every((key) => state.visibleTileKeys.includes(key))).toBe(true);
  expect(requests.length).toBeGreaterThan(9);
});
