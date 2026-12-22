<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import { hb, labels } from '../lib/backend/state.svelte';
  import { setRoomEnable, setRoomSelection } from '../lib/backend/emit';
</script>

<!-- a room whose files are missing on the device (not downloaded yet) gets a broken link icon, and its
     led is orange when selected: the room can't be loaded -->
<Box title="room">
  <ul style="padding-left: 0px">
    {#each labels.room as label, index (index)}
      {@const missing = labels.roomMissing[index] ?? false}
      <li style="list-style-type: none; align-items: left">
        <Led title={label} value={index === hb.room_selection} warning={missing} style="float: left">
          {#snippet after()}
            {#if missing}
              <svg class="Room-missing" viewBox="0 0 24 24" role="img" aria-label="room files missing">
                <title>room files missing</title>
                <path d="M9 17H7A5 5 0 0 1 7 7h2" />
                <path d="M15 7h2a5 5 0 0 1 4 8" />
                <line x1="8" y1="12" x2="12" y2="12" />
                <line x1="2" y1="2" x2="22" y2="22" />
              </svg>
            {/if}
          {/snippet}
        </Led>
      </li>
    {/each}
  </ul>
  <button class="button-black" aria-label="select room" onclick={() => setRoomSelection(hb.room_selection)}></button>
  {#snippet bottom()}
    <LedSwitch title="on" active={hb.room_enabled} onclick={() => setRoomEnable(!hb.room_enabled)} />
  {/snippet}
</Box>

<style>
  .Room-missing {
    flex-shrink: 0;
    width: 1em;
    height: 1em;
    margin-left: 6px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
