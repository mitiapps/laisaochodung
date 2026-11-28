import { expect, test } from '@playwright/test';
import { KEY_BINDINGS } from '../../src/contracts/controls.js';
import { CAMERA_MODE_STORAGE_KEY } from '../../src/ui/lib/camera-mode-store.js';
import { CONTROL_PRESET_STORAGE_KEY } from '../../src/ui/lib/control-preset-store.js';
import { controlLayout, layoutActions } from '../../src/ui/lib/hud-view.js';
import { badgeFor } from '../../src/ui/lib/key-label.js';
import { readToastFit } from './toast-fit.js';

/**
 * Control presets, camera modes, run modes and the on-screen controls on the shipped build: Đơn
 * giản is the default, every action of the vehicle has a working on-screen control with its key
 * badge in cabin order, touch drives the same input as the keys (the scooter's Lùi button as R),
 * the camera switches by key and button, the one layout fits a desktop window and landscape phones
 * without overlapping, centred where the screen is wide enough, and Lái tự do runs with no score.
 */

/** Keys of one action, from the game's own bindings. */
const KEY = Object.fromEntries(KEY_BINDINGS.map((b) => [b.action, b.keys[0]]));

/**
 * Starts a map (tutorial 01 unless named) with a vehicle from the home page.
 * @param {import('@playwright/test').Page} page Page.
 * @param {'car-sedan' | 'scooter'} vehicleId Vehicle.
 * @param {string} [mapId] Map.
 */
async function startRun(page, vehicleId, mapId = 'tutorial-01-co-ban') {
  await page.goto('/#/');
  await page.getByTestId(`vehicle-${vehicleId}`).check();
  await page.getByTestId(`map-${mapId}`).check();
  await page.getByTestId('start-button').click();
  await expect(page.getByTestId('hud')).toBeVisible();
  await expect(page.getByTestId('hud-speed')).not.toHaveText('');
}

/**
 * Numeric `data-value` of a HUD element.
 * @param {import('@playwright/test').Page} page Page.
 * @param {string} id Test id.
 * @returns {Promise<number>} Value.
 */
async function value(page, id) {
  return Number(await page.getByTestId(id).getAttribute('data-value'));
}

/**
 * Centre of an element in viewport coordinates.
 * @param {import('@playwright/test').Locator} locator Element.
 * @returns {Promise<{x: number, y: number}>} Centre.
 */
async function centre(locator) {
  const box = await locator.boundingBox();
  if (!box) throw new Error('The element has no box');
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/**
 * Share of pixels that differ clearly between two screenshots of the same size, decoded in the page.
 * @param {import('@playwright/test').Page} page Page.
 * @param {Buffer} a PNG.
 * @param {Buffer} b PNG.
 * @returns {Promise<number>} Share 0..1.
 */
function changedShare(page, a, b) {
  return page.evaluate(async ([pa, pb]) => {
    /**
     * @param {string} b64 PNG as base64.
     * @returns {Promise<Uint8ClampedArray>} RGBA pixels.
     */
    const pixels = async (b64) => {
      const bitmap = await createImageBitmap(new Blob([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], { type: 'image/png' }));
      const ctx = /** @type {OffscreenCanvasRenderingContext2D} */ (new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d'));
      ctx.drawImage(bitmap, 0, 0);
      return ctx.getImageData(0, 0, bitmap.width, bitmap.height).data;
    };
    const [da, db] = [await pixels(pa), await pixels(pb)];
    let changed = 0;
    for (let i = 0; i < da.length; i += 4) {
      const d = Math.max(Math.abs(da[i] - db[i]), Math.abs(da[i + 1] - db[i + 1]), Math.abs(da[i + 2] - db[i + 2]));
      if (d > 32) changed += 1;
    }
    return changed / (da.length / 4);
  }, [a.toString('base64'), b.toString('base64')]);
}

/**
 * Collects console errors and page errors.
 * @param {import('@playwright/test').Page} page Page.
 * @returns {string[]} Live list of problems.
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

test('Đơn giản is the default: the car starts in D, W drives it, and the scooter brake applies both brakes', async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto('/#/');
  await expect(page.getByTestId('vehicle-car-sedan').locator('..')).toHaveText(/^\s*Ô tô con\s*$/u);
  await expect(page.getByTestId('preset-simple')).toBeChecked();

  await startRun(page, 'car-sedan');
  await expect(page.getByTestId('hud-gear')).toHaveText('D');
  // The gear lever's knob shows the same gear.
  await expect(page.getByTestId('hud-gear-lever')).toHaveText('D');
  await expect(page.getByTestId('hud-gear-lever')).toHaveAttribute('data-value', 'D');
  await page.keyboard.down(KEY.throttle);
  await expect.poll(async () => Number(await page.getByTestId('hud-speed').innerText()), { timeout: 15_000 }).toBeGreaterThan(0);
  await page.keyboard.up(KEY.throttle);

  await startRun(page, 'scooter');
  // An automatic scooter has no gear to show.
  await expect(page.getByTestId('hud-gear')).toHaveCount(0);
  await expect(page.getByTestId('hud-gear-lever')).toHaveCount(0);
  await page.keyboard.down(KEY.brake);
  await expect.poll(() => value(page, 'hud-brake-front')).toBeGreaterThan(0);
  await expect.poll(() => value(page, 'hud-brake-rear')).toBeGreaterThan(0);
  await page.keyboard.up(KEY.brake);
  expect(problems).toEqual([]);
});

test('desktop: every control of the vehicle has exactly one visible key badge, other actions none, and a mouse click on a button keeps a held key', async ({ page }) => {
  const problems = watchProblems(page);
  for (const [vehicleId, legalClass] of /** @type {const} */ ([
    ['scooter', 'motorbike'],
    ['car-sedan', 'car'],
  ])) {
    await startRun(page, vehicleId);
    const shown = new Set(layoutActions(controlLayout(legalClass, 'simple')));
    for (const binding of KEY_BINDINGS) {
      const badges = page.locator(`[data-badge="${binding.action}"]:visible`);
      await expect(badges, `${vehicleId} ${binding.action}`).toHaveCount(shown.has(binding.action) ? 1 : 0);
      if (shown.has(binding.action)) await expect(badges).toHaveText(badgeFor(binding.action));
    }
  }

  // Hold the throttle key, then press the horn with the mouse: the button never takes focus, so
  // nothing blurs and the throttle stays held.
  await page.keyboard.down(KEY.throttle);
  await expect.poll(() => value(page, 'hud-throttle')).toBe(1);
  const horn = await centre(page.locator('[data-action="horn"]'));
  await page.mouse.move(horn.x, horn.y);
  await page.mouse.down();
  await expect(page.getByTestId('hud-horn')).toHaveAttribute('data-on', 'true');
  await page.mouse.up();
  await expect(page.getByTestId('hud-horn')).toHaveAttribute('data-on', 'false');
  await page.waitForTimeout(300);
  expect(await value(page, 'hud-throttle')).toBe(1);
  await page.keyboard.up(KEY.throttle);
  expect(problems).toEqual([]);
});

