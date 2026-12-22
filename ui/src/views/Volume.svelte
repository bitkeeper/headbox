<!--
SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
SPDX-License-Identifier: GPL-3.0-only
-->

<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import KnobDb, { knobStyle } from '../lib/knob/KnobDb.svelte';
  import { hb, about, type UiLayout } from '../lib/backend/state.svelte';
  import { setMute, setUiLayout, setVolumeLevel } from '../lib/backend/emit';

  const layouts: { layout: UiLayout; title: string }[] = [
    { layout: 'classic', title: 'BAR' },
    { layout: 'meters', title: 'VU' },
  ];
</script>

<Box title="volume" style="background-color: transparent; border-right: solid; border-color: #BDC9D7">
  <!-- the main volume may come from CamillaDSP (moOde's knob, the CamillaDSP GUI: -150 to +50 dB): a value
       outside the knob's range is shown at its end, the backend keeps the real one -->
  <KnobDb
    style="{knobStyle}; width: 130px; height: 130px"
    onchange={setVolumeLevel}
    min={-60}
    max={0}
    angle={270}
    value={Math.min(0, Math.max(-60, hb.volume_level))}
    steps={600}
    scale={[-60, 0]}
  />
  Volume
  <div style="padding-top: 10px"></div>
  <Led title="mute" value={hb.mute_enabled} />
  <button class="button-black" aria-label="mute" onclick={() => setMute(!hb.mute_enabled)}></button>
  <!-- the layout of the main page (docs/design/LAYOUT_TOGGLE_PLAN.md): two leds and a button, like the
       in / out selector of the levels -->
  <ul class="Volume-layout">
    {#each layouts as l (l.layout)}
      <li style="list-style-type: none">
        <Led title={l.title} value={hb.ui_layout === l.layout} ledRight={l.layout === 'meters'} style="float: left" />
      </li>
    {/each}
  </ul>
  <button
    class="button-black"
    aria-label="switch between the led bar and vu meter layout"
    onclick={() => setUiLayout(hb.ui_layout === 'meters' ? 'classic' : 'meters')}
  ></button>
  <!-- the version, on one line with the camilladsp status in the source box -->
  {#if about.version}
    <div class="Volume-version">headbox {about.version}</div>
  {/if}
</Box>

<style>
  /* the layout selector at the bottom, above the version; in one row like LevelsSides */
  .Volume-layout {
    margin-top: auto;
    margin-bottom: 0;
    display: flex;
    flex-direction: row;
    gap: 20px;
    padding-left: 0;
  }

  /* no spacing below the items of a row (global li rule) */
  .Volume-layout li {
    margin-bottom: 0;
  }

  /* same position and height as the LedStatus in the source box */
  .Volume-version {
    margin-top: 26px;
    margin-bottom: 36px;
    padding-top: 5px;
    padding-bottom: 10px;
    line-height: 12px;
  }
</style>
