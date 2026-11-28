import { expect, test } from '@playwright/test';
import { KEY_BINDINGS } from '../../src/contracts/controls.js';

/**
 * The endless window moving in the browser, with the real sim and renderer (dev server, for the
 * dev-only `window.__laisaochodung.debugInfo()`): the car drives east from the start until the
 * window has recentred, the queued chunks all load, the run keeps running and nothing logs an
 * error.
 */

/** First key of each action, from the game's own bindings. */
const KEY = Object.fromEntries(KEY_BINDINGS.map((b) => [b.action, b.keys[0]]));
const SEED = 2;
/** Past this x the window centre leaves chunk (0, 0): half a 200 m chunk plus the 20 m hysteresis. */
const RECENTRE_X = 120;

/**
 * Dev diagnostics of the session.
 * @param {import('@playwright/test').Page} page Page.
 * @returns {Promise<import('../../src/game/session.js').DebugInfo>} Info.
 */
function debugInfo(page) {
  return page.evaluate(() =>
    /** @type {{__laisaochodung: {debugInfo: () => import('../../src/game/session.js').DebugInfo}}} */ (/** @type {unknown} */ (window)).__laisaochodung.debugInfo(),
  );
}

test('the endless window recentres and loads its chunks while the car drives', async ({ page }) => {
  test.setTimeout(240_000);
  /** @type {string[]} */
  const problems = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(`console: ${msg.text()}`);
  });
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`));

  await page.goto(`/#/play?map=endless&vehicle=car-sedan&seed=${SEED}`);
  await expect.poll(async () => (await debugInfo(page)).status, { timeout: 60_000 }).toBe('running');
  const first = await debugInfo(page);
  expect(first.runSeed).toBe(SEED);
  expect(first.traffic).toBe('off');
  expect(first.endless).toEqual({ chunks: 25, pending: 0 });
  // Seed 2 starts on an unturned chunk: the start pose faces east along row 0.
  expect(Math.abs(/** @type {NonNullable<typeof first.ego>} */ (first.ego).heading)).toBeLessThan(1e-3);

  // Đơn giản (the default preset) shifts by itself: holding the throttle drives east.
  await page.keyboard.down(KEY.throttle);
  await expect.poll(async () => (await debugInfo(page)).ego?.x ?? 0, { timeout: 180_000, intervals: [1000] }).toBeGreaterThan(RECENTRE_X + 20);
  await page.keyboard.up(KEY.throttle);

  await expect.poll(async () => (await debugInfo(page)).endless, { timeout: 30_000 }).toEqual({ chunks: 25, pending: 0 });
  const after = await debugInfo(page);
  expect(after.status).toBe('running');
  expect(after.keptFrames).toBe(0);
  expect(problems).toEqual([]);
});
