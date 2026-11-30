import Ajv from 'ajv';
import packageSchema from '../../../content/world-package-v1.schema.json';
import provenanceSchema from '../../../content/world-provenance-v1.schema.json';
import charactersSchema from '../../../content/characters-v1.schema.json';
import initialStateSchema from '../../../content/initial-state-v1.schema.json';
import { parseCity, type Bounds, type City } from '../render/city-data';
import { parseTheme, parseVisuals, type MapTheme, type MapVisuals } from '../render/visual-data';

const roles = ['world', 'visual', 'theme', 'provenance'] as const;
const manifestLimit = 65_536;

export interface WorldIdentity {
  readonly worldId: string;
  readonly worldSchemaVersion: number;
  readonly worldRevision: number;
  readonly semanticHash: string;
  readonly gameplayHash?: string;
}

export interface LoadedWorldIdentity extends WorldIdentity {
  readonly gameplayHash: string;
}

interface Manifest extends WorldIdentity {
  readonly displayName: string;
  readonly bounds: Bounds;
  readonly visualRevision: number;
  readonly modules?: readonly { role: string; schemaVersion: number; capability: string; path: string; bytes: number; sha256: string }[];
  readonly files: Readonly<Record<typeof roles[number], { path: string; bytes: number; sha256: string; schemaVersion?: number }>>;
}

export interface WorldInit {
  readonly manifest: Uint8Array<ArrayBuffer>;
  readonly world: Uint8Array<ArrayBuffer>;
  readonly characters?: Uint8Array<ArrayBuffer>;
  readonly initialState?: Uint8Array<ArrayBuffer>;
}

export interface WorldPackage {
  readonly identity: LoadedWorldIdentity;
  readonly city: City;
  readonly visuals: MapVisuals;
  readonly theme: MapTheme;
  readonly osmAttribution?: boolean;
  readonly init: WorldInit;
}

const ajv = new Ajv();
const matchesManifest = ajv.compile<Manifest>(packageSchema);
const matchesProvenance = ajv.compile<{ method: string }>(provenanceSchema);
const matchesCharacters = ajv.compile(charactersSchema);
const matchesInitial = ajv.compile(initialStateSchema);
const utf8 = new TextDecoder('utf-8', { fatal: true });

export function worldPackageUrl(query: URLSearchParams, appBase: URL): URL {
  const slug = query.get('world') ?? 'breakwater';
  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug) || slug.length > 64) {
    throw new Error('WORLD_PACKAGE_INVALID_ID');
  }
  const base = new URL(query.get('worldBase') ?? 'worlds/', appBase);
  if (!['http:', 'https:'].includes(base.protocol) || base.search || base.hash || base.username || base.password) {
    throw new Error('WORLD_PACKAGE_INVALID_BASE');
  }
  if (!base.pathname.endsWith('/')) base.pathname += '/';
  return new URL(slug + '/', base);
}

async function readBytes(root: URL, filename: string, limit: number, fetchFile: typeof fetch, expectedSize?: number) {
  const response = await fetchFile(new URL(filename, root), {
    cache: 'no-cache', redirect: 'error', signal: AbortSignal.timeout(15000),
  });
  if (!response.ok || !response.body) throw new Error('WORLD_PACKAGE_FILE: ' + filename + ' (HTTP ' + response.status + ')');
  const bytes = new Uint8Array(limit);
  const reader = response.body.getReader();
  let size = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      if (size + value.length > limit) throw new Error('WORLD_PACKAGE_SIZE_LIMIT: ' + filename);
      bytes.set(value, size);
      size += value.length;
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  if (expectedSize !== undefined && size !== expectedSize) throw new Error('WORLD_PACKAGE_SIZE_MISMATCH: ' + filename);
  return bytes.subarray(0, size);
}

function decode(bytes: Uint8Array, filename: string): unknown {
  try {
    return JSON.parse(utf8.decode(bytes));
  } catch {
    throw new Error('WORLD_PACKAGE_JSON: ' + filename);
  }
}

async function sha256(bytes: Uint8Array<ArrayBuffer>): Promise<string> {
  if (!globalThis.crypto?.subtle) throw new Error('WORLD_PACKAGE_CRYPTO_UNAVAILABLE');
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
}

