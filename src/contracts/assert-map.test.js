import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { assertMap, checkMap, ContractError } from './index.js';

/** @typedef {import('./check.js').UntrustedJson} UntrustedJson Parsed fixture JSON. */

/** @type {UntrustedJson} */
const MAP = JSON.parse(readFileSync(new URL('../../tests/fixtures/map-minimal.json', import.meta.url), 'utf8'));

describe('checkMap on malformed road lane lists', () => {
  it.each([
    ['lanes', /roads\[0\]\.lanes/u],
    ['laneLines', /roads\[0\]\.laneLines/u],
  ])('lists a problem, not a TypeError, when road %s is an object', (key, pattern) => {
    const m = structuredClone(MAP);
    m.roads[0][key] = {};
    expect(checkMap(m).join('\n')).toMatch(pattern);
    expect(() => assertMap(m)).toThrow(ContractError);
  });
});

describe('checkMap on the map kind', () => {
  it('accepts the three map kinds and rejects any other', () => {
    for (const kind of ['tutorial', 'osm', 'endless']) {
      const m = structuredClone(MAP);
      m.kind = kind;
      if (kind === 'osm') {
        m.attribution = '© OpenStreetMap contributors, ODbL';
        m.origin = { lat: 10.78, lon: 106.7 };
      }
      expect(checkMap(m), kind).toEqual([]);
    }
    const m = structuredClone(MAP);
    m.kind = 'city';
    expect(checkMap(m).join('\n')).toMatch(/kind/u);
  });
});
