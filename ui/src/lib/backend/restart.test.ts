// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { describe, expect, it, vi } from 'vitest';
import { createRestartWatcher } from './restart';

function memoryStore() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
  };
}

describe('createRestartWatcher', () => {
  it('takes the first id as the backend of this page', () => {
    const reload = vi.fn();
    const watch = createRestartWatcher(reload, memoryStore());
    watch('a');
    expect(reload).not.toHaveBeenCalled();
  });

  it('does not reload on a reconnect to the same backend', () => {
    const reload = vi.fn();
    const watch = createRestartWatcher(reload, memoryStore());
    watch('a');
    watch('a');
    expect(reload).not.toHaveBeenCalled();
  });

  it('reloads when the backend restarted', () => {
    const reload = vi.fn();
    const watch = createRestartWatcher(reload, memoryStore());
    watch('a');
    watch('b');
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it('reloads only once per backend id in a tab', () => {
    const store = memoryStore();
    const reload = vi.fn();
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    // the page before the reload
    const before = createRestartWatcher(reload, store);
    before('a');
    before('b');
    // a page that still knew 'a' after the reload: no second reload for 'b'
    const after = createRestartWatcher(reload, store);
    after('a');
    after('b');
    expect(reload).toHaveBeenCalledTimes(1);
    expect(warn).toHaveBeenCalledTimes(1);
    warn.mockRestore();
  });

  it('reloads again for the next restart', () => {
    const reload = vi.fn();
    const watch = createRestartWatcher(reload, memoryStore());
    watch('a');
    watch('b');
    watch('c');
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it('works without storage, also when it throws', () => {
    const reload = vi.fn();
    const throwing = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    };
    const watch = createRestartWatcher(reload, throwing);
    watch('a');
    watch('b');
    const watchNone = createRestartWatcher(reload, null);
    watchNone('a');
    watchNone('b');
    expect(reload).toHaveBeenCalledTimes(2);
  });
});
