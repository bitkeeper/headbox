// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Meter ballistics: how fast a meter follows its input, like the physical meters it imitates.
 * Pure and driven by explicit time steps (ms), so results don't depend on the frame rate.
 * See docs/VU_METER_PLAN.md §4.10.
 *
 * - NeedleBallistics: the moving coil of a needle meter: a damped mass-spring system on the
 *   needle position, with about 1.5 % overshoot; it falls back the same way. The position is
 *   clamped by the end stops (0 and 1). A VU meter (IEC 60268-17) reaches 99 % of a step in
 *   300 ms; the app uses a faster needle (NEEDLE_INTEGRATION_MS), because a 300 ms needle lags
 *   the beat by 0.1–0.2 s.
 * - RmsBallistics: an RMS meter with 300 ms integration: exponential averaging of the power
 *   (mean square), 99 % in 300 ms both ways, no overshoot.
 * - MeterBallistics: one of the two, chosen by mode, with the output as a position on the
 *   meter scale (0..1). Only one meter set is shown at a time, so the view sets the mode.
 */
import { meterFraction } from './vuscale';

/**
 * Peak marker fall rate, PPM type I (IEC 60268-10, DIN 45406): 20 dB in 1.7 s.
 * The marker is held 1.5 s first (PeakHold).
 */
export const PPM_FALL_DB_PER_SEC = 20 / 1.7;

/** time to reach 99 % of a step for the rms meter (ms); also the VU meter standard */
export const INTEGRATION_MS = 300;

/**
 * time to reach 99 % of a step for the needle (ms). The VU standard is 300 ms, but then the
 * needle reaches 50 % only after 114 ms and visibly lags the beat. At 120 ms: 50 % after about
 * 46 ms, so it moves with the music and still swings like a needle (90 ms was also tried).
 */
export const NEEDLE_INTEGRATION_MS = 120;

/** needle damping ratio; 0.8 gives exp(-ζπ/√(1-ζ²)) ≈ 1.5 % overshoot */
export const NEEDLE_DAMPING = 0.8;

/** longest step the needle integrates at once (ms); longer frames are split */
const MAX_SUBSTEP_MS = 1;

/** unit step response of an under-damped 2nd order system at ωn·t = x */
function stepResponse(x: number, zeta: number): number {
  const wd = Math.sqrt(1 - zeta * zeta);
  return 1 - Math.exp(-zeta * x) * (Math.cos(wd * x) + (zeta / wd) * Math.sin(wd * x));
}

