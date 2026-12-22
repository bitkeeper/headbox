<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import LedStatus from '../components/LedStatus.svelte';
  import { hb, cdsp, labels } from '../lib/backend/state.svelte';
  import { setSourceSelection } from '../lib/backend/emit';

  // the sources this installation supports, from sources.yml (event 'sources'); the id is the
  // source_selection value. With one source none: one led says nothing. The camilladsp status stays.
  const shown = $derived(labels.sources.length > 1 ? labels.sources : []);
</script>

<Box title="source" style="background-color: transparent; border-right: solid; border-color: #BDC9D7">
  <div style="padding-top: 10px"></div>
  {#each shown as source (source.id)}
    <li style="list-style-type: none">
      <!-- orange: selected, but it can't play now (event 'source_status'): its device is off or
           unplugged, or for the USB gadget no pc (cable pulled, pc asleep). It plays when it's back -->
      <Led
        title={source.label}
        value={source.id === hb.source_selection}
        warning={labels.sourceStatus[source.id] === false}
      />
      <button class="button-black" aria-label={source.label} onclick={() => setSourceSelection(source.id)}></button>
    </li>
  {/each}
  <!-- camilladsp status: gray offline, orange other config active, green headbox config active -->
  <div style="margin-top: auto; margin-bottom: 36px">
    <LedStatus title="camilladsp" status={cdsp.status} />
  </div>
</Box>
