<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<!--
  Frequency response of the parametric EQ on a black display:
  - white line: total response of the enabled bands (without the preamp); when the eq is off
    flat (`flatWhenOff`, eq view: what is heard) or dimmed (eq editor: still shows what is edited)
  - full size (eq editor): grid and labels, the selected band's own response shaded red and a
    numbered dot per band at (frequency, gain); tapping a dot selects the band
  - optional `reference` (eq editor, the profile when the values differ): its total response as a
    faint dashed line behind the white one
  - without `markers` (the graphic eq, above its sliders): no dots and no frequency labels, a low graph
  - compact (eq view): only the total response
-->
<script lang="ts">
  import { bandResponse, freqToX, logFrequencies, totalResponse, FREQ_MIN, FREQ_MAX, GRAPH_PAD, type PeqBand, type PeqType } from '../lib/peq';

  let {
    types,
    bands,
    enabled,
    width,
    height,
    compact = false,
    markers = true,
    flatWhenOff = false,
    selected = null,
    reference = null,
    onselect,
  }: {
    types: PeqType[];
    bands: PeqBand[];
    /** eq on */
    enabled: boolean;
    /** eq off: draw the response flat instead of dimmed */
    flatWhenOff?: boolean;
    width: number;
    height: number;
    compact?: boolean;
    /** the numbered dots and the frequency labels */
    markers?: boolean;
    selected?: number | null;
    /** bands to compare with, drawn behind the response */
    reference?: PeqBand[] | null;
    onselect?: (index: number) => void;
  } = $props();

  // plot area and level range
  const pad = $derived(compact ? { left: 6, right: 6, top: 6, bottom: 6 } : { ...GRAPH_PAD, ...(markers ? { top: 12, bottom: 28 } : { top: 8, bottom: 8 }) });
  const range = $derived(compact ? 12 : 15);
  const plotW = $derived(width - pad.left - pad.right);
  const plotH = $derived(height - pad.top - pad.bottom);

  const fx = (f: number) => freqToX(f, pad.left, plotW);
  const dy = (db: number) => pad.top + plotH / 2 - (Math.max(-range, Math.min(range, db)) * plotH) / 2 / range;

  const freqs = $derived(logFrequencies(compact ? 120 : 300));

  function path(levels: number[]): string {
    return 'M' + freqs.map((f, i) => `${fx(f).toFixed(1)},${dy(levels[i]).toFixed(1)}`).join(' L');
  }

  const flat = $derived(!enabled && flatWhenOff);
  const dimmed = $derived(!enabled && !flatWhenOff);
  const total = $derived(path(flat ? freqs.map(() => 0) : totalResponse(types, bands, freqs)));
  const referenceCurve = $derived(reference ? path(totalResponse(types, reference, freqs)) : null);

  // selected band: its curve, and the area between the curve and 0 dB (closed along the 0 dB line)
  const selectedBand = $derived.by(() => {
    if (compact || selected === null || !bands[selected] || !types[selected]) return null;
    const curve = path(bandResponse(types[selected], bands[selected], freqs));
    return { curve, area: `${curve} L${fx(FREQ_MAX)},${dy(0)} L${fx(FREQ_MIN)},${dy(0)} Z` };
  });

  // grid: a line per frequency (1-2-5 major) and every 3 dB (6 dB major)
  const grid = $derived.by(() => {
    let minor = '',
      major = '';
    for (let decade = 10; decade <= 10000; decade *= 10) {
      for (let m = 1; m <= 9; m++) {
        const f = decade * m;
        if (f < FREQ_MIN || f > FREQ_MAX) continue;
        const line = `M${fx(f).toFixed(1)},${pad.top} V${pad.top + plotH} `;
        if (m === 1 || m === 2 || m === 5) major += line;
        else minor += line;
      }
    }
    major += `M${fx(FREQ_MAX).toFixed(1)},${pad.top} V${pad.top + plotH} `;
    for (let db = -range; db <= range; db += 3) {
      if (db === 0) continue;
      const line = `M${pad.left},${dy(db).toFixed(1)} H${pad.left + plotW} `;
      if (db % 6 === 0) major += line;
      else minor += line;
    }
    return { minor, major };
  });

  const dbLabels = [12, 6, 0, -6, -12];
  const freqLabels = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000];