// Descriptors must already have been verified against the actual module bytes.
export async function gameplayHash(verifiedModules: readonly { role: string; sha256: string }[]): Promise<string> {
  const sorted = [...verifiedModules].sort((a, b) => a.role < b.role ? -1 : a.role > b.role ? 1 : 0);
  return sha256(new TextEncoder().encode(sorted.map(module => `${module.role}:${module.sha256}\n`).join('')));
}

export async function loadWorldPackage(root: URL, fetchFile: typeof fetch = fetch): Promise<WorldPackage> {
  const manifestBytes = await readBytes(root, 'manifest.json', manifestLimit, fetchFile);
  const manifest = decode(manifestBytes, 'manifest.json');
  if (!matchesManifest(manifest)) {
    throw new Error('WORLD_PACKAGE_SCHEMA: manifest.json: ' + ajv.errorsText(matchesManifest.errors));
  }
  const modules = new Map<string, NonNullable<Manifest['modules']>[number]>();
  for (const module of manifest.modules ?? []) {
    if (!['characters', 'initial-state'].includes(module.role) || module.schemaVersion !== 1
      || module.capability !== 'character-routines' || module.path !== `gameplay/${module.role}.json`) {
      throw new Error('WORLD_PACKAGE_UNSUPPORTED_MODULE: ' + module.role);
    }
    if (modules.has(module.role)) throw new Error('WORLD_PACKAGE_DUPLICATE_MODULE: ' + module.role);
    modules.set(module.role, module);
  }
  if (modules.size && modules.size !== 2) throw new Error('WORLD_PACKAGE_MISSING_MODULE');
  const schemaVersions = [manifest.worldSchemaVersion, manifest.worldSchemaVersion - 1, 1, 1];
  for (const [index, role] of roles.entries()) {
    const descriptor = manifest.files[role];
    const version = descriptor.schemaVersion ?? (manifest.worldSchemaVersion === 2 ? schemaVersions[index] : 0);
    if (version !== schemaVersions[index]) {
      throw new Error('WORLD_PACKAGE_SCHEMA: incompatible file version: ' + descriptor.path);
    }
  }
  if (manifest.semanticHash !== manifest.files.world.sha256) {
    throw new Error('WORLD_PACKAGE_HASH_MISMATCH: manifest semanticHash');
  }
  const { minX, minZ, maxX, maxZ } = manifest.bounds;
  if (minX >= maxX || minZ >= maxZ) throw new Error('WORLD_PACKAGE_BOUNDS: manifest.json');
  const [worldBytes, visualBytes, themeBytes, provenanceBytes] = await Promise.all(roles.map(async role => {
    const file = manifest.files[role];
    const bytes = await readBytes(root, file.path, file.bytes, fetchFile, file.bytes);
    if (await sha256(bytes) !== file.sha256) throw new Error('WORLD_PACKAGE_HASH_MISMATCH: ' + file.path);
    return bytes;
  }));
  const city = parseCity(decode(worldBytes, 'world.json'));
  if (city.id !== manifest.worldId || city.version !== manifest.worldSchemaVersion || city.name !== manifest.displayName
    || city.bounds.minX !== minX || city.bounds.minZ !== minZ || city.bounds.maxX !== maxX || city.bounds.maxZ !== maxZ) {
    throw new Error('WORLD_PACKAGE_IDENTITY_MISMATCH: world.json');
  }
  const theme = parseTheme(decode(themeBytes, 'theme.json'));
  const visuals = parseVisuals(decode(visualBytes, 'visual.json'), city, theme);
  if ((visuals.revision ?? 1) !== manifest.visualRevision) throw new Error('WORLD_PACKAGE_IDENTITY_MISMATCH: visual.json');
  const provenance = decode(provenanceBytes, 'provenance.json');
  if (!matchesProvenance(provenance)) {
    throw new Error('WORLD_PACKAGE_SCHEMA: provenance.json: ' + ajv.errorsText(matchesProvenance.errors));
  }
  const blobs = new Map<string, Uint8Array<ArrayBuffer>>();
  for (const [role, file] of modules) {
    const bytes = await readBytes(root, file.path, file.bytes, fetchFile, file.bytes);
    if (await sha256(bytes) !== file.sha256) throw new Error('WORLD_PACKAGE_HASH_MISMATCH: ' + file.path);
    blobs.set(role, bytes);
  }
  if (modules.size) validateCharacters(city, blobs.get('characters')!, blobs.get('initial-state')!);
  const { worldId, worldSchemaVersion, worldRevision, semanticHash } = manifest;
  return { identity: { worldId, worldSchemaVersion, worldRevision, semanticHash, gameplayHash: await gameplayHash([...modules.values()]) }, city, visuals, theme,
    osmAttribution: provenance.method === 'osm-pbf',
    init: { manifest: manifestBytes, world: worldBytes, characters: blobs.get('characters'), initialState: blobs.get('initial-state') } };
}

