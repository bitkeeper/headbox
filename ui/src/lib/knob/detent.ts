// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Detent for a knob position (in linear knob steps): positions within `width` steps of
 * `center` map to `center`, so the knob 'hangs' there while dragging. The remaining travel on
 * each side is compressed, so 0 and `steps` are still reached and no value becomes unreachable.
 *
 * Positions outside 0..steps are extrapolated, the caller keeps rejecting them as before.
 * Without room for the detent on both sides of `center` the position is returned unchanged.
 */
export function applyDetent(position: number, center: number, width: number, steps: number): number {
  if (width <= 0 || center - width <= 0 || center + width >= steps) {
    return position;
  }
  const offset = position - center;
  if (Math.abs(offset) <= width) {
    return center;
  }
  if (offset < 0) {
    // center - width .. 0  ->  center .. 0
    return center + (offset + width) * (center / (center - width));
  }
  // center + width .. steps  ->  center .. steps
  return center + (offset - width) * ((steps - center) / (steps - center - width));
}
