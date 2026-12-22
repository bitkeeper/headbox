<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import KnobDb, { knobStyle } from '../lib/knob/KnobDb.svelte';
  import { hb } from '../lib/backend/state.svelte';
  import { setGainEnable, setGainLevel } from '../lib/backend/emit';

  /** half height, in the bottom row of the meters layout (docs/LAYOUT_TOGGLE_PLAN.md) */
  let { half = false }: { half?: boolean } = $props();
</script>

<Box title="gain" style={half ? 'height: 245px' : undefined}>
  <KnobDb style={knobStyle} onchange={setGainLevel} min={-12} max={6} angle={270} scale={[-12, 0, 6]} value={hb.gain_level} />
  Gain
  {#snippet bottom()}
    <LedSwitch title="on" active={hb.gain_enabled} onclick={() => setGainEnable(!hb.gain_enabled)} />
  {/snippet}
</Box>
