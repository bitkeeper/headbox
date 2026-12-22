<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import { hb } from '../lib/backend/state.svelte';
  import { setMono, setPhaseInvert } from '../lib/backend/emit';

  /** in the bottom row of the meters layout: the margins of a column box (docs/LAYOUT_TOGGLE_PLAN.md) */
  let { row = false }: { row?: boolean } = $props();
</script>

<!-- half height: shares the column with the balance box -->
<Box title="mode" direction="column" style={row ? 'height: 245px' : 'height: 245px; width: auto; margin: 0 -4px 20px 0'}>
  <div style="padding-top: 10px"></div>
  <Led title="MONO" value={hb.mono} />
  <button class="button-black" aria-label="mono" onclick={() => setMono(!hb.mono)}></button>
  <Led title="phase invert" style="padding-top: 20px" value={hb.phase_invert} />
  <button class="button-black" aria-label="phase invert" onclick={() => setPhaseInvert(!hb.phase_invert)}></button>
</Box>
