// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';
import { FLOOR, LevelsStore, UI_LATENCY_MS, VU_SUBSCRIPTION, toChannels } from './levels.svelte';
import { computeDelays } from './delay';
import { FakeSocket, FakeWebSocket } from './fakesocket.testutil';

const URL1 = 'ws://192.168.178.33:1234';
const URL2 = 'ws://10.0.0.5:1234';

// recorded VuLevelsEvent value (docs/VU_METER_PLAN.md §3.1)
const vu = {
  playback_rms: [-41.782547, -43.822617],
  playback_peak: [-33.166927, -34.600975],
  capture_rms: [-16.53926, -14.065467],
  capture_peak: [-7.070101, -3.6243625],
};

let url: string | null = URL1;
let urlListener: ((url: string | null) => void) | null = null;
/** what the backend event does: new url for the watcher */
function setUrl(u: string | null) {
  url = u;
  urlListener?.(u);
}
let store: LevelsStore;

const sockets = (u = URL1) => FakeSocket.instances.filter((s) => s.url === u && s.readyState !== FakeSocket.CLOSED);
/** [vu socket, query socket] in creation order */
const pair = (u = URL1) => sockets(u) as [FakeSocket, FakeSocket];

/** completes the GetVersion handshake on both sockets */
async function handshake(u = URL1) {
  for (const s of pair(u)) {
    s.accept();
    s.reply('GetVersion', '5.0.0');
  }
  await vi.waitFor(() => expect(store.status).toBe('connected'));
}

/** started store with an active VU subscription */
async function subscribed() {
  store.start();
  await handshake();
  const [vuSock] = pair();
  expect(vuSock.lastCommand).toBe('SubscribeVuLevels');
  vuSock.reply('SubscribeVuLevels');
  await vi.waitFor(() => expect(store.source).toBe('subscription'));
  return pair();
}

beforeEach(() => {
  FakeSocket.instances = [];
  url = URL1;
  vi.spyOn(console, 'info').mockImplementation(() => {});
  vi.spyOn(console, 'warn').mockImplementation(() => {});
  store = new LevelsStore({
    watchUrl: (listener) => {
      urlListener = listener;
      listener(url);
      return () => (urlListener = null);
    },
    WebSocket: FakeWebSocket,
    pollInterval: 40,
    clipInterval: 1000,
    clipHold: 2000,
    retryDelay: 2000,
    // long: most tests send no events for a while; the stall tests set 500
    staleMs: 60000,
  });
});

