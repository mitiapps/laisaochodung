import { describe, expect, it, vi } from 'vitest';
import { LOOK_MAX_EVENT_PX, createFreeLook } from './free-look.js';

/**
 * Dispatches a mouse move.
 * @param {EventTarget} target Target.
 * @param {number} movementX X movement.
 * @param {number} movementY Y movement.
 */
function move(target, movementX, movementY) {
  target.dispatchEvent(Object.assign(new Event('pointermove'), { pointerType: 'mouse', movementX, movementY }));
}

/**
 * @param {{requestPointerLock?: () => unknown}} [lockElement] Element to lock.
 * @returns {{freeLook: import('./free-look.js').FreeLook, target: EventTarget, doc: {pointerLockElement: unknown, exitPointerLock: import('vitest').Mock}, look: import('vitest').Mock}} Setup.
 */
function setup(lockElement = { requestPointerLock: vi.fn() }) {
  const target = new EventTarget();
  /** @type {{pointerLockElement: unknown, exitPointerLock: import('vitest').Mock}} */
  const doc = { pointerLockElement: null, exitPointerLock: vi.fn() };
  const look = vi.fn();
  const freeLook = createFreeLook({ target, doc: /** @type {never} */ (doc), lockElement, look });
  return { freeLook, target, doc, look };
}

describe('createFreeLook', () => {
  it('turns mouse movement into look calls only while held, locking the pointer for the hold', () => {
    const el = { requestPointerLock: vi.fn() };
    const { freeLook, target, doc, look } = setup(el);
    move(target, 5, 5);
    expect(look).not.toHaveBeenCalled();
    freeLook.setHeld(true);
    freeLook.setHeld(true);
    expect(el.requestPointerLock).toHaveBeenCalledTimes(1);
    expect(look.mock.calls).toEqual([[{ held: true }]]);
    doc.pointerLockElement = el;
    move(target, 12, -3);
    move(target, 0, 0);
    // A finger is the drag path's, not the key's.
    target.dispatchEvent(Object.assign(new Event('pointermove'), { pointerType: 'touch', movementX: 9, movementY: 9 }));
    // A lock or unlock spike is dropped.
    move(target, LOOK_MAX_EVENT_PX + 1, 0);
    move(target, 0, -LOOK_MAX_EVENT_PX - 1);
    expect(look).toHaveBeenLastCalledWith({ dx: 12, dy: -3, held: true });
    expect(look).toHaveBeenCalledTimes(2);
    freeLook.setHeld(false);
    expect(doc.exitPointerLock).toHaveBeenCalledTimes(1);
    expect(look).toHaveBeenLastCalledWith({ held: false });
    move(target, 5, 5);
    expect(look).toHaveBeenCalledTimes(3);
  });

  it('still looks when the pointer lock is refused, by a throw or a rejected promise, and leaves a lock it does not own alone', async () => {
    for (const requestPointerLock of [
      () => {
        throw new Error('NotAllowedError');
      },
      () => Promise.reject(new Error('NotAllowedError')),
      undefined,
    ]) {
      const { freeLook, target, doc, look } = setup({ requestPointerLock });
      freeLook.setHeld(true);
      await Promise.resolve();
      move(target, 3, 4);
      expect(look).toHaveBeenLastCalledWith({ dx: 3, dy: 4, held: true });
      doc.pointerLockElement = {};
      freeLook.dispose();
      expect(doc.exitPointerLock).not.toHaveBeenCalled();
      expect(look).toHaveBeenLastCalledWith({ held: false });
    }
  });

  it('gives back a pointer lock the browser grants after a quick tap has already ended the hold', () => {
    const el = { requestPointerLock: vi.fn() };
    const doc = Object.assign(new EventTarget(), { pointerLockElement: /** @type {unknown} */ (null), exitPointerLock: vi.fn() });
    const look = vi.fn();
    const freeLook = createFreeLook({ target: new EventTarget(), doc: /** @type {never} */ (doc), lockElement: el, look });
    freeLook.setHeld(true);
    // A lock granted during the hold stays.
    doc.pointerLockElement = el;
    doc.dispatchEvent(new Event('pointerlockchange'));
    expect(doc.exitPointerLock).not.toHaveBeenCalled();
    doc.pointerLockElement = null;
    doc.dispatchEvent(new Event('pointerlockchange'));
    // Released before the lock lands: nothing to exit yet.
    freeLook.setHeld(false);
    expect(doc.exitPointerLock).not.toHaveBeenCalled();
    doc.pointerLockElement = el;
    doc.dispatchEvent(new Event('pointerlockchange'));
    expect(doc.exitPointerLock).toHaveBeenCalledTimes(1);
    // Someone else's lock is left alone, and after dispose nothing is heard.
    doc.pointerLockElement = {};
    doc.dispatchEvent(new Event('pointerlockchange'));
    expect(doc.exitPointerLock).toHaveBeenCalledTimes(1);
    freeLook.dispose();
    doc.pointerLockElement = el;
    doc.dispatchEvent(new Event('pointerlockchange'));
    expect(doc.exitPointerLock).toHaveBeenCalledTimes(1);
  });
});
