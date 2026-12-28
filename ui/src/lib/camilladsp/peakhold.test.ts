// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test } from 'vitest';
import { PeakHold } from './peakhold';

// defaults: hold 1500 ms, fall 20 dB/s, floor -100
const create = () => new PeakHold();

describe('PeakHold', () => {
  test('starts at the floor and settled', () => {
    const p = create();
    expect(p.at(0)).toBe(-100);
    expect(p.settled(0)).toBe(true);
  });

  test('holds a new peak for holdMs', () => {
    const p = create();
    expect(p.update(-10, 1000)).toBe(-10);
    expect(p.at(1000)).toBe(-10);
    expect(p.at(2500)).toBe(-10); // exactly at the end of the hold
    expect(p.settled(2500)).toBe(false);
  });

  test('falls at fallDbPerSec after the hold', () => {
    const p = create();
    p.update(-10, 1000);
    expect(p.at(2600)).toBeCloseTo(-12, 6); // 100 ms falling
    expect(p.at(3500)).toBeCloseTo(-30, 6); // 1 s falling
  });

  test('stops at the floor', () => {
    const p = create();
    p.update(-10, 0);
    // (−10 − −100) / 20 dB/s = 4.5 s falling after 1.5 s hold
    expect(p.at(5999)).toBeGreaterThan(-100);
    expect(p.settled(5999)).toBe(false);
    expect(p.at(6000)).toBe(-100);
    expect(p.at(60000)).toBe(-100);
    expect(p.settled(6000)).toBe(true);
  });

  test('a higher peak takes over and restarts the hold', () => {
    const p = create();
    p.update(-20, 0);
    expect(p.update(-6, 500)).toBe(-6);
    expect(p.at(2000)).toBe(-6); // held until 500 + 1500
    expect(p.at(2100)).toBeCloseTo(-8, 6);
  });

  test('a lower peak during the hold is ignored', () => {
    const p = create();
    p.update(-6, 0);
    expect(p.update(-20, 500)).toBe(-6);
    expect(p.at(1500)).toBe(-6); // hold still counts from 0
    expect(p.at(1600)).toBeCloseTo(-8, 6);
  });

  test('a peak above the falling marker catches it', () => {
    const p = create();
    p.update(-6, 0);
    // at 2500 the marker fell to −26
    expect(p.update(-20, 2500)).toBe(-20);
    expect(p.at(4000)).toBe(-20);
  });

  test('a peak equal to the marker restarts the hold', () => {
    const p = create();
    p.update(-6, 0);
    p.update(-6, 1000);
    expect(p.at(2500)).toBe(-6);
  });

  test('a peak below the falling marker is ignored', () => {
    const p = create();
    p.update(-6, 0);
    expect(p.update(-40, 2500)).toBeCloseTo(-26, 6);
  });

  test('non-finite peaks are ignored', () => {
    const p = create();
    p.update(-10, 0);
    expect(p.update(NaN, 100)).toBe(-10);
    expect(p.update(Infinity, 100)).toBe(-10);
  });

  test('overs above 0 dB are kept', () => {
    expect(create().update(0.8, 0)).toBe(0.8);
  });

  test('reset goes back to the floor', () => {
    const p = create();
    p.update(-3, 0);
    p.reset();
    expect(p.at(0)).toBe(-100);
    expect(p.update(-50, 1)).toBe(-50);
  });

  test('custom options', () => {
    const p = new PeakHold({ holdMs: 500, fallDbPerSec: 60, floor: -60 });
    p.update(0, 0);
    expect(p.at(500)).toBe(0);
    expect(p.at(1000)).toBeCloseTo(-30, 6);
    expect(p.at(1500)).toBe(-60);
    expect(p.settled(1500)).toBe(true);
  });

  test('settled below the bottom of a scale, while it still falls to the floor', () => {
    const p = create();
    p.update(-60, 0);
    expect(p.settled(0, -60)).toBe(true);
    expect(p.settled(0)).toBe(false);
    p.update(-50, 0);
    expect(p.settled(0, -60)).toBe(false);
  });
});
