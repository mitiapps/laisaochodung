import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { parse, stringify } from 'yaml';
import { checkTrafficParams } from '../../src/contracts/traffic.js';
import { buildTraffic, compileTrafficParams } from './build.js';

const PARAMS_FILE = new URL('../../data/traffic/params.yaml', import.meta.url);
const DEFAULTS_FILE = new URL('../../data/legal/speed-defaults.yaml', import.meta.url);

/** @typedef {import('../../src/contracts/check.js').UntrustedJson} UntrustedJson Parsed YAML. */

/** @returns {Promise<UntrustedJson>} Fresh parsed copy of the shipped YAML. */
const shipped = async () => parse(await readFile(PARAMS_FILE, 'utf8'));
/** @returns {Promise<UntrustedJson>} Fresh parsed copy of the shipped speed defaults. */
const shippedDefaults = async () => parse(await readFile(DEFAULTS_FILE, 'utf8'));

/** @type {string} */
let dir;
beforeAll(async () => {
  dir = await mkdtemp(path.join(tmpdir(), 'traffic-build-'));
});
afterAll(async () => {
  await rm(dir, { recursive: true, force: true });
});

describe('compileTrafficParams', () => {
  it('compiles the shipped parameters to values only', async () => {
    const params = compileTrafficParams(await shipped(), await shippedDefaults());
    expect(checkTrafficParams(params)).toEqual([]);
    const text = JSON.stringify(params);
    expect(text).not.toContain('paramBasis');
    expect(text).not.toContain('sources');
    expect(Object.keys(params.classes).sort()).toEqual(['bus', 'car', 'motorbike', 'taxi', 'truck']);
    expect(params.models.motorbike).toMatchObject({ class: 'motorbike', kind: 'motorbike' });
    expect(params.classes.motorbike.reactionMeanS).toBe(0.79);
    expect(params.violations.nearEgoViolationBoost).toBe(1);
    expect(params.endless?.mix).toEqual({ motorbike: 0.75, car: 0.12, taxi: 0.06, bus: 0.02, truck: 0.05 });
    const shares = Object.values(params.personalities).map((p) => p.share);
    expect(shares.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 9);
  });

  /** @type {[string, (doc: UntrustedJson) => void, RegExp][]} */
  const broken = [
    ['a missing class row', (d) => delete d.classes.bus, /classes\.bus: missing class row/],
    ['personality shares not summing to 1', (d) => (d.personalities.normal.share = 0.5), /personalities: shares sum to 0\.9/],
    ['a missing personality', (d) => delete d.personalities.reckless, /personalities\.reckless: missing personality row/],
    ['a number without a basis', (d) => delete d.classes.car.paramBasis.timeGapS, /classes\.car\.timeGapS: missing paramBasis/],
    ['a basis naming an unknown source', (d) => (d.classes.car.paramBasis.minGapM = { sourced: 'nope' }), /unknown source "nope"/],
    ['a basis for no parameter', (d) => (d.motorbike.paramBasis.ghost = 'design'), /motorbike\.paramBasis\.ghost: names no parameter/],
    ['an unknown key', (d) => ((d.behaviour.typo = 1), (d.behaviour.paramBasis.typo = 'design')), /behaviour\.typo: unknown key/],
    ['a probability above 1', (d) => (d.personalities.reckless.violations.redLight = 1.5), /redLight: a probability is at most 1/],
    ['a motorbike model with a car kind', (d) => (d.models.motorbike.kind = 'car'), /models\.motorbike\.kind/],
    ['turn weights not summing to 1', (d) => (d.behaviour.turnWeights.left = 0.5), /behaviour\.turnWeights: shares sum/],
    ['a zero comfortable deceleration', (d) => (d.classes.bus.comfortDecelMps2 = 0), /classes\.bus\.comfortDecelMps2: must be positive/],
    ['a zero body width', (d) => (d.models.car.widthM = 0), /models\.car\.widthM: must be positive/],
    ['a reversed range', (d) => (d.humanFactors.distractionDurationS = [3, 1]), /distractionDurationS: max is below min/],
    ['a view cone wider than a half turn', (d) => (d.viewHalfAngleDeg = 200), /params\.viewHalfAngleDeg: must be at most 180/],
    ['a zero turn speed', (d) => (d.behaviour.minTurnSpeedMps = 0), /behaviour\.minTurnSpeedMps: must be positive/],
    ['a missing long-vehicle length', (d) => (delete d.behaviour.longVehicleM, delete d.behaviour.paramBasis.longVehicleM), /behaviour\.longVehicleM/],
    ['a source without an https url', (d) => (d.sources['tfd-errata'].url = 'ftp://x'), /sources\.tfd-errata/],
    ['an endless mix not summing to 1', (d) => (d.endless.mix.car = 0.5), /endless\.mix: shares sum/],
    ['an endless mix naming an unknown model', (d) => ((d.endless.mix.rickshaw = 0), (d.endless.mix.car = 0.12)), /endless\.mix\.rickshaw: unknown model/],
    ['an inverted endless spawn ring', (d) => (d.endless.spawnRingM = [300, 60]), /endless\.spawnRingM: max is below min/],
    ['an endless value without a basis', (d) => delete d.endless.paramBasis.densityPerKm, /endless\.densityPerKm: missing paramBasis/],
  ];
  it.each(broken)('rejects %s', async (_, mutate, pattern) => {
    const doc = await shipped();
    mutate(doc);
    const defaults = await shippedDefaults();
    expect(() => compileTrafficParams(doc, defaults)).toThrow(pattern);
  });

  it('carries every statutory default limit row without its citation', async () => {
    const defaults = await shippedDefaults();
    const params = compileTrafficParams(await shipped(), defaults);
    expect(params.speedDefaults).toEqual(
      defaults.map((/** @type {UntrustedJson} */ r) => ({ legalClass: r.legalClass, builtUp: r.builtUp, multiLane: r.multiLane, maxKmh: r.maxKmh })),
    );
    expect(JSON.stringify(params.speedDefaults)).not.toContain('citation');
  });

  /** @type {[string, (rows: UntrustedJson) => void, RegExp][]} */
  const brokenDefaults = [
    ['a row with an unknown class', (r) => (r[0].legalClass = 'tram'), /speedDefaults\[0\]\.legalClass/],
    ['a row with a zero limit', (r) => (r[1].maxKmh = 0), /speedDefaults\[1\]\.maxKmh: must be positive/],
    ['a row without a built-up flag', (r) => delete r[2].builtUp, /speedDefaults\[2\]\.builtUp: expected a boolean/],
    ['a duplicate row', (r) => r.push({ ...r[0] }), /duplicate row/],
  ];
  it.each(brokenDefaults)('rejects speed defaults with %s', async (_, mutate, pattern) => {
    const rows = await shippedDefaults();
    mutate(rows);
    const doc = await shipped();
    expect(() => compileTrafficParams(doc, rows)).toThrow(pattern);
  });

  it('rejects default limits written into params.yaml', async () => {
    const doc = await shipped();
    doc.speedDefaults = [];
    const defaults = await shippedDefaults();
    expect(() => compileTrafficParams(doc, defaults)).toThrow(/speedDefaults: comes from data\/legal/);
  });
});

