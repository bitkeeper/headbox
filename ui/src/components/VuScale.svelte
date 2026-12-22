<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import { METER_MAX, METER_MIN, METER_TICKS, formatDb, meterFraction } from '../lib/vuscale';

  let {
    min = METER_MIN,
    max = METER_MAX,
    ticks = METER_TICKS,
    height = 400,
  }: {
    min?: number;
    max?: number;
    /** dB values to label */
    ticks?: number[];
    /** same as the VuBar height, so the labels line up */
    height?: number;
  } = $props();

  const top = (db: number) => (1 - meterFraction(db, min, max)) * height;
</script>

<div class="VuScale" style:height="{height}px">
  {#each ticks as db (db)}
    <div class="VuScale-tick" style:top="{top(db)}px">{formatDb(db)}</div>
  {/each}
</div>

<style>
  .VuScale {
    position: relative;
    width: 30px;
  }

  .VuScale-tick {
    position: absolute;
    left: 0;
    right: 0;
    transform: translateY(-50%);
    text-align: center;
    font-size: x-small;
  }
</style>
