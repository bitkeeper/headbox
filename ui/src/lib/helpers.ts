// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Test if two numbers (=floats) are equal.
 * For broken numbers no normal compare can be used.
 *
 * @param a number to compare
 * @param b second number to compare
 * @param digits number of digits that should be equal
 * @returns true when the numbers are equal
 */
export function isEqual(a: number, b: number, digits: number = 2): boolean {
  return Math.abs(a - b) < Math.pow(10, -digits);
}
