import { describe, expect, it, vi } from 'vitest';
import { dragLook } from './drag-look.js';

/**
 * Dispatches a pointer event on `target`, bubbling to the layer.
 * @param {EventTarget} target Target.
 * @param {string} type Type.
 * @param {number} pointerId Pointer.
 * @param {number} [clientX] X.
 * @param {number} [clientY] Y.
 */
function pointer(target, type, pointerId, clientX = 0, clientY = 0) {
  target.dispatchEvent(Object.assign(new Event(type, { bubbles: true }), { pointerId, clientX, clientY }));
}

/**
 * A layer with one child control. Node `EventTarget`s do not bubble, so the child forwards its
 * events to the layer with the child as the target.
 * @returns {{layer: HTMLElement & {captured: number[]}, child: EventTarget}} Nodes.
 */
function nodes() {
  /** @type {number[]} */
  const captured = [];
  const layer = Object.assign(new EventTarget(), {
    captured,
    setPointerCapture: (/** @type {number} */ id) => captured.push(id),
  });
  const child = new EventTarget();
  for (const type of ['pointerdown', 'pointermove', 'pointerup']) {
    child.addEventListener(type, (e) => {
      const copy = Object.assign(new Event(type), { pointerId: /** @type {PointerEvent} */ (e).pointerId, clientX: 0, clientY: 0 });
      Object.defineProperty(copy, 'target', { value: child });
      layer.dispatchEvent(copy);
    });
  }
  return { layer: /** @type {never} */ (layer), child };
}

describe('dragLook', () => {
  it('looks with one pointer pressed on empty space, by its movement, until it lifts', () => {
    const { layer } = nodes();
    const onlook = vi.fn();
    dragLook(layer, onlook);
    pointer(layer, 'pointerdown', 1, 100, 100);
    expect(layer.captured).toEqual([1]);
    expect(onlook).toHaveBeenLastCalledWith({ held: true });
    pointer(layer, 'pointerdown', 2, 0, 0);
    pointer(layer, 'pointermove', 2, 50, 50);
    pointer(layer, 'pointermove', 1, 110, 96);
    expect(onlook).toHaveBeenLastCalledWith({ dx: 10, dy: -4, held: true });
    expect(onlook).toHaveBeenCalledTimes(2);
    pointer(layer, 'pointerup', 2);
    expect(onlook).toHaveBeenCalledTimes(2);
    pointer(layer, 'pointerup', 1);
    expect(onlook).toHaveBeenLastCalledWith({ held: false });
    pointer(layer, 'lostpointercapture', 1);
    expect(onlook).toHaveBeenCalledTimes(3);
  });

  it('never takes a pointer that starts on a control, and ends a drag when the layer is removed', () => {
    const { layer, child } = nodes();
    const onlook = vi.fn();
    const action = dragLook(layer, onlook);
    pointer(child, 'pointerdown', 7);
    expect(onlook).not.toHaveBeenCalled();
    expect(layer.captured).toEqual([]);
    pointer(layer, 'pointerdown', 3, 0, 0);
    pointer(layer, 'pointercancel', 3);
    expect(onlook).toHaveBeenLastCalledWith({ held: false });
    pointer(layer, 'pointerdown', 4, 0, 0);
    action.destroy();
    expect(onlook).toHaveBeenLastCalledWith({ held: false });
    expect(onlook).toHaveBeenCalledTimes(4);
    pointer(layer, 'pointerdown', 5, 0, 0);
    expect(onlook).toHaveBeenCalledTimes(4);
  });
});

describe('dragLook release', () => {
  it('ends a drag when the window loses focus or the tab goes hidden, and then takes a new one', () => {
    const win = new EventTarget();
    const doc = Object.assign(new EventTarget(), { defaultView: win, visibilityState: 'visible' });
    const layer = /** @type {HTMLElement} */ (/** @type {unknown} */ (Object.assign(new EventTarget(), { ownerDocument: doc, setPointerCapture: () => {} })));
    const onlook = vi.fn();
    const action = dragLook(layer, onlook);
    pointer(layer, 'pointerdown', 1);
    win.dispatchEvent(new Event('blur'));
    expect(onlook).toHaveBeenLastCalledWith({ held: false });
    pointer(layer, 'pointerdown', 2);
    expect(onlook).toHaveBeenLastCalledWith({ held: true });
    doc.visibilityState = 'hidden';
    doc.dispatchEvent(new Event('visibilitychange'));
    expect(onlook).toHaveBeenLastCalledWith({ held: false });
    expect(onlook).toHaveBeenCalledTimes(4);
    action.destroy();
    win.dispatchEvent(new Event('blur'));
    expect(onlook).toHaveBeenCalledTimes(4);
  });
});
