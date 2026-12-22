// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test } from 'vitest';
import { getAngleForPoint, normalizeAngle, knobScale, valueToAngle, angleToValue } from './knobMath';

describe('getAngleForPoint', () => {
  test('clockwise from positive x axis, y down', () => {
    expect(getAngleForPoint(1, 0)).toBeCloseTo(0);
    expect(getAngleForPoint(0, 1)).toBeCloseTo(90);
    expect(getAngleForPoint(-1, 0)).toBeCloseTo(180);
    expect(getAngleForPoint(0, -1)).toBeCloseTo(270);
    expect(getAngleForPoint(1, 1)).toBeCloseTo(45);
    expect(getAngleForPoint(-1, -1)).toBeCloseTo(225);
    expect(getAngleForPoint(1, -1)).toBeCloseTo(315);
    expect(getAngleForPoint(0, 0)).toBe(0);
  });

  test('matches atan2 everywhere', () => {
    for (let i = 0; i < 360; i += 7) {
      const r = (i * Math.PI) / 180;
      const x = Math.cos(r) * 30,
        y = Math.sin(r) * 30;
      const expected = (((Math.atan2(y, x) * 180) / Math.PI) + 360) % 360;
      const got = getAngleForPoint(x, y) % 360;
      expect(Math.min(Math.abs(got - expected), 360 - Math.abs(got - expected))).toBeLessThan(1e-9);
    }
  });
});

test('normalizeAngle wraps once', () => {
  expect(normalizeAngle(-1)).toBe(359);
  expect(normalizeAngle(361)).toBe(1);
  expect(normalizeAngle(360)).toBe(360);
  expect(normalizeAngle(0)).toBe(0);
});

describe('knob with KnobDb settings (steps 270, angle 270 -> max 360, rotate -135)', () => {
  const scale = knobScale(0, 360);
  const rot = -135;

  test('value to angle: symmetric 270 degree range around 12 o clock', () => {
    expect(valueToAngle(scale, rot, 0)).toBe(225); // min at 7:30
    expect(valueToAngle(scale, rot, 135)).toBe(0); // middle at 12
    expect(valueToAngle(scale, rot, 270)).toBe(135); // max at 4:30
  });

  test('angle to value round trips inside the range', () => {
    for (const v of [1, 50, 135, 200, 270]) {
      expect(angleToValue(scale, rot, valueToAngle(scale, rot, v))).toBeCloseTo(v, 9);
    }
  });

  test('edge case kept from the original: angle 225 maps to max, not min', () => {
    expect(angleToValue(scale, rot, 225)).toBe(360);
    expect(angleToValue(scale, rot, 225.5)).toBeCloseTo(0.5);
  });

  test('scale clamps', () => {
    expect(scale(-10)).toBe(0);
    expect(scale(400)).toBe(360);
    expect(scale.invert(-5)).toBe(0);
    expect(scale.invert(400)).toBe(360);
  });
});
