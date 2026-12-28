// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * How often the level meters are redrawn (docs/design/VU_METER_PLAN.md §4.11):
 * 1..60 redraws per second at most, 0: the meters are off, without a connection to CamillaDSP.
 *
 * The value comes from the backend (HEADBOX_METER_FPS, event 'meter_fps', backend -> ui only).
 * `?meter_fps=15` in the page url overrides it for this screen.
 */
export const DEFAULT_METER_FPS = 30;
export const MAX_METER_FPS = 60;

/** a whole number from 0, limited to MAX_METER_FPS; anything else: null */
export function asMeterFps(value: unknown): number | null {
  if (typeof value !== 'number' || !Number.isInteger(value) || value < 0) return null;
  return Math.min(value, MAX_METER_FPS);
}

/** `meter_fps` of a url query string; null when it's missing or not valid */
export function meterFpsFromQuery(search: string): number | null {
  const text = new URLSearchParams(search).get('meter_fps');
  if (text === null) return null;
  const fps = /^\d+$/.test(text) ? asMeterFps(Number(text)) : null;
  if (fps === null) console.warn('meters: ignoring invalid meter_fps in the url', text);
  return fps;
}

const override = meterFpsFromQuery(globalThis.location?.search ?? '');
const received = $state<{ fps: number | null }>({ fps: null });

/** handler for the backend `meter_fps` event */
export function setMeterFps(value: unknown) {
  const fps = asMeterFps(value);
  if (fps === null) console.warn('meters: ignoring invalid meter_fps', value);
  received.fps = fps ?? DEFAULT_METER_FPS;
}

/** a backend that doesn't send `meter_fps` (older than this ui): the default */
export function defaultMeterFps() {
  received.fps ??= DEFAULT_METER_FPS;
}

/** redraws per second, 0: off, null: not known yet (don't connect); reactive in components */
export function meterFps(): number | null {
  return override ?? received.fps;
}
