<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import EqGraph from '../components/EqGraph.svelte';
  import { hb, peq } from '../lib/backend/state.svelte';
  import { setPeqEnable } from '../lib/backend/emit';

  // the boxes shrink to fit the row: the curve takes the width it gets
  let displayWidth = $state(0);
  const ready = $derived(peq.types !== null && hb.peq_bands.length === peq.types.length);
</script>

<!-- parametric EQ (headbox PEQ_PLAN.md): the curve, the profile the preset is based on (no marks
     when the values differ, those are only in the editor) and the editor (edit) -->
<Box title="eq">
  <div style="padding-top: 20px"></div>
  <div class="Eq-display" bind:clientWidth={displayWidth}>
    {#if ready && peq.types && displayWidth > 0}
      <EqGraph types={peq.types} bands={hb.peq_bands} enabled={hb.peq_enabled} width={displayWidth} height={104} compact flatWhenOff />
    {:else}
      <div class="Eq-empty"></div>
    {/if}
  </div>
  <div class="Eq-text">
    <div style="font-size: 14px">{ready ? (peq.ref?.name ?? 'custom') : ''}</div>
    <div class="Eq-sub">
      {#if ready}{peq.ref?.source ? `${peq.ref.source} · ` : ''}{hb.peq_mode === 'geq' ? 'graphic' : `${hb.peq_bands.length} bands`}{/if}
    </div>
    <div class="Eq-sub">preamp {hb.peq_gain.toFixed(1)} dB</div>
  </div>
  <div style="padding-top: 22px">edit</div>
  <button class="button-black" aria-label="open the eq editor" onclick={() => (peq.editorOpen = true)}></button>
  {#snippet bottom()}
    <LedSwitch title="on" active={hb.peq_enabled} onclick={() => setPeqEnable(!hb.peq_enabled)} />
  {/snippet}
</Box>

<style>
  /* full box width, 5px from both edges like the vu meters (Box has 4px padding on the right) */
  .Eq-display,
  .Eq-text {
    align-self: stretch;
    margin: 0 1px 0 5px;
  }

  /* the curve doesn't make the box wider, its width follows the box */
  .Eq-display {
    contain: inline-size;
  }

  .Eq-empty {
    height: 104px;
    border-radius: 6px;
    background: #0a0c0e;
  }

  .Eq-text {
    padding-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 4px;
    text-align: left;
  }

  .Eq-sub {
    font-size: 12px;
    color: #9fb0bf;
  }
</style>