/** ωn·t at which the step response first reaches `level` (bisection over the first rise) */
function firstCrossing(level: number, zeta: number): number {
  const wd = Math.sqrt(1 - zeta * zeta);
  let lo = 0;
  let hi = Math.PI / wd; // the first peak; the response rises monotonically before it
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if (stepResponse(mid, zeta) < level) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

/** ωn·t at which a step reaches 99 % */
const NEEDLE_X99 = firstCrossing(0.99, NEEDLE_DAMPING);

export class NeedleBallistics {
  /** needle position, 0 (rest) .. 1 (full scale) */
  position = 0;
  #velocity = 0; // per ms
  /** natural frequency (rad/ms) */
  readonly #omega: number;

  /** `integrationMs`: time to reach 99 % of a step (300 = VU standard) */
  constructor(integrationMs = NEEDLE_INTEGRATION_MS) {
    this.#omega = NEEDLE_X99 / integrationMs;
  }

  /** moves the needle `dtMs` towards `target` (0..1); returns the new position */
  step(target: number, dtMs: number): number {
    const goal = Math.min(1, Math.max(0, Number.isFinite(target) ? target : 0));
    let left = Math.max(0, dtMs);
    while (left > 0) {
      const dt = Math.min(left, MAX_SUBSTEP_MS);
      left -= dt;
      // semi-implicit Euler: stable and accurate at 1 ms steps for ωn ≤ 0.08 rad/ms (≥ 50 ms)
      const w = this.#omega;
      const accel = w * w * (goal - this.position) - 2 * NEEDLE_DAMPING * w * this.#velocity;
      this.#velocity += accel * dt;
      this.position += this.#velocity * dt;
      // end stops: the needle can't swing past rest or full scale
      if (this.position < 0) {
        this.position = 0;
        this.#velocity = Math.max(0, this.#velocity);
      } else if (this.position > 1) {
        this.position = 1;
        this.#velocity = Math.min(0, this.#velocity);
      }
    }
    return this.position;
  }

  /** at rest on `target`: nothing to animate until the input changes */
  settled(target: number): boolean {
    return Math.abs(this.position - target) < 1e-4 && Math.abs(this.#velocity) < 1e-6;
  }

  reset(position = 0) {
    this.position = position;
    this.#velocity = 0;
  }
}

/** averaging time constant: e^(-300/τ) = 1 %, so τ = 300 / ln(100) ≈ 65 ms */
const RMS_TAU_MS = INTEGRATION_MS / Math.log(100);

export class RmsBallistics {
  #power: number;
  readonly #floor: number;

  /** `floor`: lowest level in dB, also the start value */
  constructor(floor = -100) {
    this.#floor = floor;
    this.#power = 10 ** (floor / 10);
  }

  /** shown level in dB */
  get level(): number {
    return Math.max(this.#floor, 10 * Math.log10(this.#power));
  }

  /** averages `dtMs` towards the input level (dB); returns the shown level in dB */
  step(inputDb: number, dtMs: number): number {
    const db = Number.isFinite(inputDb) ? Math.max(this.#floor, inputDb) : this.#floor;
    const target = 10 ** (db / 10);
    this.#power += (target - this.#power) * (1 - Math.exp(-Math.max(0, dtMs) / RMS_TAU_MS));
    return this.level;
  }

  /** within 0.05 dB of the input: nothing to animate until the input changes */
  settled(inputDb: number): boolean {
    const db = Number.isFinite(inputDb) ? Math.max(this.#floor, inputDb) : this.#floor;
    return Math.abs(this.level - db) < 0.05;
  }

  reset() {
    this.#power = 10 ** (this.#floor / 10);
  }
}

/** vu: needle meter (mass-spring, slight overshoot); rms: bar meter (power averaging) */
export type BallisticsMode = 'vu' | 'rms';

/**
 * The ballistics of the active meter, with the output as a position on the meter scale:
 * `step(levelDb, dtMs)` returns 0 (min) .. 1 (max). The VU needle moves on that scale, as a
 * physical needle does; the RMS meter averages the power and then maps the level to the scale.
 */
export class MeterBallistics {
  readonly mode: BallisticsMode;
  readonly #min: number;
  readonly #max: number;
  readonly #needle = new NeedleBallistics();
  readonly #rms: RmsBallistics;

  constructor(mode: BallisticsMode, min: number, max: number, floor = -100) {
    this.mode = mode;
    this.#min = min;
    this.#max = max;
    this.#rms = new RmsBallistics(floor);
  }

  get position(): number {
    return this.mode === 'vu' ? this.#needle.position : meterFraction(this.#rms.level, this.#min, this.#max);
  }

  step(levelDb: number, dtMs: number): number {
    if (this.mode === 'vu') return this.#needle.step(meterFraction(levelDb, this.#min, this.#max), dtMs);
    return meterFraction(this.#rms.step(levelDb, dtMs), this.#min, this.#max);
  }

  /** nothing to animate until the input changes */
  settled(levelDb: number): boolean {
    if (this.mode === 'vu') return this.#needle.settled(meterFraction(levelDb, this.#min, this.#max));
    return this.#rms.settled(levelDb) || Math.abs(this.position - meterFraction(levelDb, this.#min, this.#max)) < 1e-4;
  }
}
