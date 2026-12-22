// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Reload the page after a backend restart, so an open UI (also the kiosk display) always runs the
 * deployed build. The backend sends a new id at every start (event 'backend_id', first thing on
 * connect). The first id this page sees is the backend it was loaded from; a reconnect with the same
 * id was only a network interruption, another id means the backend restarted: reload, before the
 * state that follows is applied.
 *
 * A reload can't loop: the reloaded page takes the id it sees first as its own. As a guard against a
 * browser that doesn't really reload, one reload per backend id per tab (sessionStorage); a second
 * one is only logged.
 */

const RELOADED_KEY = 'headbox.reloadedFor';

/** storage that may be missing or throw (private window, blocked site data) */
type SessionStore = Pick<Storage, 'getItem' | 'setItem'> | null;

function read(store: SessionStore): string | null {
  try {
    return store?.getItem(RELOADED_KEY) ?? null;
  } catch {
    return null;
  }
}

function write(store: SessionStore, id: string) {
  try {
    store?.setItem(RELOADED_KEY, id);
  } catch {
    // without storage the guard is off; the reload itself can't loop
  }
}

/** a handler for the 'backend_id' event; reload and store are injected for the tests */
export function createRestartWatcher(reload: () => void, store: SessionStore) {
  let known: string | null = null;
  return (id: string) => {
    if (known === null || id === known) {
      known = id;
      return;
    }
    known = id;
    if (read(store) === id) {
      console.warn('headbox: the backend restarted, but this page was already reloaded for it');
      return;
    }
    write(store, id);
    reload();
  };
}

function sessionStore(): SessionStore {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

/** the watcher of this page */
export const onBackendId = createRestartWatcher(() => window.location.reload(), sessionStore());