test('the camera switches by key and by button, while driving and while paused, and the choice survives a reload and a restart', async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto('/#/');
  await expect(page.getByTestId('camera-chase')).toBeChecked();
  await startRun(page, 'car-sedan');
  const camera = page.getByTestId('hud-camera');
  await expect(camera).toHaveAttribute('data-value', 'chase');
  await page.keyboard.press(KEY.camera);
  await expect(camera).toHaveAttribute('data-value', 'cockpit');
  await camera.click();
  await expect(camera).toHaveAttribute('data-value', 'chase');

  // Paused: the overlay covers the run, but the key and the button still switch the camera.
  await page.keyboard.press(KEY.pause);
  await expect(page.getByTestId('pause-overlay')).toBeVisible();
  await page.keyboard.press(KEY.camera);
  await expect(camera).toHaveAttribute('data-value', 'cockpit');
  await camera.click();
  await expect(camera).toHaveAttribute('data-value', 'chase');
  await camera.click();
  await expect(camera).toHaveAttribute('data-value', 'cockpit');
  await expect(page.getByTestId('pause-overlay')).toBeVisible();

  await page.getByTestId('pause-restart').click();
  await expect(page.getByTestId('pause-overlay')).toHaveCount(0);
  await expect(camera).toHaveAttribute('data-value', 'cockpit');
  await page.reload();
  await expect(page.getByTestId('hud-camera')).toHaveAttribute('data-value', 'cockpit');
  await page.goto('/#/');
  await expect(page.getByTestId('camera-cockpit')).toBeChecked();
  await page.getByTestId('camera-chase').check();
  await startRun(page, 'scooter');
  await expect(page.getByTestId('hud-camera')).toHaveAttribute('data-value', 'chase');
  expect(problems).toEqual([]);
});

test('free-look: holding C and moving the mouse turns the paused view, and a drag on empty space keeps the car driving', async ({ page }) => {
  const problems = watchProblems(page);
  await startRun(page, 'car-sedan');
  const canvas = page.locator('canvas').first();
  await page.keyboard.press(KEY.pause);
  await expect(page.getByTestId('pause-overlay')).toBeVisible();
  await page.mouse.move(400, 300);
  // A still picture first, so the change below can only be the look.
  await expect.poll(async () => {
    const a = await canvas.screenshot();
    await page.waitForTimeout(300);
    return a.equals(await canvas.screenshot());
  }).toBe(true);
  const before = await canvas.screenshot();
  // The key path redraws while paused: the loop draws nothing, so any change is the look.
  await page.keyboard.down(KEY.look);
  await page.mouse.move(700, 300, { steps: 10 });
  await expect.poll(async () => (await canvas.screenshot()).equals(before)).toBe(false);
  await page.keyboard.up(KEY.look);
  await page.keyboard.press(KEY.pause);
  await expect(page.getByTestId('pause-overlay')).toHaveCount(0);

  // A mouse drag that starts on empty HUD space turns the view. The running picture is never quite
  // still (traffic, the idling car), so the turn must change far more of it than the same time
  // standing does.
  const hud = /** @type {{x: number, y: number, width: number, height: number}} */ (await page.getByTestId('hud-controls').boundingBox());
  await page.mouse.move(hud.x + hud.width / 2, hud.y + hud.height / 3);
  const standing = await canvas.screenshot();
  await page.waitForTimeout(500);
  const idle = await changedShare(page, standing, await canvas.screenshot());
  await page.mouse.down();
  await page.mouse.move(hud.x + hud.width / 2 + 200, hud.y + hud.height / 3, { steps: 10 });
  const turned = await changedShare(page, standing, await canvas.screenshot());
  await page.mouse.up();
  expect(turned).toBeGreaterThan(Math.max(0.1, idle * 3));

  // W still drives the car during a drag.
  await page.keyboard.down(KEY.throttle);
  await page.mouse.move(hud.x + hud.width / 2, hud.y + hud.height / 3);
  await page.mouse.down();
  await page.mouse.move(hud.x + hud.width / 2 + 200, hud.y + hud.height / 3, { steps: 10 });
  await expect.poll(() => value(page, 'hud-throttle')).toBe(1);
  await expect.poll(async () => Number(await page.getByTestId('hud-speed').innerText())).toBeGreaterThan(0);
  await page.mouse.up();
  await page.keyboard.up(KEY.throttle);
  expect(problems).toEqual([]);
});

