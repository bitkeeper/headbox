<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Sliders of the graphic EQ (headbox PEQ_PLAN.md phase 5), one per band, lined up with the
  frequencies of the EqGraph above them.
  - the handle: dragging it changes the gain (relative, in 0.1 dB steps, it hangs at 0 dB), a tap only
    selects the band, a double tap or double click sets 0 dB
  - a click or tap above the handle: 0.1 dB up, below it: 0.1 dB down; moving there does nothing
-->
<script lang="ts">
  import { formatGain, freqToX, GAIN_MAX, GAIN_MIN, GEQ_FREQS, GEQ_LABELS, GRAPH_PAD, sliderGain, type PeqBand } from '../lib/peq';
  import { elementZoom } from '../lib/uiscale';

  let {
    bands,
    selected,
    changed,
    width,
    onselect,
    onchange,
  }: {
    bands: PeqBand[];
    selected: number;
    /** per band: the gain differs from the profile */
    changed: boolean[];
    /** width of the graph above */
    width: number;
    onselect: (index: number) => void;
    onchange: (index: number, gain: number) => void;
  } = $props();

  const TRACK = 240;
  const PX_PER_DB = 9;
  /** a click above or below the handle, and the arrow keys */
  const STEP = 0.1;
  /** height of the gain above the track */
  const GAIN_HEIGHT = 32;
  /** half the height of the handle, for a finger a bit more than what is drawn */
  const HANDLE_MOUSE = 15;
  const HANDLE_TOUCH = 22;
  /** a finger moves a bit while it taps */
  const MOVE_PX = 5;
  const DOUBLE_TAP_MS = 350;

  const y = (gain: number) => TRACK / 2 - gain * PX_PER_DB;
  const x = (index: number) => freqToX(GEQ_FREQS[index], GRAPH_PAD.left, width - GRAPH_PAD.left - GRAPH_PAD.right);
  const clamp = (gain: number) => Math.max(GAIN_MIN, Math.min(GAIN_MAX, gain));

  /** zoom: screen px per css px (ui scale), pointer positions are in screen px */
  let drag: { index: number; pointer: number; y: number; zoom: number; gain: number; sent: number; moved: boolean; part: -1 | 0 | 1 } | null = null;
  let lastTap = { index: -1, time: 0 };

  /** where a slider is touched: 1 above the handle, -1 below it, 0 on it */
  function partAt(e: PointerEvent, index: number): -1 | 0 | 1 {
    const el = e.currentTarget as HTMLElement;
    const pointerY = (e.clientY - el.getBoundingClientRect().top) / elementZoom(el);
    const above = GAIN_HEIGHT + y(bands[index].gain) - pointerY;
    const half = e.pointerType === 'touch' ? HANDLE_TOUCH : HANDLE_MOUSE;
    return Math.abs(above) <= half ? 0 : above > 0 ? 1 : -1;
  }

  function step(index: number, direction: number) {
    const gain = bands[index].gain;
    const next = clamp(Math.round((gain + direction * STEP) * 10) / 10);
    if (next !== gain) onchange(index, next);
  }

  function down(e: PointerEvent, index: number) {
    // one slider at a time, only the main mouse button
    if (drag || e.button !== 0) return;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    const gain = bands[index].gain;
    const zoom = elementZoom(e.currentTarget as HTMLElement);
    drag = { index, pointer: e.pointerId, y: e.clientY, zoom, gain, sent: gain, moved: false, part: partAt(e, index) };
    onselect(index);
  }

  function move(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.pointer) return;
    if (!drag.moved) {
      if (Math.abs(drag.y - e.clientY) < MOVE_PX) return;
      // the drag starts here: the gain doesn't jump by the distance it took
      drag.moved = true;
      drag.y = e.clientY;
      return;
    }
    // only the handle drags
    if (drag.part !== 0) return;
    const gain = sliderGain(drag.gain, (drag.y - e.clientY) / drag.zoom / PX_PER_DB);
    if (gain === drag.sent) return;
    drag.sent = gain;
    onchange(drag.index, gain);
  }

  function up(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.pointer) return;
    const { index, moved, part } = drag;
    drag = null;
    if (moved) {
      lastTap.index = -1;
    } else if (part !== 0) {
      lastTap.index = -1;
      step(index, part);
    } else if (lastTap.index === index && e.timeStamp - lastTap.time < DOUBLE_TAP_MS) {
      lastTap.index = -1;
      onchange(index, 0);
    } else {
      lastTap = { index, time: e.timeStamp };
    }
  }

  function cancel(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.pointer) return;
    drag = null;
  }

  function key(e: KeyboardEvent, index: number) {
    const direction = e.key === 'ArrowUp' ? 1 : e.key === 'ArrowDown' ? -1 : 0;
    if (!direction) return;
    e.preventDefault();
    onselect(index);
    step(index, direction);
  }

