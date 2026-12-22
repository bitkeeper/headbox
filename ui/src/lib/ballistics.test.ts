// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test } from 'vitest';
import { MeterBallistics, NEEDLE_INTEGRATION_MS, NeedleBallistics, PPM_FALL_DB_PER_SEC, RmsBallistics } from './ballistics';

/** runs `ms` at a frame rate; calls `each` after every frame with the elapsed time */
function run(ms: number, fps: number, step: (dt: number) => void, each?: (t: number) => void) {
  const frame = 1000 / fps;
  for (let t = frame; t <= ms + 1e-9; t += frame) {
    step(frame);
    each?.(t);
  }
}

/** first time (ms, 1 ms resolution) at which `reached` holds */
function timeTo(make: () => { step: (dt: number) => number }, reached: (v: number) => boolean, limit = 2000) {
  const m = make();
  for (let t = 1; t <= limit; t++) if (reached(m.step(1))) return t;
  return Infinity;
}

describe('NeedleBallistics (VU, IEC 60268-17)', () => {
  const rise = (target: number) => {
    const n = new NeedleBallistics(300);
    return { step: (dt: number) => n.step(target, dt) };
  };

  test('a step reaches 99 % in 300 ms', () => {
    const t = timeTo(() => rise(0.6), (p) => p >= 0.99 * 0.6);
    expect(t).toBeGreaterThanOrEqual(295);
    expect(t).toBeLessThanOrEqual(305);
  });

  test('overshoot is about 1.5 %', () => {
    const n = new NeedleBallistics(300);
    let max = 0;
    run(1500, 1000, (dt) => n.step(0.6, dt), () => (max = Math.max(max, n.position)));
    const overshoot = (max - 0.6) / 0.6;
    expect(overshoot).toBeGreaterThan(0.01);
    expect(overshoot).toBeLessThan(0.02);
  });

  test('falls back as fast as it rises', () => {
    const fall = () => {
      const n = new NeedleBallistics(300);
      n.reset(0.8);
      return { step: (dt: number) => n.step(0.2, dt) };
    };
    // 99 % of the way from 0.8 down to 0.2
    const t = timeTo(fall, (p) => p <= 0.8 - 0.99 * 0.6);
    expect(t).toBeGreaterThanOrEqual(295);
    expect(t).toBeLessThanOrEqual(305);
  });

  test('settles on the target', () => {
    const n = new NeedleBallistics(300);
    run(3000, 60, (dt) => n.step(0.5, dt));
    expect(n.position).toBeCloseTo(0.5, 4);
    expect(n.settled(0.5)).toBe(true);
    expect(n.settled(0.6)).toBe(false);
  });

  test('end stops: never below rest or above full scale', () => {
    const n = new NeedleBallistics(300);
    let min = 1;
    let max = 0;
    run(1000, 60, (dt) => n.step(1, dt), () => (max = Math.max(max, n.position)));
    run(1000, 60, (dt) => n.step(0, dt), () => (min = Math.min(min, n.position)));
    expect(max).toBe(1);
    expect(min).toBe(0);
    expect(n.settled(0)).toBe(true);
  });

  test('the same movement at 30, 60 and 144 fps', () => {
    const at = (fps: number) => {
      const n = new NeedleBallistics(300);
      const samples: number[] = [];
      run(600, fps, (dt) => n.step(0.7, dt), (t) => {
        if (Math.abs(t - Math.round(t / 100) * 100) < 1000 / fps / 2) samples.push(n.position);
      });
      return n.position;
    };
    const p30 = at(30);
    expect(at(60)).toBeCloseTo(p30, 3);
    expect(at(144)).toBeCloseTo(p30, 3);
  });

  test('invalid input rests the needle', () => {
    const n = new NeedleBallistics(300);
    n.reset(0.5);
    run(2000, 60, (dt) => n.step(NaN, dt));
    expect(n.position).toBe(0);
  });
});

