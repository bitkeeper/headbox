// SPDX-FileCopyrightText: 2018 Hugo Zapata
// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only AND MIT

/**
 * Knob geometry, ported 1:1 from react-rotary-knob 3.0.3 (src/index.tsx, src/utils.ts)
 * so the knob behaves exactly like the React version, including its edge cases.
 *
 * Angles for points are measured clockwise from the positive x axis (screen
 * coordinates, y down). Knob angles are measured clockwise from 12 o'clock.
 */

/**
 * Returns the angle (degrees) for a point, (0,0) being the center of the circle.
 * 0 = right, 90 = down, 180 = left, 270 = up.
 */
export function getAngleForPoint(x: number, y: number): number {
  if (x == 0 && y == 0) return 0;

  const angleDeg = (Math.atan(x / y) * 180) / Math.PI;
  const quadrant = getQuadrant(x, y);
  if (quadrant === 1 || quadrant === 2) {
    return 90 - angleDeg;
  }
  return 270 - angleDeg;
}

function getQuadrant(x: number, y: number): number {
  if (x >= 0 && y >= 0) return 1;
  if (x <= 0 && y >= 0) return 2;
  if (x <= 0 && y <= 0) return 3;
  if (x >= 0 && y <= 0) return 4;
  return 1;
}

/** returns angles between 0 and 360 for values lower 0 or greater 360 (single wrap) */
export function normalizeAngle(angle: number): number {
  if (angle < 0) {
    return angle + 360;
  } else if (angle > 360) {
    return angle - 360;
  }
  return angle;
}

export type KnobScale = {
  (value: number): number;
  invert(angle: number): number;
};

/**
 * Clamped linear scale value -> angle, same as the d3 scaleLinear used by react-rotary-knob:
 * domain [min, max] maps to range [clampMin, clampMax] (the domain/range order swap it does for
 * rotateDegrees outside 90..270 gives the same mapping).
 */
export function knobScale(min: number, max: number, clampMin = 0, clampMax = 360): KnobScale {
  const clamp = (v: number, a: number, b: number) => Math.min(Math.max(v, Math.min(a, b)), Math.max(a, b));
  const scale = ((value: number) =>
    clamp(clampMin + ((value - min) / (max - min)) * (clampMax - clampMin), clampMin, clampMax)) as KnobScale;
  scale.invert = (angle: number) => clamp(min + ((angle - clampMin) / (clampMax - clampMin)) * (max - min), min, max);
  return scale;
}

/** converts a value to a knob angle, respecting rotateDegrees */
export function valueToAngle(scale: KnobScale, rotateDegrees: number, value: number): number {
  return normalizeAngle((scale(value) + rotateDegrees) % 360);
}

/** converts a knob angle to a value, respecting rotateDegrees */
export function angleToValue(scale: KnobScale, rotateDegrees: number, angle: number): number {
  return scale.invert(normalizeAngle(angle - rotateDegrees));
}
