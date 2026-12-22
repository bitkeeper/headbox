// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Minimal stand-in for the browser WebSocket, for tests only; the test plays CamillaDSP.
 */
export class FakeSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  static instances: FakeSocket[] = [];

  readyState = FakeSocket.CONNECTING;
  sent: { command: string; value?: unknown }[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(readonly url: string) {
    FakeSocket.instances.push(this);
  }

  send(frame: string) {
    this.sent.push(JSON.parse(frame));
  }

  close() {
    if (this.readyState === FakeSocket.CLOSED) return;
    this.readyState = FakeSocket.CLOSED;
    this.onclose?.();
  }

  // ---- test side ----
  accept() {
    this.readyState = FakeSocket.OPEN;
    this.onopen?.();
  }

  /** messages sent by the test side; with `sent` it tells whether a request is unanswered */
  replies = 0;

  reply(reply: string, value?: unknown, result = 'Ok') {
    this.replies++;
    this.onmessage?.({ data: JSON.stringify({ reply, result, value }) });
  }

  raw(data: unknown) {
    this.replies++;
    this.onmessage?.({ data });
  }

  /** the last request still waits for its reply (only meaningful without a subscription) */
  get waiting() {
    return this.sent.length > this.replies;
  }

  get commands() {
    return this.sent.map((m) => m.command);
  }

  get lastCommand() {
    return this.sent.at(-1)?.command;
  }

  static latest() {
    return FakeSocket.instances[FakeSocket.instances.length - 1];
  }
}

export const FakeWebSocket = FakeSocket as unknown as typeof WebSocket;
