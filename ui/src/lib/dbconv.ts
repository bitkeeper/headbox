// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Generates a function that converts a linear value to a dB value
 *
 * @param begin in dB the lowest value of the range
 * @param end in dB the highest value of the range
 * @param linSteps number of steps in the linear scale
 * @returns a function that takes a linear value and returns dB
 */
export function lin2db(begin: number, end: number, linSteps: number): (volume: number) => number {
  const range = Math.abs(end - begin),
    y = Math.pow(10, range / 20),
    a = 1 / y,
    b = Math.log(y);

  return function (volume: number): number {
    const x = volume / linSteps,
      r = a * Math.exp(b * x);
    return 20 * Math.log10(r) + end;
  };
}

/**
 * Generates a function that converts a dB value to a linear value.
 *
 * @param begin in dB the lowest value of the range
 * @param end in dB the highest value of the range
 * @param linSteps number of steps in the linear scale
 * @returns a function that takes a dB value and returns the linear value
 */
export function db2lin(begin: number, end: number, linSteps: number): (volume: number) => number {
  const range = Math.abs(end - begin),
    y = Math.pow(10, range / 20),
    a = 1 / y,
    b = Math.log(y);

  return function (volume: number): number {
    const v = volume - end,
      r = Math.pow(10, v / 20.0),
      x = Math.log(r / a) / b;
    return x * linSteps;
  };
}
