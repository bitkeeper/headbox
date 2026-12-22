<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import KnobDb, { knobStyle } from '../lib/knob/KnobDb.svelte';
  import { hb } from '../lib/backend/state.svelte';
  import { setBalanceEnable, setBalanceLevel } from '../lib/backend/emit';

  /** in the bottom row of the meters layout: the margins of a column box (docs/LAYOUT_TOGGLE_PLAN.md) */
  let { row = false }: { row?: boolean } = $props();
</script>

<!-- half height: shares the column with the mode box; red like source/volume: not part of a preset -->
<Box
  title="balance"
  style={row
    ? 'height: 245px; background-color: transparent'
    : 'height: 245px; width: auto; margin: 0 -4px 0 0; background-color: transparent'}
>
  <KnobDb style={knobStyle} onchange={setBalanceLevel} min={-12} max={12} angle={270} minLabel="L" maxLabel="R" value={hb.balance_level} />
  {#snippet bottom()}
    <LedSwitch title="on" active={hb.balance_enabled} onclick={() => setBalanceEnable(!hb.balance_enabled)} />
  {/snippet}
</Box>
