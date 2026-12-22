<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  /**
   * the levels of the meters layout (docs/LAYOUT_TOGGLE_PLAN.md): two analog vu meters side by
   * side, half height over four columns, in / out at the right
   */
  import Box from '../components/Box.svelte';
  import LevelsSides from '../components/LevelsSides.svelte';
  import VuNeedle from '../components/VuNeedle.svelte';
  import { onMount } from 'svelte';
  import { levels, levelsSide } from '../lib/camilladsp';

  const shown = $derived(levels[levelsSide.side]);

  // one ballistics mode for the needles (lib/ballistics.ts)
  const mode = 'vu';

  // levels read directly from CamillaDSP; onMount (untracked), because start() reads
  // connection state that must not re-run this
  onMount(() => {
    levels.start();
    return () => levels.stop();
  });
</script>

<!-- width from the column it is in (stretch), height of a half box -->
<Box title="levels" style="height: 245px; width: auto; align-self: stretch">
  <div class="Levels-wide" class:Levels-offline={levels.status !== 'connected'} title={levels.lastError ?? undefined}>
    <div class="Levels-wide-needle">
      <VuNeedle level={shown.rms[0]} peak={shown.peak[0]} ballistics={mode} label="L" width="100%" />
    </div>
    <div class="Levels-wide-needle">
      <VuNeedle level={shown.rms[1]} peak={shown.peak[1]} ballistics={mode} label="R" width="100%" />
    </div>
    <div class="Levels-wide-sides">
      <LevelsSides />
    </div>
  </div>
</Box>

<style>
  .Levels-wide {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: center;
    gap: 16px;
    margin: 12px 8px 0 8px;
  }

  /* the needles share the width the box gets, at most 300 px: the height follows from the 200:130
     face, 195 px at most, which fits the half box below its legend */
  .Levels-wide-needle {
    flex: 1 1 0;
    min-width: 0;
    max-width: 300px;
  }

  .Levels-wide-sides {
    display: flex;
    flex-direction: column;
    align-items: center;
    flex-shrink: 0;
    width: 120px;
    /* the bottom of the in / out button on the bottom of the meters */
    align-self: flex-end;
  }

  .Levels-offline {
    opacity: 0.4;
  }
</style>
