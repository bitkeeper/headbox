<!--
  Parametric EQ editor (headbox PEQ_PLAN.md phase 2), full screen on top of the main row:
  - response graph and band selection
  - right, half height: the knobs of the selected band with reset and band on below them
    (band box) and the preamp with eq on (output box)
  - below them the profiles box (phase 3): the profile list, store and delete; done (red) at the
    bottom right closes the editor
  Band values and preamp are preset settings: a change makes the preset dirty, store keeps it.
  A profile is loaded into them and stored from them; amber marks show what differs from the
  profile the preset is based on (only here, not in the main row).
-->
<script lang="ts">
  import Box from '../components/Box.svelte';
  import Container from '../components/Container.svelte';
  import Led from '../components/Led.svelte';
  import LedSwitch from '../components/LedSwitch.svelte';
  import EqGraph from '../components/EqGraph.svelte';
  import EqKnobS10 from '../components/EqKnobS10.svelte';
  import EqValueEntry, { type ValueEntry } from '../components/EqValueEntry.svelte';
  import EqProfileList from '../components/EqProfileList.svelte';
  import { autoEq, hb, peq } from '../lib/backend/state.svelte';
  import {
    importAutoEq,
    refreshAutoEq,
    renamePeqProfile,
    searchAutoEq,
    uploadAutoEq,
    setPeqBands,
    setPeqEnable,
    setPeqGain,
    setPeqProfile,
    setPeqProfileDelete,
    setPeqProfileStore,
  } from '../lib/backend/emit';
  import {
    checkProfileName,
    AUTOEQ_MAX_UPLOAD,
    AUTOEQ_MIN_QUERY,
    formatFreq,
    formatQ,
    profileDiff,
    typeShort,
    NAME_MAX_LENGTH,
    FREQ_MAX,
    FREQ_MIN,
    GAIN_MAX,
    GAIN_MIN,
    PREAMP_MAX,
    PREAMP_MIN,
    Q_MAX,
    Q_MIN,
    type PeqBand,
  } from '../lib/peq';

  let selected = $state(0);

  const types = $derived(peq.types);
  /** the profile the preset is based on, null: none */
  const profile = $derived(peq.ref);
  const bands = $derived(hb.peq_bands);
  const ready = $derived(types !== null && bands.length === types.length);
  const band = $derived(bands[selected]);
  const type = $derived(types?.[selected] ?? 'Peaking');
  const diff = $derived(profileDiff(bands, hb.peq_gain, profile));
  // autoeq search (phase 4): the list shows the results while searching
  let searching = $state(false);
  let typed = $state('');
  let searchTimer: ReturnType<typeof setTimeout> | undefined;
  const SEARCH_DELAY_MS = 300;

  const mode = $derived(
    hb.peq_profile_store ? 'store' : hb.peq_profile_delete ? 'delete' : searching ? 'import' : 'load',
  );

  function sendSearch(text: string) {
    clearTimeout(searchTimer);
    autoEq.message = null;
    if (text.replace(/[^a-z0-9]/gi, '').length < AUTOEQ_MIN_QUERY) {
      autoEq.results = [];
      return;
    }
    autoEq.busy = true;
    searchAutoEq(text);
  }

  function startSearch() {
    // one mode at a time
    if (hb.peq_profile_store) setPeqProfileStore(false);
    if (hb.peq_profile_delete) setPeqProfileDelete(false);
    autoEq.message = null;
    searching = true;
    // the last search of this ui, its results are still there
    typed = autoEq.query;
    entry = {
      kind: 'search',
      label: 'search autoeq',
      value: typed,
      note: 'model, e.g. hd 800 s',
      oninput: (text) => {
        typed = text;
        // search when typing stops
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => sendSearch(text), SEARCH_DELAY_MS);
      },
      onsubmit: (text) => {
        typed = text;
        sendSearch(text);
      },
      // phase 4c: a ParametricEQ file from autoeq.app, browse is only shown with a mouse
      onfile: uploadFile,
      fileNote: 'or browse an autoeq.app file',
    };
  }

  /** upload a ParametricEQ file chosen on a pc; like importing a result the search ends when the
      profile is created, an error shows in the list's status line */
  async function uploadFile(file: File) {
    autoEq.message = null;
    if (file.size > AUTOEQ_MAX_UPLOAD) {
      autoEq.message = `file too large (at most ${AUTOEQ_MAX_UPLOAD / 1024} kB)`;
      return;
    }
    let text: string;
    try {
      text = await file.text();
    } catch {
      autoEq.message = 'file not readable';
      return;
    }
    autoEq.busy = true;
    uploadAutoEq(file.name, text);
  }

  /** a file dropped on the profile list while searching */
  function dropFile(e: DragEvent) {
    if (!searching) return;
    e.preventDefault();
    const file = e.dataTransfer?.files[0];
    if (file) uploadFile(file);
  }

  function endSearch() {
    clearTimeout(searchTimer);
    searching = false;
    if (entry?.kind === 'search') entry = null;
  }

  /** the autoeq button: start the search, or end it like cancel in the search bar */
  function toggleSearch() {
    if (searching) endSearch();
    else startSearch();
  }

  /** the search bar closes, the results stay until the profile is created, so an error shows
      with them */
  function importResult(path: string) {
    clearTimeout(searchTimer);
    if (entry?.kind === 'search') entry = null;
    autoEq.message = null;
    autoEq.busy = true;
    importAutoEq(path);
  }

  function refreshList() {
    autoEq.message = null;
    autoEq.busy = true;
    refreshAutoEq(typed);
  }

  $effect(() => () => clearTimeout(searchTimer));

  /** send the whole list with one band changed */
  function updateBand(index: number, change: Partial<PeqBand>) {
    const next = $state.snapshot(hb.peq_bands);
    next[index] = { ...next[index], ...change };
    setPeqBands(next);
  }

  /** back to the value of the profile */
  function resetBand() {
    if (profile) updateBand(selected, { ...profile.bands[selected] });
  }

  /** rename a profile in the input bar; `created`: just stored as new, cancel keeps its name */
  function editName(id: string, created = false) {
    const current = peq.profiles.find((p) => p.id === id);
    if (!current) return;
    entry = {
      kind: 'text',
      label: created ? 'name new profile' : 'rename profile',
      value: current.name,
      maxLength: NAME_MAX_LENGTH,
      validate: (name) => checkProfileName(name, peq.profiles, id),
      apply: (name) => {
        if (name !== current.name) renamePeqProfile(id, name);
      },
    };
  }

  // stored as a new profile from this ui: offer to name it (the backend sends the list first)
  $effect(() => {
    const id = peq.created;
    if (id === null) return;
    peq.created = null;
    // an import: back to the profiles, the new one among them, renamed with hold
    if (searching) {
      endSearch();
      return;
    }
    editName(id, true);
  });

  // enter a value exactly: long press or double click on a knob
  let entry = $state<ValueEntry | null>(null);

  /** entry for a value of the selected band, applied to that band also when the selection changes */
  function editBand(key: 'freq' | 'q' | 'gain') {
    const index = selected;
    const fields = {
      freq: { label: 'freq', unit: 'Hz', min: FREQ_MIN, max: FREQ_MAX, decimals: 0 },
      q: { label: 'q', unit: '', min: Q_MIN, max: Q_MAX, decimals: 2 },
      gain: { label: 'gain', unit: 'dB', min: GAIN_MIN, max: GAIN_MAX, decimals: 1 },
    };
    entry = {
      ...fields[key],
      label: `band ${index + 1} · ${fields[key].label}`,
      value: hb.peq_bands[index][key],
      apply: (value: number) => updateBand(index, { [key]: value }),
    };
  }

  function editPreamp() {
    entry = {
      label: 'preamp',
      unit: 'dB',
      min: PREAMP_MIN,
      max: PREAMP_MAX,
      decimals: 1,
      value: hb.peq_gain,
      apply: setPeqGain,
    };
  }
