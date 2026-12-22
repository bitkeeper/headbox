// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test } from 'vitest';
import { CdspError, asNumber, asSignalLevels, asSpectrum, asString, decode, encode, type CdspMessage } from './protocol';

// frames recorded from the live CamillaDSP 5.0.0 (docs/VU_METER_PLAN.md §3.1-3.3)
const frames = {
  version: '{"reply":"GetVersion","result":"Ok","value":"5.0.0"}',
  subscribed: '{"reply":"SubscribeVuLevels","result":"Ok"}',
  vuEvent:
    '{"reply":"VuLevelsEvent","result":"Ok","value":{"playback_rms":[-41.782547,-43.822617],"playback_peak":[-33.166927,-34.600975],"capture_rms":[-16.53926,-14.065467],"capture_peak":[-7.070101,-3.6243625]}}',
  levelsFirst:
    '{"reply":"GetSignalLevelsSinceLast","result":"Ok","value":{"playback_rms":[],"playback_peak":[],"capture_rms":[],"capture_peak":[]}}',
  clipped: '{"reply":"GetClippedSamples","result":"Ok","value":0}',
  unknown: '{"reply":"Invalid","error":"unknown variant `GetBogus`, expected one of `SetConfigFilePath`"}',
  streaming: '{"reply":"Invalid","error":"Only StopSubscription is accepted while streaming is active"}',
  noAudio: '{"reply":"GetSpectrum","result":"InvalidRequestError","message":"No audio data available"}',
  spectrumEvent:
    '{"reply":"SpectrumEvent","result":"Ok","value":{"frequencies":[20.0,200.0,2000.0,20000.0],"magnitudes":[-65.728195,-30.485989,-37.3023,-56.434547]}}',
};

const errorOf = (m: CdspMessage) => {
  if (m.kind !== 'error') throw new Error(`expected error, got ${m.kind}`);
  return m.error;
};

describe('encode', () => {
  test('command without value', () => {
    expect(JSON.parse(encode('GetVersion'))).toEqual({ command: 'GetVersion' });
  });

  test('command with value', () => {
    expect(JSON.parse(encode('SubscribeVuLevels', { max_rate: 25, attack: 10, release: 300 }))).toEqual({
      command: 'SubscribeVuLevels',
      value: { max_rate: 25, attack: 10, release: 300 },
    });
  });

  test('null inside the value is kept (spectrum channel average)', () => {
    const msg = JSON.parse(encode('GetSpectrum', { side: 'playback', channel: null, min_freq: 20, max_freq: 20000, n_bins: 8 }));
    expect(msg.value).toHaveProperty('channel', null);
  });
});

describe('decode', () => {
  test('reply with value', () => {
    expect(decode(frames.version)).toEqual({ kind: 'reply', name: 'GetVersion', value: '5.0.0' });
    expect(decode(frames.clipped)).toEqual({ kind: 'reply', name: 'GetClippedSamples', value: 0 });
  });

  test('subscription reply has no value', () => {
    expect(decode(frames.subscribed)).toEqual({ kind: 'reply', name: 'SubscribeVuLevels', value: undefined });
  });

  test('events', () => {
    const vu = decode(frames.vuEvent);
    expect(vu.kind).toBe('event');
    expect(vu.name).toBe('VuLevelsEvent');
    expect(decode(frames.spectrumEvent)).toMatchObject({ kind: 'event', name: 'SpectrumEvent' });
  });

  test('error result with message', () => {
    const m = decode(frames.noAudio);
    expect(m.name).toBe('GetSpectrum');
    const err = errorOf(m);
    expect(err).toBeInstanceOf(CdspError);
    expect(err.code).toBe('InvalidRequestError');
    expect(err.message).toBe('InvalidRequestError: No audio data available');
  });

  test('error result on an event', () => {
    const m = decode('{"reply":"VuLevelsEvent","result":"ProcessingStopped","value":"Done"}');
    expect(m.name).toBe('VuLevelsEvent');
    expect(errorOf(m).code).toBe('ProcessingStopped');
    expect(errorOf(m).value).toBe('Done');
  });

  test('invalid command', () => {
    expect(errorOf(decode(frames.unknown)).code).toBe('Invalid');
    const err = errorOf(decode(frames.streaming));
    expect(err.code).toBe('Invalid');
    expect(err.message).toContain('Only StopSubscription is accepted');
  });

  test.each([
    ['not json', 'nope'],
    ['no reply field', '{"result":"Ok"}'],
    ['no result field', '{"reply":"GetVersion"}'],
    ['array', '[1,2]'],
    ['binary frame', new ArrayBuffer(4)],
  ])('bad frame: %s', (_label, frame) => {
    const m = decode(frame);
    expect(m.name).toBe('');
    expect(errorOf(m).code).toBe('BadFrame');
  });
});

describe('payloads', () => {
  const valueOf = (frame: string) => (decode(frame) as { value: unknown }).value;

  test('signal levels', () => {
    const levels = asSignalLevels(valueOf(frames.vuEvent));
    expect(levels?.playback_rms).toEqual([-41.782547, -43.822617]);
    expect(levels?.playback_peak).toEqual([-33.166927, -34.600975]);
  });

  test('signal levels with empty channel arrays (first since-last read)', () => {
    expect(asSignalLevels(valueOf(frames.levelsFirst))?.playback_rms).toEqual([]);
  });

  test('signal levels rejects malformed payloads', () => {
    expect(asSignalLevels(undefined)).toBeNull();
    expect(asSignalLevels({ playback_rms: [0], playback_peak: [0], capture_rms: [0] })).toBeNull();
    expect(asSignalLevels({ playback_rms: ['x'], playback_peak: [], capture_rms: [], capture_peak: [] })).toBeNull();
  });

  test('spectrum', () => {
    const s = asSpectrum(valueOf(frames.spectrumEvent));
    expect(s?.frequencies).toEqual([20, 200, 2000, 20000]);
    expect(s?.magnitudes).toHaveLength(4);
    expect(asSpectrum({ frequencies: [1, 2], magnitudes: [1] })).toBeNull();
  });

  test('scalars', () => {
    expect(asNumber(valueOf(frames.clipped))).toBe(0);
    expect(asNumber('3')).toBeNull();
    expect(asNumber(NaN)).toBeNull();
    expect(asString(valueOf(frames.version))).toBe('5.0.0');
    expect(asString(5)).toBeNull();
  });
});
