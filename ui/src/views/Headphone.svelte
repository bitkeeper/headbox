<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';

  // local only for now, not connected to the backend (same as the React app)
  let config = $state({
    enabled: false,
    brand: 'Sennheiser',
    model: 'HD800S',
    measurement: 'rtings',
  });

  function onClickSelect() {
    // todo: show headphone selection dialog
  }
</script>

<Box title="headphone">
  <div style="padding-top: 20px"></div>
  <ul class="HeadphoneSection-display">
    <li style="list-style-type: none; align-items: left">{config.brand}</li>
    <li style="list-style-type: none; align-items: left">{config.model}</li>
    <li style="list-style-type: none; align-items: left">{config.measurement}</li>
  </ul>
  select
  <button class="button-black" aria-label="select headphone" onclick={onClickSelect}></button>
  <div style="height: 44%"></div>
  <LedSwitch title="on" active={config.enabled} onclick={() => (config.enabled = !config.enabled)} />
</Box>

<style>
  .HeadphoneSection-display {
    background: black;
    text-align: left;
    padding-left: 10px;
    padding-top: 10px;
    width: 150px;
    height: 80px;
    font-size: larger;
  }
</style>
