// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Playback and capture levels and clip state of CamillaDSP, for the vu meters.
 *
 * Two connections (a subscribed socket accepts nothing but StopSubscription, §3.2):
 *  - `vu`:    SubscribeVuLevels -> playback/capture rms and peak. If CamillaDSP rejects the command it falls back
 *             to polling GetSignalLevelsSinceLast.
 *  - `query`: polls GetClippedSamples -> clipping, and GetBufferLevel + GetConfigJson -> delay.
 *
 * Every level event is shown `delay` ms after it arrived (delay.ts), so the meters stay in sync
 * with what is heard: CamillaDSP measures before the playback buffer.
 *
 * The url comes from watchCdspUrl() (config.svelte.ts) and is followed: the connections open when
 * it becomes known and move when it changes. While not connected the levels sit at FLOOR.
 *
 * When no level event arrives for `staleMs` (plus the display delay) the levels drop to FLOOR and the
 * subscription is made again. CamillaDSP doesn't end a subscription when it stalls (the USB source:
 * the pc stops sending, stop_on_inactive false keeps CamillaDSP running): the open subscription
 * gets no more events and the meters would freeze at the last chunk, a new one gets the stalled
 * levels (playback [], capture -200 dB).
 * A stall can also show up as events that keep repeating the same levels. Only an event that differs
 * from the previous one counts as fresh; repeats don't restart the timer and are dropped once it
 * fired. The subscription is alive then, so it is not made again (docs/VU_METER_PLAN.md §4.5).
 * Read-only towards CamillaDSP, see docs/VU_METER_PLAN.md §2.
 */
import { ClipCounter } from './clip';
import { watchCdspUrl, type CdspUrlListener } from './config.svelte';
import { CdspConnection, type CdspStatus } from './connection.svelte';
import { NO_DELAY, asDeviceTiming, computeDelays, smooth, type Delays, type DeviceTiming } from './delay';
import { CdspError, asNumber, asSignalLevels, type SignalLevels, type VuSubscription } from './protocol';

/** dB value for "no signal"; CamillaDSP reports silence as about -1000 dB */
export const FLOOR = -100;

/**
 * max_rate caps the event rate; CamillaDSP itself sends at most one event per chunk. Measured
 * (2026-10-05, chunksize 512 at 44.1 kHz): uncapped about 60 Hz but in bursts, capped the gaps
 * stay about 45 ms whatever max_rate says (30 -> 22 Hz, 40..60 -> 31..33 Hz with paired
 * events). 30 gives evenly spaced updates; the store measures the real interval for the delay.
 *
 * attack/release 10 ms: nearly raw levels. release also smooths the peaks (measured: up to 7 dB
 * higher at 300 ms), and the meters apply their own ballistics (lib/ballistics.ts).
 */
export const VU_SUBSCRIPTION: VuSubscription = { max_rate: 30, attack: 10, release: 10 };

/**
 * latency the meters add themselves: one 16 ms frame. Their ballistics (lib/ballistics.ts) lag by
 * design; that lag is the meter behaviour, not latency to correct.
 */
export const UI_LATENCY_MS = 16;

const envOffset = Number(import.meta.env.VITE_CDSP_LEVEL_OFFSET_MS ?? 0);

export type LevelsSource = 'subscription' | 'polling' | null;

export type LevelsOptions = {
  /** calls the listener with the CamillaDSP url (null while unknown) now and on changes; returns unwatch */
  watchUrl?: (listener: CdspUrlListener) => () => void;
  /** polling fallback interval (ms) */
  pollInterval?: number;
  /** GetClippedSamples interval (ms) */
  clipInterval?: number;
  /** how long `clipping` stays true after a clip (ms) */
  clipHold?: number;
  /** delay before subscribing again after CamillaDSP ended or refused it (ms) */
  retryDelay?: number;
  /** no level event for this long (ms, plus the display delay): FLOOR and subscribe again */
  staleMs?: number;
  /** how often samplerate/chunksize are read again (ms) */
  configInterval?: number;
  /** see UI_LATENCY_MS */
  uiLatencyMs?: number;
  /** manual delay correction (ms, may be negative); default VITE_CDSP_LEVEL_OFFSET_MS */
  offsetMs?: number;
  /** upper limit of the delay (ms) */
  maxDelayMs?: number;
  /** for tests */
  WebSocket?: typeof WebSocket;
};

/** two channels (L, R) in dB; missing, non-finite and very low values become FLOOR */
export function toChannels(values: readonly number[]): [number, number] {
  const ch = (v: number | undefined) => (v === undefined || !Number.isFinite(v) || v < FLOOR ? FLOOR : v);
  return [ch(values[0]), ch(values[1])];
}

