<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  /** the levels of the classic layout: led-style bars with a peak-hold marker, full height */
  import Box from '../components/Box.svelte';
  import LevelsSides from '../components/LevelsSides.svelte';
  import VuBar from '../components/VuBar.svelte';
  import VuScale from '../components/VuScale.svelte';
  import { onMount } from 'svelte';
  import { levels, levelsSide } from '../lib/camilladsp';

  const shown = $derived(levels[levelsSide.side]);

  const BAR_HEIGHT = 335;

  // one ballistics mode for the bars (lib/ballistics.ts)
  const mode = 'rms';

  // levels read directly from CamillaDSP; onMount (untracked), because start() reads
  // connection state that must not re-run this
  onMount(() => {
    levels.start();
    return () => levels.stop();
  });
</script>

<Box title="levels">
  <div style="padding-top: 24px"></div>
  <div class="Levels-meters" class:Levels-offline={levels.status !== 'connected'} title={levels.lastError ?? undefined}>
    <VuBar level={shown.rms[0]} peak={shown.peak[0]} ballistics={mode} label="L" height={BAR_HEIGHT} />
    <VuScale height={BAR_HEIGHT} />
    <VuBar level={shown.rms[1]} peak={shown.peak[1]} ballistics={mode} label="R" height={BAR_HEIGHT} />
  </div>
  {#snippet bottom()}
    <LevelsSides />
  {/snippet}
</Box>

<style>
  .Levels-meters {
    display: flex;
    flex-direction: row;
    gap: 6px;
  }

  .Levels-offline {
    opacity: 0.4;
  }
</style>
