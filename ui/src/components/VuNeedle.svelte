<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import { MeterBallistics, type BallisticsMode } from '../lib/ballistics';
  import { meterFrames } from '../lib/meterframes';
  import {
    METER_CLIP,
    METER_MAX,
    METER_MIN,
    METER_MINOR_TICKS,
    METER_RED,
    METER_TICKS,
    formatDb,
    meterFraction,
  } from '../lib/vuscale';

  let {
    level,
    peak,
    ballistics = 'vu',
    min = METER_MIN,
    max = METER_MAX,
    peakWarn = METER_CLIP,
    peakHoldMs = 1500,
    label,
    width = 160,
  }: {
    /** rms level in dBFS, as raw as possible; the ballistics are applied here */
    level: number;
    /** how the needle follows the level (lib/ballistics.ts); set by the view */
    ballistics?: BallisticsMode;
    /** peak level in dBFS, drives the peak led */
    peak: number;
    /** scale range in dBFS, the same calibration as VuBar (lib/vuscale.ts) */
    min?: number;
    max?: number;
    /** peak led lights at or above this dBFS level (default: full scale, METER_CLIP) */
    peakWarn?: number;
    /** how long the peak led stays on (ms) */
    peakHoldMs?: number;
    label?: string;
    /** px, or a css width such as '100%' (fills the parent); the height follows from the 200×130 view box */
    width?: number | string;
  } = $props();

  const uid = $props.id();

  // geometry in view box units: the pivot sits below the face, the bezel hides it
  const PX = 100;
  const PY = 150;
  const SWEEP = 48; // degrees left and right of vertical
  const angleOf = (db: number) => -SWEEP + 2 * SWEEP * meterFraction(db, min, max);
  const point = (r: number, deg: number): [number, number] => {
    const rad = (deg * Math.PI) / 180;
    return [PX + r * Math.sin(rad), PY - r * Math.cos(rad)];
  };
  const arc = (r: number, from: number, to: number) => {
    const [x1, y1] = point(r, from);
    const [x2, y2] = point(r, to);
    return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
  };

  const marks = $derived(
    [...METER_TICKS.map((db) => ({ db, label: true })), ...METER_MINOR_TICKS.map((db) => ({ db, label: false }))]
      .filter((m) => m.db >= min && m.db <= max)
      .map((m) => {
        const deg = angleOf(m.db);
        return {
          ...m,
          tick: [point(m.label ? 86 : 91, deg), point(100, deg)] as const,
          text: point(110, deg),
          red: m.db >= METER_RED,
        };
      }),
  );

  // the needle runs on animation frames (limited, lib/meterframes.ts) while it moves, and stops when settled
  const meter = $derived(new MeterBallistics(ballistics, min, max));
  let position = $state(0);
  let running = false;
  let last = 0;

  function tick(now: number) {
    position = meter.step(level, last ? now - last : 0);
    last = now;
    running = !meter.settled(level);
    if (running) meterFrames.request(tick);
  }

  $effect(() => {
    void level;
    void meter;
    if (!running && !meter.settled(level)) {
      running = true;
      last = 0;
      meterFrames.request(tick);
    }
  });

  $effect(() => () => meterFrames.cancel(tick));

  const needleAngle = $derived(-SWEEP + 2 * SWEEP * position);

  // peak led: on while the peak is at or above peakWarn, and peakHoldMs after it dropped below
  let peakHeld = $state(false);
  let peakTimer: ReturnType<typeof setTimeout> | null = null;
  const over = $derived(peak >= peakWarn);
  const peakLit = $derived(over || peakHeld);

  $effect(() => {
    if (over) {
      if (peakTimer) clearTimeout(peakTimer);
      peakTimer = null;
      peakHeld = true;
    } else if (!peakTimer) {
      peakTimer = setTimeout(() => {
        peakTimer = null;
        peakHeld = false;
      }, peakHoldMs);
    }
  });

  $effect(() => () => {
    if (peakTimer) clearTimeout(peakTimer);
  });
</script>

<svg
  class="VuNeedle"
  viewBox="0 0 200 130"
  style:width={typeof width === 'number' ? `${width}px` : width}
  role="img"
  aria-label="vu meter {label ?? ''}"
