<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  KnobLog is a variant of the rotary knob for values with a logarithmic scale, like a frequency
  or a Q factor (eq editor). Same handling as KnobDb:
  - the value maps logarithmically onto `steps` linear knob steps
  - limits the angle of the knob used for the value (default 270 degrees)
  - prevents crossing from max to min and vice versa
  The skin label shows the value with `format`.
-->
<script lang="ts">
  import Knob from './Knob.svelte';
  import skinEq from './skinEq';
  import type { KnobSkin } from './types';
  import { isEqual } from '../helpers';

  let {
    value,
    min,
    max,
    angle = 270,
    steps = 270,
    format = (v: number) => String(v),
    skin = skinEq,
    style,
    onchange,
    onedit,
  }: {
    value: number;
    min: number;
    max: number;
    angle?: number;
    steps?: number;
    format?: (value: number) => string;
    skin?: KnobSkin;
    style?: string;
    onchange?: (value: number) => void;
    /** enter the value exactly: long press (touch) or double click (mouse), see Knob */
    onedit?: () => void;
  } = $props();

  const rotateKnobBy = $derived(-angle / 2);
  // the knob uses the full circle, the part above `steps` is the dead zone
  const maxSteps = $derived(Math.round((steps / angle) * 360));

  const toSteps = (v: number) => (steps * Math.log(v / min)) / Math.log(max / min);
  const fromSteps = (s: number) => min * Math.pow(max / min, s / steps);

  const valueLin = $derived(toSteps(Math.min(Math.max(value, min), max)));

  const labelAttrs = { 'text-anchor': 'middle', x: '100' };

  function onRotate(linValue: number) {
    const _value = Math.round(linValue);
    // keep it in range
    if (_value <= steps && _value >= 0) {
      // prevent crossover between max and min and vice versa
      if (Math.abs(valueLin - _value) <= maxSteps - steps) {
        const newValue = fromSteps(_value);
        if (onchange !== undefined && !isEqual(newValue, value, 4)) {
          onchange(newValue);
        }
      }
    }
  }
</script>

<span class="KnobLog">
  <Knob
    {skin}
    {style}
    onchange={onRotate}
    min={0}
    max={maxSteps}
    rotateDegrees={rotateKnobBy}
    unlockDistance={16}
    value={valueLin}
    label={() => format(value)}
    {labelAttrs}
    {onedit}
  />
</span>

<style>
  .KnobLog {
    display: inline-flex;
    position: relative;
    /* a double click or long press would select the value text in the knob */
    user-select: none;
    -webkit-user-select: none;
  }
</style>
