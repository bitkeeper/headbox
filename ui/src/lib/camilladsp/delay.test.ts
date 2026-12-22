// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test } from 'vitest';
import { asDeviceTiming, computeDelays, smooth } from './delay';

// measured on the live system (docs/VU_METER_PLAN.md)
const now = { samplerate: 44100, chunksize: 512 };
const before = { samplerate: 44100, chunksize: 4096 };

describe('computeDelays', () => {
  test('current config: buffer about 2200 frames, chunk 512', () => {
    const d = computeDelays({ bufferFrames: 2205, timing: now, eventIntervalMs: 33, uiLatencyMs: 31 });
    // 50 + 5.8 - (16.5 + 31) = 8.3 ms
    expect(d.playback).toBeCloseTo(50 + 512 / 44.1 / 2 - 16.5 - 31, 6);
    expect(d.capture).toBeCloseTo(d.playback + 512 / 44.1, 6);
  });

  test('old config: buffer about 20000 frames, chunk 4096 (about 0.44 s)', () => {
    const d = computeDelays({ bufferFrames: 20000, timing: before, eventIntervalMs: 55, uiLatencyMs: 31 });
    // 453.5 + 46.4 - (27.5 + 31) = 441.4 ms
    expect(d.playback).toBeCloseTo(441.45, 1);
    expect(d.capture - d.playback).toBeCloseTo(4096 / 44.1, 6);
  });

  test('follows the samplerate', () => {
    const at44 = computeDelays({ bufferFrames: 4410, timing: now, eventIntervalMs: 0, uiLatencyMs: 0 });
    const at88 = computeDelays({ bufferFrames: 4410, timing: { samplerate: 88200, chunksize: 512 }, eventIntervalMs: 0, uiLatencyMs: 0 });
    expect(at44.playback).toBeCloseTo(100 + 512 / 44.1 / 2, 6);
    expect(at88.playback).toBeCloseTo(50 + 512 / 88.2 / 2, 6);
  });

  test('never negative', () => {
    const d = computeDelays({ bufferFrames: 0, timing: now, eventIntervalMs: 100, uiLatencyMs: 50 });
    expect(d).toEqual({ playback: 0, capture: 0 });
  });

  test('capped at maxMs', () => {
    const d = computeDelays({ bufferFrames: 441000, timing: now, eventIntervalMs: 0, uiLatencyMs: 0, maxMs: 1000 });
    expect(d).toEqual({ playback: 1000, capture: 1000 });
  });

  test('manual offset, also negative', () => {
    const base = computeDelays({ bufferFrames: 4410, timing: now, eventIntervalMs: 0, uiLatencyMs: 0 });
    const plus = computeDelays({ bufferFrames: 4410, timing: now, eventIntervalMs: 0, uiLatencyMs: 0, offsetMs: 20 });
    const minus = computeDelays({ bufferFrames: 4410, timing: now, eventIntervalMs: 0, uiLatencyMs: 0, offsetMs: -20 });
    expect(plus.playback - base.playback).toBeCloseTo(20, 6);
    expect(base.playback - minus.playback).toBeCloseTo(20, 6);
  });

  test('invalid input gives no delay', () => {
    const args = { eventIntervalMs: 0, uiLatencyMs: 0 };
    expect(computeDelays({ ...args, bufferFrames: 1000, timing: { samplerate: 0, chunksize: 512 } })).toEqual({ playback: 0, capture: 0 });
    expect(computeDelays({ ...args, bufferFrames: NaN, timing: now })).toEqual({ playback: 0, capture: 0 });
    // a negative buffer reading counts as empty
    expect(computeDelays({ ...args, bufferFrames: -5, timing: now }).playback).toBeCloseTo(512 / 44.1 / 2, 6);
  });
});

describe('asDeviceTiming', () => {
  test('from GetConfigJson (a json string)', () => {
    const value = JSON.stringify({ title: 'Flat', devices: { samplerate: 44100, chunksize: 512, queuelimit: 1 } });
    expect(asDeviceTiming(value)).toEqual(now);
  });

  test.each([
    ['not a string', { devices: { samplerate: 44100, chunksize: 512 } }],
    ['invalid json', '{nope'],
    ['no devices', '{}'],
    ['missing chunksize', '{"devices":{"samplerate":44100}}'],
    ['zero samplerate', '{"devices":{"samplerate":0,"chunksize":512}}'],
  ])('rejects %s', (_label, value) => {
    expect(asDeviceTiming(value)).toBeNull();
  });
});

test('smooth', () => {
  expect(smooth(null, 2000, 0.3)).toBe(2000);
  expect(smooth(2000, 3000, 0.3)).toBeCloseTo(2300, 6);
  expect(smooth(2000, 2000, 0.3)).toBe(2000);
});
