<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import { hb } from '../lib/backend/state.svelte';
  import { setTargetEnable, setTargetSelection } from '../lib/backend/emit';

  // TODO: load from backend; the backend cycles through these, count must match (4)
  const targets = ['ASH', 'harmon', 'rtings', 'toole'];
</script>

<Box title="target">
  <ul style="padding-left: 0px">
    {#each targets as label, index (index)}
      <li style="list-style-type: none; align-items: left">
        <Led title={label} value={index === hb.target_selection} style="float: left" />
      </li>
    {/each}
  </ul>
  <button class="button-black" aria-label="select target" onclick={() => setTargetSelection(hb.target_selection)}></button>
  <div style="padding-top: 229px"></div>
  <LedSwitch title="on" active={hb.target_enabled} onclick={() => setTargetEnable(!hb.target_enabled)} />
</Box>
