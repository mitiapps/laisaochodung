import { expect, test } from '@playwright/test';
import { KEY_BINDINGS } from '../../src/contracts/controls.js';
import { CONTROL_PRESET_STORAGE_KEY } from '../../src/ui/lib/control-preset-store.js';

/** First key of each action, from the game's own bindings. */
const KEY = Object.fromEntries(KEY_BINDINGS.map((b) => [b.action, b.keys[0]]));

/**
 * Smoke path through the shipped build: the home page lists the vehicles and maps, a run of
 * tutorial 01 starts with the car, the HUD follows the keys, and the static pages render.
 * Assertions read the DOM only; pixels are never compared, since headless WebGL is software.
 */

/**
 * Speed shown on the HUD, in km/h.
 * @param {import('@playwright/test').Page} page Page.
 * @returns {Promise<number>} Speed.
 */
async function hudSpeed(page) {
  return Number(await page.getByTestId('hud-speed').innerText());
}

// These runs drive the Thực tế preset (manual gears, separate brakes); the preset is stored before load.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(([key, value]) => localStorage.setItem(key, value), [CONTROL_PRESET_STORAGE_KEY, 'real']);
});

test('the app loads, drives, and its pages render without console errors', async ({ page }) => {
  const problems = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(`console: ${msg.text()}`);
  });
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`));
  // vite preview serves public/_headers (vite.config.js): the run must pass under that policy.
  await page.exposeFunction('reportCspViolation', (/** @type {string} */ text) => problems.push(`csp: ${text}`));
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => {
      /** @type {{reportCspViolation: (text: string) => void}} */ (/** @type {unknown} */ (window)).reportCspViolation(
        `${e.violatedDirective} ${e.blockedURI}`,
      );
    });
  });

  const response = await page.goto('/#/');
  expect(response?.headers()['content-security-policy']).toContain("default-src 'self'");
  await expect(page.getByTestId('vehicle-car-sedan')).toBeVisible();
  await expect(page.getByTestId('vehicle-scooter')).toBeVisible();
  await expect(page.getByTestId('map-tutorial-01-co-ban')).toBeVisible();
  await expect(page.getByTestId('map-osm-pasteur')).toBeVisible();

  await page.getByTestId('vehicle-car-sedan').check();
  await page.getByTestId('map-tutorial-01-co-ban').check();
  await page.getByTestId('start-button').click();

  await expect(page.getByTestId('play-screen')).toBeVisible();
  await expect(page.getByTestId('hud')).toBeVisible();

  // The car starts in neutral: the gear-up key puts it in first gear before the throttle can move it.
  await expect(page.getByTestId('hud-gear')).toHaveText('N');
  await page.keyboard.press(KEY.gearUp);
  await expect(page.getByTestId('hud-gear')).toHaveText('1');

  // Hold the throttle for three seconds; the HUD speed is then polled, not read at a fixed instant.
  await page.keyboard.down(KEY.throttle);
  await page.waitForTimeout(3000);
  await expect.poll(() => hudSpeed(page), { timeout: 15_000 }).toBeGreaterThan(0);
  await page.keyboard.up(KEY.throttle);

  // The left-indicator key lights the left indicator.
  await page.keyboard.press(KEY.signalLeft);
  await expect(page.getByTestId('hud-indicator-left')).toHaveAttribute('data-on', 'true');

  // Shifting up again while rolling changes the gear readout from first to second.
  await page.keyboard.press(KEY.gearUp);
  await expect(page.getByTestId('hud-gear')).toHaveText('2');

  await expect(page.getByTestId('hud-nav-distance')).toContainText(/m|km/);

  await page.goto('/#/gioi-thieu');
  await expect(page.getByTestId('page-disclaimer')).toBeVisible();

  await page.goto('/#/lien-he');
  await expect(page.getByTestId('page-contact')).toBeVisible();
  await expect(page.getByTestId('contact-github')).toHaveAttribute('href', 'https://github.com/mitiapps/laisaochodung/issues');
  await expect(page.getByTestId('contact-email')).toHaveAttribute('href', 'mailto:tiennm99@outlook.com');

  await expect(page.getByTestId('nav-donate')).toHaveCount(1);
  await page.goto('/#/ung-ho');
  await expect(page.getByTestId('page-donate')).toBeVisible();
  await expect(page.getByTestId('donate-qr')).toHaveJSProperty('complete', true);
  expect(await page.getByTestId('donate-qr').evaluate((img) => img.naturalWidth)).toBeGreaterThan(0);

  await page.goto('/#/ghi-cong');
  await expect(page.getByTestId('page-credits')).toBeVisible();
  await expect(page.getByTestId('credits-osm')).toContainText('OpenStreetMap');
  await expect(page.getByTestId('credits-libraries')).toContainText('three.js');
  const licences = await page.request.get('/third-party-licenses.md');
  expect(licences.ok()).toBe(true);
  expect(await licences.text()).toContain('three');

  expect(problems).toEqual([]);
});

test('the home page loads no renderer code; starting a run loads it and draws', async ({ page }) => {
  // GLSL text from three.js's shader chunks; minification keeps string literals.
  const THREE_MARKER = '#include <begin_vertex>';
  /** @type {{url: string, body: Promise<string>}[]} */
  const scripts = [];
  page.on('response', (res) => {
    if (res.request().resourceType() === 'script') scripts.push({ url: res.url(), body: res.text() });
  });
  /**
   * URLs of the scripts loaded so far that hold three.js.
   * @returns {Promise<string[]>} URLs.
   */
  const withThree = async () => {
    const bodies = await Promise.all(scripts.map((s) => s.body));
    return scripts.filter((_s, i) => bodies[i].includes(THREE_MARKER)).map((s) => s.url);
  };
  /** @type {string[]} */
  const problems = [];
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(`console: ${msg.text()}`);
  });

  await page.goto('/#/');
  await expect(page.getByTestId('start-button')).toBeVisible();
  await page.waitForLoadState('networkidle');
  expect(scripts.length).toBeGreaterThan(0);
  expect(await withThree()).toEqual([]);

  await page.getByTestId('vehicle-car-sedan').check();
  await page.getByTestId('map-tutorial-01-co-ban').check();
  await page.getByTestId('start-button').click();
  await expect(page.getByTestId('hud')).toBeVisible();
  await expect(page.getByTestId('game-canvas')).toBeVisible();
  expect(await withThree()).toHaveLength(1);
  expect(problems).toEqual([]);
});
