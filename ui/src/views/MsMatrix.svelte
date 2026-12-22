<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import KnobDb, { knobStyle } from '../lib/knob/KnobDb.svelte';
  import { hb } from '../lib/backend/state.svelte';
  import { setMsEnable, setMsWidth } from '../lib/backend/emit';

  /** half height, in the bottom row of the meters layout (docs/LAYOUT_TOGGLE_PLAN.md) */
  let { half = false }: { half?: boolean } = $props();
</script>

<Box title="ms-matrix" style={half ? 'height: 245px' : undefined}>
  <KnobDb style={knobStyle} onchange={setMsWidth} min={-12} max={12} angle={270} scale={[-12, 0, 12]} value={hb.ms_width} />
  Width
  {#snippet bottom()}
    <LedSwitch title="on" active={hb.ms_enabled} onclick={() => setMsEnable(!hb.ms_enabled)} />
  {/snippet}
</Box>