afterEach(() => {
  store.dispose();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

test('toChannels clamps and fills missing channels', () => {
  expect(toChannels([-41.7, -43.8])).toEqual([-41.7, -43.8]);
  expect(toChannels([-1000, -3])).toEqual([FLOOR, -3]);
  expect(toChannels([])).toEqual([FLOOR, FLOOR]);
  expect(toChannels([-6])).toEqual([-6, FLOOR]);
  expect(toChannels([NaN, -Infinity])).toEqual([FLOOR, FLOOR]);
  expect(toChannels([0.5, 0])).toEqual([0.5, 0]); // overs are kept, the bar clamps
});

describe('lifecycle', () => {
  test('nothing connects before start()', () => {
    expect(FakeSocket.instances).toHaveLength(0);
    expect(store.status).toBe('idle');
  });

  test('start opens two connections and subscribes', async () => {
    await subscribed();
    const [vuSock, query] = pair();
    expect(vuSock.sent[1]).toEqual({ command: 'SubscribeVuLevels', value: VU_SUBSCRIPTION });
    expect(query.commands).toEqual(['GetVersion']);
    expect(store.version).toBe('5.0.0');
  });

  test('waits for the url', async () => {
    url = null;
    store.start();
    expect(FakeSocket.instances).toHaveLength(0);
    setUrl(URL1);
    expect(sockets()).toHaveLength(2);
  });

  test('follows a url change', async () => {
    await subscribed();
    setUrl(URL2);
    expect(sockets(URL1)).toHaveLength(0);
    expect(sockets(URL2)).toHaveLength(2);
  });

  test('start/stop are counted', async () => {
    await subscribed();
    store.start();
    store.stop();
    expect(sockets()).toHaveLength(2);
    store.stop();
    expect(sockets()).toHaveLength(0);
    expect(store.status).toBe('idle');
  });

  test('stop sends StopSubscription', async () => {
    const [vuSock] = await subscribed();
    store.stop();
    expect(vuSock.lastCommand).toBe('StopSubscription');
  });
});

describe('levels', () => {
  test('events update rms and peak of both sides', async () => {
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
    expect(store.playback.peak).toEqual([-33.166927, -34.600975]);
    expect(store.capture.rms).toEqual([-16.53926, -14.065467]);
    expect(store.capture.peak).toEqual([-7.070101, -3.6243625]);
  });

  test('malformed events are ignored', async () => {
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    vuSock.reply('VuLevelsEvent', { playback_rms: 'x' });
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
  });

  test('drop to FLOOR when the connection is lost', async () => {
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    vuSock.close();
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.playback.peak).toEqual([FLOOR, FLOOR]);
    expect(store.capture.rms).toEqual([FLOOR, FLOOR]);
    expect(store.capture.peak).toEqual([FLOOR, FLOOR]);
    expect(store.source).toBeNull();
    expect(store.status).toBe('disconnected');
  });

  test('drop to FLOOR on stop', async () => {
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    store.stop();
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
  });

  test('subscribes again after a reconnect', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    vuSock.close();
    vi.advanceTimersByTime(1000);
    const again = sockets().find((s) => s.commands.length === 0 && s !== vuSock)!;
    again.accept();
    again.reply('GetVersion', '5.0.0');
    await vi.waitFor(() => expect(again.lastCommand).toBe('SubscribeVuLevels'));
  });

  test('ended stream (ProcessingStopped): FLOOR, then subscribe again after retryDelay', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    vuSock.reply('VuLevelsEvent', 'Done', 'ProcessingStopped');
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.source).toBeNull();
    expect(store.status).toBe('connected');

    vi.advanceTimersByTime(1999);
    expect(vuSock.commands.filter((c) => c === 'SubscribeVuLevels')).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(vuSock.commands.filter((c) => c === 'SubscribeVuLevels')).toHaveLength(2);
  });

  test('refused for another reason (ProcessingNotRunningError): retry later', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    store.start();
    await handshake();
    const [vuSock] = pair();
    vuSock.reply('SubscribeVuLevels', undefined, 'ProcessingNotRunningError');
    await vi.advanceTimersByTimeAsync(1999); // flushes the rejection first
    expect(store.source).toBeNull();
    expect(vuSock.commands.filter((c) => c === 'SubscribeVuLevels')).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(vuSock.commands.filter((c) => c === 'SubscribeVuLevels')).toHaveLength(2);
  });

  test('unsupported subscription (Invalid): polling fallback', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    store.start();
    await handshake();
    const [vuSock] = pair();
    vuSock.raw('{"reply":"Invalid","error":"unknown variant `SubscribeVuLevels`"}');
    await vi.waitFor(() => expect(store.source).toBe('polling'));

    vi.advanceTimersByTime(40);
    expect(vuSock.lastCommand).toBe('GetSignalLevelsSinceLast');
    // first since-last read on a connection returns empty arrays (§3.1)
    vuSock.reply('GetSignalLevelsSinceLast', { playback_rms: [], playback_peak: [], capture_rms: [], capture_peak: [] });
    await vi.waitFor(() => expect(store.playback.rms).toEqual([FLOOR, FLOOR]));

    vi.advanceTimersByTime(40);
    vuSock.reply('GetSignalLevelsSinceLast', vu);
    await vi.waitFor(() => expect(store.playback.rms).toEqual([-41.782547, -43.822617]));

    // no second request while one is in flight
    vi.advanceTimersByTime(40);
    const n = vuSock.sent.length;
    vi.advanceTimersByTime(200);
    expect(vuSock.sent.length).toBe(n);
  });
});

const now512 = { samplerate: 44100, chunksize: 512 };
const old4096 = { samplerate: 44100, chunksize: 4096 };

const flush = async () => {
  for (let i = 0; i < 6; i++) await Promise.resolve();
};

/** advance to the next query poll and answer all of its requests */
async function queryRound(query: FakeSocket, { clipped = 0, buffer = 2205, timing = now512, every = 1000 } = {}) {
  vi.advanceTimersByTime(every);
  for (let i = 0; i < 3 && query.waiting; i++) {
    const command = query.lastCommand;
    if (command === 'GetClippedSamples') query.reply(command, clipped);
    else if (command === 'GetBufferLevel') query.reply(command, buffer);
    else if (command === 'GetConfigJson') query.reply(command, JSON.stringify({ devices: timing }));
    await flush();
  }
}