/** capture = CamillaDSP input (before processing), playback = output (after processing) */
export type LevelsSide = 'playback' | 'capture';

export type SideLevels = {
  /** rms (VU) level per channel (L, R) in dB */
  rms: [number, number];
  /** peak level per channel in dB, as reported (no hold, see peakhold.ts) */
  peak: [number, number];
};

const silent = (): SideLevels => ({ rms: [FLOOR, FLOOR], peak: [FLOOR, FLOOR] });
const isSilent = (s: SideLevels) => [...s.rms, ...s.peak].every((v) => v === FLOOR);

const sameValues = (a: readonly number[], b: readonly number[]) => a.length === b.length && a.every((v, i) => v === b[i]);
/** bit-identical raw levels: CamillaDSP repeating the last chunk while stalled */
const sameLevels = (a: SignalLevels, b: SignalLevels) =>
  sameValues(a.playback_rms, b.playback_rms) &&
  sameValues(a.playback_peak, b.playback_peak) &&
  sameValues(a.capture_rms, b.capture_rms) &&
  sameValues(a.capture_peak, b.capture_peak);

export class LevelsStore {
  playback = $state<SideLevels>(silent());
  capture = $state<SideLevels>(silent());
  /** true for `clipHold` ms after CamillaDSP clipped samples at playback */
  clipping = $state(false);
  /** where the levels come from right now */
  source = $state<LevelsSource>(null);
  /** current display delay per side (ms) */
  delay = $state<Delays>(NO_DELAY);

  readonly #watchUrl: (listener: CdspUrlListener) => () => void;
  readonly #pollInterval: number;
  readonly #clipInterval: number;
  readonly #clipHold: number;
  readonly #retryDelay: number;
  readonly #staleMs: number;
  readonly #configInterval: number;
  readonly #uiLatencyMs: number;
  readonly #offsetMs: number;
  readonly #maxDelayMs: number;
  readonly #vu: CdspConnection;
  readonly #query: CdspConnection;
  readonly #clip = new ClipCounter();

  #users = 0;
  #unwatch: (() => void) | null = null;
  #retry: ReturnType<typeof setTimeout> | null = null;
  // no level events (staleMs): the timer, and how often in a row it fired without an event since
  #stale: ReturnType<typeof setTimeout> | null = null;
  #staleCount = 0;
  // raw levels of the last fresh event (null: the next one counts as fresh), whether repeats of
  // it arrived since the timer was armed, and whether they are hidden (the timer fired)
  #lastLevels: SignalLevels | null = null;
  #repeated = false;
  #repeatsHidden = false;
  #poll: ReturnType<typeof setInterval> | null = null;
  #polling = false;
  #queryTimer: ReturnType<typeof setInterval> | null = null;
  #queryBusy = false;
  #clipHoldTimer: ReturnType<typeof setTimeout> | null = null;

  // delay inputs
  #timing: DeviceTiming | null = null;
  #timingAt = 0;
  #bufferFrames: number | null = null;
  #lastEventAt: number | null = null;
  #eventIntervalMs: number | null = null;
  // delayed playout: a reset bumps the generation so pending events are dropped; the
  // sequence number keeps an older event from overwriting a newer one
  #generation = 0;
  #seq = 0;
  #shown: Record<LevelsSide, number> = { playback: 0, capture: 0 };
  #pending = new Set<ReturnType<typeof setTimeout>>();

