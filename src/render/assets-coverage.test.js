import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { parse } from 'yaml';
import { SIGN_ART, signArtPath } from './sign-art.js';
import trafficParams from '../generated/traffic-params.json' with { type: 'json' };
import { ACTOR_MODELS, CAR_BODIES, DEBRIS, PASSENGER, RIDERS, SWAP_BODIES, VEHICLE_MODELS, VEHICLE_PALETTE, WALKERS, resolveLook } from './vehicles/index.js';
import { MOTORBIKE_TYPES } from './vehicles/motorbike.js';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PUBLIC = join(ROOT, 'public');

/**
 * Files under a directory, relative to `public/`, with forward slashes.
 * @param {string} dir Absolute directory.
 * @returns {string[]} Paths.
 */
function filesUnder(dir) {
  /** @type {string[]} */
  const out = [];
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) out.push(...filesUnder(full));
    else out.push(relative(PUBLIC, full).split('\\').join('/'));
  }
  return out;
}

const signCodes = /** @type {{code: string}[]} */ (parse(readFileSync(join(ROOT, 'data/signs/signs.yaml'), 'utf8'))).map(
  (s) => s.code,
);
const credits = /** @type {import('../contracts/catalog.js').Credit[]} */ (
  JSON.parse(readFileSync(join(ROOT, 'data/credits/credits.json'), 'utf8'))
);

describe('sign art', () => {
  it('ships exactly one SVG per code of data/signs/signs.yaml', () => {
    const shipped = filesUnder(join(PUBLIC, 'signs')).sort();
    expect(shipped).toEqual(signCodes.map(signArtPath).sort());
  });

  it('has drawing data for exactly the sign table codes', () => {
    expect(Object.keys(SIGN_ART).sort()).toEqual([...signCodes].sort());
  });

  it('gives every SVG an explicit pixel size so it rasterises on a canvas', () => {
    for (const code of signCodes) {
      const svg = readFileSync(join(PUBLIC, signArtPath(code)), 'utf8');
      expect(svg).toMatch(/<svg[^>]*\swidth="\d+"[^>]*\sheight="\d+"/);
      expect(svg).toMatch(/viewBox="0 0 \d+ \d+"/);
    }
  });
});

describe('credits', () => {
  it('credits every shipped model and sign file', () => {
    const files = [...filesUnder(join(PUBLIC, 'models')), ...filesUnder(join(PUBLIC, 'signs'))];
    const credited = new Set(credits.map((c) => c.file));
    expect(files.filter((f) => !credited.has(f))).toEqual([]);
  });

  it('lists no credit for a file that is not shipped', () => {
    for (const c of credits) expect(() => statSync(join(PUBLIC, c.file))).not.toThrow();
  });

  it('records the fields of every credit and the exact line of CC BY works', () => {
    for (const c of credits) {
      for (const key of ['file', 'title', 'author', 'sourceUrl', 'licence', 'licenceUrl']) {
        expect(typeof c[/** @type {keyof typeof c} */ (key)]).toBe('string');
      }
      expect(typeof c.ownWork).toBe('boolean');
      expect(c.sourceUrl).toMatch(/^https:\/\//);
      expect(c.licenceUrl).toMatch(/^https:\/\//);
      if (c.licence.startsWith('CC BY')) expect(c.creditLine).toBeTruthy();
    }
  });

  it('ships every GLB a model config points at', () => {
    for (const cfg of [...Object.values(VEHICLE_MODELS), ...Object.values(ACTOR_MODELS)]) {
      if (cfg.glb) expect(credits.some((c) => c.file === cfg.glb)).toBe(true);
    }
    for (const spec of [...Object.values(CAR_BODIES), ...Object.values(SWAP_BODIES)]) {
      for (const file of [spec.glb, spec.far]) expect(credits.some((c) => c.file === file), file).toBe(true);
    }
  });

  it('credits every vehicle model and the palette as own work under Apache-2.0', () => {
    const files = [...filesUnder(join(PUBLIC, 'models/vehicles'))];
    expect(files).toContain(VEHICLE_PALETTE);
    for (const file of files) {
      const credit = credits.find((c) => c.file === file);
      expect(credit, file).toMatchObject({ author: 'laisaochodung', licence: 'Apache-2.0', ownWork: true });
    }
  });

  it('keeps the model payload under 6 MB', () => {
    const total = filesUnder(join(PUBLIC, 'models')).reduce((sum, f) => sum + statSync(join(PUBLIC, f)).size, 0);
    expect(total).toBeLessThan(6 * 1024 * 1024);
  });
});

/**
 * Model keys of the `traffic.mix` of every map source.
 * @returns {string[]} Keys.
 */
function mapMixModels() {
  const maps = join(ROOT, 'data/maps');
  /** @type {string[]} */
  const out = [];
  for (const dir of readdirSync(maps)) {
    const file = join(maps, dir, 'source.yaml');
    // Only map directories, as the map build reads them (endless-tiles holds tile sources, no traffic).
    if (!statSync(join(maps, dir)).isDirectory() || !existsSync(file)) continue;
    const source = /** @type {{traffic?: {mix?: {model: string}[]}}} */ (parse(readFileSync(file, 'utf8')));
    for (const entry of source.traffic?.mix ?? []) out.push(entry.model);
  }
  return out;
}

describe('traffic models', () => {
  const models = /** @type {Record<string, {kind: 'car' | 'motorbike'}>} */ (trafficParams.models);

  it('resolves every traffic model key and map mix entry to a shipped GLB or a procedural builder', () => {
    const keys = new Set([...Object.keys(models), ...mapMixModels()]);
    expect(keys.size).toBeGreaterThan(0);
    for (const model of keys) {
      const spec = models[model];
      expect(spec, `model ${model} is in the traffic parameters`).toBeDefined();
      for (let variant = 0; variant < 6; variant += 1) {
        const look = resolveLook({ id: `npc-${variant}`, kind: spec.kind, model, variant });
        if (look.family === 'car') {
          const body = CAR_BODIES[look.body];
          expect(body, `${model} body ${look.body}`).toBeDefined();
          expect(credits.some((c) => c.file === body.glb)).toBe(true);
        } else if (look.family === 'bike') {
          expect(MOTORBIKE_TYPES).toContain(look.body);
          expect(credits.some((c) => c.file === SWAP_BODIES[look.body].glb)).toBe(true);
        } else {
          expect(look.family).toBe('bus');
        }
      }
    }
  });

  it('ships and credits every vehicle model, character and debris piece the views load', () => {
    const files = [
      ...Object.values(CAR_BODIES).map((b) => b.glb),
      ...Object.values(SWAP_BODIES).map((b) => b.glb),
      ...RIDERS,
      PASSENGER,
      ...WALKERS,
      ...DEBRIS.map((d) => d.glb),
      VEHICLE_PALETTE,
    ];
    for (const file of files) expect(credits.some((c) => c.file === file), file).toBe(true);
  });
});

