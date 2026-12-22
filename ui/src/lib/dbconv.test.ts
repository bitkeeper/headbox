// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { expect, test } from 'vitest';
import { lin2db, db2lin } from './dbconv';
import { isEqual } from './helpers';

test('lin to db', () => {
  expect(lin2db(-24, 0, 1000)(0)).toBeCloseTo(-24, 2);
  expect(lin2db(-24, 0, 1000)(500)).toBeCloseTo(-12, 2);
  expect(lin2db(-24, 0, 1000)(1000)).toBeCloseTo(0, 2);

  expect(lin2db(-30, 6, 1000)(0)).toBeCloseTo(-30, 2);
  expect(lin2db(-30, 6, 1000)(1000)).toBeCloseTo(6, 2);
});

test('db to lin', () => {
  expect(db2lin(-24, 0, 1000)(-24)).toEqual(0);
  expect(db2lin(-24, 0, 1000)(-12)).toEqual(500);
  expect(db2lin(-24, 0, 1000)(0)).toEqual(1000);

  expect(db2lin(-30, 6, 1000)(6)).toEqual(1000);
  expect(db2lin(-30, 6, 1000)(-30)).toEqual(0);
});

test('lin/db round trip', () => {
  const toDb = lin2db(-60, 0, 600),
    toLin = db2lin(-60, 0, 600);
  for (const lin of [0, 1, 123, 300, 599, 600]) {
    expect(toLin(toDb(lin))).toBeCloseTo(lin, 6);
  }
});

test('isEqual', () => {
  expect(isEqual(1.001, 1.002)).toBe(true);
  expect(isEqual(1.0, 1.02)).toBe(false);
  expect(isEqual(1.0001, 1.0004, 3)).toBe(true);
});
