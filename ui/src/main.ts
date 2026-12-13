import { mount } from 'svelte';
import './app.css';
import App from './App.svelte';
import { initSocket } from './lib/backend/socket';

initSocket();

const app = mount(App, {
  target: document.getElementById('app')!,
});

export default app;
