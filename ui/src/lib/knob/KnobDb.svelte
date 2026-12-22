<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts" module>
  export const knobStyle = 'width: 100px; height: 100px; display: inline-block; padding-top: 20px';
</script>

<!--
  KnobDb is a variant of the rotary knob suited for audio control.
  Added features:
  - uses dB as value (logarithmic mapping onto `steps` linear knob steps)
  - the skin label shows the dB value
  - limits the angle of the knob used for the value (default 270 degrees)
  - prevents crossing from max to min and vice versa
  - when 0 dB is in the range: a tick at 0 dB (lit when the value is exactly 0), and when 0 dB
    is not at the end of the range a detent, while dragging the knob 'hangs' at 0 dB for
    `detent` degrees
-->
<script lang="ts">
  import Knob from './Knob.svelte';
  import skinS10 from './skinS10';
  import type { KnobSkin } from './types';
  import { lin2db, db2lin } from '../dbconv';
  import { isEqual } from '../helpers';
  import { applyDetent } from './detent';
  import { knobScale, valueToAngle } from './knobMath';

  let {
    value,
    min,
    max,
    angle = 270,
    steps = 270,
    detent = 4,
    minLabel,
    maxLabel,
    scale = [],
    skin = skinS10,
    style,
    onchange,
    onedit,
  }: {
    value: number;
    min: number;
    max: number;
    angle?: number;
    steps?: number;
    /** degrees of knob travel the value stays at 0 dB while dragging, 0 = no detent */
    detent?: number;
    /** text next to the knob at the min and max position, e.g. L and R */
    minLabel?: string;
    maxLabel?: string;
    /** dB values printed around the knob, e.g. [-12, -6, 0, 6, 12] */
    scale?: number[];
    skin?: KnobSkin;
    style?: string;
    onchange?: (value: number) => void;
    /** enter the value exactly: long press (touch) or double click (mouse), see Knob */
    onedit?: () => void;
  } = $props();

  const rotateKnobBy = $derived(-angle / 2);
  // the knob uses the full circle, the part above `steps` is the dead zone
  const maxSteps = $derived(Math.round((steps / angle) * 360));
  const fnDb2Lin = $derived(db2lin(min, max, steps));
  const fnLin2Db = $derived(lin2db(min, max, steps));
  const valueLin = $derived(fnDb2Lin(value));

  const labelAttrs = { 'text-anchor': 'middle', x: '100' };

  function label(linValue: number) {
    const text = fnLin2Db(linValue).toFixed(1);
    // rounding errors around 0 dB would show '-0.0'
    return text === '-0.0' ? '0.0' : text;
  }

  // 0 dB position in linear steps, only when 0 dB is in the range (applyDetent skips the end points)
  const zeroLin = $derived(min <= 0 && max >= 0 ? fnDb2Lin(0) : undefined);
  const detentSteps = $derived((detent * steps) / angle);
  // only drags use the detent, the arrow keys keep stepping through 0 dB
  let dragging = false;

  function onRotate(linValue: number) {
    const detentLin =
      dragging && zeroLin !== undefined ? applyDetent(linValue, zeroLin, detentSteps, steps) : linValue;
    const atZero = detentLin === zeroLin;
    const _value = atZero ? detentLin : Math.round(detentLin);
    // keep it in range
    if (_value <= steps && _value >= 0) {
      // prevent crossover between max and min and vice versa
      if (Math.abs(valueLin - _value) <= maxSteps - steps) {
        if (onchange !== undefined) {
          const newValueDb = atZero ? 0 : fnLin2Db(_value);
          if (!isEqual(newValueDb, value)) {
            onchange(newValueDb);
          }
        }
      }
    }
  }

  // 0 dB tick on the ring around the knob, geometry of skinS10 (viewBox 207, knob center 103)
  const tick = { center: 103, inner: 74, outer: 84 };
  const zeroAngle = $derived(
    zeroLin !== undefined ? valueToAngle(knobScale(0, maxSteps), rotateKnobBy, zeroLin) : undefined,
  );
  const zeroRad = $derived(((zeroAngle ?? 0) * Math.PI) / 180);
  const atZeroDb = $derived(isEqual(value, 0, 6));
  // the ring gets darker towards the bottom: lighten the unlit tick from #6b6b6b (top) to #aaaaaa (bottom)
  const tickGrey = $derived(Math.round(0x6b + ((0xaa - 0x6b) * (1 - Math.cos(zeroRad))) / 2));
  const tickColor = $derived(atZeroDb ? '#d8d8d8' : `rgb(${tickGrey}, ${tickGrey}, ${tickGrey})`);

  // min/max labels just outside the ring, at the end positions of the knob
  const endLabelRadius = 124;
  function endLabelPos(linValue: number) {
    const rad = (valueToAngle(knobScale(0, maxSteps), rotateKnobBy, linValue) * Math.PI) / 180;
    return { x: tick.center + endLabelRadius * Math.sin(rad), y: tick.center - endLabelRadius * Math.cos(rad) };
  }
  const minLabelPos = $derived(endLabelPos(0));
  const maxLabelPos = $derived(endLabelPos(steps));

  // printed scale around the knob (like a Nord panel), at the position of each dB value
  const scaleMarks = $derived(
    scale.filter((db) => db >= min && db <= max).map((db) => ({ db, ...endLabelPos(fnDb2Lin(db)) })),
  );
</script>

<span class="KnobDb">
  <Knob
    {skin}
    {style}
    onchange={onRotate}
    onstart={() => (dragging = true)}
    onend={() => (dragging = false)}
    min={0}
    max={maxSteps}
    rotateDegrees={rotateKnobBy}
    unlockDistance={16}
    value={valueLin}
    {label}
    {labelAttrs}
    {onedit}
  />
  {#if zeroAngle !== undefined || minLabel || maxLabel || scaleMarks.length}
    <svg class="KnobDb-overlay" viewBox="0 0 207 207" aria-hidden="true">
      {#each scaleMarks as mark (mark.db)}
        <text class="KnobDb-scale" x={mark.x} y={mark.y}>{mark.db}</text>
      {/each}
      {#if zeroAngle !== undefined}
        <line
          x1={tick.center + tick.inner * Math.sin(zeroRad)}
          y1={tick.center - tick.inner * Math.cos(zeroRad)}
          x2={tick.center + tick.outer * Math.sin(zeroRad)}
          y2={tick.center - tick.outer * Math.cos(zeroRad)}
          stroke={tickColor}
        />
      {/if}
      {#if minLabel}
        <text x={minLabelPos.x} y={minLabelPos.y}>{minLabel}</text>
      {/if}
      {#if maxLabel}
        <text x={maxLabelPos.x} y={maxLabelPos.y}>{maxLabel}</text>
      {/if}
    </svg>
  {/if}
</span>

<style>
  .KnobDb {
    display: inline-flex;
    position: relative;
    /* a double click or long press would select the value text in the knob */
    user-select: none;
    -webkit-user-select: none;
  }

  /* covers the knob svg: the square content box at the bottom of the knob container */
  .KnobDb-overlay {
    position: absolute;
    left: 0;
    bottom: 0;
    width: 100%;
    aspect-ratio: 1;
    pointer-events: none;
    /* the scale labels at the top and the sides are outside the knob square */
    overflow: visible;
  }

  .KnobDb-overlay line {
    stroke-width: 4;
    stroke-linecap: round;
  }

  .KnobDb-overlay text {
    fill: white;
    font-size: 30px;
    font-weight: bold;
    text-anchor: middle;
    dominant-baseline: central;
  }

  .KnobDb-overlay text.KnobDb-scale {
    font-size: 24px;
  }
</style>
