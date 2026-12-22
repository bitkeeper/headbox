// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Where the ui finds the CamillaDSP websocket.
 *
 * Resolution order (docs/VU_METER_PLAN.md §4.1):
 *  1. VITE_CDSP_URL, a development override (e.g. ws://192.168.178.33:1234)
 *  2. the backend event `cdsp_location` ({host, port}, sent on connect); a loopback or
 *     wildcard host is replaced by the host the page was loaded from, because the browser
 *     usually runs on another machine than the backend
 *  3. otherwise null: not known yet, stay disconnected
 */

export type CdspLocation = { host: string; port: number };

export function asCdspLocation(value: unknown): CdspLocation | null {
  if (typeof value !== 'object' || value === null) return null;
  const { host, port } = value as Record<string, unknown>;
  if (typeof host !== 'string' || host === '') return null;
  if (typeof port !== 'number' || !Number.isInteger(port) || port <= 0 || port > 65535) return null;
  return { host, port };
}

/** hosts the backend can use but a browser on another machine can't */
export function isLocalOnlyHost(host: string): boolean {
  const h = host.toLowerCase().replace(/^\[|\]$/g, '');
  return h === 'localhost' || h === '::1' || h === '0.0.0.0' || h === '::' || h.startsWith('127.');
}

export function resolveCdspUrl(override: string | undefined, location: CdspLocation | null, pageHost: string): string | null {
  if (override) return override;
  if (!location) return null;

  let host = isLocalOnlyHost(location.host) && pageHost ? pageHost : location.host;
  // bare IPv6 addresses need brackets in a url (page hostnames already have them)
  if (host.includes(':') && !host.startsWith('[')) host = `[${host}]`;
  return `ws://${host}:${location.port}`;
}

export const cdspConfig = $state<{ location: CdspLocation | null }>({ location: null });

export type CdspUrlListener = (url: string | null) => void;
const listeners = new Set<CdspUrlListener>();

/** handler for the backend `cdsp_location` event; invalid payloads are ignored */
export function setCdspLocation(value: unknown) {
  const location = asCdspLocation(value);
  if (location) {
    cdspConfig.location = location;
    const url = cdspUrl();
    for (const listener of listeners) listener(url);
  } else {
    console.warn('camilladsp: ignoring invalid cdsp_location', value);
  }
}

/** current CamillaDSP websocket url, or null while unknown; reactive in components (reads cdspConfig) */
export function cdspUrl(): string | null {
  return resolveCdspUrl(import.meta.env.VITE_CDSP_URL, cdspConfig.location, globalThis.location?.hostname ?? '');
}

/**
 * Calls `listener` now and after every location update (also when the url stays the same).
 * Plain callbacks instead of an $effect, so it works outside components and in node tests.
 * Returns the unsubscribe function.
 */
export function watchCdspUrl(listener: CdspUrlListener): () => void {
  listeners.add(listener);
  listener(cdspUrl());
  return () => listeners.delete(listener);
}