type Resident = { id: string; tier: 'Resident'; homeLocationId: string; job: null | { workLocationId: string; startMinute: number; endMinute: number }; sleep: { startMinute: number; endMinute: number }; relationshipIds: string[] };
type Ambient = { id: string; tier: 'Ambient'; patrolNodeIds: string[] };
type Initial = { characterId: string; position: { node: string } | { edge: string; offsetMm: number }; cash?: number; bankBalance?: number };

function validateCharacters(city: City, characters: Uint8Array, initial: Uint8Array): void {
  const defs = decode(characters, 'gameplay/characters.json');
  const states = decode(initial, 'gameplay/initial-state.json');
  if (!matchesCharacters(defs)) throw new Error('WORLD_PACKAGE_SCHEMA: gameplay/characters.json: ' + ajv.errorsText(matchesCharacters.errors));
  if (!matchesInitial(states)) throw new Error('WORLD_PACKAGE_SCHEMA: gameplay/initial-state.json: ' + ajv.errorsText(matchesInitial.errors));
  const entries = (defs as { characters: (Resident | Ambient)[] }).characters;
  const instances = (states as { characters: Initial[] }).characters;
  const fail = (file: string, id: string, field: string): never => { throw new Error(`WORLD_PACKAGE_INVALID_CONTENT: gameplay/${file}.json: ${id}: ${field}`); };
  const ids = new Set<string>();
  const locations = new Set(city.locations.map(location => location.id));
  const nodes = new Set(city.navigation.nodes.map(node => node.id));
  const edges = new Map(city.navigation.edges.map(edge => [edge.id, edge.lengthMm]));
  for (const entry of entries) {
    if (ids.has(entry.id)) fail('characters', entry.id, 'id');
    ids.add(entry.id);
    if (entry.tier === 'Resident') {
      if (!locations.has(entry.homeLocationId)) fail('characters', entry.id, 'homeLocationId');
      const { startMinute: ss, endMinute: se } = entry.sleep;
      if (ss === se) fail('characters', entry.id, 'sleep');
      if (entry.job) {
        const { startMinute: start, endMinute: end, workLocationId } = entry.job;
        if (!locations.has(workLocationId)) fail('characters', entry.id, 'job.workLocationId');
        if (start >= end) fail('characters', entry.id, 'job');
        for (let m = start; m < end; m++) if (ss < se ? m >= ss && m < se : m >= ss || m < se) fail('characters', entry.id, 'job/sleep');
      }
    } else if (entry.patrolNodeIds.some(id => !nodes.has(id))) fail('characters', entry.id, 'patrolNodeIds');
  }
  if (!entries.some(entry => entry.tier === 'Resident')) fail('characters', '*', 'tier');
  for (const entry of entries) if (entry.tier === 'Resident' && entry.relationshipIds.some(id => id === entry.id || !ids.has(id))) fail('characters', entry.id, 'relationshipIds');
  const seen = new Set<string>();
  for (const state of instances) {
    const entry = entries.find(item => item.id === state.characterId);
    if (!entry || seen.has(state.characterId)) fail('initial-state', state.characterId, 'characterId');
    seen.add(state.characterId);
    if ((entry!.tier === 'Resident') !== (state.cash !== undefined && state.bankBalance !== undefined)
      || (entry!.tier === 'Ambient' && (state.cash !== undefined || state.bankBalance !== undefined))) fail('initial-state', state.characterId, 'cash/bankBalance');
    const pos = state.position;
    if ('node' in pos ? !nodes.has(pos.node) : !edges.has(pos.edge) || pos.offsetMm >= edges.get(pos.edge)!) fail('initial-state', state.characterId, 'position');
  }
  for (const id of ids) if (!seen.has(id)) fail('initial-state', id, 'characterId');
}
