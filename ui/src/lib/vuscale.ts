// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Calibration shared by all level meters (VuBar, VuScale, VuNeedle): dBFS, linear in dB,
 * from METER_MIN to METER_MAX. 0 dBFS is full scale; like the CamillaDSP GUI the scale goes
 * on to +6 dBFS, so overs stay visible. Keeping it in one place makes the bar and the
 * needle always read the same.
 */
export const METER_MIN = -60;
export const METER_MAX = 6;

/** labelled marks, as printed next to the bars and on the needle face */
export const METER_TICKS = [6, 0, -6, -12, -20, -30, -40, -60];

/** unlabelled marks on the needle face, between the labelled ones */
export const METER_MINOR_TICKS = [3, -3, -9, -15, -25, -35, -50];

/** color zones: yellow from, red from (dBFS) */
export const METER_YELLOW = -12;
export const METER_RED = -3;

/**
 * Clip indicator threshold (dBFS): a peak at full scale. Lower values (e.g. the red zone at
 * -3) light it on normal peaks of mastered music, which reach about -0.5 dBFS.
 */
export const METER_CLIP = -0.1;

/** tick label: positive values get a plus sign (+6) */
export const formatDb = (db: number) => (db > 0 ? `+${db}` : `${db}`);

/** position on the scale, 0 (min) .. 1 (max); linear in dB, clamped */
export function meterFraction(db: number, min = METER_MIN, max = METER_MAX): number {
  if (Number.isNaN(db)) return 0;
  return Math.min(1, Math.max(0, (db - min) / (max - min)));
}