>
  <defs>
    <linearGradient id="{uid}-face" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#f6ebcb" />
      <stop offset="1" stop-color="#e2cf9c" />
    </linearGradient>
    <clipPath id="{uid}-clip">
      <rect x="0" y="0" width="200" height="130" rx="8" />
    </clipPath>
  </defs>

  <g clip-path="url(#{uid}-clip)">
    <rect x="0" y="0" width="200" height="130" fill="url(#{uid}-face)" />

    <!-- scale -->
    <path d={arc(100, -SWEEP, angleOf(METER_RED))} class="VuNeedle-arc" />
    <path d={arc(102, angleOf(METER_RED), SWEEP)} class="VuNeedle-arc-red" />
    {#each marks as m (m.db)}
      <line
        x1={m.tick[0][0]}
        y1={m.tick[0][1]}
        x2={m.tick[1][0]}
        y2={m.tick[1][1]}
        class={m.red ? 'VuNeedle-tick-red' : 'VuNeedle-tick'}
      />
      {#if m.label}
        <text x={m.text[0]} y={m.text[1]} class="VuNeedle-num" class:VuNeedle-num-red={m.red}>
          {formatDb(m.db)}
        </text>
      {/if}
    {/each}
    <text x={PX} y="88" class="VuNeedle-vu">dB</text>

    <!-- needle; moved by the ballistics (lib/ballistics.ts) on animation frames -->
    <g class="VuNeedle-needle" style:transform="rotate({needleAngle.toFixed(2)}deg)">
      <line x1={PX} y1={PY} x2={PX} y2={PY - 120} />
    </g>

    <!-- bezel over the pivot -->
    <rect x="0" y="108" width="200" height="22" class="VuNeedle-bezel" />
    {#if label}
      <text x="14" y="123" class="VuNeedle-label">{label}</text>
    {/if}
    <text x="166" y="123" class="VuNeedle-peak-text">PEAK</text>
    <circle cx="180" cy="119" r="4" class={peakLit ? 'VuNeedle-led-on' : 'VuNeedle-led-off'} />
  </g>
  <rect x="1" y="1" width="198" height="128" rx="8" class="VuNeedle-frame" />
</svg>

<style>
  .VuNeedle {
    display: block;
    /* height from the view box aspect ratio */
    aspect-ratio: 200 / 130;
    height: auto;
    /* Box uppercases its content; the face prints "dB" */
    text-transform: none;
  }

  .VuNeedle-arc {
    fill: none;
    stroke: #2b2c2e;
    stroke-width: 1.2;
  }

  .VuNeedle-arc-red {
    fill: none;
    stroke: #c62828;
    stroke-width: 5;
  }

  .VuNeedle-tick {
    stroke: #2b2c2e;
    stroke-width: 1.2;
  }

  .VuNeedle-tick-red {
    stroke: #c62828;
    stroke-width: 1.4;
  }

  .VuNeedle-num {
    font-size: 9px;
    font-weight: bold;
    fill: #2b2c2e;
    text-anchor: middle;
    dominant-baseline: middle;
  }

  .VuNeedle-num-red {
    fill: #c62828;
  }

  .VuNeedle-vu {
    font-size: 15px;
    font-weight: bold;
    fill: #2b2c2e;
    text-anchor: middle;
    letter-spacing: 1px;
  }

  .VuNeedle-needle {
    transform-box: view-box;
    transform-origin: 100px 150px;
    will-change: transform;
  }

  .VuNeedle-needle line {
    stroke: #111;
    stroke-width: 1.6;
    stroke-linecap: round;
  }

  .VuNeedle-bezel {
    fill: #2b2c2e;
  }

  .VuNeedle-label {
    font-size: 11px;
    font-weight: bold;
    fill: white;
  }

  .VuNeedle-peak-text {
    font-size: 7px;
    font-weight: bold;
    fill: #bdc9d7;
    text-anchor: end;
  }

  .VuNeedle-led-on {
    fill: #ff3b30;
    filter: drop-shadow(0 0 3px #ff3b30);
  }

  .VuNeedle-led-off {
    fill: #5a1616;
  }

  .VuNeedle-frame {
    fill: none;
    stroke: #1b2329;
    stroke-width: 2;
  }
</style>