test('an unknown stored camera mode gives the chase camera', async ({ page }) => {
  await page.addInitScript(([key]) => localStorage.setItem(key, 'drone'), [CAMERA_MODE_STORAGE_KEY]);
  await page.goto('/#/');
  await expect(page.getByTestId('camera-chase')).toBeChecked();
  await startRun(page, 'car-sedan');
  await expect(page.getByTestId('hud-camera')).toHaveAttribute('data-value', 'chase');
});

test('the preset chosen on the home page survives a reload and a restart', async ({ page }) => {
  const problems = watchProblems(page);
  await page.goto('/#/');
  await page.getByTestId('preset-real').check();
  await page.reload();
  await expect(page.getByTestId('preset-real')).toBeChecked();
  await startRun(page, 'car-sedan');
  await expect(page.getByTestId('hud-gear')).toHaveText('N');
  await page.keyboard.press(KEY.pause);
  await expect(page.getByTestId('pause-preset')).toContainText('Điều khiển: Thực tế');
  await page.getByTestId('pause-restart').click();
  await expect(page.getByTestId('pause-overlay')).toHaveCount(0);
  await page.keyboard.press(KEY.gearUp);
  await expect(page.getByTestId('hud-gear')).toHaveText('1');
  await page.keyboard.press(KEY.pause);
  await page.getByTestId('pause-restart').click();
  await expect(page.getByTestId('hud-gear')).toHaveText('N');
  await page.keyboard.press(KEY.pause);
  await expect(page.getByTestId('pause-preset')).toContainText('Thực tế');
  expect(problems).toEqual([]);
});

