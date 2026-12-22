// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test } from 'vitest';
import { applyDetent } from './detent';

describe('applyDetent', () => {
  // ms width -12..12 dB: 270 steps, 0 dB at step 135, detent of 4 steps
  const center = 135,
    width = 4,
    steps = 270;
  const detent = (position: number) => applyDetent(position, center, width, steps);

  test('positions within the detent map to the center', () => {
    for (const position of [131, 132.5, 135, 137.9, 139]) {
      expect(detent(position)).toBe(center);
    }
  });

  test('keeps the end points', () => {
    expect(detent(0)).toBeCloseTo(0, 10);
    expect(detent(steps)).toBeCloseTo(steps, 10);
  });

  test('continues from the center when leaving the detent', () => {
    expect(detent(139.0001)).toBeCloseTo(center, 3);
    expect(detent(130.9999)).toBeCloseTo(center, 3);
    expect(detent(140)).toBeGreaterThan(center);
    expect(detent(130)).toBeLessThan(center);
  });

  test('is monotonic, so every value stays reachable', () => {
    let previous = -Infinity;
    for (let position = 0; position <= steps; position += 0.25) {
      const mapped = detent(position);
      expect(mapped).toBeGreaterThanOrEqual(previous);
      previous = mapped;
    }
  });

  test('compresses the travel outside the detent', () => {
    // 131 steps of travel cover the 135 steps above the center
    expect(detent(center + width + 131)).toBeCloseTo(steps, 10);
    expect(detent(center - width - 131)).toBeCloseTo(0, 10);
  });

  test('positions outside the range are extrapolated, not clamped', () => {
    expect(detent(-10)).toBeLessThan(0);
    expect(detent(300)).toBeGreaterThan(steps);
  });

  test('no detent without width or room on both sides', () => {
    expect(applyDetent(133, center, 0, steps)).toBe(133);
    // gain -30..6 dB: 0 dB at step 225, room enough
    expect(applyDetent(226, 225, 4, 270)).toBe(225);
    // 0 dB at the end of the range (volume -60..0)
    expect(applyDetent(598, 600, 4, 600)).toBe(598);
    expect(applyDetent(2, 2, 4, 270)).toBe(2);
  });
});
