import { expect, test } from '@playwright/test';
import { KEY_BINDINGS } from '../../src/contracts/controls.js';

/**
 * The endless map with traffic in the browser, with the real sim and renderer (dev server, for the
 * dev-only `window.__laisaochodung.debugInfo()`). The run starts free with the map traffic, NPCs
 * are drawn, and the car drives for about 10 s without a console error.
 *
 * "Drawn" is shown by draw calls: the same seed standing at the start draws more with traffic than
 * with `?traffic=off`, since only the traffic adds the actor instanced meshes (each skipped while it
 * holds no instance) to the frame. Overflowing the actor pool would log a console error.
 */

/** First key of each action, from the game's own bindings. */
const KEY = Object.fromEntries(KEY_BINDINGS.map((b) => [b.action, b.keys[0]]));
const SEED = 2;
/** Seconds the car drives. */
const DRIVE_S = 10;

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

/**
 * Opens a run of the endless map with traffic and waits until it runs.
 * @param {import('@playwright/test').Page} page Page.
 * @param {string} query Extra play-hash query.
 * @returns {Promise<void>} Resolves once running.
 */
async function open(page, query = '') {
  await page.goto(`/#/play?map=endless-traffic&vehicle=car-sedan&seed=${SEED}${query}`);
  await expect.poll(async () => (await debugInfo(page)).status, { timeout: 60_000 }).toBe('running');
  await expect(page.getByTestId('hud')).toBeVisible();
}

/**
 * Draw calls of the last frame, once the run has stood for a moment.
 * @param {import('@playwright/test').Page} page Page.
 * @returns {Promise<number>} Draw calls.
 */
async function idleDrawCalls(page) {
  await page.waitForTimeout(2000);
  const calls = (await debugInfo(page)).drawCalls;
  expect(typeof calls).toBe('number');
  return /** @type {number} */ (calls);
}

test('the endless map with traffic draws its NPCs and drives without console errors', async ({ page }) => {
  test.setTimeout(240_000);
  /** @type {string[]} */
  const problems = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(`console: ${msg.text()}`);
  });
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`));

  // The same window without traffic: no actor mesh is drawn.
  await open(page, '&traffic=off');
  const quiet = await debugInfo(page);
  expect(quiet.traffic).toBe('off');
  expect(quiet.agents).toBe(0);
  const quietCalls = await idleDrawCalls(page);

  await open(page);
  const first = await debugInfo(page);
  expect(first.runSeed).toBe(SEED);
  expect(first.traffic).toBe('map');
  expect(first.endless).toEqual({ chunks: 25, pending: 0 });
  await expect(page.getByTestId('hud-tally')).toBeVisible();
  await expect(page.getByTestId('hud-score')).toHaveCount(0);
  await expect.poll(async () => (await debugInfo(page)).agents, { timeout: 30_000 }).toBeGreaterThan(10);
  expect(await idleDrawCalls(page)).toBeGreaterThan(quietCalls);

  // Đơn giản (the default preset) shifts by itself: holding the throttle drives off.
  await page.keyboard.down(KEY.throttle);
  await page.waitForTimeout(DRIVE_S * 1000);
  await page.keyboard.up(KEY.throttle);
  const after = await debugInfo(page);
  expect(after.status).toBe('running');
  expect(Math.hypot((after.ego?.x ?? 0) - (first.ego?.x ?? 0), (after.ego?.z ?? 0) - (first.ego?.z ?? 0))).toBeGreaterThan(10);
  expect(after.agents).toBeGreaterThan(10);
  expect(after.keptFrames).toBe(0);
  expect(problems).toEqual([]);
});