test.describe('touch', () => {
  test.use({ hasTouch: true });

  test('tapping the throttle, the left indicator and the lights does what their keys do, and hides the badges', async ({ page }) => {
    const problems = watchProblems(page);
    await startRun(page, 'car-sedan');
    const cdp = await page.context().newCDPSession(page);

    /**
     * Holds a real touch on an element for a while.
     * @param {string} action `data-action` of the element.
     * @param {number} ms Hold time.
     * @param {() => Promise<void>} [during] Check made while the touch is down.
     */
    const touchHold = async (action, ms, during) => {
      const { x, y } = await centre(page.locator(`[data-action="${action}"]`));
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y, id: 1 }] });
      await page.waitForTimeout(ms);
      await during?.();
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    };
    const tap = async (/** @type {string} */ action) => {
      const { x, y } = await centre(page.locator(`[data-action="${action}"]`));
      await page.touchscreen.tap(x, y);
    };
    const badge = page.locator('[data-badge="throttle"]');

    // Throttle: a held touch and a held W both reach full throttle and fall back to 0.
    await touchHold('throttle', 600, async () => {
      await expect.poll(() => value(page, 'hud-throttle')).toBe(1);
    });
    await expect.poll(() => value(page, 'hud-throttle')).toBe(0);
    await expect(badge).toBeHidden();
    await page.keyboard.down(KEY.throttle);
    await expect.poll(() => value(page, 'hud-throttle')).toBe(1);
    await page.keyboard.up(KEY.throttle);
    await expect.poll(() => value(page, 'hud-throttle')).toBe(0);
    await expect(badge).toBeVisible();

    // Left indicator: a tap toggles it as Z does.
    await tap('signalLeft');
    await expect(page.getByTestId('hud-indicator-left')).toHaveAttribute('data-on', 'true');
    await expect(badge).toBeHidden();
    await page.keyboard.press(KEY.signalLeft);
    await expect(page.getByTestId('hud-indicator-left')).toHaveAttribute('data-on', 'false');
    await expect(badge).toBeVisible();
    await tap('signalLeft');
    await expect(page.getByTestId('hud-indicator-left')).toHaveAttribute('data-on', 'true');
    await page.keyboard.press(KEY.signalLeft);

    // Lights: a tap cycles off → low as L does, and L cycles on to high.
    await tap('lightsCycle');
    await expect(page.getByTestId('hud-low-beam')).toHaveAttribute('data-on', 'true');
    await page.keyboard.press(KEY.lightsCycle);
    await expect(page.getByTestId('hud-high-beam')).toHaveAttribute('data-on', 'true');
    await expect(page.getByTestId('hud-low-beam')).toHaveAttribute('data-on', 'false');
    await tap('lightsCycle');
    await expect(page.getByTestId('hud-high-beam')).toHaveAttribute('data-on', 'false');
    await page.keyboard.press(KEY.lightsCycle);
    await expect(page.getByTestId('hud-low-beam')).toHaveAttribute('data-on', 'true');
    expect(problems).toEqual([]);
  });

  test('holding the Đơn giản scooter brake lever by touch applies both brakes, as S does', async ({ page }) => {
    const problems = watchProblems(page);
    await startRun(page, 'scooter');
    const cdp = await page.context().newCDPSession(page);
    const { x, y } = await centre(page.locator('[data-action="brake"]'));
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y, id: 1 }] });
    await expect.poll(() => value(page, 'hud-brake-front')).toBeGreaterThan(0);
    await expect.poll(() => value(page, 'hud-brake-rear')).toBeGreaterThan(0);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await expect.poll(() => value(page, 'hud-brake-front')).toBe(0);
    await expect.poll(() => value(page, 'hud-brake-rear')).toBe(0);
    expect(problems).toEqual([]);
  });

  test('tapping Số − and Số + on the car steps the selector down and up, as K and I do', async ({ page }) => {
    const problems = watchProblems(page);
    // Đơn giản: the car starts in D on the selector R, N, D.
    await startRun(page, 'car-sedan');
    const knob = page.getByTestId('hud-gear-lever');
    await expect(knob).toHaveText('D');
    const tap = async (/** @type {'gearUp' | 'gearDown'} */ action) => {
      const { x, y } = await centre(page.locator(`[data-action="${action}"]`));
      await page.touchscreen.tap(x, y);
    };
    await tap('gearDown');
    await expect(knob).toHaveText('N');
    await tap('gearDown');
    await expect(knob).toHaveText('R');
    await expect(page.getByTestId('hud-gear')).toHaveText('R');
    await tap('gearUp');
    await expect(knob).toHaveText('N');
    await tap('gearUp');
    await expect(knob).toHaveText('D');
    expect(problems).toEqual([]);
  });

  test('the throttle takes a touch hold after a restart, even with a finger still down from the last run', async ({ page }) => {
    const problems = watchProblems(page);
    await startRun(page, 'scooter');
    const cdp = await page.context().newCDPSession(page);
    const throttle = await centre(page.locator('[data-action="throttle"]'));
    /**
     * Sends the touch points down now (pressing new ids) or lifts the listed ones.
     * @param {'touchStart' | 'touchEnd'} type Event.
     * @param {{x: number, y: number, id: number}[]} touchPoints Points down after a start, or lifted by an end.
     * @returns {Promise<unknown>} The CDP reply.
     */
    const touch = (type, touchPoints) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints });
    // The HUD stands still while paused, so the throttle is read only while the run is going.
    const throttleIs = (/** @type {number} */ want, /** @type {string} */ message) => expect.poll(() => value(page, 'hud-throttle'), { message }).toBe(want);

    // Finger 1 holds the throttle and finger 2 taps pause.
    await touch('touchStart', [{ ...throttle, id: 1 }]);
    await throttleIs(1, 'finger 1 holds the throttle');
    const pause = await centre(page.getByTestId('hud-pause'));
    await touch('touchStart', [{ ...throttle, id: 1 }, { ...pause, id: 2 }]);
    await touch('touchEnd', [{ ...pause, id: 2 }]);
    await expect(page.getByTestId('pause-overlay')).toBeVisible();
    // Chơi lại, with finger 1 still on the throttle. A tap by a second finger fires no click, so
    // the click is dispatched on the button itself.
    await page.getByTestId('pause-restart').dispatchEvent('click');
    await expect(page.getByTestId('pause-overlay')).toHaveCount(0);
    await throttleIs(0, 'the new run starts with the throttle released');

    // A new finger on the throttle drives the new run; lifting every finger releases it.
    await touch('touchStart', [{ ...throttle, id: 1 }, { x: throttle.x, y: throttle.y - 20, id: 3 }]);
    await throttleIs(1, 'a new touch holds the throttle of the new run');
    await touch('touchEnd', [{ ...throttle, id: 1 }, { x: throttle.x, y: throttle.y - 20, id: 3 }]);
    await throttleIs(0, 'lifting every finger releases the throttle');

    // A one-finger pause and restart leaves the throttle working too.
    await page.touchscreen.tap(pause.x, pause.y);
    await expect(page.getByTestId('pause-overlay')).toBeVisible();
    const restart = await centre(page.getByTestId('pause-restart'));
    await page.touchscreen.tap(restart.x, restart.y);
    await expect(page.getByTestId('pause-overlay')).toHaveCount(0);
    await touch('touchStart', [{ ...throttle, id: 4 }]);
    await throttleIs(1, 'a hold after a one-finger restart');
    await touch('touchEnd', [{ ...throttle, id: 4 }]);
    await throttleIs(0, 'released');
    expect(problems).toEqual([]);
  });

  test('holding R and holding the Lùi button push the stopped scooter back alike, and it stops on release', async ({ page }) => {
    const problems = watchProblems(page);
    await startRun(page, 'scooter');
    const button = page.getByTestId('hud-push-back');
    const chip = page.getByTestId('hud-reverse');
    await expect(button).toHaveAttribute('data-on', 'false');
    await expect(chip).toHaveCount(0);
    const cdp = await page.context().newCDPSession(page);
    const { x, y } = await centre(page.locator('[data-action="pushBack"]'));
    for (const [how, down, up] of /** @type {const} */ ([
      ['R', () => page.keyboard.down(KEY.pushBack), () => page.keyboard.up(KEY.pushBack)],
      [
        'Lùi',
        () => cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y, id: 1 }] }),
        () => cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }),
      ],
    ])) {
      await down();
      // The push acts: the frame gear reads R, so the button lights and the speed panel shows LÙI.
      await expect(button, how).toHaveAttribute('data-on', 'true');
      await expect(chip, how).toBeVisible();
      await expect.poll(async () => Number(await page.getByTestId('hud-speed').innerText()), { message: how }).toBeGreaterThan(0);
      await up();
      // Feet down: the push ends and the scooter stands still again.
      await expect(button, how).toHaveAttribute('data-on', 'false');
      await expect(chip, how).toHaveCount(0);
      await expect.poll(async () => Number(await page.getByTestId('hud-speed').innerText()), { message: how, timeout: 3000 }).toBe(0);
    }
    expect(problems).toEqual([]);
  });
});

