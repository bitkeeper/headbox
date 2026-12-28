<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  /**
   * The in / out selector of the level views: two leds and a button that switches between the
   * levels of the CamillaDSP input (capture) and output (playback). The choice is shared
   * (levelsSide), so it survives a layout switch.
   */
  import Led from './Led.svelte';
  import { levelsSide, type LevelsSide } from '../lib/camilladsp';

  let { off = false }: { /** the meters are off (lib/meterfps.svelte.ts): nothing to select */ off?: boolean } = $props();

  const sides: { side: LevelsSide; title: string }[] = [
    { side: 'capture', title: 'IN' },
    { side: 'playback', title: 'OUT' },
  ];
</script>

<!-- in and out on one line, the out led on the right: mirrored -->
<ul class="Levels-sides">
  {#each sides as s (s.side)}
    <li style="list-style-type: none">
      <Led title={s.title} value={!off && levelsSide.side === s.side} ledRight={s.side === 'playback'} style="float: left" />
    </li>
  {/each}
</ul>
<button
  class="button-black"
  aria-label="select in or out levels"
  disabled={off}
  onclick={() => (levelsSide.side = levelsSide.side === 'playback' ? 'capture' : 'playback')}
></button>

<style>
  .Levels-sides {
    display: flex;
    flex-direction: row;
    gap: 20px;
    padding-left: 0px;
    margin-bottom: 0px;
  }

  /* no spacing below the items of a row (global li rule) */
  .Levels-sides li {
    margin-bottom: 0;
  }

  button:disabled {
    cursor: default;
  }
</style>
