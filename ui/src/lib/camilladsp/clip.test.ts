// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { expect, test } from 'vitest';
import { ClipCounter } from './clip';

test('first value is the baseline', () => {
  const c = new ClipCounter();
  expect(c.update(0)).toBe(false);
  expect(new ClipCounter().update(1234)).toBe(false);
});

test('an increase is a clip, an equal value is not', () => {
  const c = new ClipCounter();
  c.update(0);
  expect(c.update(0)).toBe(false);
  expect(c.update(3)).toBe(true);
  expect(c.update(3)).toBe(false);
  expect(c.update(4)).toBe(true);
});

test('a decrease (CamillaDSP restarted) becomes the new baseline', () => {
  const c = new ClipCounter();
  c.update(100);
  expect(c.update(0)).toBe(false);
  expect(c.update(0)).toBe(false);
  expect(c.update(2)).toBe(true);
});

test('reset forgets the baseline', () => {
  const c = new ClipCounter();
  c.update(5);
  c.reset();
  expect(c.update(9)).toBe(false);
  expect(c.update(10)).toBe(true);
});