async function started() {
  vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
  return subscribed();
}

describe('no level events (stalled)', () => {
  // CamillaDSP stalled (USB source, the pc stopped): the open subscription gets no more events, a new
  // one gets the stalled levels (recorded on the Pi, CamillaDSP 5.0.0)
  const stalled = { playback_rms: [], playback_peak: [], capture_rms: [-200, -200], capture_peak: [-200, -200] };
  const subscribes = (sock: FakeSocket) => sock.commands.filter((c) => c === 'SubscribeVuLevels').length;

  beforeEach(() => {
    store.dispose();
    store = new LevelsStore({
      watchUrl: (listener) => {
        listener(URL1);
        return () => {};
      },
      WebSocket: FakeWebSocket,
      retryDelay: 2000,
      staleMs: 500,
    });
  });

  test('FLOOR after staleMs without events, then subscribed again', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    vi.advanceTimersByTime(499);
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
    vi.advanceTimersByTime(1);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.capture.peak).toEqual([FLOOR, FLOOR]);
    expect(vuSock.lastCommand).toBe('StopSubscription');

    vuSock.reply('StopSubscription');
    await vi.waitFor(() => expect(vuSock.lastCommand).toBe('SubscribeVuLevels'));
    expect(subscribes(vuSock)).toBe(2);
    vuSock.reply('SubscribeVuLevels');
    await vi.waitFor(() => expect(store.source).toBe('subscription'));
    vuSock.reply('VuLevelsEvent', stalled);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.capture.rms).toEqual([FLOOR, FLOOR]);
  });

  test('regular events: no resubscribe', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    for (let i = 0; i < 50; i++) {
      vuSock.reply('VuLevelsEvent', { ...vu, playback_rms: [-40 - i / 10, -43.822617] });
      vi.advanceTimersByTime(40);
    }
    expect(subscribes(vuSock)).toBe(1);
    expect(store.playback.rms).toEqual([-44.9, -43.822617]);
  });

  /** sends `event` every 40 ms for `ms` */
  const repeat = (sock: FakeSocket, event: object, ms: number) => {
    for (let t = 0; t < ms; t += 40) {
      sock.reply('VuLevelsEvent', event);
      vi.advanceTimersByTime(40);
    }
  };

  test('repeated levels: FLOOR after staleMs, no resubscribe; levels that differ show again', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    vuSock.reply('VuLevelsEvent', vu);
    vi.advanceTimersByTime(40);
    repeat(vuSock, { ...vu }, 440); // equal values in a new object, as from the socket
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
    repeat(vuSock, vu, 40);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.capture.peak).toEqual([FLOOR, FLOOR]);

    // more repeats stay at FLOOR, also past the next timer and retryDelay
    repeat(vuSock, vu, 3000);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.capture.rms).toEqual([FLOOR, FLOOR]);
    expect(subscribes(vuSock)).toBe(1);
    expect(vuSock.commands).not.toContain('StopSubscription');

    vuSock.reply('VuLevelsEvent', { ...vu, capture_rms: [-16, -14] });
    expect(store.capture.rms).toEqual([-16, -14]);
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
    // the new levels are fresh: they stay until staleMs passed again
    repeat(vuSock, { ...vu, capture_rms: [-16, -14] }, 440);
    expect(store.capture.rms).toEqual([-16, -14]);
  });

  test('polling: repeated levels drop to FLOOR, levels that differ show again', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    store.start();
    await handshake();
    const [vuSock] = pair();
    vuSock.raw('{"reply":"Invalid","error":"unknown variant `SubscribeVuLevels`"}');
    await vi.advanceTimersByTimeAsync(0);
    expect(store.source).toBe('polling');

    const poll = async (event: object) => {
      vi.advanceTimersByTime(40);
      vuSock.reply('GetSignalLevelsSinceLast', event);
      await vi.advanceTimersByTimeAsync(0);
    };
    await poll(vu);
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
    for (let i = 0; i < 25; i++) await poll(vu);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.source).toBe('polling');
    await poll({ ...vu, playback_rms: [-6, -6] });
    expect(store.playback.rms).toEqual([-6, -6]);
  });

  test('repeats that stop: the next timer resubscribes', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    repeat(vuSock, vu, 520);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(subscribes(vuSock)).toBe(1);
    vi.advanceTimersByTime(500);
    expect(vuSock.lastCommand).toBe('StopSubscription');
  });

  test('a new subscription without events either: the next try after retryDelay', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    vi.advanceTimersByTime(500);
    vuSock.reply('StopSubscription');
    await vi.advanceTimersByTimeAsync(0); // vi.waitFor would move the fake clock
    expect(subscribes(vuSock)).toBe(2);
    vuSock.reply('SubscribeVuLevels');
    await vi.advanceTimersByTimeAsync(0);
    expect(store.source).toBe('subscription');

    vi.advanceTimersByTime(1999);
    expect(vuSock.lastCommand).toBe('SubscribeVuLevels');
    vi.advanceTimersByTime(1);
    expect(vuSock.lastCommand).toBe('StopSubscription');
  });

  test('the display delay is added: the last event is shown first', async () => {
    store.dispose();
    store = new LevelsStore({
      watchUrl: (listener) => {
        listener(URL1);
        return () => {};
      },
      WebSocket: FakeWebSocket,
      clipInterval: 100,
      staleMs: 500,
    });
    const [vuSock, query] = await started();
    vuSock.reply('VuLevelsEvent', vu); // keeps the subscription alive during the query round
    await queryRound(query, { buffer: 20000, timing: old4096, every: 100 });
    const delay = Math.max(store.delay.playback, store.delay.capture);
    expect(delay).toBeGreaterThan(400);

    vuSock.reply('VuLevelsEvent', { ...vu, playback_rms: [-6, -6] });
    vi.advanceTimersByTime(Math.floor(500 + delay) - 1);
    expect(store.playback.rms).toEqual([-6, -6]);
    expect(subscribes(vuSock)).toBe(1);
    vi.advanceTimersByTime(1);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(vuSock.lastCommand).toBe('StopSubscription');
  });

  test('a lost connection stops the timer', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'setInterval', 'clearTimeout', 'clearInterval'] });
    const [vuSock] = await subscribed();
    vuSock.close();
    vi.advanceTimersByTime(600);
    expect(vuSock.commands.filter((c) => c === 'StopSubscription')).toHaveLength(0);
  });
});

