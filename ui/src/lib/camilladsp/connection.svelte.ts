// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * One websocket connection to CamillaDSP.
 *
 * - Requests are sent one at a time: CamillaDSP replies in order, and an `Invalid` reply
 *   doesn't name its command, so only the request in flight can own a reply.
 * - A connection holds at most one subscription. While it is active CamillaDSP accepts only
 *   StopSubscription, so other requests are rejected locally. Use a second connection for
 *   queries (docs/VU_METER_PLAN.md §3.2).
 * - After a lost connection it reconnects with exponential backoff. The subscription is gone
 *   then: `onOpen` runs after every successful (re)connect, and is the place to subscribe.
 */
import { CdspError, decode, encode, type CdspCommand, type CdspEventName } from './protocol';

export type CdspStatus = 'idle' | 'connecting' | 'connected' | 'disconnected';

export type CdspConnectionOptions = {
  /** shown in log messages, e.g. 'vu' or 'query' */
  name?: string;
  /** runs after the handshake of every (re)connect */
  onOpen?: () => void;
  /** runs when an open (handshaked) connection is lost; not on close() */
  onClose?: () => void;
  /** reconnect delay in ms, doubled per failed attempt */
  minBackoff?: number;
  maxBackoff?: number;
  /** a request without a reply within this time (ms) drops the connection */
  requestTimeout?: number;
  /** for tests */
  WebSocket?: typeof WebSocket;
};

type Pending = {
  command: CdspCommand;
  frame: string;
  resolve: (value: unknown) => void;
  reject: (err: CdspError) => void;
};

type Subscription = {
  event: CdspEventName;
  onEvent: (value: unknown) => void;
  onEnd?: (err: CdspError) => void;
};

export class CdspConnection {
  status = $state<CdspStatus>('idle');
  /** CamillaDSP version from the handshake */
  version = $state<string | null>(null);
  lastError = $state<string | null>(null);

  readonly #name: string;
  readonly #onOpen?: () => void;
  readonly #onClose?: () => void;
  readonly #minBackoff: number;
  readonly #maxBackoff: number;
  readonly #requestTimeout: number;
  readonly #WebSocket: typeof WebSocket;

  #url: string | null = null;
  #ws: WebSocket | null = null;
  #queue: Pending[] = [];
  #timeout: ReturnType<typeof setTimeout> | null = null;
  #subscription: Subscription | null = null;
  #backoff: number;
  #reconnect: ReturnType<typeof setTimeout> | null = null;

  constructor(options: CdspConnectionOptions = {}) {
    this.#name = options.name ?? 'cdsp';
    this.#onOpen = options.onOpen;
    this.#onClose = options.onClose;
    this.#minBackoff = options.minBackoff ?? 1000;
    this.#maxBackoff = options.maxBackoff ?? 10000;
    this.#requestTimeout = options.requestTimeout ?? 5000;
    this.#WebSocket = options.WebSocket ?? globalThis.WebSocket;
    this.#backoff = this.#minBackoff;
  }

  get url() {
    return this.#url;
  }

  get subscribed() {
    return this.#subscription !== null;
  }

