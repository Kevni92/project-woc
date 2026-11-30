import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import type { Frame, Mode } from './contract-harness';
import { startServer } from './native-host';

import { compareTranscript, startHarness } from './contract-runner';

const modes: Mode[] = ['wasm', 'ws'];
function fixture(name: string): Frame[] {
  return JSON.parse(readFileSync(new URL('../../protocol/fixtures/' + name + '.json', import.meta.url), 'utf8'));
}

for (const mode of modes) {
  test(mode + ' matches the native CLI contract fixture', async ({ page }) => {
    const server = mode === 'ws' ? await startServer(true) : null;
    try {
      await startHarness(page, mode, server?.url ?? '');
      const received = await compareTranscript(page, fixture('dual-runtime'), 'breakwater', server ? (frame => {
        if (frame.op === 'tick') server.tick();
        else server.elapse(frame.microseconds);
      }) : undefined);

      const request = (id: string) => received.find(({ message }) => message.requestId === id)?.message;
      expect(request('incompatible')).toMatchObject({ type: 'Error', payload: { code: 'UNSUPPORTED_VERSION' } });
      const welcome = request('hello-a');
      expect(welcome).toMatchObject({ protocolVersion: 5, payload: { gameplayHash: expect.stringMatching(/^[0-9a-f]{64}$/) } });
      if (welcome?.type !== 'Welcome') throw new Error('Missing v5 Welcome');
      expect(welcome.payload.capabilities).toContain('CharacterRoutines');
      const v4Rejection = await page.evaluate(async () => {
        const modulePath = '/tests/contract-harness.ts';
        const harness: typeof import('./contract-harness') = await import(modulePath);
        return harness.probeUnsupportedVersion(4);
      });
      expect(v4Rejection).toMatchObject({ protocolVersion: 4, type: 'Error',
        requestId: 'old-version', payload: { code: 'UNSUPPORTED_VERSION' } });
      const initial = received.find(({ connection, message }) => connection === 1 && message.type === 'Snapshot' && !message.requestId);
      if (initial?.message.type !== 'Snapshot') throw new Error('Missing initial snapshot');
      expect(initial.message.payload.characters.find(row => row.id === 'resident-ada'))
        .toMatchObject({ activity: 'Idle', tier: 'Resident' });
      expect(initial.message.payload.characters.find(row => row.id === 'ambient-01'))
        .toMatchObject({ activity: 'Idle', tier: 'Ambient' });
      expect(initial.message.payload.characters.every(row => !Object.hasOwn(row, 'attributes')
        && !Object.hasOwn(row, 'job') && !Object.hasOwn(row, 'bankBalance')
        && !Object.hasOwn(row, 'relationshipIds'))).toBe(true);
      for (const [id, code] of [
        ['ambient', 'NOT_ELIGIBLE'],
        ['contended', 'CHARACTER_BUSY'],
        ['unauthorized', 'NOT_CONTROLLER'],
        ['failed-switch', 'CHARACTER_BUSY'],
        ['reroute', 'ALREADY_TRAVELING'],
      ]) {
        expect(request(id)).toMatchObject({ type: 'CommandResult', payload: { accepted: false, code } });
      }
      expect(request('retained')).toMatchObject({ payload: { controlled: { id: 'resident-ben', cash: 200 } } });
      expect(request('retained')).toMatchObject({ payload: { controlled: {
        bankBalance: 0, homeLocationId: 'apartments', job: { workLocationId: 'workshop', startMinute: 600, endMinute: 1080 },
        sleep: { startMinute: 1320, endMinute: 360 }, attributes: { strength: 50, endurance: 50, focus: 50, intelligence: 50 },
        relationshipIds: [],
      } } });
      expect(request('hello-c')).toMatchObject({ payload: { sessionId: 'session-3' } });
      expect(request('hello-d')).toMatchObject({ payload: { sessionId: 'session-4' } });
      expect(request('preview-a')).toMatchObject({
        type: 'RoutePreviewResult', payload: { positionRevision: 0, route: { durationMs: 219267, distanceMm: 243629 } },
      });
      expect(request('private-preview')).toMatchObject({ payload: { accepted: false, code: 'NOT_CONTROLLER' } });
      expect(request('unknown-place')).toMatchObject({ payload: { accepted: false, code: 'LOCATION_NOT_FOUND' } });
      expect(request('final-b')).toMatchObject({ payload: {
        controlled: { travel: { locationId: 'workshop', progressMm: 133333, remainingMs: 99267 } },
      } });
      expect(request('final-c')).toMatchObject({ payload: { controlled: { travel: null, locationId: 'market' } } });
      expect(request('final-d')).toMatchObject({ payload: { controlled: { locationId: null,
        travel: { locationId: 'cafe', progressMm: 23000, remainingMs: 226467 } } } });

      for (const [id, character, cash, tick] of [
        ['final-b', 'resident-ada', 100, 2],
        ['final-c', 'resident-ben', 200, 2],
        ['final-d', 'resident-ada', 100, 4],
      ] as const) {
        const message = request(id);
        const simSeconds = tick === 2 ? 120 : 240;
        expect(message).toMatchObject({
          type: 'Snapshot', worldTick: tick * 600,
          payload: { gameMinutes: 480 + simSeconds / 60, simulationTimeMs: simSeconds * 1000,
            timeFactor: 1, controlled: { id: character, cash } },
        });
        const details = message?.type === 'Snapshot' ? message.payload.controlled : null;
        expect(details).toMatchObject({
          bankBalance: 0, homeLocationId: 'apartments',
          job: character === 'resident-ada'
            ? { workLocationId: 'cafe', startMinute: 480, endMinute: 960 }
            : { workLocationId: 'workshop', startMinute: 600, endMinute: 1080 },
          sleep: { startMinute: 1320, endMinute: 360 },
          attributes: { strength: 50, endurance: 50, focus: 50, intelligence: 50 }, relationshipIds: [],
        });
        if (message?.type !== 'Snapshot') throw new Error('Missing final snapshot');
        const summary = message.payload.characters.find(row => row.id === character);
        expect(summary?.tier).toBe('Resident');
        expect(summary?.activity).toMatch(/^(Idle|Traveling|Working|Sleeping)$/);
        if (id === 'final-c') expect(summary?.position).toEqual({ x: 89, z: -28 });
        if (id === 'final-d') expect(summary?.travel?.route.points[0]).toEqual({ x: 26, z: 225 });
        expect(message.payload.characters.every(row => !Object.hasOwn(row, 'cash'))).toBe(true);
      }
    } finally {
      await server?.stop();
    }
  });

  test(mode + ' loads Cove with the same native CLI transcript', async ({ page }) => {
    const server = mode === 'ws' ? await startServer(true, 'cove') : null;
    try {
      await startHarness(page, mode, server?.url ?? '', 'cove');
      const received = await compareTranscript(page, fixture('cove-runtime'), 'cove', server ? (frame => {
        if (frame.op === 'tick') server.tick();
        else server.elapse(frame.microseconds);
      }) : undefined);
      const request = (id: string) => received.find(({ message }) => message.requestId === id)?.message;
      expect(request('hello-a')).toMatchObject({ payload: { worldId: 'cove', worldRevision: 1 } });
      expect(request('contended')).toMatchObject({ payload: { accepted: false, code: 'CHARACTER_BUSY' } });
      expect(request('preview-a')).toMatchObject({ payload: { route: { distanceMm: 68000, durationMs: 61200 } } });
      const finalA = request('final-a');
      expect(finalA).toMatchObject({ worldTick: 1200,
        payload: { controlled: { locationId: 'shore-lookout', travel: null } } });
      if (finalA?.type !== 'Snapshot') throw new Error('Missing final Cove snapshot');
      expect(finalA.payload.characters.find(row => row.id === 'resident-ada')).toMatchObject({
        position: { x: 32, z: 65 }, eligible: true, name: 'Ada', occupied: true, status: 'AtLocation', travel: null,
        tier: 'Resident', activity: 'Idle',
      });
      expect(request('final-b')).toMatchObject({ payload: { controlled: { id: 'resident-ben', cash: 200 } } });
    } finally {
      await server?.stop();
    }
  });

  test(mode + ' recovers a dropped delta over the real transport', async ({ page }) => {
    const server = mode === 'ws' ? await startServer(true) : null;
    try {
      await startHarness(page, mode, server?.url ?? '');
      await page.evaluate(async () => {
        const modulePath = '/tests/contract-harness.ts';
        const harness: typeof import('./contract-harness') = await import(modulePath);
        await harness.simulateGap();
      });
      if (server) {
        server.elapse(60_000_000);
      } else {
        await page.evaluate(async () => {
          const modulePath = '/tests/contract-harness.ts';
          const harness: typeof import('./contract-harness') = await import(modulePath);
          await harness.apply({ op: 'elapse', microseconds: 60_000_000 });
        });
      }
      await expect.poll(() => page.evaluate(async () => {
        const modulePath = '/tests/contract-harness.ts';
        const harness: typeof import('./contract-harness') = await import(modulePath);
        return harness.recovery();
      })).toMatchObject({
        snapshotRequests: 1,
        state: {
          status: 'connected', synchronizing: false,
          view: { revision: 602, worldTick: 600, controlled: {
            id: 'resident-ada', cash: 100, travel: { locationId: 'workshop', progressMm: 66666, remainingMs: 159267 },
          } },
        },
      });
    } finally {
      await server?.stop();
    }
  });

  test(mode + ' runs the same built debug UI with a running clock', async ({ page }) => {
    const server = mode === 'ws' ? await startServer(false) : null;
    const errors: string[] = [];
    page.on('pageerror', error => errors.push(error.message));
    try {
      const query = new URLSearchParams({ transport: mode, view: 'debug' });
      if (server) query.set('ws', server.url);
      await page.goto('/?' + query);
      await expect(page.getByRole('heading', { name: 'Simulations-Debugger' })).toBeVisible();

      const left = page.getByRole('region', { name: 'Client A' });
      const right = page.getByRole('region', { name: 'Client B' });
      const adaLeft = left.getByRole('listitem').filter({ hasText: 'Ada' });
      const adaRight = right.getByRole('listitem').filter({ hasText: 'Ada' });
      const benRight = right.getByRole('listitem').filter({ hasText: 'Ben' });
      await left.getByRole('button', { name: 'Verbinden' }).click();
      await right.getByRole('button', { name: 'Verbinden' }).click();
      await expect(left.getByText('Verbunden · session-1')).toBeVisible();
      await expect(right.getByText('Verbunden · session-2')).toBeVisible();
      expect(page.workers().some(worker => worker.url().includes('wasm.worker'))).toBe(mode === 'wasm');

      const clockControls = left.getByRole('group', { name: 'Simulationszeit steuern' });
      await clockControls.getByRole('button', { name: '10×' }).click();
      await expect(clockControls.getByRole('button', { name: '10×' })).toHaveAttribute('aria-pressed', 'true');
      await clockControls.getByRole('button', { name: 'Pause' }).click();
      await expect(clockControls.getByRole('button', { name: 'Pause' })).toHaveAttribute('aria-pressed', 'true');
      const displayedTick = left.locator('.world div').filter({ hasText: 'Tick' }).locator('dd');
      const pausedTick = await displayedTick.textContent();
      await page.waitForTimeout(1200);
      await expect(displayedTick).toHaveText(pausedTick ?? '');
      await clockControls.getByRole('button', { name: '1×' }).click();
      await expect(clockControls.getByRole('button', { name: '1×' })).toHaveAttribute('aria-pressed', 'true');

      await adaLeft.getByRole('button', { name: 'Übernehmen' }).click();
      await expect(adaRight.getByText('Belegt')).toBeVisible();
      await expect(adaLeft.getByText(/Konto · 0/)).toBeVisible();
      await expect(adaLeft.getByText(/Wohnort · Uferhöfe/)).toBeVisible();
      await expect(adaLeft.getByText(/Arbeitsort · Café Tide/)).toBeVisible();
      await expect(adaLeft.getByText(/Arbeitszeit · 08:00–16:00/)).toBeVisible();
      await expect(adaLeft.getByText(/Schlafzeit · 22:00–06:00/)).toBeVisible();
      await expect(adaRight.getByText(/Konto ·/)).toHaveCount(0);
      await adaRight.getByRole('button', { name: 'Übernehmen' }).click();
      await expect(right.getByRole('alert')).toContainText('CHARACTER_BUSY');
      await benRight.getByRole('button', { name: 'Übernehmen' }).click();
      await expect(benRight.getByText('Bargeld · 200')).toBeVisible();
      await expect(benRight.getByText(/Konto · 0/)).toBeVisible();
      await expect(benRight.getByText(/Arbeitsort · Kranwerkstatt/)).toBeVisible();
      await expect(benRight.getByText(/Arbeitszeit · 10:00–18:00/)).toBeVisible();
      await expect(benRight.getByText(/Attribute · Kraft 50 · Ausdauer 50/)).toBeVisible();
      // A takeover preserves an already started NPC trip; finish it before issuing a manual trip.
      await clockControls.getByRole('button', { name: '60×' }).click();
      await expect(adaLeft.getByRole('button', { name: 'Zu Fuß zu Möwenpark' })).toBeEnabled();
      await clockControls.getByRole('button', { name: '1×' }).click();
      await adaLeft.getByRole('button', { name: 'Zu Fuß zu Möwenpark' }).click();
      await expect(adaLeft.getByText('Bargeld · 100')).toBeVisible();
      await expect(adaRight.getByText('0 m / 0 m')).toHaveCount(0);
      await expect(adaRight.getByText('Bargeld')).toHaveCount(0);
      await expect(left.getByRole('listitem').filter({ hasText: 'Passant' }).getByRole('button')).toHaveCount(0);
      await expect(left.getByText(/Tag 1, \d{2}:\d{2}/)).toBeVisible();

      await adaLeft.getByRole('button', { name: 'Freigeben' }).click();
      await expect(adaRight.getByText('Frei')).toBeVisible();
      await adaRight.getByRole('button', { name: 'Übernehmen' }).click();
      await expect(adaRight.getByText('Bargeld · 100')).toBeVisible();
      await expect(adaRight.getByText(/Unterwegs · overlook/)).toBeVisible();
      await right.getByRole('button', { name: 'Trennen' }).click();
      await expect(adaLeft.getByText('Frei')).toBeVisible();
      await right.getByRole('button', { name: 'Verbinden' }).click();
      await expect(right.getByText('Verbunden · session-3')).toBeVisible();
      await adaRight.getByRole('button', { name: 'Übernehmen' }).click();
      await expect(adaRight.getByText('Bargeld · 100')).toBeVisible();
      await right.getByRole('button', { name: 'Snapshot anfordern' }).click();
      await expect(right.getByRole('button', { name: 'Snapshot anfordern' })).toBeEnabled();

      if (server) {
        await server.stop();
        await expect(left.getByRole('alert')).toContainText('WEBSOCKET_');
        await expect(right.getByRole('alert')).toContainText('WEBSOCKET_');
      }
      expect(errors).toEqual([]);
    } finally {
      await server?.stop();
    }
  });
}

test('wasm shows startup errors and can retry with a fresh worker', async ({ page }) => {
  const wasmAsset = '**/*.wasm';
  await page.route(wasmAsset, route => route.abort());
  await page.goto('/?view=debug');
  const panel = page.getByRole('region', { name: 'Client A' });
  await panel.getByRole('button', { name: 'Verbinden' }).click();
  await expect(panel.getByRole('alert')).toContainText('WORKER_FAILED');
  await page.unroute(wasmAsset);
  await panel.getByRole('button', { name: 'Verbinden' }).click();
  await expect(panel.getByText('Verbunden · session-1')).toBeVisible();
  await expect(panel.getByRole('alert')).toHaveCount(0);
});