describe('clipping', () => {
  test('polls GetClippedSamples on the query connection, the first value is the baseline', async () => {
    const [, query] = await started();
    await queryRound(query, { clipped: 1234 });
    expect(query.commands).toContain('GetClippedSamples');
    expect(store.clipping).toBe(false);
    await queryRound(query, { clipped: 1234 });
    expect(store.clipping).toBe(false);
  });

  test('an increase sets clipping for clipHold ms', async () => {
    const [, query] = await started();
    await queryRound(query, { clipped: 0 });
    await queryRound(query, { clipped: 5 });
    expect(store.clipping).toBe(true);
    vi.advanceTimersByTime(1999);
    expect(store.clipping).toBe(true);
    vi.advanceTimersByTime(1);
    expect(store.clipping).toBe(false);
  });

  test('the baseline is reset on reconnect', async () => {
    const [, query] = await started();
    await queryRound(query, { clipped: 0 });
    query.close();
    vi.advanceTimersByTime(1000);
    const again = sockets().find((s) => s !== query && s.commands.length === 0)!;
    again.accept();
    again.reply('GetVersion', '5.0.0');
    await vi.waitFor(() => expect(again.commands).toEqual(['GetVersion']));
    await queryRound(again, { clipped: 50 }); // new baseline, not a clip
    expect(store.clipping).toBe(false);
  });

  test('the vu connection is never used for queries', async () => {
    const [vuSock] = await started();
    vi.advanceTimersByTime(5000);
    expect(vuSock.commands).not.toContain('GetClippedSamples');
    expect(vuSock.commands).not.toContain('GetBufferLevel');
  });
});

