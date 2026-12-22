// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// Backend (headbox, aiohttp + python-socketio) used by the dev server proxy.
const backend = process.env.HEADBOX_BACKEND ?? 'http://localhost:9090';

export default defineConfig({
  plugins: [svelte()],
  server: {
    proxy: {
      // socket.io lives at /ws/socket.io on the backend
      '/ws': { target: backend, ws: true },
    },
  },
  test: {
    include: ['src/**/*.test.ts'],
  },
});
