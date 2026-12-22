<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Ring around a knob with skinEq (eq editor): the value as a light arc over a dark track of
  `angle` degrees, symmetric around 12 o'clock. Laid over the knob, same viewBox as the skin.
-->
<script lang="ts">
  let {
    fraction,
    angle = 270,
  }: {
    /** position of the value, 0 = min, 1 = max */
    fraction: number;
    angle?: number;
  } = $props();

  const center = 103.5;
  const radius = 96;

  function point(deg: number) {
    const rad = (deg * Math.PI) / 180;
    return `${center + radius * Math.sin(rad)} ${center - radius * Math.cos(rad)}`;
  }

  function arc(from: number, to: number) {
    const large = to - from > 180 ? 1 : 0;
    return `M ${point(from)} A ${radius} ${radius} 0 ${large} 1 ${point(to)}`;
  }

  const start = $derived(-angle / 2);
  const track = $derived(arc(start, angle / 2));
  const clamped = $derived(Math.min(Math.max(fraction, 0), 1));
  const value = $derived(arc(start, start + angle * clamped));
</script>

<svg class="KnobRing" viewBox="0 0 207 207" aria-hidden="true">
  <path d={track} stroke="#4f5a63" />
  {#if clamped > 0.002}
    <path d={value} stroke="#e8e8e8" />
  {/if}
</svg>

<style>
  .KnobRing {
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    overflow: visible;
  }

  .KnobRing path {
    fill: none;
    stroke-width: 11;
  }
</style>