describe('delay', () => {
  const expected = (buffer: number, timing: { samplerate: number; chunksize: number }) =>
    computeDelays({ bufferFrames: buffer, timing, eventIntervalMs: 1000 / VU_SUBSCRIPTION.max_rate, uiLatencyMs: UI_LATENCY_MS });

  test('no delay until buffer level and config are known', async () => {
    const [vuSock] = await started();
    expect(store.delay).toEqual({ playback: 0, capture: 0 });
    vuSock.reply('VuLevelsEvent', vu);
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
  });

  test('computed from GetBufferLevel and GetConfigJson', async () => {
    const [, query] = await started();
    await queryRound(query, { buffer: 20000, timing: old4096 });
    expect(query.commands).toEqual(['GetVersion', 'GetClippedSamples', 'GetBufferLevel', 'GetConfigJson']);
    expect(store.delay.playback).toBeCloseTo(expected(20000, old4096).playback, 6);
    expect(store.delay.capture).toBeCloseTo(expected(20000, old4096).capture, 6);
    expect(store.delay.playback).toBeGreaterThan(400);
  });

  test('each side is shown after its own delay', async () => {
    const [vuSock, query] = await started();
    await queryRound(query, { buffer: 20000, timing: old4096 });
    const { playback, capture } = store.delay;
    vuSock.reply('VuLevelsEvent', vu);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);

    // timers truncate fractional delays (452.3 ms fires at 452 ms)
    vi.advanceTimersByTime(Math.floor(playback) - 1);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    vi.advanceTimersByTime(1);
    expect(store.playback.rms).toEqual([-41.782547, -43.822617]);
    expect(store.capture.rms).toEqual([FLOOR, FLOOR]); // one chunk later

    vi.advanceTimersByTime(Math.floor(capture) - Math.floor(playback));
    expect(store.capture.rms).toEqual([-16.53926, -14.065467]);
  });

  test('a lost connection drops the pending events', async () => {
    const [vuSock, query] = await started();
    await queryRound(query, { buffer: 20000, timing: old4096 });
    vuSock.reply('VuLevelsEvent', vu);
    vuSock.close();
    vi.advanceTimersByTime(1000);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]);
    expect(store.capture.rms).toEqual([FLOOR, FLOOR]);
  });

  test('an older event never overwrites a newer one when the delay shrinks', async () => {
    // a fast query poll, so the delay can shrink while the old event still waits
    store.dispose();
    store = new LevelsStore({
      watchUrl: (listener) => {
        listener(URL1);
        return () => {};
      },
      WebSocket: FakeWebSocket,
      clipInterval: 50,
      staleMs: 60000,
    });
    const [vuSock, query] = await started();
    await queryRound(query, { buffer: 44100, timing: old4096, every: 50 }); // 1 s buffer
    expect(store.delay.playback).toBe(1000); // capped
    vuSock.reply('VuLevelsEvent', vu); // the old event: shown after 1000 ms

    // the buffer empties within 700 ms: the delay shrinks (smoothed) to a few ms
    for (let i = 0; i < 14; i++) await queryRound(query, { buffer: 0, timing: old4096, every: 50 });
    const small = store.delay.playback;
    expect(small).toBeLessThan(50);
    expect(store.playback.rms).toEqual([FLOOR, FLOOR]); // the old event still waits

    const newer = { ...vu, playback_rms: [-6, -6] };
    vuSock.reply('VuLevelsEvent', newer);
    vi.advanceTimersByTime(Math.ceil(small));
    expect(store.playback.rms).toEqual([-6, -6]);
    vi.advanceTimersByTime(1000); // the old event's timer fires now; it is ignored
    expect(store.playback.rms).toEqual([-6, -6]);
  });

  test('measured again after a reconnect of the query connection', async () => {
    const [, query] = await started();
    await queryRound(query, { buffer: 20000, timing: old4096 });
    const before = store.delay.playback;
    expect(before).toBeGreaterThan(0);

    // while only the query connection is down the levels may still run: keep the last delay
    query.close();
    expect(store.delay.playback).toBe(before);

    // after the reconnect nothing is known until it is measured again (could be another config)
    vi.advanceTimersByTime(1000);
    const again = sockets().find((s) => s !== query && s.commands.length === 0)!;
    again.accept();
    again.reply('GetVersion', '5.0.0');
    await vi.waitFor(() => expect(store.delay).toEqual({ playback: 0, capture: 0 }));
    await queryRound(again, { buffer: 2205, timing: now512 });
    expect(store.delay.playback).toBeCloseTo(expected(2205, now512).playback, 6);
  });
});
