/**
 * Swipe detection, a port of react-swipeable 7.0.2 (touch only, the defaults used by the React app):
 * - native passive touch listeners on the element, so touches stopped by child elements
 *   (the knobs call stopImmediatePropagation) never count as a swipe
 * - a swipe starts once the touch moved `delta` px from its start position,
 *   the direction is decided by the larger axis
 * - the callback for the direction is called on touchend
 */
export type SwipeDirection = 'Left' | 'Right' | 'Up' | 'Down';

export type SwipeOptions = {
  onSwipedLeft?: () => void;
  onSwipedRight?: () => void;
  onSwipedUp?: () => void;
  onSwipedDown?: () => void;
  /** min distance (px) before a swipe is tracked */
  delta?: number;
};

function getDirection(absX: number, absY: number, deltaX: number, deltaY: number): SwipeDirection {
  if (absX > absY) {
    return deltaX > 0 ? 'Right' : 'Left';
  }
  return deltaY > 0 ? 'Down' : 'Up';
}

export function swipe(node: HTMLElement, options: SwipeOptions) {
  let opts = options;
  let start = { x: 0, y: 0 };
  let swiping = false;
  let dir: SwipeDirection | undefined;

  function onStart(e: TouchEvent) {
    // if more than a single touch don't track
    if (e.touches.length > 1) return;
    start = { x: e.touches[0].clientX, y: e.touches[0].clientY };
    swiping = false;
    dir = undefined;
  }

  function onMove(e: TouchEvent) {
    // discount a swipe if additional touches are present
    if (e.touches.length > 1) return;
    const deltaX = e.touches[0].clientX - start.x,
      deltaY = e.touches[0].clientY - start.y;
    const absX = Math.abs(deltaX),
      absY = Math.abs(deltaY);
    // under delta and not swiping yet: skip
    if (absX < (opts.delta ?? 10) && absY < (opts.delta ?? 10) && !swiping) return;
    dir = getDirection(absX, absY, deltaX, deltaY);
    swiping = true;
  }

  function onEnd() {
    if (swiping && dir) {
      opts[`onSwiped${dir}`]?.();
    }
    swiping = false;
    dir = undefined;
  }

  const listeners = [
    ['touchstart', onStart],
    ['touchmove', onMove],
    ['touchend', onEnd],
  ] as const;
  for (const [type, handler] of listeners) node.addEventListener(type, handler, { passive: true });

  return {
    update(newOptions: SwipeOptions) {
      opts = newOptions;
    },
    destroy() {
      for (const [type, handler] of listeners) node.removeEventListener(type, handler);
    },
  };
}