</script>

<div class="EqGraph" style="width: {width}px; height: {height}px">
  <svg {width} {height} viewBox="0 0 {width} {height}" role="img" aria-label="Frequency response of the EQ">
    {#if !compact}
      <path d={grid.minor} stroke="#1e262c" />
      <path d={grid.major} stroke="#34424d" />
    {/if}
    <path d="M{pad.left},{dy(0)} H{pad.left + plotW}" stroke={compact ? '#4d5b66' : '#6b7b88'} stroke-width={compact ? 1 : 1.5} />
    {#if selectedBand}
      <!-- only the curve is stroked, not the closing edge along 0 dB -->
      <path d={selectedBand.area} style="fill: rgba(229, 72, 77, 0.22)" />
      <path d={selectedBand.curve} stroke="#e5484d" stroke-width="1.5" />
    {/if}
    {#if referenceCurve}
      <path d={referenceCurve} stroke="#9fb0bf" stroke-opacity="0.65" stroke-width="2" stroke-dasharray="7 5" />
    {/if}
    <path
      d={total}
      stroke={dimmed ? '#8a949c' : '#ffffff'}
      stroke-width={compact ? 2 : 2.5}
      stroke-dasharray={dimmed ? '8 6' : undefined}
      stroke-linejoin="round"
    />
  </svg>

  {#if !compact}
    {#each dbLabels as db (db)}
      <div class="EqGraph-label EqGraph-db" style="top: {dy(db)}px">{db > 0 ? `+${db}` : db}</div>
    {/each}
    {#if markers}
    {#each freqLabels as f (f)}
      <div class="EqGraph-label EqGraph-freq" style="left: {fx(f)}px; top: {height - 22}px">
        {f >= 1000 ? `${f / 1000}k` : f}
      </div>
    {/each}
    {#each bands as band, index (index)}
      <button
        class="EqGraph-dot"
        class:selected={index === selected}
        class:off={!band.enabled}
        style="left: {fx(band.freq)}px; top: {dy(band.gain)}px"
        aria-label="select band {index + 1}"
        onclick={() => onselect?.(index)}>{index + 1}</button
      >
    {/each}
    {/if}
  {/if}
</div>

<style>
  .EqGraph {
    position: relative;
    border-radius: 6px;
    background: #0a0c0e;
    box-shadow: inset 0 2px 8px rgba(0, 0, 0, 0.8);
    overflow: hidden;
  }

  .EqGraph svg {
    position: absolute;
    left: 0;
    top: 0;
  }

  .EqGraph path {
    fill: none;
  }

  .EqGraph-label {
    position: absolute;
    font-size: 11px;
    color: #8796a3;
    pointer-events: none;
  }

  .EqGraph-db {
    left: 4px;
    width: 34px;
    margin-top: -8px;
    text-align: right;
  }

  .EqGraph-freq {
    width: 40px;
    margin-left: -20px;
    text-align: center;
  }

  /* a band dot is a button: 30 px, a bit larger touch area through the border */
  .EqGraph-dot {
    position: absolute;
    width: 30px;
    height: 30px;
    margin: -15px 0 0 -15px;
    padding: 0;
    border-radius: 50%;
    border: 2px solid #d8d8d8;
    background: #1b1b1b;
    color: #ffffff;
    font: bold 13px 'Segoe UI', system-ui, sans-serif;
    cursor: pointer;
  }

  .EqGraph-dot.selected {
    background: #e5484d;
    border-color: #ffffff;
    box-shadow: 0 0 10px rgba(255, 80, 80, 0.8);
    z-index: 1;
  }

  .EqGraph-dot.off {
    border-style: dashed;
    border-color: #6b6b6b;
    color: #8a8a8a;
  }
</style>
