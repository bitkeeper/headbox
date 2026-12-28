<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import { PeakHold, FLOOR } from '../lib/camilladsp';
  import { MeterBallistics, PPM_FALL_DB_PER_SEC, type BallisticsMode } from '../lib/ballistics';
  import { meterFrames } from '../lib/meterframes';
  import { METER_MAX, METER_MIN, METER_RED, METER_YELLOW, meterFraction } from '../lib/vuscale';

  let {
    level,
    peak,
    ballistics = 'rms',
    min = METER_MIN,
    max = METER_MAX,
    label,
    height = 400,
    width = 28,
  }: {
    /** rms level in dBFS, as raw as possible; the ballistics are applied here */
    level: number;
    /** peak level in dBFS as reported; held and released here (PPM) */
    peak: number;
    /** how the bar follows the level (lib/ballistics.ts); set by the view */
    ballistics?: BallisticsMode;
    min?: number;
    max?: number;
    label?: string;
    height?: number;
    width?: number;
  } = $props();

  /** position on the scale, 0 (min) .. 1 (max); shared calibration (lib/vuscale.ts) */
  const frac = (db: number) => meterFraction(db, min, max);
  /** css percentage from the bottom for a dB value */
  const pos = (db: number) => `${(frac(db) * 100).toFixed(2)}%`;

  // color zones: green, yellow from METER_YELLOW, red from METER_RED
  const gradient = $derived(
    `linear-gradient(to top, #3fbf4f 0%, #3fbf4f ${pos(METER_YELLOW)}, #e8c21b ${pos(METER_YELLOW)}, #e8c21b ${pos(METER_RED)}, #e03030 ${pos(METER_RED)}, #e03030 100%)`,
  );

  // bar and peak marker run on animation frames (limited, lib/meterframes.ts) while they move on the scale:
  // the marker falls on to FLOOR, below min there is nothing to see
  const meter = $derived(new MeterBallistics(ballistics, min, max, FLOOR));
  const hold = new PeakHold({ floor: FLOOR, fallDbPerSec: PPM_FALL_DB_PER_SEC });
  let position = $state(0);
  let marker = $state(FLOOR);
  let running = false;
  let last = 0;

  const atRest = (now: number) => meter.settled(level) && hold.settled(now, min);

  function tick(now: number) {
    position = meter.step(level, last ? now - last : 0);
    marker = hold.at(now);
    last = now;
    running = !atRest(now);
    if (running) meterFrames.request(tick);
  }

  $effect(() => {
    void level;
    void meter;
    const now = performance.now();
    hold.update(peak, now); // drawn by tick: no redraws besides the limited ones
    if (!running && !atRest(now)) {
      running = true;
      last = 0;
      meterFrames.request(tick);
    }
  });

  $effect(() => () => meterFrames.cancel(tick));
</script>

<div class="VuBar">
  <div class="VuBar-bar" style:height="{height}px" style:width="{width}px" style:background-image={gradient}>
    <!-- covers the unlit part from the top; transform only, no layout work per update -->
    <div class="VuBar-mask" style:transform="scaleY({(1 - position).toFixed(4)})"></div>
    <div class="VuBar-segments"></div>
    <div
      class="VuBar-peak"
      class:VuBar-peak-hidden={marker <= min}
      style:transform="translateY({((1 - frac(marker)) * height).toFixed(1)}px)"
    ></div>
  </div>
  {#if label}
    <div class="VuBar-label">{label}</div>
  {/if}
</div>

<style>
  .VuBar {
    display: flex;
    flex-direction: column;
    align-items: center;
  }

  .VuBar-bar {
    position: relative;
    overflow: hidden;
    border-radius: 2px;
    background-color: #1b2329;
  }

  .VuBar-mask {
    position: absolute;
    inset: 0;
    background-color: rgba(20, 26, 31, 0.85);
    transform-origin: top;
    will-change: transform;
  }

  /* dark gaps between led-like segments */
  .VuBar-segments {
    position: absolute;
    inset: 0;
    background-image: repeating-linear-gradient(to top, transparent 0, transparent 6px, #313f4a 6px, #313f4a 8px);
  }

  .VuBar-peak {
    position: absolute;
    top: -1px;
    left: 0;
    right: 0;
    height: 3px;
    background-color: white;
    will-change: transform;
  }

  .VuBar-peak-hidden {
    visibility: hidden;
  }

  .VuBar-label {
    padding-top: 6px;
  }
</style>
