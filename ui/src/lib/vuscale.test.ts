// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { expect, test } from 'vitest';
import { METER_MINOR_TICKS, METER_TICKS, formatDb, meterFraction } from './vuscale';

test('linear in dB from -60 to +6 dBFS', () => {
  expect(meterFraction(6)).toBe(1);
  expect(meterFraction(-60)).toBe(0);
  expect(meterFraction(0)).toBeCloseTo(60 / 66, 6);
  expect(meterFraction(-27)).toBeCloseTo(0.5, 6);
  expect(meterFraction(-15)).toBeCloseTo(45 / 66, 6);
});

test('clamped, silence and big overs', () => {
  expect(meterFraction(-100)).toBe(0);
  expect(meterFraction(-Infinity)).toBe(0);
  expect(meterFraction(NaN)).toBe(0);
  expect(meterFraction(9)).toBe(1);
  expect(meterFraction(Infinity)).toBe(1);
});

test('custom range', () => {
  expect(meterFraction(-40, -80, 0)).toBeCloseTo(0.5, 6);
});

test('ticks lie on the scale and do not overlap', () => {
  const all = [...METER_TICKS, ...METER_MINOR_TICKS];
  expect(new Set(all).size).toBe(all.length);
  for (const db of all) {
    expect(meterFraction(db)).toBeGreaterThanOrEqual(0);
    expect(meterFraction(db)).toBeLessThanOrEqual(1);
  }
});

test('tick labels', () => {
  expect(formatDb(6)).toBe('+6');
  expect(formatDb(0)).toBe('0');
  expect(formatDb(-12)).toBe('-12');
});
