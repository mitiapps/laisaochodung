/**
 * The keyboard path of free-look: while the look key (C) is held, mouse movement turns the view.
 * The input mixer reports the hold (`onLook`), including its release on blur, a hidden tab and the
 * end of a run; this module turns the mouse movement of that hold into `look` calls. On the press it
 * asks for pointer lock, so the cursor never stops at the screen edge, and gives it back on the
 * release. Pointer lock is best effort: where the browser refuses it, or exits it (Esc), the mouse
 * still turns the view from its movement while the key is held. It reads mouse `pointermove`, not
 * `mousemove`: the HUD cancels `pointerdown`, which stops compatibility mouse events while a
 * button is down, so C plus a held button still turns the view.
 */

/**
 * Largest movement of one pointer event that counts, in CSS pixels. Browsers can report a spike
 * on the move right after the pointer locks or unlocks (the cursor jumping); a real mouse event is
 * far smaller, so a larger one is dropped instead of spinning the view.
 */
export const LOOK_MAX_EVENT_PX = 200;

/**
 * @typedef {object} FreeLookOptions
 * @property {EventTarget} target Where pointer movement arrives (the window).
 * @property {{pointerLockElement?: Element | null, exitPointerLock?: () => void} & Partial<Pick<EventTarget, 'addEventListener' | 'removeEventListener'>>} [doc]
 *   Document, for leaving pointer lock and hearing when the browser grants it.
 * @property {{requestPointerLock?: () => unknown}} [lockElement] Element to lock the pointer to.
 * @property {(move: {dx?: number, dy?: number, held: boolean}) => void} look Receives the movement
 *   in CSS pixels and whether the key still holds.
 */

/**
 * @typedef {object} FreeLook
 * @property {(held: boolean) => void} setHeld The look key went down (true) or up (false).
 * @property {() => void} dispose Releases the hold and removes the listener.
 */

/**
 * Creates the keyboard path of free-look.
 * @param {FreeLookOptions} options Options.
 * @returns {FreeLook} Free-look.
 */
export function createFreeLook({ target, doc, lockElement, look }) {
  let held = false;

  /** @param {Event} ev Pointer event. */
  const onMove = (ev) => {
    const e = /** @type {PointerEvent} */ (ev);
    if (e.pointerType !== 'mouse') return;
    const dx = Number.isFinite(e.movementX) ? e.movementX : 0;
    const dy = Number.isFinite(e.movementY) ? e.movementY : 0;
    if (Math.abs(dx) > LOOK_MAX_EVENT_PX || Math.abs(dy) > LOOK_MAX_EVENT_PX) return;
    if (dx !== 0 || dy !== 0) look({ dx, dy, held: true });
  };

  const lock = () => {
    try {
      const pending = lockElement?.requestPointerLock?.();
      // Newer browsers return a promise that rejects where the lock is refused.
      if (pending && typeof (/** @type {Promise<void>} */ (pending)).catch === 'function') {
        /** @type {Promise<void>} */ (pending).catch(() => {});
      }
    } catch {
      // Refused synchronously (older browsers, or no user activation): look without the lock.
    }
  };

  const unlock = () => {
    if (doc?.pointerLockElement && doc.pointerLockElement === lockElement) doc.exitPointerLock?.();
  };

  // The browser grants the lock asynchronously: after a quick tap of the key it can arrive once the
  // hold has already ended, so give back a lock that lands outside a hold.
  const onLockChange = () => {
    if (!held) unlock();
  };
  doc?.addEventListener?.('pointerlockchange', onLockChange);

  /** @param {boolean} next Held. */
  const setHeld = (next) => {
    if (next === held) return;
    held = next;
    if (held) {
      target.addEventListener('pointermove', onMove);
      lock();
      look({ held: true });
    } else {
      target.removeEventListener('pointermove', onMove);
      unlock();
      look({ held: false });
    }
  };

  return {
    setHeld,
    dispose() {
      setHeld(false);
      doc?.removeEventListener?.('pointerlockchange', onLockChange);
    },
  };
}