</script>

{#snippet done()}
  <div class="EqEditor-done">
    close
    <button
      class="button-red"
      aria-label="close the eq editor"
      onclick={() => {
        autoEq.message = null;
        peq.editorOpen = false;
      }}
    ></button>
  </div>
{/snippet}

<div class="EqEditor">
  <!-- same position as the main row: 20 px red above and below the boxes -->
  <Container style="padding: 10px 5px 5px 5px; justify-content: center">
    {#if ready && types && band}
      <div class="EqEditor-graphbox">
        <Box title="eq · {profile ? `${profile.name} · ${profile.source}` : 'custom'}" style="width: 1130px">
          <div style="padding-top: 14px"></div>
          <EqGraph
            {types}
            {bands}
            enabled={hb.peq_enabled}
            {selected}
            reference={diff.any && profile ? profile.bands : null}
            width={1100}
            height={360}
            onselect={(index) => (selected = index)}
          />
        </Box>
        {#if diff.any}
          <!-- in the title bar, right: the values differ from the profile -->
          <div class="EqEditor-changed"><span class="mark-amber on"></span>changed</div>
        {/if}
        <!-- on the box: the buttons as far from the bottom as the buttons of the band and output box -->
        <div class="EqEditor-bands">
          {#each bands as b, index (index)}
            <div class="EqEditor-band">
              <Led title="{index + 1} {typeShort[types[index]]}" value={b.enabled} />
              <div class="EqEditor-freq" class:changed={diff.bands[index]}>
                {formatFreq(b.freq)} Hz<span class="mark-amber" class:on={diff.bands[index]}></span>
              </div>
              <button
                class={index === selected ? 'button-grey' : 'button-black'}
                aria-label="select band {index + 1}"
                onclick={() => (selected = index)}
              ></button>
            </div>
          {/each}
        </div>
      </div>

      <!-- right side: band and output half height (like mode and balance), below them the eq box -->
      <div class="EqEditor-right">
        <div class="hbox" style="gap: 20px">
      <Box title="band {selected + 1} · {type}" style="width: 500px; height: 245px; margin: 0">
        <div class="EqEditor-knobs">
          <!-- knobs in the style and size of the main row (EqKnobS10), the preamp too -->
          <EqKnobS10
            label="freq"
            log
            steps={1080}
            value={band.freq}
            min={FREQ_MIN}
            max={FREQ_MAX}
            format={formatFreq}
            scale={[
              { value: 20, text: '20' },
              { value: 200, text: '200' },
              { value: 2000, text: '2k' },
              { value: 20000, text: '20k' },
            ]}
            onchange={(freq) => updateBand(selected, { freq })}
            onedit={() => editBand('freq')}
          />
          <EqKnobS10
            label="q"
            log
            value={band.q}
            min={Q_MIN}
            max={Q_MAX}
            format={formatQ}
            scale={[
              { value: 0.1, text: '0.1' },
              { value: 1, text: '1' },
              { value: 10, text: '10' },
            ]}
            onchange={(q) => updateBand(selected, { q })}
            onedit={() => editBand('q')}
          />
          <EqKnobS10
            label="gain"
            value={band.gain}
            min={GAIN_MIN}
            max={GAIN_MAX}
            scale={[-12, 0, 12]}
            onchange={(gain) => updateBand(selected, { gain })}
            onedit={() => editBand('gain')}
          />
        </div>
        <!-- reset and band on below the knobs, on one row with eq on of the output box -->
        <div class="EqEditor-bottom">
          <div class="EqEditor-reset" class:disabled={!profile}>
            reset
            <button class="button-black" aria-label="reset band to the profile" disabled={!profile} onclick={resetBand}></button>
          </div>
          <LedSwitch title="on" active={band.enabled} onclick={() => updateBand(selected, { enabled: !band.enabled })} />
        </div>
      </Box>

      <Box title="output" style="height: 245px; margin: 0">
        <div class="EqEditor-knobs">
          <EqKnobS10
            label="preamp"
            value={hb.peq_gain}
            min={PREAMP_MIN}
            max={PREAMP_MAX}
            scale={[-12, -6, 0]}
            marked={diff.gain}
            onchange={setPeqGain}
            onedit={editPreamp}
          />
        </div>
        <div class="EqEditor-bottom">
          <LedSwitch title="on" active={hb.peq_enabled} onclick={() => setPeqEnable(!hb.peq_enabled)} />
        </div>
      </Box>
        </div>

        <!-- the width of band and output: the profile list, store and delete; done at the bottom
             right (on the box, same height as the bottom buttons of the main row) -->
        <div class="EqEditor-eqbox">
          <Box title="profiles" style="width: 724px; height: 245px; margin: 0">
            <div></div>
          </Box>
          <!-- while searching a file dropped on the list is uploaded (a pc) -->
          <div
            class="EqEditor-profiles"
            role="region"
            aria-label="profiles"
            ondragover={(e) => {
              if (searching) e.preventDefault();
            }}
            ondrop={dropFile}
          >
            <EqProfileList
              profiles={peq.profiles}
              current={hb.peq_profile}
              changed={diff.any}
              {mode}
              autoeq={{ ...autoEq, typed }}
              onpick={(id) => {
                autoEq.message = null;
                setPeqProfile(id);
              }}
              onrename={(id) => editName(id)}
              onimport={importResult}
              onrefresh={refreshList}
            />
            <!-- label and led above the button, like done -->
            <div class="EqEditor-profileactions">
              <div class="EqEditor-action">
                <Led title="store" value={hb.peq_profile_store} ledRight style="padding: 0" />
                <button
                  class="button-red"
                  aria-label="store the eq in a profile"
                  onclick={() => {
                    endSearch();
                    setPeqProfileStore(!hb.peq_profile_store);
                  }}
                ></button>
              </div>
              <div class="EqEditor-action">
                <Led title="delete" value={hb.peq_profile_delete} ledRight style="padding: 0" />
                <button
                  class="button-black"
                  aria-label="delete a profile"
                  onclick={() => {
                    endSearch();
                    setPeqProfileDelete(!hb.peq_profile_delete);
                  }}
                ></button>
              </div>
            </div>
          </div>
          <!-- autoeq below store, on one row with done: led lit while searching -->
          <div class="EqEditor-action EqEditor-autoeq">
            <Led title="autoeq" value={searching} ledRight style="padding: 0" />
            <button class="button-black" aria-label="search and import from autoeq" onclick={toggleSearch}></button>
          </div>
          {@render done()}
        </div>
      </div>
    {:else}
      <div class="EqEditor-eqbox">
        <Box title="eq" style="width: 500px">
          <div style="padding-top: 40px">no eq data from the headbox</div>
        </Box>
        {@render done()}
      </div>
    {/if}
  </Container>
  {#if entry}
    <div class="EqEditor-entry">
      <!-- a new entry (another knob, a name) starts with its own value -->
      {#key entry}
        <EqValueEntry
          {entry}
          onclose={() => {
            if (entry?.kind === 'search') endSearch();
            entry = null;
          }}
        />
      {/key}
    </div>
  {/if}
</div>

<style>
  /* covers the main row, same panel background */
  .EqEditor {
    position: fixed;
    left: 0;
    top: 0;
    width: 100%;
    height: 550px;
    z-index: 10;
    background: linear-gradient(#b4393f, #9a2e34);
    text-align: center;
  }

  /* value entry at the top above the on screen keyboard, over the graph so the knobs stay visible */
  .EqEditor-entry {
    position: absolute;
    left: 20px;
    width: 1140px;
    top: 51px;
    display: flex;
    justify-content: center;
    z-index: 1;
  }

  .EqEditor-graphbox {
    position: relative;
  }

  /* the bottom of the buttons 15 px above the bottom of the box (box margin 10 px): like the
     buttons of the half height band and output boxes */
  .EqEditor-bands {
    position: absolute;
    left: 27px;
    bottom: 25px;
    display: flex;
    justify-content: space-between;
    width: 1100px;
    color: white;
    font-size: small;
    font-weight: bold;
    text-transform: uppercase;
  }

  .EqEditor-band {
    width: 104px;
    display: flex;
    flex-direction: column;
    align-items: center;
  }

  .EqEditor-band :global(.Led) {
    padding-top: 0;
    padding-bottom: 6px;
  }

  .EqEditor-freq {
    padding-bottom: 6px;
    font-size: 11px;
    color: #9fb0bf;
    display: flex;
    align-items: center;
    gap: 4px;
    /* the mark's space on the left too, so the text stays centered */
    padding-left: 12px;
  }

  .EqEditor-freq.changed {
    color: #ffc46b;
  }

  /* in the title bar of the graph box, right */
  .EqEditor-changed {
    position: absolute;
    top: 11px;
    right: 24px;
    display: flex;
    align-items: center;
    gap: 5px;
    padding: 1px 8px;
    border-radius: 9px;
    background: #313f4a;
    color: #ffc46b;
    font-size: 11px;
    font-weight: bold;
    text-transform: uppercase;
  }

  /* band and output (half height) above the eq box, like the mode / balance column */
  .EqEditor-right {
    display: flex;
    flex-direction: column;
    gap: 20px;
    margin: 10px;
  }

  .EqEditor-knobs {
    display: flex;
    justify-content: space-around;
    width: 100%;
    /* room for the top scale labels below the title bar */
    padding: 8px 20px 0 20px;
    box-sizing: border-box;
  }

  /* reset / band on and eq on: the bottom row of the half height boxes */
  .EqEditor-bottom {
    margin-top: auto;
    padding-bottom: 36px;
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 50px;
    width: 100%;
  }

  .EqEditor-bottom :global(.LedSwitch-enable-box) {
    padding-right: 0;
  }

  .EqEditor-reset {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  /* no profile to go back to */
  .EqEditor-reset.disabled {
    opacity: 0.45;
  }

  .EqEditor-reset button:disabled {
    cursor: default;
  }

  /* below the title bar: the list takes the width that store and delete leave */
  .EqEditor-profiles {
    position: absolute;
    left: 20px;
    right: 34px;
    top: 32px;
    bottom: 20px;
    display: flex;
    gap: 24px;
  }

  .EqEditor-profiles :global(.EqProfileList) {
    flex: 1;
    min-width: 0;
  }

  /* store and delete on one row at the top right, done below them (right aligned with delete) */
  .EqEditor-profileactions {
    flex: none;
    align-self: flex-start;
    padding-top: 10px;
    display: flex;
    gap: 20px;
    color: white;
    font-size: small;
    font-weight: bold;
    text-transform: uppercase;
  }

  .EqEditor-action {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
  }

  .EqEditor-eqbox {
    position: relative;
  }

  /* done: red like store, at the bottom right of the eq box */
  /* under store (right of delete: 34 + 90 + 20 px), the button at the height of done */
  .EqEditor-autoeq {
    position: absolute;
    right: 144px;
    bottom: 15px;
    color: white;
    font-size: small;
    font-weight: bold;
    text-transform: uppercase;
  }

  .EqEditor-done {
    position: absolute;
    right: 34px;
    bottom: 15px;
    color: white;
    font-size: small;
    font-weight: bold;
    text-transform: uppercase;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
  }
</style>
