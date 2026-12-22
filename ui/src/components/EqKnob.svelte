<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Knob of the eq editor: the existing knob (KnobLog for frequency and Q, KnobDb for gains) with
  skinEq, the value ring around it, the min / max text below the ring and the label.
-->
<script lang="ts">
  import KnobLog from '../lib/knob/KnobLog.svelte';
  import KnobDb from '../lib/knob/KnobDb.svelte';
  import KnobRing from '../lib/knob/KnobRing.svelte';
  import skinEq from '../lib/knob/skinEq';

  let {
    label,
    value,
    min,
    max,
    log = false,
    format,
    minText,
    maxText,
    size = 140,
    onchange,
    onedit,
  }: {
    label: string;
    value: number;
    min: number;
    max: number;
    /** logarithmic scale (frequency, Q), else linear dB (gain) */
    log?: boolean;
    /** label in the knob, only for a log knob (KnobDb shows dB) */
    format?: (value: number) => string;
    minText: string;
    maxText: string;
    size?: number;
    onchange: (value: number) => void;
    /** enter the value exactly: long press (touch) or double click (mouse) */
    onedit?: () => void;
  } = $props();

  const fraction = $derived(
    log ? Math.log(value / min) / Math.log(max / min) : (value - min) / (max - min),
  );
  const knobStyle = $derived(`width: ${size}px; height: ${size}px`);
</script>

<div class="EqKnob">
  <div class="EqKnob-knob" style={knobStyle}>
    {#if log}
      <KnobLog style={knobStyle} {value} {min} {max} {format} {onchange} {onedit} />
    {:else}
      <KnobDb style={knobStyle} skin={skinEq} {value} {min} {max} {onchange} {onedit} />
    {/if}
    <KnobRing {fraction} />
  </div>
  <div class="EqKnob-range" style="width: {size}px"><span>{minText}</span><span>{maxText}</span></div>
  <div class="EqKnob-label">{label}</div>
</div>

<style>
  .EqKnob {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
  }

  .EqKnob-knob {
    position: relative;
  }

  .EqKnob-range {
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    color: #9fb0bf;
    text-transform: none;
  }

  .EqKnob-label {
    font-size: 14px;
  }
</style>
