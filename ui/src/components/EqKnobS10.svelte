<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Knob of the eq editor in the style of the main row (Gain, Balance): skinS10 with the scale
  printed around the knob. Gains use KnobDb as is; frequency and Q use KnobLog with skinS10 and
  the same scale overlay as KnobDb (geometry of skinS10: viewBox 207, knob center 103).
  The other look, skinEq with a value ring, is EqKnob.
-->
<script lang="ts">
  import KnobDb from '../lib/knob/KnobDb.svelte';
  import KnobLog from '../lib/knob/KnobLog.svelte';
  import skinS10 from '../lib/knob/skinS10';

  let {
    label,
    value,
    min,
    max,
    log = false,
    format,
    scale = [],
    size = 100,
    steps,
    onchange,
    onedit,
    marked = false,
  }: {
    label: string;
    /** an amber mark beside the label (the value differs from the profile) */
    marked?: boolean;
    value: number;
    min: number;
    max: number;
    /** logarithmic scale (frequency, Q), else linear dB (gain) */
    log?: boolean;
    /** label in the knob, only for a log knob (KnobDb shows dB) */
    format?: (value: number) => string;
    /** values printed around the knob; for a log knob with their text */
    scale?: (number | { value: number; text: string })[];
    /** knob size in px, 100 = the knobs of the main row (KnobDb knobStyle) */
    size?: number;
    /** knob steps over the whole range, only for a log knob (KnobLog default 270) */
    steps?: number;
    onchange: (value: number) => void;
    /** enter the value exactly: long press (touch) or double click (mouse) */
    onedit?: () => void;
  } = $props();

  // like KnobDb's knobStyle, scaled: the padding above makes room for the top scale labels
  const knobStyle = $derived(
    `width: ${size}px; height: ${size}px; display: inline-block; padding-top: ${Math.round(size / 5)}px`,
  );

  const dbScale = $derived(scale.filter((mark): mark is number => typeof mark === 'number'));

  // log knob: scale marks just outside the ring at the position of each value, as KnobDb does
  const angle = 270;
  const center = 103;
  const labelRadius = 124;
  const logMarks = $derived(
    scale
      .map((mark) => (typeof mark === 'number' ? { value: mark, text: String(mark) } : mark))
      .filter((mark) => mark.value >= min && mark.value <= max)
      .map((mark) => {
        const fraction = Math.log(mark.value / min) / Math.log(max / min);
        const rad = ((-angle / 2 + angle * fraction) * Math.PI) / 180;
        return { ...mark, x: center + labelRadius * Math.sin(rad), y: center - labelRadius * Math.cos(rad) };
      }),
  );
</script>

<div class="EqKnobS10">
  {#if log}
    <span class="EqKnobS10-log">
      <KnobLog style={knobStyle} skin={skinS10} {value} {min} {max} {steps} {format} {onchange} {onedit} />
      <svg class="EqKnobS10-overlay" viewBox="0 0 207 207" aria-hidden="true">
        {#each logMarks as mark (mark.value)}
          <text x={mark.x} y={mark.y}>{mark.text}</text>
        {/each}
      </svg>
    </span>
  {:else}
    <KnobDb style={knobStyle} {value} {min} {max} scale={dbScale} {onchange} {onedit} />
  {/if}
  <div class="EqKnobS10-label">{label}<span class="mark-amber" class:on={marked}></span></div>
</div>

<style>
  .EqKnobS10 {
    display: flex;
    flex-direction: column;
    align-items: center;
  }

  .EqKnobS10-log {
    display: inline-flex;
    position: relative;
  }

  /* same as the KnobDb overlay: covers the square knob svg at the bottom of the container */
  .EqKnobS10-overlay {
    position: absolute;
    left: 0;
    bottom: 0;
    width: 100%;
    aspect-ratio: 1;
    pointer-events: none;
    overflow: visible;
  }

  .EqKnobS10-overlay text {
    fill: white;
    font-size: 24px;
    font-weight: bold;
    text-anchor: middle;
    dominant-baseline: central;
  }

  /* the mark right of the label, the label stays centered under the knob */
  .EqKnobS10-label {
    padding-top: 4px;
    position: relative;
  }

  .EqKnobS10-label .mark-amber {
    position: absolute;
    right: -14px;
    /* the middle of the text, below the 4 px padding */
    top: calc(50% + 2px);
    transform: translateY(-50%);
  }
</style>
