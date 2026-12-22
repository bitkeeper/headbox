<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import { hb, preset } from '../lib/backend/state.svelte';
  import { setPresetSelection, setPresetStore } from '../lib/backend/emit';

  const presetCount = 6;
</script>

<Box title="preset">
  <div style="padding-top: 10px"></div>
  {#each { length: presetCount }, index (index)}
    <li style="list-style-type: none">
      <div style="padding-top: 10px"></div>
      <!-- in store mode all leds are lit: pick the slot to store in -->
      <!-- the selected preset is dimmed when its settings are changed (dirty), not in store mode -->
      <LedSwitch
        title={index + 1}
        buttonCls="button-black"
        active={index === hb.preset_selection || hb.preset_store}
        dimmed={index === hb.preset_selection && preset.dirty && !hb.preset_store}
        onclick={() => setPresetSelection(index)}
      />
    </li>
  {/each}
  {#snippet bottom()}
    STORE
    <button class="button-red" aria-label="store preset" onclick={() => setPresetStore(!hb.preset_store)}></button>
  {/snippet}
</Box>
