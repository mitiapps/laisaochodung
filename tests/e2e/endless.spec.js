import { expect, test } from '@playwright/test';
import { KEY_BINDINGS } from '../../src/contracts/controls.js';
import { CONTROL_PRESET_STORAGE_KEY } from '../../src/ui/lib/control-preset-store.js';

/** First key of each action, from the game's own bindings. */
const KEY = Object.fromEntries(KEY_BINDINGS.map((b) => [b.action, b.keys[0]]));

/**
 * Smoke path of the endless map through the shipped build: the home page lists it and forces Lái
 * tự do while it is chosen, a run starts free, the car drives for a few seconds, and nothing logs an
 * error. A play link without `mode=free` still runs free. The endless map with traffic is listed
 * beside it and locks the mode picker the same way (`endless-traffic.spec.js` drives it).
 */

/**
 * Collects console errors and page errors.
 * @param {import('@playwright/test').Page} page Page.
 * @returns {string[]} Problems, filled as they happen.
 */
function watchProblems(page) {
  /** @type {string[]} */
  const problems = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(`console: ${msg.text()}`);
  });
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`));
  return problems;
}

// The Thực tế preset (manual gears), as the main smoke run, so first gear is one key away.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(([key, value]) => localStorage.setItem(key, value), [CONTROL_PRESET_STORAGE_KEY, 'real']);
});

test('the endless map starts in free mode from the home page and drives without console errors', async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto('/#/');
  const entry = page.getByTestId('map-endless');
  await expect(entry).toBeVisible();
  await expect(page.locator('label', { has: entry })).toContainText('Phố vô tận');

  // Chấm điểm is chosen first; choosing the endless map switches the picker to Lái tự do and locks it.
  await page.getByTestId('map-tutorial-01-co-ban').check();
  await expect(page.getByTestId('mode-scored')).toBeChecked();
  await entry.check();
  await expect(page.getByTestId('mode-free')).toBeChecked();
  await expect(page.getByTestId('mode-scored')).toBeDisabled();
  await expect(page.getByTestId('mode-free-only')).toBeVisible();
  await expect(page.getByTestId('start-button')).toHaveAttribute('href', /map=endless.*mode=free/u);
  // Another map unlocks the picker again, on the mode chosen before.
  await page.getByTestId('map-tutorial-01-co-ban').check();
  await expect(page.getByTestId('mode-scored')).toBeEnabled();
  await expect(page.getByTestId('mode-scored')).toBeChecked();
  await entry.check();

  await page.getByTestId('vehicle-car-sedan').check();
  await page.getByTestId('start-button').click();
  await expect(page.getByTestId('hud')).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId('game-canvas')).toBeVisible();
  await expect(page.getByTestId('hud-tally')).toBeVisible();
  await expect(page.getByTestId('hud-score')).toHaveCount(0);

  await page.keyboard.press(KEY.gearUp);
  await expect(page.getByTestId('hud-gear')).toHaveText('1');
  await page.keyboard.down(KEY.throttle);
  await page.waitForTimeout(4000);
  await expect.poll(async () => Number(await page.getByTestId('hud-speed').innerText()), { timeout: 15_000 }).toBeGreaterThan(0);
  await page.keyboard.up(KEY.throttle);

  expect(problems).toEqual([]);
});

test('a play link to the endless map without mode=free still runs free', async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto('/#/play?map=endless&vehicle=car-sedan');
  await expect(page.getByTestId('hud')).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId('hud-tally')).toBeVisible();
  await expect(page.getByTestId('hud-score')).toHaveCount(0);
  expect(problems).toEqual([]);
});

test('the home page lists the endless map with traffic, choosing it locks Lái tự do, and it starts', async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto('/#/');
  const entry = page.getByTestId('map-endless-traffic');
  await expect(entry).toBeVisible();
  await expect(page.locator('label', { has: entry })).toContainText('Phố vô tận (có xe cộ)');
  await expect(page.locator('label', { has: page.getByTestId('map-endless') })).toContainText('đường vắng');
  await entry.check();
  await expect(page.getByTestId('mode-free')).toBeChecked();
  await expect(page.getByTestId('mode-scored')).toBeDisabled();
  await expect(page.getByTestId('start-button')).toHaveAttribute('href', /map=endless-traffic.*mode=free/u);
  // The shipped build starts it on a random seed, with its traffic.
  await page.getByTestId('vehicle-car-sedan').check();
  await page.getByTestId('start-button').click();
  await expect(page.getByTestId('hud')).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId('hud-tally')).toBeVisible();
  await expect(page.getByTestId('hud-score')).toHaveCount(0);
  await page.waitForTimeout(5000);
  await expect(page.getByTestId('hud')).toBeVisible();
  expect(problems).toEqual([]);
});
