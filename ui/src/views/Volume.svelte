<script lang="ts">
  import Box from '../components/Box.svelte';
  import Led from '../components/Led.svelte';
  import KnobDb, { knobStyle } from '../lib/knob/KnobDb.svelte';
  import { hb, about } from '../lib/backend/state.svelte';
  import { setMute, setUiLayout, setVolumeLevel } from '../lib/backend/emit';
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
  <!-- the version, on one line with the camilladsp status in the source box. A tap switches the layout of
       the main page (hidden toggle, docs/LAYOUT_TOGGLE_PLAN.md); it looks like plain text -->
  {#if about.version}
    <button
      class="Volume-version"
      aria-label="headbox {about.version}, switch layout"
      onclick={() => setUiLayout(hb.ui_layout === 'meters' ? 'classic' : 'meters')}
    >headbox {about.version}</button>
  {/if}
</Box>

<style>
  /* same position and height as the LedStatus in the source box */
  .Volume-version {
    /* a button that looks like the text it was: first the button defaults off (font also sets the
       line height, so before it) */
    font: inherit;
    position: relative;
    border: 0;
    margin: 0;
    padding: 0;
    background: none;
    color: inherit;
    letter-spacing: inherit;

    margin-top: auto;
    margin-bottom: 36px;
    padding-top: 5px;
    padding-bottom: 10px;
    line-height: 12px;
    text-transform: inherit;
    cursor: pointer;
    -webkit-tap-highlight-color: transparent;
  }

  /* a larger hit area for a finger (at least 44 px high), without moving anything */
  .Volume-version::after {
    content: '';
    position: absolute;
    inset: -9px -12px;
  }

  .Volume-version:focus:not(:focus-visible) {
    outline: none;
  }
</style>