test.describe('run modes', () => {
  /**
   * Starts tutorial 01 by car in a run mode from the home page.
   * @param {import('@playwright/test').Page} page Page.
   * @param {'scored' | 'free'} mode Run mode.
   */
  const startIn = async (page, mode) => {
    await page.goto('/#/');
    await page.getByTestId('vehicle-car-sedan').check();
    await page.getByTestId('map-tutorial-01-co-ban').check();
    await page.getByTestId(`mode-${mode}`).check();
    await page.getByTestId('start-button').click();
    await expect(page.getByTestId('hud')).toBeVisible();
    await expect(page.getByTestId('hud-speed')).not.toHaveText('');
  };

  test('Lái tự do: no score and no nav arrow; pause, then Thoát shows the free summary', async ({ page }) => {
    const problems = watchProblems(page);
    await startIn(page, 'free');
    await expect(page).toHaveURL(/mode=free/u);
    await expect(page.getByTestId('hud-tally')).toHaveText('0 lỗi');
    await expect(page.getByTestId('hud-score')).toHaveCount(0);
    await expect(page.getByTestId('hud-nav')).toHaveCount(0);
    await page.keyboard.press(KEY.pause);
    await expect(page.getByTestId('pause-quit')).toHaveText('Thoát');
    await page.getByTestId('pause-quit').click();
    await expect(page.getByTestId('result-screen')).toHaveAttribute('data-mode', 'free');
    await expect(page.getByTestId('result-title')).toHaveText('Kết thúc lái tự do');
    await expect(page.getByTestId('result-score')).toHaveCount(0);
    await expect(page.getByTestId('result-licence')).toHaveCount(0);
    expect(problems).toEqual([]);
  });

  test('Chấm điểm stays the default and unchanged: score, nav arrow, Kết thúc lượt chơi and a scored result', async ({ page }) => {
    const problems = watchProblems(page);
    await page.goto('/#/');
    await expect(page.getByTestId('mode-scored')).toBeChecked();
    await startIn(page, 'scored');
    await expect(page.getByTestId('hud-score')).toBeVisible();
    await expect(page.getByTestId('hud-nav')).toBeVisible();
    await expect(page.getByTestId('hud-tally')).toHaveCount(0);
    await page.keyboard.press(KEY.pause);
    await expect(page.getByTestId('pause-quit')).toHaveText('Kết thúc lượt chơi');
    await page.getByTestId('pause-quit').click();
    await expect(page.getByTestId('result-screen')).toHaveAttribute('data-mode', 'scored');
    await expect(page.getByTestId('result-title')).toHaveText('Kết quả');
    await expect(page.getByTestId('result-score')).toBeVisible();
    await expect(page.getByTestId('result-ended-by')).toHaveText('Bỏ cuộc');
    expect(problems).toEqual([]);
  });
});

/**
 * @typedef {{x: number, y: number, w: number, h: number}} Box
 */

/**
 * Whether two boxes share some area.
 * @param {Box} a Box.
 * @param {Box} b Box.
 * @returns {boolean} Overlap.
 */
const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/**
 * Reads the boxes of the on-screen controls, the speed panel and the toast stack at its reserved
 * size (its width and its capped height).
 * @param {import('@playwright/test').Page} page Page.
 * @returns {Promise<{controls: ({actions: string[]} & Box)[], speed: Box, toasts: Box, topLeft: Box, keepClear: ({name: string} & Box)[], viewport: {w: number, h: number}}>} Layout.
 */
function readLayout(page) {
  return page.evaluate(() => {
    /**
     * @param {Element} el Element.
     * @returns {{x: number, y: number, w: number, h: number}} Box.
     */
    const boxOf = (el) => {
      const r = el.getBoundingClientRect();
      return { x: r.left, y: r.top, w: r.width, h: r.height };
    };
    const stack = /** @type {Element} */ (document.querySelector('[data-testid="toast-stack"]'));
    return {
      controls: [...document.querySelectorAll('[data-action]')].map((el) => ({
        actions: /** @type {string} */ (el.getAttribute('data-action')).split(' '),
        ...boxOf(el),
      })),
      speed: boxOf(/** @type {Element} */ (document.querySelector('[data-testid="hud-speed-panel"]'))),
      toasts: { ...boxOf(stack), h: Number.parseFloat(getComputedStyle(stack).maxHeight) },
      topLeft: boxOf(/** @type {Element} */ (document.querySelector('[data-testid="hud-readouts"]'))),
      // What the toast stack must keep clear of besides the controls: the top-right row (the voice
      // button included) and every visible key badge.
      keepClear: [
        { name: 'top buttons', ...boxOf(/** @type {Element} */ (document.querySelector('[data-testid="hud-top-buttons"]'))) },
        ...[...document.querySelectorAll('[data-badge]')]
          .filter((el) => el.getClientRects().length > 0)
          .map((el) => ({ name: `badge ${el.getAttribute('data-badge')}`, ...boxOf(el) })),
      ],
      viewport: { w: window.innerWidth, h: window.innerHeight },
    };
  });
}

/**
 * Box of the speed panel with a three-digit speed written into its readout, read before the next
 * render can rewrite it, and whether the readout still lies inside the panel with nothing spilling out.
 * @param {import('@playwright/test').Page} page Page.
 * @returns {Promise<Box & {inside: boolean}>} Box and fit.
 */
function readFastSpeedPanel(page) {
  return page.evaluate(() => {
    const readout = /** @type {Element} */ (document.querySelector('[data-testid="hud-speed"]'));
    readout.textContent = '188';
    const panel = /** @type {Element} */ (document.querySelector('[data-testid="hud-speed-panel"]'));
    const r = panel.getBoundingClientRect();
    const t = readout.getBoundingClientRect();
    const inside = t.left >= r.left && t.right <= r.right && panel.scrollWidth <= panel.clientWidth;
    return { x: r.left, y: r.top, w: r.width, h: r.height, inside };
  });
}

/** Widest the car's speed panel may be on a landscape phone, so it fits left of the stalk. */
const CAR_SPEED_PANEL_MAX_W = 218;