</script>

<div class="EqSliders" style="width: {width}px">
  {#each [12, 6, 0, -6, -12] as db (db)}
    <div class="EqSliders-db" style="top: {y(db)}px">{db > 0 ? `+${db}` : db}</div>
    <div class="EqSliders-line" style="top: {y(db)}px; left: {GRAPH_PAD.left}px; right: {GRAPH_PAD.right}px"></div>
  {/each}
  {#each bands as band, index (index)}
    <div
      class="EqSliders-slider"
      class:selected={index === selected}
      style="left: {x(index)}px"
      role="slider"
      tabindex="0"
      aria-label="{GEQ_LABELS[index]} Hz"
      aria-orientation="vertical"
      aria-valuemin={GAIN_MIN}
      aria-valuemax={GAIN_MAX}
      aria-valuenow={band.gain}
      aria-valuetext="{formatGain(band.gain)} dB"
      onpointerdown={(e) => down(e, index)}
      onpointermove={move}
      onpointerup={up}
      onpointercancel={cancel}
      onkeydown={(e) => key(e, index)}
      oncontextmenu={(e) => e.preventDefault()}
    >
      <div class="EqSliders-gain" class:changed={changed[index]}>
        {formatGain(band.gain)}<span class="mark-amber" class:on={changed[index]}></span>
      </div>
      <div class="EqSliders-track" style="height: {TRACK}px">
        <div class="EqSliders-fill" style="top: {y(Math.max(0, band.gain))}px; height: {Math.abs(band.gain) * PX_PER_DB}px"></div>
        <div class="EqSliders-cap" style="top: {y(band.gain)}px"></div>
      </div>
      <div class="EqSliders-label">{GEQ_LABELS[index]}</div>
    </div>
  {/each}
</div>

<style>
  /* the track starts below the gains: the lines and db labels are placed from there */
  .EqSliders {
    position: relative;
    height: 240px;
    margin-top: 38px;
  }

  .EqSliders-db {
    position: absolute;
    left: 4px;
    width: 34px;
    margin-top: -8px;
    text-align: right;
    font-size: 11px;
    color: #bdc9d7;
  }

  .EqSliders-line {
    position: absolute;
    height: 1px;
    background: rgba(189, 201, 215, 0.28);
  }

  .EqSliders-slider {
    position: absolute;
    top: -32px;
    width: 100px;
    margin-left: -50px;
    cursor: pointer;
    touch-action: none;
    user-select: none;
    -webkit-user-select: none;
    -webkit-touch-callout: none;
    outline: none;
  }

  .EqSliders-slider:focus-visible .EqSliders-cap {
    outline: 2px solid white;
  }

  .EqSliders-gain,
  .EqSliders-label {
    display: flex;
    justify-content: center;
    align-items: center;
    height: 32px;
    font-size: 15px;
    text-transform: none;
  }

  .EqSliders-gain {
    gap: 4px;
    /* the mark's space on the left too, so the text stays centered */
    padding-left: 12px;
  }

  .EqSliders-gain.changed {
    color: #ffc46b;
  }

  .EqSliders-track {
    position: relative;
    width: 10px;
    margin: 0 auto;
    border-radius: 5px;
    background: #0a0c0e;
    box-shadow:
      inset 0 1px 4px #000,
      0 1px 0 rgba(255, 255, 255, 0.15);
  }

  .EqSliders-fill {
    position: absolute;
    left: 3px;
    width: 4px;
    background: #e5484d;
  }

  /* in the style of the buttons: grey, red when selected */
  .EqSliders-cap {
    position: absolute;
    cursor: ns-resize;
    left: -23px;
    width: 56px;
    height: 30px;
    margin-top: -15px;
    border-radius: 4px;
    background: linear-gradient(transparent 14px, #1b1b1b 14px, #1b1b1b 16px, transparent 16px), linear-gradient(#d4d5d8, #8f9094);
    box-shadow:
      inset 0 1px 0 rgba(255, 255, 255, 0.4),
      0 3px 5px rgba(0, 0, 0, 0.6);
  }

  .EqSliders-slider.selected .EqSliders-cap {
    background: linear-gradient(transparent 14px, #fff 14px, #fff 16px, transparent 16px), linear-gradient(#ec6a5c, #b8322a);
  }
</style>
