// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Display delay that keeps the meters in sync with what is heard.
 *
 * CamillaDSP measures a level when it processes a chunk; the audio is heard only after it
 * passed the playback buffer. So the meters run early, and the ui delays every level event:
 *
 *   playback: buffer + chunk/2                 (level = average over the chunk, its middle)
 *   capture:  buffer + chunk/2 + chunk         (one chunk more: the processing step)
 *   minus what the ui itself adds: half the event interval, plus `uiLatencyMs`
 *   (half the css transition and a frame), plus a manual offset; clamped to 0..maxMs.
 *
 * The buffer is measured (GetBufferLevel), so it follows target_level, device and rate
 * adjust; samplerate and chunksize come from the active config. See docs/VU_METER_PLAN.md.
 */
export type DeviceTiming = { samplerate: number; chunksize: number };

export type DelayInput = {
  /** playback buffer fill in frames (GetBufferLevel), smoothed */
  bufferFrames: number;
  timing: DeviceTiming;
  /** average time between level events (ms) */
  eventIntervalMs: number;
  /** latency the meters add themselves (css transition/2 + a frame) */
  uiLatencyMs: number;
  /** manual correction, e.g. for a DAC with known extra latency (ms, may be negative) */
  offsetMs?: number;
  maxMs?: number;
};

export type Delays = { playback: number; capture: number };

export const NO_DELAY: Delays = { playback: 0, capture: 0 };

export function computeDelays(input: DelayInput): Delays {
  const { bufferFrames, timing, eventIntervalMs, uiLatencyMs, offsetMs = 0, maxMs = 1000 } = input;
  if (!(timing.samplerate > 0) || !(timing.chunksize > 0) || !Number.isFinite(bufferFrames)) return NO_DELAY;

  const ms = (frames: number) => (1000 * frames) / timing.samplerate;
  const chunk = ms(timing.chunksize);
  const own = Math.max(0, eventIntervalMs) / 2 + uiLatencyMs;
  const clamp = (d: number) => Math.min(maxMs, Math.max(0, d));

  const playback = ms(Math.max(0, bufferFrames)) + chunk / 2 - own + offsetMs;
  return { playback: clamp(playback), capture: clamp(playback + chunk) };
}

/** samplerate and chunksize from a GetConfigJson value (a json string), or null */
export function asDeviceTiming(value: unknown): DeviceTiming | null {
  if (typeof value !== 'string') return null;
  try {
    const devices = (JSON.parse(value) as { devices?: Record<string, unknown> }).devices;
    const samplerate = devices?.samplerate;
    const chunksize = devices?.chunksize;
    if (typeof samplerate !== 'number' || typeof chunksize !== 'number') return null;
    if (!(samplerate > 0) || !(chunksize > 0)) return null;
    return { samplerate, chunksize };
  } catch {
    return null;
  }
}

/** exponential smoothing; the first sample (prev null) is taken as is */
export function smooth(prev: number | null, next: number, alpha: number): number {
  return prev === null ? next : prev + alpha * (next - prev);
}