/**
 * Widest row of bottom controls and speed panel, the HUD box each vehicle needs, from the clamp
 * bounds in `hud.svelte`: car 340 + 408 px, scooter 356 + 384 px (its right side holds the grip
 * column, the Lùi push-back button and the speed panel). The layout test measures the row.
 */
const MIN_HUD_W = { car: 748, motorbike: 740 };

/**
 * Viewports of the layout test. On the narrower ones the HUD box is too narrow for the groups on
 * both sides of a centred steering, so the row shifts left and only containment is checked there.
 * At 774 × 390 the HUD box is 750 px, the box a notched 844 px phone leaves inside its safe-area
 * insets, with 2 px to spare for the car and 10 px for the scooter: it pins that tight case.
 */
const LAYOUT_VIEWPORTS = [
  { width: 1280, height: 720, centred: true },
  { width: 1100, height: 600, centred: true },
  { width: 844, height: 390, centred: true },
  { width: 800, height: 360, centred: false },
  { width: 774, height: 390, centred: false },
];

for (const { centred, ...viewport } of LAYOUT_VIEWPORTS) {
  test.describe(`layout at ${viewport.width} × ${viewport.height}`, () => {
    test.use({ viewport });

    for (const [vehicleId, legalClass] of /** @type {const} */ ([
      ['car-sedan', 'car'],
      ['scooter', 'motorbike'],
    ])) {
      for (const preset of /** @type {const} */ (['simple', 'real'])) {
        test(`${vehicleId} on ${preset}: the controls of the layout, at least 56 px, overlapping nothing, in cabin order around the steering`, async ({ page }) => {
          await page.addInitScript(([key, value]) => localStorage.setItem(key, value), [CONTROL_PRESET_STORAGE_KEY, preset]);
          await startRun(page, vehicleId);
          const zones = controlLayout(legalClass, preset);
          const layout = await readLayout(page);
          expect(Number.isFinite(layout.toasts.h) && layout.toasts.h > 0).toBe(true);
          // Exactly the controls of the layout, each action once.
          const drawn = layout.controls.flatMap((c) => c.actions);
          expect([...drawn].sort()).toEqual([...layoutActions(zones)].sort());
          for (const c of layout.controls) {
            const name = c.actions.join(' ');
            expect(c.x, name).toBeGreaterThanOrEqual(0);
            expect(c.y, name).toBeGreaterThanOrEqual(0);
            expect(c.x + c.w, name).toBeLessThanOrEqual(layout.viewport.w);
            expect(c.y + c.h, name).toBeLessThanOrEqual(layout.viewport.h);
            expect(c.w, name).toBeGreaterThanOrEqual(56);
            expect(c.h, name).toBeGreaterThanOrEqual(56);
            expect(overlap(c, layout.speed), `${name} on the speed panel`).toBe(false);
            expect(overlap(c, layout.toasts), `${name} on the toast stack`).toBe(false);
          }
          // The toast stack sits at the top right, clear of the speed panel, the top-left score or
          // tally box, the top-right buttons and every key badge.
          expect(layout.toasts.x + layout.toasts.w, 'the toast stack right edge').toBeLessThanOrEqual(layout.viewport.w);
          const buttons = layout.keepClear[0];
          if (layout.viewport.h <= 480) {
            expect(layout.toasts.x + layout.toasts.w, 'the toast stack left of the top-right buttons').toBeLessThanOrEqual(buttons.x);
          } else {
            expect(Math.abs(layout.toasts.x + layout.toasts.w - (buttons.x + buttons.w)), 'the toast stack right edge under the buttons').toBeLessThanOrEqual(1);
          }
          expect(overlap(layout.toasts, layout.speed), 'the toast stack on the speed panel').toBe(false);
          expect(overlap(layout.toasts, layout.topLeft), 'the toast stack on the top-left readouts').toBe(false);
          for (const k of layout.keepClear) expect(overlap(layout.toasts, k), `the toast stack on the ${k.name}`).toBe(false);
          // The row of bottom controls and the speed panel is as wide as the documented minimum.
          const row = [...layout.controls.filter((c) => !c.actions.some((a) => zones.top.includes(/** @type {never} */ (a)))), layout.speed];
          const rowW = Math.max(...row.map((b) => b.x + b.w)) - Math.min(...row.map((b) => b.x));
          expect(rowW, 'the width of the control row').toBeCloseTo(MIN_HUD_W[legalClass], 0);
          for (let i = 0; i < layout.controls.length; i += 1) {
            for (let j = i + 1; j < layout.controls.length; j += 1) {
              const [a, b] = [layout.controls[i], layout.controls[j]];
              expect(overlap(a, b), `${a.actions.join(' ')} on ${b.actions.join(' ')}`).toBe(false);
            }
          }

          /**
           * @param {string} action Action.
           * @returns {Box} Box of its control.
           */
          const boxOf = (action) => {
            const c = layout.controls.find((x) => x.actions.includes(action));
            if (!c) throw new Error(`no control for ${action}`);
            return c;
          };
          const cx = (/** @type {Box} */ b) => b.x + b.w / 2;
          const right = (/** @type {Box} */ b) => b.x + b.w;
          const steering = boxOf('steerLeft');
          const stalkLeft = Math.min(...zones.stalk.flat().map((a) => cx(boxOf(a))));
          const stalkRight = Math.max(...zones.stalk.flat().map((a) => right(boxOf(a))));
          // The steering in the middle of the screen, the stalk immediately on its left.
          if (centred) expect(Math.abs(cx(steering) - layout.viewport.w / 2)).toBeLessThanOrEqual(2);
          else expect(cx(steering)).toBeLessThanOrEqual(layout.viewport.w / 2);
          // The speed panel inside the screen, and as wide with a three-digit speed as at a standstill.
          expect(layout.speed.x, 'the speed panel left edge').toBeGreaterThanOrEqual(0);
          expect(layout.speed.x + layout.speed.w, 'the speed panel right edge').toBeLessThanOrEqual(layout.viewport.w);
          const fastSpeed = await readFastSpeedPanel(page);
          expect(fastSpeed.w, 'the speed panel width at three digits').toBe(layout.speed.w);
          expect(fastSpeed.x, 'the speed panel left edge at three digits').toBe(layout.speed.x);
          expect(fastSpeed.inside, 'a three-digit speed inside the speed panel').toBe(true);
          expect(stalkLeft).toBeLessThan(cx(steering));
          expect(stalkRight).toBeLessThanOrEqual(steering.x);
          // The left hand lever sits next to the left end of the steering.
          for (const lever of zones.leftLever) {
            expect(cx(boxOf(lever))).toBeLessThan(cx(steering));
            expect(right(boxOf(lever))).toBeLessThanOrEqual(steering.x);
            expect(steering.x - right(boxOf(lever))).toBeLessThanOrEqual(16);
          }
          for (const horn of zones.horn) {
            expect(cx(boxOf(horn))).toBeGreaterThan(cx(steering));
            expect(boxOf(horn).x).toBeGreaterThanOrEqual(right(steering));
          }
          if (legalClass === 'car') {
            // Left to right as in a cabin: steering, brake, throttle, then the gear lever and console.
            expect(cx(steering)).toBeLessThan(cx(boxOf('brake')));
            expect(cx(boxOf('brake'))).toBeLessThan(cx(boxOf('throttle')));
            // The pedals sit next to the wheel: the brake pedal starts just right of the horn.
            for (const horn of zones.horn) expect(boxOf('brake').x - right(boxOf(horn))).toBeLessThanOrEqual(16);
            for (const c of [...zones.gears, ...zones.console]) expect(cx(boxOf(c))).toBeGreaterThan(cx(boxOf('throttle')));
            // The gear lever: Số + over Số − in one column, the handbrake right of it.
            const [up, down] = [boxOf('gearUp'), boxOf('gearDown')];
            expect(Math.abs(cx(up) - cx(down))).toBeLessThanOrEqual(1);
            expect(up.y + up.h).toBeLessThanOrEqual(down.y);
            expect(cx(boxOf('handbrake'))).toBeGreaterThan(cx(up));
            await expect(page.getByTestId('hud-gear')).toBeVisible();
            await expect(page.getByTestId('hud-gear-lever')).toHaveText(await page.getByTestId('hud-gear').innerText());
            if (viewport.width === 844) expect(layout.speed.w, 'the car speed panel width').toBeLessThanOrEqual(CAR_SPEED_PANEL_MAX_W);
          } else {
            // The right end of the handlebar starts with the throttle grip; on Thực tế the front brake
            // lever sits over it, on Đơn giản the grip is alone, since the one brake is the left lever.
            const throttle = boxOf('throttle');
            expect(throttle.x).toBeGreaterThanOrEqual(right(steering));
            expect(throttle.x - right(steering)).toBeLessThanOrEqual(16);
            if (preset === 'real') {
              const brake = boxOf('brake');
              expect(Math.abs(cx(brake) - cx(throttle))).toBeLessThanOrEqual(1);
              expect(brake.y + brake.h).toBeLessThanOrEqual(throttle.y);
            } else {
              expect(zones.rightGrip).toEqual(['throttle']);
            }
            // The hazard switch in the top row of the switch cluster, left of the handlebar.
            expect(cx(boxOf('hazard'))).toBeLessThan(cx(steering));
            expect(Math.abs(boxOf('hazard').y - boxOf('lightsCycle').y)).toBeLessThanOrEqual(1);
            await expect(page.getByTestId('hud-gear')).toHaveCount(0);
            // The Lùi push-back button between the grip column and the speed panel.
            const push = boxOf('pushBack');
            expect(push.x).toBeGreaterThanOrEqual(right(throttle));
            expect(right(push)).toBeLessThanOrEqual(layout.speed.x);
          }
          await expect(page.getByTestId('hud-steer')).toHaveAttribute('data-shape', legalClass === 'car' ? 'wheel' : 'handlebar');
        });
      }
    }
  });
}

