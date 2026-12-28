// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { MeterFrames } from './meterframes';

/** a display: runs the requested frames at its own rate */
let queue = new Map<number, FrameRequestCallback>();
let id = 0;
let now = 1000;
/** frames in which something was requested */
let woken = 0;

beforeEach(() => {
  queue = new Map();
  now = 1000;
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => (queue.set(++id, cb), id));
  vi.stubGlobal('cancelAnimationFrame', (n: number) => queue.delete(n));
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function display(seconds: number, hz = 60) {
  for (let i = 0; i < Math.round(seconds * hz); i++) {
    const step = 1000 / hz + (i % 2 ? 0.4 : -0.4); // jitter
    now += step;
    vi.advanceTimersByTime(step);
    const frames = queue;
    if (frames.size) woken++;
    queue = new Map();
    for (const cb of frames.values()) cb(now);
  }
}

/** a meter that keeps moving; returns the times it was drawn */
function moving(frames: MeterFrames) {
  const drawn: number[] = [];
  const tick = (t: number) => {
    drawn.push(t);
    frames.request(tick);
  };
  frames.request(tick);
  return drawn;
}

test.each([
  [60, 60],
  [30, 60],
  [25, 60],
  [20, 60],
  [15, 60],
  [1, 60],
  [60, 144],
  [30, 144],
])('%i redraws per second on a %i Hz display', (fps, hz) => {
  const drawn = moving(new MeterFrames(() => fps));
  display(10, hz);
  expect(Math.abs(drawn.length - fps * 10)).toBeLessThanOrEqual(Math.max(1, fps * 0.2));
});

test('between redraws the browser is not woken for every frame', () => {
  woken = 0;
  const drawn = moving(new MeterFrames(() => 15));
  display(4);
  expect(woken).toBeLessThanOrEqual(drawn.length * 2);
});

test('a display slower than the limit: every frame', () => {
  const drawn = moving(new MeterFrames(() => 60));
  display(2, 30);
  expect(drawn).toHaveLength(60);
});

test('all meters are drawn in the same frame, also one that starts later', () => {
  const frames = new MeterFrames(() => 20);
  const left = moving(frames);
  display(0.51);
  const right = moving(frames);
  display(1);
  expect(right.length).toBeGreaterThan(15);
  expect(left.slice(-right.length)).toEqual(right);
});

test('at rest no frames are requested; a restart respects the limit', () => {
  const frames = new MeterFrames(() => 10);
  const draw = vi.fn();
  frames.request(draw);
  frames.request(draw);
  display(0.02);
  expect(draw).toHaveBeenCalledTimes(1);
  expect(queue.size).toBe(0);
  frames.request(draw);
  display(0.05);
  expect(draw).toHaveBeenCalledTimes(1);
  display(0.1);
  expect(draw).toHaveBeenCalledTimes(2);
});

test('cancel: only that meter, and the loop ends with the last one', () => {
  const frames = new MeterFrames(() => 60);
  const a = vi.fn();
  const b = vi.fn();
  frames.request(a);
  frames.request(b);
  frames.cancel(a);
  expect(queue.size).toBe(1);
  frames.cancel(b);
  expect(queue.size).toBe(0);

  // also while it waits between two redraws
  const slow = new MeterFrames(() => 5);
  const again = vi.fn(() => slow.request(again));
  slow.request(again);
  display(0.05);
  slow.cancel(again);
  display(1);
  expect(again).toHaveBeenCalledTimes(1);
});
