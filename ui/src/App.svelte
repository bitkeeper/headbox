<script lang="ts">
  import Container from './components/Container.svelte';
  import Source from './views/Source.svelte';
  import Mode from './views/Mode.svelte';
  import Balance from './views/Balance.svelte';
  import MsMatrix from './views/MsMatrix.svelte';
  import Gain from './views/Gain.svelte';
  import CrossFeed from './views/CrossFeed.svelte';
  import Room from './views/Room.svelte';
  // Headphone is a local-only placeholder; its slot shows the output levels for now
  // import Headphone from './views/Headphone.svelte';
  import LevelsBar from './views/LevelsBar.svelte';
  import LevelsVu from './views/LevelsVu.svelte';
  import Target from './views/Target.svelte';
  import Eq from './views/Eq.svelte';
  import EqEditor from './views/EqEditor.svelte';
  import { hb, peq } from './lib/backend/state.svelte';
  import Preset from './views/Preset.svelte';
  import Volume from './views/Volume.svelte';
  import { swipe } from './lib/swipe';

  // swipe functionality is moved to the mweb browser, no need for swip anymore
  // swipe up/down switches to the moOde ui
  const swipeUrl = import.meta.env.VITE_SWIPE_URL || 'http://192.168.178.33/';
  const slide = () => {
    window.location.href = swipeUrl;
  };
</script>

<!-- <div class="App" use:swipe={{ onSwipedUp: slide, onSwipedDown: slide }}> -->
<div class="App">
  <div class="horizontally-spaced-content">
    <!-- 10px at the top: the boxes (510 px) are centered in the 550 px display, 20 px red above and below -->
    <Container style="padding: 10px 5px 5px 5px">
      {#if hb.ui_layout === 'meters'}
        <!-- meters layout (docs/LAYOUT_TOGGLE_PLAN.md): wide vu meters over four columns of half boxes -->
        <Source />
        <div class="vbox App-meters">
          <LevelsVu />
          <div class="hbox">
            <Balance row />
            <Mode row />
            <Gain half />
            <MsMatrix half />
          </div>
        </div>
        <CrossFeed />
        <Room />
        <Eq />
        <Preset />
        <Volume />
      {:else}
      <Source />
      <!-- mode and balance share one column, same size as a single box -->
      <div class="vbox" style="width: 200px; padding-right: 4px; margin: 10px">
        <Mode />
        <Balance />
      </div>
      <Gain />
      <MsMatrix />      
      <CrossFeed />
      <Room />
      
      <LevelsBar />
      <!-- <Target /> -->
      <!-- the eq view takes the place of the headphone placeholder -->
      <!-- <Headphone /> -->
      <Eq />
      <Preset />
      <Volume />
      {/if}
    </Container>
  </div>
  {#if peq.editorOpen}
    <EqEditor />
  {/if}
</div>

<style>
  /* the four columns of the meters layout as one flex item. Of a single box only the width (200 px)
     shrinks, not its padding and margins (24 px). The block's base width is 4 × 224 = 896 px and
     shrinks as a whole: this factor (4 × 200 / 896) makes it shrink as much as four single columns,
     so the boxes in it get the width of the other boxes. min-width 0: the boxes in it have a fixed width (200 px), so
     without it the block can't shrink below their sum */
  .App-meters {
    flex-shrink: 0.8929;
    min-width: 0;
  }
</style>
