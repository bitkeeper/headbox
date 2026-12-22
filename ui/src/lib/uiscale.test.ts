// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, it } from 'vitest';
import { fitScale } from './uiscale';

describe('fitScale', () => {
  it('is 1 on the kiosk display and larger windows', () => {
    expect(fitScale(1920, 550)).toBe(1);
    expect(fitScale(2560, 1440)).toBe(1);
  });

  it('fits the smallest side', () => {
    expect(fitScale(1536, 900)).toBe(0.8);
    expect(fitScale(1920, 440)).toBe(0.8);
  });

  it('stops at 0.6', () => {
    expect(fitScale(800, 600)).toBe(0.6);
  });

  it('rounds down', () => {
    expect(fitScale(1920, 549)).toBe(0.998);
  });
});