// The widest top-right row (voice, camera and pause buttons) leaves the toast stack the least room
// on a landscape phone; tutorial 02 is a map with voice cues, so it shows the voice button.
for (const viewport of [
  { width: 774, height: 390 },
  { width: 800, height: 360 },
]) {
  test.describe(`the toast stack beside the voice button at ${viewport.width} × ${viewport.height}`, () => {
    test.use({ viewport });

    test('stays left of the top-right row and clear of the readouts, running and paused', async ({ page }) => {
      const problems = watchProblems(page);
      await startRun(page, 'car-sedan', 'tutorial-02-nga-tu');
      await expect(page.getByTestId('hud-voice')).toBeVisible();
      for (const paused of [false, true]) {
        if (paused) {
          await page.keyboard.press(KEY.pause);
          await expect(page.getByTestId('pause-overlay')).toBeVisible();
        }
        const layout = await readLayout(page);
        const buttons = layout.keepClear[0];
        const state = paused ? 'paused' : 'running';
        expect(layout.toasts.x + layout.toasts.w, `${state}: left of the top-right row`).toBeLessThanOrEqual(buttons.x);
        expect(overlap(layout.toasts, layout.topLeft), `${state}: on the top-left readouts`).toBe(false);
        expect(overlap(layout.toasts, layout.speed), `${state}: on the speed panel`).toBe(false);
        for (const k of layout.keepClear) expect(overlap(layout.toasts, k), `${state}: on the ${k.name}`).toBe(false);
      }
      expect(problems).toEqual([]);
    });
  });
}

