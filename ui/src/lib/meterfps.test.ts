// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';
import { asMeterFps, meterFpsFromQuery } from './meterfps.svelte';

beforeEach(() => {
  vi.spyOn(console, 'warn').mockImplementation(() => {});
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.resetModules();
});

test('asMeterFps: 0..60, higher is limited, the rest is invalid', () => {
  expect([0, 1, 30, 60, 61, 1000].map(asMeterFps)).toEqual([0, 1, 30, 60, 60, 60]);
  for (const value of [-1, 1.5, NaN, Infinity, '30', null, undefined, true]) expect(asMeterFps(value)).toBeNull();
});

test('meterFpsFromQuery', () => {
  expect(meterFpsFromQuery('?meter_fps=15')).toBe(15);
  expect(meterFpsFromQuery('?a=1&meter_fps=0')).toBe(0);
  expect(meterFpsFromQuery('?meter_fps=100')).toBe(60);
  expect(meterFpsFromQuery('')).toBeNull();
  for (const text of ['', '-1', 'x', '1.5', '1e1']) expect(meterFpsFromQuery(`?meter_fps=${text}`)).toBeNull();
});

describe('meterFps', () => {
  /** the module as loaded by a page with this query string */
  async function load(search: string) {
    vi.stubGlobal('location', { search });
    vi.resetModules();
    return import('./meterfps.svelte');
  }

  test('unknown until the backend sends it', async () => {
    const m = await load('');
    expect(m.meterFps()).toBeNull();
    m.setMeterFps(0);
    expect(m.meterFps()).toBe(0);
  });

  test('the url wins, before and after the event', async () => {
    const m = await load('?meter_fps=15');
    expect(m.meterFps()).toBe(15);
    m.setMeterFps(0);
    expect(m.meterFps()).toBe(15);
  });

  test('0 in the url: off on this screen only', async () => {
    const m = await load('?meter_fps=0');
    m.setMeterFps(30);
    expect(m.meterFps()).toBe(0);
  });

  test('the default for an older backend or an invalid value, not over a value received', async () => {
    const m = await load('');
    m.defaultMeterFps();
    expect(m.meterFps()).toBe(30);
    m.setMeterFps(20);
    m.defaultMeterFps();
    expect(m.meterFps()).toBe(20);
    m.setMeterFps('x');
    expect(m.meterFps()).toBe(30);
  });
});