describe('RmsBallistics (300 ms integration, on the power)', () => {
  const towards = (from: number, to: number) => {
    const r = new RmsBallistics();
    r.step(from, 1e6); // settle on `from`
    return { step: (dt: number) => r.step(to, dt) };
  };

  test('starts at the floor', () => {
    expect(new RmsBallistics().level).toBe(-100);
  });

  test('a rise reaches 99 % of the power in 300 ms', () => {
    // 99 % of the power of -10 dB, from silence: -10 + 10·log10(0.99) ≈ -10.044 dB
    const t = timeTo(() => towards(-100, -10), (db) => db >= -10 + 10 * Math.log10(0.99));
    expect(t).toBeGreaterThanOrEqual(298);
    expect(t).toBeLessThanOrEqual(302);
  });

  test('a fall loses 99 % of the power (20 dB) in 300 ms, about 67 dB/s', () => {
    const t = timeTo(() => towards(-10, -100), (db) => db <= -30);
    expect(t).toBeGreaterThanOrEqual(298);
    expect(t).toBeLessThanOrEqual(302);
  });

  test('no overshoot', () => {
    const r = new RmsBallistics();
    let max = -100;
    run(2000, 60, (dt) => r.step(-12, dt), () => (max = Math.max(max, r.level)));
    expect(max).toBeLessThanOrEqual(-12 + 1e-9);
    expect(r.settled(-12)).toBe(true);
  });

  test('the same at 30, 60 and 144 fps (exact for any step)', () => {
    const at = (fps: number) => {
      const r = new RmsBallistics();
      run(450, fps, (dt) => r.step(-20, dt));
      return r.level;
    };
    // the frames don't divide 450 ms evenly, so compare at whole frames of each rate
    expect(Math.abs(at(30) - at(60))).toBeLessThan(0.3);
    expect(Math.abs(at(144) - at(60))).toBeLessThan(0.3);
  });

  test('floor, silence and invalid input', () => {
    const r = new RmsBallistics();
    r.step(-1000, 1e6);
    expect(r.level).toBe(-100);
    r.step(NaN, 1e6);
    expect(r.level).toBe(-100);
    expect(r.settled(-1000)).toBe(true);
  });
});

describe('MeterBallistics', () => {
  test('vu mode: a needle on the meter scale (-60..+6 dBFS)', () => {
    const m = new MeterBallistics('vu', -60, 6);
    let max = 0;
    run(1500, 60, (dt) => m.step(-27, dt), () => (max = Math.max(max, m.position)));
    expect(m.position).toBeCloseTo(0.5, 3); // -27 dBFS is the middle of the scale
    expect(max).toBeGreaterThan(0.5 * 1.01); // with overshoot
    expect(m.settled(-27)).toBe(true);
  });

  test('rms mode: power averaging, no overshoot', () => {
    const m = new MeterBallistics('rms', -60, 6);
    let max = 0;
    run(1500, 60, (dt) => m.step(-27, dt), () => (max = Math.max(max, m.position)));
    expect(m.position).toBeCloseTo(0.5, 3);
    expect(max).toBeLessThanOrEqual(0.5 + 1e-9);
    expect(m.settled(-27)).toBe(true);
  });

  test('both rest at 0 on silence', () => {
    for (const mode of ['vu', 'rms'] as const) {
      const m = new MeterBallistics(mode, -60, 6);
      expect(m.position).toBe(0);
      expect(m.settled(-100)).toBe(true);
    }
  });

  test('PPM fall rate: 20 dB in 1.7 s', () => {
    expect(PPM_FALL_DB_PER_SEC * 1.7).toBeCloseTo(20, 6);
  });
});

describe('the app needle (NEEDLE_INTEGRATION_MS)', () => {
  test('is 120 ms: 99 % after 120 ms, 50 % after about 46 ms', () => {
    expect(NEEDLE_INTEGRATION_MS).toBe(120);
    const rise = () => {
      const n = new NeedleBallistics();
      return { step: (dt: number) => n.step(1, dt) };
    };
    const t99 = timeTo(rise, (p) => p >= 0.99);
    const t50 = timeTo(rise, (p) => p >= 0.5);
    expect(t99).toBeGreaterThanOrEqual(118);
    expect(t99).toBeLessThanOrEqual(122);
    expect(t50).toBeGreaterThanOrEqual(43);
    expect(t50).toBeLessThanOrEqual(49);
  });

  test('keeps the overshoot and is frame-rate independent', () => {
    const n = new NeedleBallistics();
    let max = 0;
    run(800, 1000, (dt) => n.step(0.6, dt), () => (max = Math.max(max, n.position)));
    expect((max - 0.6) / 0.6).toBeGreaterThan(0.01);
    expect((max - 0.6) / 0.6).toBeLessThan(0.02);
    const at = (fps: number) => {
      const m = new NeedleBallistics();
      run(240, fps, (dt) => m.step(0.7, dt));
      return m.position;
    };
    expect(at(144)).toBeCloseTo(at(60), 2);
  });

  test('MeterBallistics vu mode uses it', () => {
    const m = new MeterBallistics('vu', 0, 1);
    let t = 0;
    while (m.position < 0.99 * 0.5 && t < 1000) {
      m.step(0.5, 1);
      t++;
    }
    expect(t).toBeLessThanOrEqual(122);
  });
});