  /** connects to `url`, or reconnects when the url changed; keeps retrying until close() */
  open(url: string) {
    if (url === this.#url && this.status !== 'idle') return;
    this.#teardown();
    this.#url = url;
    this.#backoff = this.#minBackoff;
    this.#connect();
  }

  /** stops the subscription (if any), closes the socket and stops reconnecting */
  close() {
    this.#teardown();
    this.#url = null;
    this.status = 'idle';
  }

  request(command: CdspCommand, value?: unknown): Promise<unknown> {
    if (!this.#ws || this.#ws.readyState !== this.#WebSocket.OPEN) {
      return Promise.reject(new CdspError('NotConnected', `${this.#name} is not connected`));
    }
    if (this.#subscription && command !== 'StopSubscription') {
      return Promise.reject(new CdspError('Invalid', `${command} not allowed while a subscription is active`));
    }
    return new Promise((resolve, reject) => {
      this.#queue.push({ command, frame: encode(command, value), resolve, reject });
      if (this.#queue.length === 1) this.#sendHead();
    });
  }

  /**
   * Starts a subscription. Resolves when CamillaDSP accepted it, rejects when it refused
   * (e.g. `Invalid` for an unsupported command). `onEnd` runs when CamillaDSP ends it with an
   * error event (e.g. ProcessingStopped); a lost connection ends it without calling `onEnd`.
   */
  async subscribe(
    command: CdspCommand,
    value: unknown,
    event: CdspEventName,
    onEvent: (value: unknown) => void,
    onEnd?: (err: CdspError) => void,
  ): Promise<void> {
    await this.request(command, value);
    this.#subscription = { event, onEvent, onEnd };
  }

  async unsubscribe(): Promise<void> {
    if (!this.#subscription) return;
    // events can still arrive until the StopSubscription reply, they are ignored
    this.#subscription = null;
    await this.request('StopSubscription');
  }

  #connect() {
    const url = this.#url;
    if (!url) return;
    this.status = 'connecting';
    let ws: WebSocket;
    try {
      ws = new this.#WebSocket(url);
    } catch (err) {
      this.lastError = String(err);
      this.#scheduleReconnect();
      return;
    }
    this.#ws = ws;
    ws.onopen = () => this.#handshake(ws);
    ws.onmessage = (ev) => this.#receive(ev.data);
    ws.onclose = () => {
      if (ws === this.#ws) this.#lost(`${this.#name}: connection closed`);
    };
    // onclose always follows onerror, the reconnect happens there
    ws.onerror = () => {
      if (ws === this.#ws) this.lastError = `${this.#name}: websocket error (${url})`;
    };
  }

  async #handshake(ws: WebSocket) {
    try {
      const version = await this.request('GetVersion');
      if (ws !== this.#ws) return;
      this.version = typeof version === 'string' ? version : null;
      this.status = 'connected';
      this.lastError = null;
      this.#backoff = this.#minBackoff;
      console.info(`camilladsp ${this.#name}: connected to ${this.#url}, CamillaDSP ${this.version}`);
      this.#onOpen?.();
    } catch (err) {
      if (ws !== this.#ws) return;
      this.lastError = String(err);
      ws.close();
    }
  }

  #receive(frame: unknown) {
    const msg = decode(frame);
    const sub = this.#subscription;

    if (sub && msg.name === sub.event) {
      if (msg.kind === 'event') {
        sub.onEvent(msg.value);
      } else if (msg.kind === 'error') {
        this.#subscription = null;
        this.lastError = String(msg.error);
        sub.onEnd?.(msg.error);
      }
      return;
    }
    if (msg.kind === 'event') return; // late event after unsubscribe

    const head = this.#queue[0];
    if (!head || (msg.name !== head.command && msg.name !== 'Invalid')) {
      console.warn(`camilladsp ${this.#name}: unexpected message`, frame);
      return;
    }
    this.#queue.shift();
    this.#clearTimeout();
    if (msg.kind === 'error') {
      head.reject(msg.error);
    } else {
      head.resolve(msg.value);
    }
    if (this.#queue.length > 0) this.#sendHead();
  }

  #sendHead() {
    const head = this.#queue[0];
    this.#ws?.send(head.frame);
    this.#clearTimeout();
    this.#timeout = setTimeout(() => {
      this.lastError = `${this.#name}: ${head.command} timed out`;
      this.#ws?.close();
    }, this.#requestTimeout);
  }

  #lost(reason: string) {
    const wasConnected = this.status === 'connected';
    this.#detach(reason);
    this.version = null;
    this.status = 'disconnected';
    this.#scheduleReconnect();
    if (wasConnected) this.#onClose?.();
  }

  #scheduleReconnect() {
    this.status = 'disconnected';
    const delay = this.#backoff;
    this.#backoff = Math.min(this.#backoff * 2, this.#maxBackoff);
    this.#reconnect = setTimeout(() => {
      this.#reconnect = null;
      this.#connect();
    }, delay);
  }

  /** closes the socket without reconnecting */
  #teardown() {
    if (this.#reconnect) {
      clearTimeout(this.#reconnect);
      this.#reconnect = null;
    }
    const ws = this.#ws;
    if (ws && ws.readyState === this.#WebSocket.OPEN && this.#subscription) {
      // a clean stop avoids a warning in the CamillaDSP log
      ws.send(encode('StopSubscription'));
    }
    this.#detach(`${this.#name}: closed`);
    this.version = null;
    if (ws) {
      ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
      ws.close();
    }
  }

  /** forgets the socket, its subscription and its pending requests */
  #detach(reason: string) {
    this.#ws = null;
    this.#subscription = null;
    this.#clearTimeout();
    const queue = this.#queue;
    this.#queue = [];
    for (const p of queue) p.reject(new CdspError('NotConnected', reason));
  }

  #clearTimeout() {
    if (this.#timeout) {
      clearTimeout(this.#timeout);
      this.#timeout = null;
    }
  }
}
