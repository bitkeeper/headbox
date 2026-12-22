// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';
import { CdspConnection } from './connection.svelte';
import { CdspError } from './protocol';
import { FakeSocket, FakeWebSocket } from './fakesocket.testutil';

const latest = () => FakeSocket.latest();
const URL1 = 'ws://192.168.178.33:1234';
let connections: CdspConnection[] = [];

function create(onOpen = vi.fn()) {
  const conn = new CdspConnection({
    name: 'test',
    onOpen,
    minBackoff: 1000,
    maxBackoff: 4000,
    requestTimeout: 500,
    WebSocket: FakeWebSocket,
  });
  connections.push(conn);
  return { conn, onOpen };
}

/** opens and completes the GetVersion handshake */
async function connected(onOpen = vi.fn()) {
  const { conn } = create(onOpen);
  conn.open(URL1);
  const ws = latest();
  ws.accept();
  ws.reply('GetVersion', '5.0.0');
  await vi.waitFor(() => expect(conn.status).toBe('connected'));
  return { conn, ws, onOpen };
}

beforeEach(() => {
  FakeSocket.instances = [];
  vi.spyOn(console, 'info').mockImplementation(() => {});
  vi.spyOn(console, 'warn').mockImplementation(() => {});
});

afterEach(() => {
  // stops request timeouts and reconnect timers
  for (const c of connections) c.close();
  connections = [];
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('handshake', () => {
  test('GetVersion, then connected and onOpen', async () => {
    const { conn, ws, onOpen } = await connected();
    expect(ws.url).toBe(URL1);
    expect(ws.commands).toEqual(['GetVersion']);
    expect(conn.version).toBe('5.0.0');
    expect(onOpen).toHaveBeenCalledOnce();
  });

  test('status is connecting until the handshake is done', () => {
    const { conn } = create();
    conn.open(URL1);
    expect(conn.status).toBe('connecting');
    latest().accept();
    expect(conn.status).toBe('connecting');
  });

  test('open with the same url is a no-op, another url reconnects', async () => {
    const { conn, ws } = await connected();
    conn.open(URL1);
    expect(FakeSocket.instances).toHaveLength(1);
    conn.open('ws://10.0.0.5:1234');
    expect(ws.readyState).toBe(FakeSocket.CLOSED);
    expect(latest().url).toBe('ws://10.0.0.5:1234');
    expect(conn.status).toBe('connecting');
  });
});

describe('requests', () => {
  test('are sent one at a time and matched in order', async () => {
    const { conn, ws } = await connected();
    const a = conn.request('GetState');
    const b = conn.request('GetClippedSamples');
    expect(ws.commands).toEqual(['GetVersion', 'GetState']);
    ws.reply('GetState', 'Running');
    expect(await a).toBe('Running');
    expect(ws.commands).toEqual(['GetVersion', 'GetState', 'GetClippedSamples']);
    ws.reply('GetClippedSamples', 0);
    expect(await b).toBe(0);
  });

  test('value is sent along', async () => {
    const { conn, ws } = await connected();
    conn.request('GetSpectrum', { side: 'playback', channel: null, min_freq: 20, max_freq: 20000, n_bins: 8 }).catch(() => {});
    expect(ws.sent[1]).toEqual({
      command: 'GetSpectrum',
      value: { side: 'playback', channel: null, min_freq: 20, max_freq: 20000, n_bins: 8 },
    });
  });

  test('error result rejects with CdspError', async () => {
    const { conn, ws } = await connected();
    const p = conn.request('GetSpectrum', {});
    ws.onmessage?.({ data: '{"reply":"GetSpectrum","result":"InvalidRequestError","message":"No audio data available"}' });
    await expect(p).rejects.toMatchObject({ code: 'InvalidRequestError' });
  });

  test('Invalid reply rejects the request in flight', async () => {
    const { conn, ws } = await connected();
    const p = conn.request('GetState');
    ws.raw('{"reply":"Invalid","error":"unknown variant"}');
    await expect(p).rejects.toMatchObject({ code: 'Invalid' });
  });

  test('unexpected replies are ignored', async () => {
    const { conn, ws } = await connected();
    const p = conn.request('GetState');
    ws.reply('GetClippedSamples', 3);
    ws.raw('garbage');
    ws.reply('GetState', 'Running');
    expect(await p).toBe('Running');
  });

  test('rejected when not connected', async () => {
    const { conn } = create();
    await expect(conn.request('GetState')).rejects.toMatchObject({ code: 'NotConnected' });
  });

  test('pending requests are rejected when the connection drops', async () => {
    const { conn, ws } = await connected();
    const p = conn.request('GetState');
    ws.close();
    await expect(p).rejects.toBeInstanceOf(CdspError);
    expect(conn.status).toBe('disconnected');
  });

  test('a timeout drops the connection', async () => {
    const { conn, ws } = await connected();
    vi.useFakeTimers();
    const p = conn.request('GetState');
    vi.advanceTimersByTime(500);
    await expect(p).rejects.toMatchObject({ code: 'NotConnected' });
    expect(ws.readyState).toBe(FakeSocket.CLOSED);
    expect(conn.lastError).toContain('timed out');
  });
});

describe('subscription', () => {
  const vuValue = { playback_rms: [-41.7, -43.8], playback_peak: [-33.1, -34.6], capture_rms: [], capture_peak: [] };

  async function subscribed() {
    const c = await connected();
    const onEvent = vi.fn();
    const onEnd = vi.fn();
    const p = c.conn.subscribe('SubscribeVuLevels', { max_rate: 25, attack: 10, release: 300 }, 'VuLevelsEvent', onEvent, onEnd);
    c.ws.reply('SubscribeVuLevels');
    await p;
    return { ...c, onEvent, onEnd };
  }

  test('events reach the handler', async () => {
    const { conn, ws, onEvent } = await subscribed();
    expect(conn.subscribed).toBe(true);
    expect(ws.sent[1]).toEqual({ command: 'SubscribeVuLevels', value: { max_rate: 25, attack: 10, release: 300 } });
    ws.reply('VuLevelsEvent', vuValue);
    ws.reply('VuLevelsEvent', vuValue);
    expect(onEvent).toHaveBeenCalledTimes(2);
    expect(onEvent).toHaveBeenCalledWith(vuValue);
  });

  test('refused subscription rejects and stays unsubscribed', async () => {
    const { conn, ws } = await connected();
    const p = conn.subscribe('SubscribeVuLevels', {}, 'VuLevelsEvent', vi.fn());
    ws.raw('{"reply":"Invalid","error":"unknown variant `SubscribeVuLevels`"}');
    await expect(p).rejects.toMatchObject({ code: 'Invalid' });
    expect(conn.subscribed).toBe(false);
  });

  test('other requests are rejected locally while subscribed', async () => {
    const { conn, ws } = await subscribed();
    await expect(conn.request('GetClippedSamples')).rejects.toMatchObject({ code: 'Invalid' });
    expect(ws.commands).toEqual(['GetVersion', 'SubscribeVuLevels']);
  });

  test('unsubscribe sends StopSubscription and ignores late events', async () => {
    const { conn, ws, onEvent } = await subscribed();
    const p = conn.unsubscribe();
    expect(conn.subscribed).toBe(false);
    ws.reply('VuLevelsEvent', vuValue);
    ws.reply('StopSubscription');
    await p;
    expect(ws.commands).toEqual(['GetVersion', 'SubscribeVuLevels', 'StopSubscription']);
    expect(onEvent).not.toHaveBeenCalled();
  });

  test('error event ends the subscription and calls onEnd', async () => {
    const { conn, ws, onEnd, onEvent } = await subscribed();
    ws.reply('VuLevelsEvent', 'Done', 'ProcessingStopped');
    expect(onEnd).toHaveBeenCalledOnce();
    expect(onEnd.mock.calls[0][0]).toMatchObject({ code: 'ProcessingStopped' });
    expect(conn.subscribed).toBe(false);
    expect(conn.status).toBe('connected');
    ws.reply('VuLevelsEvent', vuValue);
    expect(onEvent).not.toHaveBeenCalled();
  });

  test('close sends StopSubscription before closing', async () => {
    const { conn, ws } = await subscribed();
    conn.close();
    expect(ws.commands.at(-1)).toBe('StopSubscription');
    expect(ws.readyState).toBe(FakeSocket.CLOSED);
    expect(conn.status).toBe('idle');
  });
});

describe('reconnect', () => {
  test('with exponential backoff, capped, and reset after success', async () => {
    vi.useFakeTimers();
    const { conn, onOpen } = create();
    conn.open(URL1);
    latest().close(); // refused
    expect(conn.status).toBe('disconnected');

    vi.advanceTimersByTime(999);
    expect(FakeSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(FakeSocket.instances).toHaveLength(2); // after 1 s
    latest().close();
    vi.advanceTimersByTime(2000);
    expect(FakeSocket.instances).toHaveLength(3); // after 2 s
    latest().close();
    vi.advanceTimersByTime(4000);
    expect(FakeSocket.instances).toHaveLength(4); // after 4 s
    latest().close();
    vi.advanceTimersByTime(4000);
    expect(FakeSocket.instances).toHaveLength(5); // capped at 4 s

    latest().accept();
    latest().reply('GetVersion', '5.0.0');
    await vi.waitFor(() => expect(conn.status).toBe('connected'));
    expect(onOpen).toHaveBeenCalledOnce();

    latest().close(); // lost after success: back to the minimum delay
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.instances).toHaveLength(6);
  });

  test('onOpen runs again after a reconnect, the subscription is gone', async () => {
    const { conn, ws, onOpen } = await connected();
    const p = conn.subscribe('SubscribeVuLevels', {}, 'VuLevelsEvent', vi.fn());
    ws.reply('SubscribeVuLevels');
    await p;

    vi.useFakeTimers();
    ws.close();
    expect(conn.subscribed).toBe(false);
    expect(conn.version).toBeNull();
    vi.advanceTimersByTime(1000);
    vi.useRealTimers();
    latest().accept();
    latest().reply('GetVersion', '5.0.0');
    await vi.waitFor(() => expect(onOpen).toHaveBeenCalledTimes(2));
  });

  test('onClose runs when an open connection is lost, not on close() or a failed connect', async () => {
    const onClose = vi.fn();
    const conn = new CdspConnection({ onClose, WebSocket: FakeWebSocket });
    connections.push(conn);
    conn.open(URL1);
    latest().close(); // refused before the handshake
    expect(onClose).not.toHaveBeenCalled();

    conn.open('ws://10.0.0.5:1234');
    latest().accept();
    latest().reply('GetVersion', '5.0.0');
    await vi.waitFor(() => expect(conn.status).toBe('connected'));
    latest().close();
    expect(onClose).toHaveBeenCalledOnce();

    conn.close();
    expect(onClose).toHaveBeenCalledOnce();
  });

  test('a failed handshake closes and retries', async () => {
    vi.useFakeTimers();
    const { conn } = create();
    conn.open(URL1);
    const ws = latest();
    ws.accept();
    ws.raw('{"reply":"Invalid","error":"nope"}');
    await vi.waitFor(() => expect(ws.readyState).toBe(FakeSocket.CLOSED));
    expect(conn.status).toBe('disconnected');
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.instances).toHaveLength(2);
  });

  test('close stops reconnecting', async () => {
    vi.useFakeTimers();
    const { conn } = create();
    conn.open(URL1);
    latest().close();
    conn.close();
    vi.advanceTimersByTime(10000);
    expect(FakeSocket.instances).toHaveLength(1);
    expect(conn.status).toBe('idle');
  });
});
