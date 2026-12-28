// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * The animation frames of the level meters, limited to a number of redraws per second
 * (docs/design/VU_METER_PLAN.md §4.11). One instance is shared by all meters, so left and right are
 * drawn in the same frame: with a limit each they could take turns and the browser would paint
 * twice as often.
 */
import { DEFAULT_METER_FPS, meterFps } from './meterfps.svelte';

/** a frame this much too early still counts (ms): frame times jitter around the display's rate */
const TOLERANCE_MS = 2;
/** until this long before the next redraw no frame is requested (ms): one frame of a 60 Hz display */
const FRAME_MS = 17;

type FrameCallback = (now: number) => void;

export class MeterFrames {
  readonly #fps: () => number;
  #waiting = new Set<FrameCallback>();
  /** in the callbacks: what they request is scheduled after the last one */
  #drawing = false;
  #frame = 0;
  #timer: ReturnType<typeof setTimeout> | null = null;
  /** when the next redraw is due (ms); kept while idle, so a restart respects the limit too */
  #due = 0;

  constructor(fps: () => number) {
    this.#fps = fps;
  }

  /** calls `callback` once, at the next redraw; requesting it again before that changes nothing */
  request(callback: FrameCallback) {
    this.#waiting.add(callback);
    if (!this.#drawing) this.#schedule(0);
  }

  cancel(callback: FrameCallback) {
    this.#waiting.delete(callback);
    if (this.#waiting.size > 0) return;
    if (this.#frame) cancelAnimationFrame(this.#frame);
    this.#frame = 0;
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
  }

  /**
   * the next frame, `wait` ms from now at the earliest. A timer for the wait, because requesting
   * every frame and skipping most of them still wakes up the browser at the display's rate
   */
  #schedule(wait: number) {
    if (this.#frame || this.#timer) return;
    if (wait > 0) {
      this.#timer = setTimeout(() => {
        this.#timer = null;
        this.#schedule(0);
      }, wait);
    } else {
      this.#frame = requestAnimationFrame(this.#tick);
    }
  }

  #tick = (now: number) => {
    this.#frame = 0;
    if (now >= this.#due - TOLERANCE_MS) {
      const interval = 1000 / this.#fps();
      // from the due time, not from now: the average is right for rates that don't divide the
      // display's rate too. Behind (idle, slow browser): from now, no catching up
      this.#due = now - this.#due < interval ? this.#due + interval : now + interval;
      const callbacks = this.#waiting;
      this.#waiting = new Set();
      this.#drawing = true;
      for (const callback of callbacks) callback(now);
      this.#drawing = false;
    }
    if (this.#waiting.size > 0) this.#schedule(this.#due - now - FRAME_MS);
  };
}

/** shared by all meters; off or not known yet: the default, for a needle still falling to rest */
export const meterFrames = new MeterFrames(() => meterFps() || DEFAULT_METER_FPS);