describe('buildTraffic', () => {
  it('writes the compiled JSON', async () => {
    const outFile = path.join(dir, 'out', 'traffic-params.json');
    const { models } = await buildTraffic({ outFile });
    expect(models).toBe(5);
    const written = JSON.parse(await readFile(outFile, 'utf8'));
    expect(checkTrafficParams(written)).toEqual([]);
    expect(written.speedDefaults.length).toBe((await shippedDefaults()).length);
  });

  it('fails with a clear message on an invalid file', async () => {
    const doc = await shipped();
    delete doc.classes.truck;
    doc.personalities.careful.share = 0.3;
    const inFile = path.join(dir, 'bad.yaml');
    await writeFile(inFile, stringify(doc));
    await expect(buildTraffic({ inFile, outFile: path.join(dir, 'never.json') })).rejects.toThrow(
      /2 problem\(s\):[\s\S]*classes\.truck: missing class row[\s\S]*personalities: shares sum to 1\.05/,
    );
  });

  it('reports unreadable and malformed files', async () => {
    await expect(buildTraffic({ inFile: path.join(dir, 'missing.yaml') })).rejects.toThrow(/Cannot read/);
    const inFile = path.join(dir, 'malformed.yaml');
    await writeFile(inFile, 'classes: [unclosed\n');
    await expect(buildTraffic({ inFile })).rejects.toThrow(/Invalid YAML/);
  });
});
