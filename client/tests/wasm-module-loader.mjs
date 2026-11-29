import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import createWoc from '../src/generated/woc.mjs';

const root = new URL('../../content/public/worlds/cove/', import.meta.url);
const read = name => readFile(new URL(name, root));
const wasmBinary = await readFile(new URL('../src/generated/woc.wasm', import.meta.url));

async function init(change) {
  const manifest = JSON.parse(await read('manifest.json'));
  const world = await read('world.json');
  let definitions = await read('gameplay/characters.json');
  let state = await read('gameplay/initial-state.json');
  ({ definitions, state } = change?.(manifest, definitions, state) ?? { definitions, state });
  const runtime = await createWoc({ wasmBinary });
  const blobs = [Buffer.from(JSON.stringify(manifest)), world, definitions, state];
  const pointers = blobs.map(blob => blob.length ? runtime._malloc(blob.length) : 0);
  try {
    blobs.forEach((blob, i) => { if (blob.length) runtime.HEAPU8.set(blob, pointers[i]); });
    const code = runtime._woc_init(...blobs.flatMap((blob, i) => [pointers[i], blob.length]));
    const start = runtime._woc_output_data();
    return { code, error: new TextDecoder().decode(runtime.HEAPU8.subarray(start, start + runtime._woc_output_size())) };
  } finally { pointers.forEach(ptr => runtime._free(ptr)); }
}

test('WASM validates actual module bytes, not just browser verification', async () => {
  assert.equal((await init()).code, 0);
  const mismatch = await init((manifest, definitions, state) => {
    const altered = Buffer.from(definitions); altered[0] ^= 1;
    return { definitions: altered, state };
  });
  assert.notEqual(mismatch.code, 0);
  assert.match(mismatch.error, /WORLD_PACKAGE_HASH_MISMATCH/);
  const missing = await init((manifest, definitions) => ({ definitions, state: Buffer.alloc(0) }));
  assert.notEqual(missing.code, 0);
  assert.match(missing.error, /MISSING_MODULE/);
  const reference = await init((manifest, definitions, state) => {
    const data = JSON.parse(definitions); data.characters[0].homeLocationId = 'missing';
    const altered = Buffer.from(JSON.stringify(data));
    const descriptor = manifest.modules.find(module => module.role === 'characters');
    descriptor.bytes = altered.length;
    descriptor.sha256 = createHash('sha256').update(altered).digest('hex');
    return { definitions: altered, state };
  });
  assert.notEqual(reference.code, 0);
  assert.match(reference.error, /homeLocationId/);
});
