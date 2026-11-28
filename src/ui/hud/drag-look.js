/**
 * Free-look by dragging: a Svelte action for the HUD control layer. A mouse button or one finger
 * pressed on empty space of the layer itself (not on a control inside it) captures that pointer
 * and reports its movement until it lifts, is cancelled or loses capture. Only one pointer looks
 * at a time, and fingers on a pedal or the steering are never taken, since their target is the
 * control. Removing the layer (a restart rebuilds it), the window losing focus and the tab going
 * hidden end a drag in progress, so a lost pointer up never leaves the view held.
 */

/**
 * @typedef {(move: {dx?: number, dy?: number, held: boolean}) => void} OnDragLook Receives the
 *   movement in CSS pixels and whether the drag still holds.
 */

/**
 * @param {HTMLElement} node Control layer.
 * @param {OnDragLook} onlook Handler.
 * @returns {{update: (next: OnDragLook) => void, destroy: () => void}} Action.
 */
export function dragLook(node, onlook) {
  let handler = onlook;
  /** @type {number | null} */
  let pointerId = null;
  let lastX = 0;
  let lastY = 0;

  const end = () => {
    if (pointerId === null) return;
    pointerId = null;
    handler({ held: false });
  };

  /** @param {PointerEvent} e Event. */
  const onDown = (e) => {
    if (e.target !== node || pointerId !== null) return;
    pointerId = e.pointerId;
    lastX = e.clientX;
    lastY = e.clientY;
    try {
      node.setPointerCapture(e.pointerId);
    } catch {
      // A pointer that is already gone cannot be captured; its up or cancel still ends the drag.
    }
    handler({ held: true });
  };

  /** @param {PointerEvent} e Event. */
  const onMove = (e) => {
    if (e.pointerId !== pointerId) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX;
    lastY = e.clientY;
    if (dx !== 0 || dy !== 0) handler({ dx, dy, held: true });
  };

  /** @param {PointerEvent} e Event. */
  const onEnd = (e) => {
    if (e.pointerId === pointerId) end();
  };

  node.addEventListener('pointerdown', onDown);
  node.addEventListener('pointermove', onMove);
  node.addEventListener('pointerup', onEnd);
  node.addEventListener('pointercancel', onEnd);
  node.addEventListener('lostpointercapture', onEnd);
  const doc = node.ownerDocument;
  const win = doc?.defaultView;
  const onVisibility = () => {
    if (doc?.visibilityState === 'hidden') end();
  };
  win?.addEventListener('blur', end);
  doc?.addEventListener('visibilitychange', onVisibility);

  return {
    update(next) {
      handler = next;
    },
    destroy() {
      node.removeEventListener('pointerdown', onDown);
      node.removeEventListener('pointermove', onMove);
      node.removeEventListener('pointerup', onEnd);
      node.removeEventListener('pointercancel', onEnd);
      node.removeEventListener('lostpointercapture', onEnd);
      win?.removeEventListener('blur', end);
      doc?.removeEventListener('visibilitychange', onVisibility);
      end();
    },
  };
}
