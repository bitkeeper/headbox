<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import KnobDb, { knobStyle } from '../lib/knob/KnobDb.svelte';
  import { hb, labels } from '../lib/backend/state.svelte';
  import { setCrossfeedEnable, setCrossfeedSelection, setCrossfeedFeedback } from '../lib/backend/emit';
</script>

<Box title="crossfeed">
  <ul style="padding-left: 0px">
    {#each labels.crossfeed as label, index (index)}
      <li style="list-style-type: none; align-items: left">
        <Led title={label} value={index === hb.crossfeed_selection} style="float: left" />
      </li>
    {/each}
  </ul>
  <button class="button-black" aria-label="select crossfeed" onclick={() => setCrossfeedSelection(hb.crossfeed_selection)}></button>
  <!-- centers the feedback knob between the select button and the on switch -->
  <div style="padding-top: 25px"></div>
  <KnobDb style={knobStyle} onchange={setCrossfeedFeedback} min={-12} max={12} angle={270} scale={[-12, 0, 12]} value={hb.crossfeed_feedback} />
  Feedback
  {#snippet bottom()}
    <LedSwitch title="on" active={hb.crossfeed_enabled} onclick={() => setCrossfeedEnable(!hb.crossfeed_enabled)} />
  {/snippet}
</Box>
