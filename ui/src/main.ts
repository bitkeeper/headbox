// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

import { mount } from 'svelte';
import './app.css';
import App from './App.svelte';
import { initSocket } from './lib/backend/socket';
import { initUiScale } from './lib/uiscale';

initUiScale();

initSocket();

const app = mount(App, {
  target: document.getElementById('app')!,
});

export default app;
