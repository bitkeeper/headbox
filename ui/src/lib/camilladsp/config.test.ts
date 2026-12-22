// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, test, vi } from 'vitest';
import { asCdspLocation, cdspConfig, isLocalOnlyHost, resolveCdspUrl, setCdspLocation, watchCdspUrl } from './config.svelte';

const live = { host: '192.168.178.33', port: 1234 };

describe('asCdspLocation', () => {
  test('payload as sent by the backend', () => {
    expect(asCdspLocation({ host: '192.168.178.33', port: 1234 })).toEqual(live);
  });

  test.each([
    ['null', null],
    ['string', 'ws://x:1'],
    ['missing port', { host: 'x' }],
    ['port as string', { host: 'x', port: '1234' }],
    ['port out of range', { host: 'x', port: 70000 }],
    ['empty host', { host: '', port: 1234 }],
  ])('rejects %s', (_label, value) => {
    expect(asCdspLocation(value)).toBeNull();
  });
});

test('isLocalOnlyHost', () => {
  for (const h of ['localhost', 'LOCALHOST', '127.0.0.1', '127.1.2.3', '::1', '[::1]', '0.0.0.0', '::']) {
    expect(isLocalOnlyHost(h), h).toBe(true);
  }
  for (const h of ['192.168.178.33', 'headbox.local', 'fe80::1', '10.0.0.127']) {
    expect(isLocalOnlyHost(h), h).toBe(false);
  }
});

describe('resolveCdspUrl', () => {
  test('override wins', () => {
    expect(resolveCdspUrl('ws://10.0.0.5:4321', live, 'page')).toBe('ws://10.0.0.5:4321');
  });

  test('empty override is ignored', () => {
    expect(resolveCdspUrl('', live, 'page')).toBe('ws://192.168.178.33:1234');
  });

  test('unknown location', () => {
    expect(resolveCdspUrl(undefined, null, 'page')).toBeNull();
  });

  test('backend location', () => {
    expect(resolveCdspUrl(undefined, live, 'localhost')).toBe('ws://192.168.178.33:1234');
  });

  test('loopback host is replaced by the page host', () => {
    expect(resolveCdspUrl(undefined, { host: '127.0.0.1', port: 1234 }, '192.168.178.33')).toBe('ws://192.168.178.33:1234');
  });

  test('loopback host is kept when there is no page host', () => {
    expect(resolveCdspUrl(undefined, { host: 'localhost', port: 1234 }, '')).toBe('ws://localhost:1234');
  });

  test('ipv6 hosts get brackets', () => {
    expect(resolveCdspUrl(undefined, { host: 'fe80::1', port: 1234 }, 'page')).toBe('ws://[fe80::1]:1234');
    expect(resolveCdspUrl(undefined, { host: '::1', port: 1234 }, '[fe80::2]')).toBe('ws://[fe80::2]:1234');
  });
});

describe('setCdspLocation', () => {
  test('stores a valid location', () => {
    setCdspLocation({ host: '192.168.178.33', port: 1234 });
    expect(cdspConfig.location).toEqual(live);
  });

  test('watchCdspUrl: called now, on updates, not after unsubscribe', () => {
    const listener = vi.fn();
    const unwatch = watchCdspUrl(listener);
    expect(listener).toHaveBeenLastCalledWith('ws://192.168.178.33:1234');
    setCdspLocation({ host: '10.0.0.5', port: 4321 });
    expect(listener).toHaveBeenLastCalledWith('ws://10.0.0.5:4321');
    unwatch();
    setCdspLocation({ host: '192.168.178.33', port: 1234 });
    expect(listener).toHaveBeenCalledTimes(2);
  });

  test('keeps the previous location on an invalid payload', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    setCdspLocation({ host: 'x' });
    expect(cdspConfig.location).toEqual(live);
    expect(warn).toHaveBeenCalledOnce();
    warn.mockRestore();
  });
});