  constructor(options: LevelsOptions = {}) {
    this.#watchUrl = options.watchUrl ?? watchCdspUrl;
    this.#pollInterval = options.pollInterval ?? 40;
    this.#clipInterval = options.clipInterval ?? 1000;
    this.#clipHold = options.clipHold ?? 2000;
    this.#retryDelay = options.retryDelay ?? 2000;
    this.#staleMs = options.staleMs ?? 500;
    this.#configInterval = options.configInterval ?? 10000;
    this.#uiLatencyMs = options.uiLatencyMs ?? UI_LATENCY_MS;
    this.#offsetMs = options.offsetMs ?? (Number.isFinite(envOffset) ? envOffset : 0);
    this.#maxDelayMs = options.maxDelayMs ?? 1000;
    this.#vu = new CdspConnection({
      name: 'vu',
      WebSocket: options.WebSocket,
      onOpen: () => void this.#subscribe(),
      onClose: () => this.#stopLevels(),
    });
    this.#query = new CdspConnection({
      name: 'query',
      WebSocket: options.WebSocket,
      onOpen: () => {
        // a reconnect can mean another CamillaDSP (restart, new config): measure again
        this.#clip.reset();
        this.#timing = null;
        this.#bufferFrames = null;
        this.#updateDelay();
      },
    });
  }

  /** status of the levels connection */
  get status(): CdspStatus {
    return this.#vu.status;
  }

  get version() {
    return this.#vu.version;
  }

  get lastError() {
    return this.#vu.lastError ?? this.#query.lastError;
  }

  /** starts monitoring; counted, so every start() needs a stop() */
  start() {
    if (this.#users++ > 0) return;
    this.#unwatch = this.#watchUrl((url) => this.#follow(url));
    this.#queryTimer = setInterval(() => void this.#pollQuery(), this.#clipInterval);
  }

  stop() {
    if (this.#users === 0 || --this.#users > 0) return;
    this.dispose();
  }

  /** stops monitoring regardless of the number of users (HMR, tests) */
  dispose() {
    this.#users = 0;
    this.#unwatch?.();
    this.#unwatch = null;
    if (this.#queryTimer) clearInterval(this.#queryTimer);
    this.#queryTimer = null;
    if (this.#clipHoldTimer) clearTimeout(this.#clipHoldTimer);
    this.#clipHoldTimer = null;
    this.clipping = false;
    this.#follow(null);
  }

  #follow(url: string | null) {
    if (url) {
      this.#vu.open(url);
      this.#query.open(url);
    } else {
      this.#vu.close();
      this.#query.close();
      this.#stopLevels();
    }
  }

  async #subscribe() {
    this.#clearRetry();
    try {
      await this.#vu.subscribe(
        'SubscribeVuLevels',
        VU_SUBSCRIPTION,
        'VuLevelsEvent',
        (value) => this.#apply(value),
        (err) => {
          // e.g. ProcessingStopped: CamillaDSP ended the stream, the socket stays open
          console.info(`camilladsp vu: subscription ended (${err.message})`);
          this.#stopLevels();
          this.#retryLater();
        },
      );
      this.source = 'subscription';
      this.#armStale();
    } catch (err) {
      if (!(err instanceof CdspError) || err.code === 'NotConnected') return; // onOpen runs again
      if (err.code === 'Invalid') {
        console.info('camilladsp vu: SubscribeVuLevels not supported, polling instead');
        this.#startPolling();
      } else {
        // e.g. ProcessingNotRunningError
        this.#retryLater();
      }
    }
  }

  #retryLater() {
    this.#clearRetry();
    this.#retry = setTimeout(() => {
      this.#retry = null;
      if (this.#vu.status === 'connected') void this.#subscribe();
    }, this.#retryDelay);
  }

  #clearRetry() {
    if (this.#retry) clearTimeout(this.#retry);
    this.#retry = null;
  }

  #startPolling() {
    this.source = 'polling';
    this.#armStale();
    this.#poll = setInterval(async () => {
      if (this.#polling || this.#vu.status !== 'connected') return;
      this.#polling = true;
      try {
        this.#apply(await this.#vu.request('GetSignalLevelsSinceLast'));
      } catch {
        this.#reset();
      } finally {
        this.#polling = false;
      }
    }, this.#pollInterval);
  }

  /** subscription and polling are gone (connection lost, closed or stream ended) */
  #stopLevels() {
    this.#clearRetry();
    this.#clearStale();
    this.#staleCount = 0;
    if (this.#poll) clearInterval(this.#poll);
    this.#poll = null;
    this.source = null;
    this.#reset();
  }

  /** a level event arrived: show each side after its delay */
  #apply(value: unknown) {
    const levels = asSignalLevels(value);
    if (!levels) return;
    if (this.#lastLevels && sameLevels(levels, this.#lastLevels)) {
      // a repeat doesn't restart the timer; once it fired, it can't bring the frozen level back
      this.#repeated = true;
      if (this.#repeatsHidden) return;
    } else {
      this.#lastLevels = levels;
      this.#repeated = false;
      this.#repeatsHidden = false;
      this.#staleCount = 0;
      this.#armStale();
    }
    this.#measureInterval();
    const seq = ++this.#seq;
    this.#show('playback', seq, levels);
    this.#show('capture', seq, levels);
  }

  #show(side: LevelsSide, seq: number, levels: SignalLevels) {
    const generation = this.#generation;
    const update = () => {
      if (generation !== this.#generation || seq <= this.#shown[side]) return;
      this.#shown[side] = seq;
      const [rms, peak] =
        side === 'playback' ? [levels.playback_rms, levels.playback_peak] : [levels.capture_rms, levels.capture_peak];
      this[side] = { rms: toChannels(rms), peak: toChannels(peak) };
    };
    const delay = this.delay[side];
    if (delay <= 0) {
      update();
      return;
    }
    const timer = setTimeout(() => {
      this.#pending.delete(timer);
      update();
    }, delay);
    this.#pending.add(timer);
  }

  /**
   * (Re)starts the timer for the next level event: staleMs after the last one, plus the display delay
   * (the last event is shown that much later). After a resubscribe that brought no events either, the
   * next try waits retryDelay.
   */
  #armStale() {
    this.#clearStale();
    const timeout =
      this.#staleCount > 0 ? this.#retryDelay : this.#staleMs + Math.max(this.delay.playback, this.delay.capture);
    this.#stale = setTimeout(() => {
      this.#stale = null;
      this.#onStale();
    }, timeout);
  }

  #clearStale() {
    if (this.#stale) clearTimeout(this.#stale);
    this.#stale = null;
  }

  /**
   * no new levels: FLOOR. Only repeats: the source is alive, wait for levels that differ. No events
   * at all: a subscription is made again (polling goes on by itself).
   */
  #onStale() {
    if (this.#repeated) {
      if (!this.#repeatsHidden) console.info('camilladsp vu: levels repeat (stalled?), FLOOR');
      const last = this.#lastLevels;
      this.#reset();
      this.#lastLevels = last;
      this.#repeatsHidden = true;
      this.#armStale();
      return;
    }
    if (this.#staleCount++ === 0) console.info('camilladsp vu: no levels (stalled?), FLOOR and subscribing again');
    this.#reset();
    if (this.source === 'subscription') {
      void this.#resubscribe();
    } else if (this.source === 'polling') {
      this.#armStale();
    }
  }

  async #resubscribe() {
    this.source = null;
    try {
      await this.#vu.unsubscribe();
    } catch {
      // not connected or timed out: the reconnect subscribes again (onOpen)
      return;
    }
    if (this.#vu.status === 'connected') await this.#subscribe();
  }

  /** smoothed time between level events, part of the ui's own latency */
  #measureInterval() {
    const now = performance.now();
    if (this.#lastEventAt !== null) {
      const interval = Math.min(now - this.#lastEventAt, 500);
      this.#eventIntervalMs = smooth(this.#eventIntervalMs, interval, 0.1);
    }
    this.#lastEventAt = now;
  }

  #reset() {
    this.#generation++;
    for (const timer of this.#pending) clearTimeout(timer);
    this.#pending.clear();
    this.#lastEventAt = null;
    this.#lastLevels = null;
    this.#repeated = false;
    this.#repeatsHidden = false;
    if (!isSilent(this.playback)) this.playback = silent();
    if (!isSilent(this.capture)) this.capture = silent();
  }

  /** once per clipInterval on the query connection: clip counter, buffer level, config */
  async #pollQuery() {
    if (this.#queryBusy || this.#query.status !== 'connected') return;
    this.#queryBusy = true;
    try {
      const count = asNumber(await this.#query.request('GetClippedSamples'));
      if (count !== null && this.#clip.update(count)) this.#flagClip();

      const frames = asNumber(await this.#query.request('GetBufferLevel'));
      if (frames !== null) this.#bufferFrames = smooth(this.#bufferFrames, frames, 0.3);

      const now = performance.now();
      if (!this.#timing || now - this.#timingAt >= this.#configInterval) {
        const timing = asDeviceTiming(await this.#query.request('GetConfigJson'));
        if (timing) {
          if (this.#timing && (timing.samplerate !== this.#timing.samplerate || timing.chunksize !== this.#timing.chunksize)) {
            this.#bufferFrames = frames; // another config: don't smooth across it
          }
          this.#timing = timing;
          this.#timingAt = now;
        }
      }
      this.#updateDelay();
    } catch {
      // the connection reconnects by itself; everything is measured again on open
    } finally {
      this.#queryBusy = false;
    }
  }

  #updateDelay() {
    const next =
      this.#timing && this.#bufferFrames !== null
        ? computeDelays({
            bufferFrames: this.#bufferFrames,
            timing: this.#timing,
            eventIntervalMs: this.#eventIntervalMs ?? 1000 / VU_SUBSCRIPTION.max_rate,
            uiLatencyMs: this.#uiLatencyMs,
            offsetMs: this.#offsetMs,
            maxMs: this.#maxDelayMs,
          })
        : NO_DELAY;
    if (next.playback !== this.delay.playback || next.capture !== this.delay.capture) this.delay = next;
  }

  #flagClip() {
    this.clipping = true;
    if (this.#clipHoldTimer) clearTimeout(this.#clipHoldTimer);
    this.#clipHoldTimer = setTimeout(() => {
      this.#clipHoldTimer = null;
      this.clipping = false;
    }, this.#clipHold);
  }
}

/** the app-wide instance; views call levels.start() on mount and levels.stop() on destroy */
export const levels = new LevelsStore();

// don't keep sockets of the old module open when vite hot-reloads this one
import.meta.hot?.dispose(() => levels.dispose());
