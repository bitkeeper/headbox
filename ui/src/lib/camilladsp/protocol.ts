// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * CamillaDSP websocket protocol (CamillaDSP 5): message encoding and decoding.
 * Pure functions, no I/O. See docs/VU_METER_PLAN.md §3 for the verified wire format.
 *
 *   request: {"command": "<Name>", "value": <optional>}
 *   reply:   {"reply": "<Name>", "result": "Ok" | "<ErrorName>", "value"?: ..., "message"?: "..."}
 *   invalid: {"reply": "Invalid", "error": "..."}   (unknown command, or any command except
 *                                                     StopSubscription during a subscription)
 *   event:   same shape as a reply, with reply "<Name>Event" (VuLevelsEvent, SpectrumEvent, ...)
 */

/** commands used by the ui; the ui only reads from CamillaDSP */
export type CdspCommand =
  | 'GetVersion'
  | 'GetState'
  | 'GetClippedSamples'
  | 'GetBufferLevel'
  | 'GetConfigJson'
  | 'GetSignalLevelsSinceLast'
  | 'GetSpectrum'
  | 'SubscribeVuLevels'
  | 'SubscribeSpectrum'
  | 'StopSubscription';

export type CdspEventName = 'VuLevelsEvent' | 'SpectrumEvent';

/** error result names returned by CamillaDSP, plus the local codes 'Invalid' and 'BadFrame' */
export type CdspErrorCode =
  | 'Invalid'
  | 'BadFrame'
  | 'InvalidRequestError'
  | 'InvalidValueError'
  | 'RateLimitExceededError'
  | 'ShutdownInProgressError'
  | 'ProcessingNotRunningError'
  | 'ProcessingStopped'
  | (string & {});

export class CdspError extends Error {
  readonly code: CdspErrorCode;
  readonly value: unknown;

  constructor(code: CdspErrorCode, message?: string, value?: unknown) {
    super(message ? `${code}: ${message}` : code);
    this.name = 'CdspError';
    this.code = code;
    this.value = value;
  }
}

/** a decoded frame; `name` is the reply/event name ('' for a frame that couldn't be parsed) */
export type CdspMessage =
  | { kind: 'reply'; name: string; value: unknown }
  | { kind: 'event'; name: string; value: unknown }
  | { kind: 'error'; name: string; error: CdspError };

export function encode(command: CdspCommand, value?: unknown): string {
  return JSON.stringify(value === undefined ? { command } : { command, value });
}

const isRecord = (x: unknown): x is Record<string, unknown> =>
  typeof x === 'object' && x !== null && !Array.isArray(x);

export const isEventName = (name: string) => name.endsWith('Event');

export function decode(frame: unknown): CdspMessage {
  const bad = (why: string): CdspMessage => ({ kind: 'error', name: '', error: new CdspError('BadFrame', why) });

  if (typeof frame !== 'string') return bad('not a text frame');
  let msg: unknown;
  try {
    msg = JSON.parse(frame);
  } catch {
    return bad(`invalid json: ${frame.slice(0, 100)}`);
  }
  if (!isRecord(msg) || typeof msg.reply !== 'string') return bad(`no reply field: ${frame.slice(0, 100)}`);

  const name = msg.reply;
  if (name === 'Invalid') {
    const error = typeof msg.error === 'string' ? msg.error : undefined;
    return { kind: 'error', name, error: new CdspError('Invalid', error) };
  }
  if (typeof msg.result !== 'string') return bad(`no result field: ${frame.slice(0, 100)}`);
  if (msg.result !== 'Ok') {
    const message = typeof msg.message === 'string' ? msg.message : undefined;
    return { kind: 'error', name, error: new CdspError(msg.result, message, msg.value) };
  }
  return { kind: isEventName(name) ? 'event' : 'reply', name, value: msg.value };
}

// ---- payloads -------------------------------------------------------------

/** VuLevelsEvent and GetSignalLevelsSinceLast; dB per channel, 0 dB = full scale */
export type SignalLevels = {
  playback_rms: number[];
  playback_peak: number[];
  capture_rms: number[];
  capture_peak: number[];
};

export type VuSubscription = {
  /** Hz, 0 = uncapped (CamillaDSP caps it at its own rate, about 18 Hz here) */
  max_rate: number;
  /** ms */
  attack: number;
  /** ms */
  release: number;
};

export type SpectrumRequest = {
  side: 'playback' | 'capture';
  /** null averages all channels */
  channel: number | null;
  min_freq: number;
  max_freq: number;
  n_bins: number;
  /** SubscribeSpectrum only */
  max_rate?: number;
};

/** log-spaced bins, both edges included; magnitudes in dB (reference undocumented) */
export type Spectrum = {
  frequencies: number[];
  magnitudes: number[];
};

const isNumberArray = (x: unknown): x is number[] => Array.isArray(x) && x.every((v) => typeof v === 'number');

/**
 * Validates a levels payload. Empty channel arrays are valid: the first
 * GetSignalLevelsSinceLast on a new connection returns [] for every key.
 */
export function asSignalLevels(value: unknown): SignalLevels | null {
  if (!isRecord(value)) return null;
  const keys = ['playback_rms', 'playback_peak', 'capture_rms', 'capture_peak'] as const;
  return keys.every((k) => isNumberArray(value[k])) ? (value as SignalLevels) : null;
}

export function asSpectrum(value: unknown): Spectrum | null {
  if (!isRecord(value) || !isNumberArray(value.frequencies) || !isNumberArray(value.magnitudes)) return null;
  if (value.frequencies.length !== value.magnitudes.length) return null;
  return value as Spectrum;
}

export function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

export function asString(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}
