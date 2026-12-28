// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Peak-hold marker for a vu bar: a new peak is held for `holdMs`, then falls at
 * `fallDbPerSec` until `floor`. A higher peak (than the falling marker) takes over at once.
 *
 * Framework-free and driven by explicit timestamps (ms, e.g. performance.now()): the shown
 * value is computed from the last peak and its time, so it doesn't depend on the frame rate.
 */
export type PeakHoldOptions = {
  /** ms the peak stays put; default 1500 */
  holdMs?: number;
  /** fall speed after the hold; default 20 dB/s */
  fallDbPerSec?: number;
  /** lowest value in dB; default -100 (levels FLOOR) */
  floor?: number;
};

export class PeakHold {
  readonly holdMs: number;
  readonly fallDbPerSec: number;
  readonly floor: number;

  #peak: number;
  #since = -Infinity;

  constructor(options: PeakHoldOptions = {}) {
    this.holdMs = options.holdMs ?? 1500;
    this.fallDbPerSec = options.fallDbPerSec ?? 20;
    this.floor = options.floor ?? -100;
    this.#peak = this.floor;
  }

  /** feeds a peak (dB) measured at `now`; returns the marker value at `now` */
  update(peak: number, now: number): number {
    if (Number.isFinite(peak) && peak >= this.at(now)) {
      this.#peak = peak;
      this.#since = now;
    }
    return this.at(now);
  }

  /** marker value (dB) at `now`; doesn't change state */
  at(now: number): number {
    const falling = now - this.#since - this.holdMs;
    if (falling <= 0) return this.#peak;
    return Math.max(this.floor, this.#peak - (this.fallDbPerSec * falling) / 1000);
  }

  /**
   * true when the marker is at or below `bottom` (the bottom of the scale; default the floor):
   * nothing to animate until the next update
   */
  settled(now: number, bottom = this.floor): boolean {
    return this.at(now) <= bottom;
  }

  reset() {
    this.#peak = this.floor;
    this.#since = -Infinity;
  }
}