for (const viewport of [
  { width: 1280, height: 720 },
  { width: 1100, height: 600 },
  { width: 844, height: 390 },
  { width: 800, height: 360 },
]) {
  test.describe(`the map attribution at ${viewport.width} × ${viewport.height}`, () => {
    test.use({ viewport });

    for (const vehicleId of /** @type {const} */ (['car-sedan', 'scooter'])) {
      test(`stays readable under the ${vehicleId} controls on osm-pasteur`, async ({ page }) => {
        await page.addInitScript(([key]) => localStorage.setItem(key, 'real'), [CONTROL_PRESET_STORAGE_KEY]);
        await page.goto('/#/');
        await page.getByTestId(`vehicle-${vehicleId}`).check();
        await page.getByTestId('map-osm-pasteur').check();
        await page.getByTestId('start-button').click();
        // osm-pasteur with its traffic loads in about 2 s on an idle host and 9 s with the CPU
        // shared under software GL, past the default 5 s.
        await expect(page.getByTestId('hud')).toBeVisible({ timeout: 20_000 });
        const link = page.getByTestId('osm-attribution').locator('a');
        await expect(link).toBeVisible();
        const box = /** @type {Box} */ (await link.boundingBox().then((b) => (b ? { x: b.x, y: b.y, w: b.width, h: b.height } : null)));
        expect(box).not.toBeNull();
        const layout = await readLayout(page);
        for (const c of layout.controls) expect(overlap(c, box), `${c.actions.join(' ')} on the attribution`).toBe(false);
        expect(overlap(layout.speed, box), 'the speed panel on the attribution').toBe(false);
        // Nothing drawn over the link's centre either.
        const onTop = await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest('a')?.href ?? null, { x: box.x + box.w / 2, y: box.y + box.h / 2 });
        expect(onTop).toContain('openstreetmap.org');
      });
    }
  });
}

/** Title of the speeding breach toast. */
const SPEEDING_TITLE = 'Chạy quá tốc độ quy định';

/**
 * Makes the page release the throttle and pause the run as soon as a breach toast with the given
 * title is added, from a DOM observer inside the page rather than from the test process.
 * @param {import('@playwright/test').Page} page Page.
 * @param {string} title Breach title to wait for.
 * @returns {Promise<void>} Resolves once the observer is installed.
 */
function pauseOnBreach(page, title) {
  return page.evaluate(
    ([wanted, throttleKey, pauseKey]) => {
      const observer = new MutationObserver(() => {
        const titles = document.querySelectorAll('[data-testid="breach-toast"] [data-testid="breach-title"]');
        if (![...titles].some((t) => t.textContent?.trim() === wanted)) return;
        observer.disconnect();
        window.dispatchEvent(new KeyboardEvent('keyup', { code: throttleKey }));
        window.dispatchEvent(new KeyboardEvent('keydown', { code: pauseKey }));
      });
      observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    },
    [title, KEY.throttle, KEY.pause],
  );
}

test.describe('toasts on a landscape phone', () => {
  test.use({ viewport: { width: 844, height: 390 } });

  test('a real speeding toast shows in short form, fully inside the stack and above the speed arc', async ({ page }) => {
    test.setTimeout(120_000);
    const problems = watchProblems(page);
    await startRun(page, 'car-sedan');
    // Full throttle down the straight start of tutorial 01 runs over the limit. The page itself
    // releases the throttle and pauses in the same task that adds the speeding toast, before the
    // next frame steps the sim, so the car cannot reach the crosswalk or crash however slowly the
    // test process answers, and the layout is read on a still frame.
    await pauseOnBreach(page, SPEEDING_TITLE);
    await page.keyboard.down(KEY.throttle);
    await expect(page.getByTestId('pause-overlay')).toBeVisible({ timeout: 60_000 });
    await page.keyboard.up(KEY.throttle);
    const newest = page.getByTestId('toast-stack').locator('[data-testid="breach-toast"]:visible');
    await expect(newest).toHaveCount(1);
    await expect(newest.getByTestId('breach-title')).toHaveText(SPEEDING_TITLE);
    await expect(newest.getByTestId('breach-penalty-short')).toBeVisible();
    await expect(newest.getByTestId('breach-toast-details')).toBeHidden();
    const fit = await readToastFit(page);
    expect(fit.scroll).toBeLessThanOrEqual(fit.client);
    expect(fit.toastBottom).toBeLessThanOrEqual(fit.arcTop);
    // In the button row, left of the buttons, with the paused labels ("Tiếp tục") showing.
    const toastBox = /** @type {{x: number, y: number, width: number, height: number}} */ (await newest.boundingBox());
    const buttonsBox = /** @type {{x: number, y: number, width: number, height: number}} */ (await page.getByTestId('hud-top-buttons').boundingBox());
    expect(toastBox.x + toastBox.width).toBeLessThanOrEqual(buttonsBox.x);
    // A tap on the penalty line opens the details. The pause overlay covers the stack and toasts
    // expire on the wall clock, so the tap is dispatched on the button itself.
    await newest.getByTestId('breach-penalty-short').dispatchEvent('click');
    await expect(newest).toHaveAttribute('data-expanded', 'true');
    await expect(newest.getByTestId('breach-toast-details')).toBeVisible();
    expect(problems).toEqual([]);
  });
});

test('an empty or invalid stored preset gives Đơn giản', async ({ page }) => {
  await page.addInitScript(([key]) => localStorage.setItem(key, 'arcade'), [CONTROL_PRESET_STORAGE_KEY]);
  await page.goto('/#/');
  await expect(page.getByTestId('preset-simple')).toBeChecked();
});
