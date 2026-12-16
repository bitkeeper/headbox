# Parametric EQ (PEQ) – plan

Add a 10 band parametric EQ with an overall gain (preamp) to `config/headbox.yml`, to correct the
frequency response of the headphone with an [AutoEq](https://github.com/jaakkopasanen/AutoEq)
profile. A new EQ view (before the preset view) has an on button that switches it on and off.

Prefix of all CamillaDSP parts: `PEQ`, like `XF` is the crossfeed and `BRR` the room.

## Phases

1. **Working configuration** (done) – one fixed AutoEq profile (rtings HD 800 S) in
   `headbox.yml`, switched with the EQ on button. Goal: listen and decide whether it works.
2. **Editor** (built, to test on the Pi) – frequency, Q, gain and enable per band and the preamp, edited in a full screen
   editor opened from the EQ view (see [paramtetriceq.md](paramtetriceq.md)).
3. **Profiles** (built, to test on the Pi) – a library of named EQ settings in `data/peq.yml`, managed from the
   editor. A profile is loaded into the working EQ
   and stored from it; the preset keeps its own band values and refers to the profile it is based
   on. The editor shows which bands differ from that profile.
4. **AutoEq import** (built, to test on the Pi) – search the AutoEq results and import the parametric EQ of a
   headphone as a new profile, downloaded when needed: 4a an import function and script, 4b the
   search in the editor; 4c upload a ParametricEQ file made in autoeq.app from a pc.
5. **Graphic EQ mode** (built, to test on the Pi) – a simpler way to edit the same 10 bands: fixed frequencies and Q,
   10 sliders and an automatic preamp. The mode is stored in the preset and the profile.

## Source: `config/ae_rtings_hd800s.yml`

AutoEq export, rtings (Bruel & Kjaer 5128) measurement of the Sennheiser HD 800 S.

| Part | Content | Used |
|---|---|---|
| `Preamp_1` | Gain -6.3 dB | yes, as `PEQ_Gain` |
| `Filter_1` … `Filter_10` | Biquad, 1 Lowshelf, 8 Peaking, 1 Highshelf | yes, as `PEQ_1` … `PEQ_10` |
| `devices` | Alsa hw:0, 48 kHz, resampler | no, `headbox.yml` keeps its own devices |

The AutoEq file numbers the bands in its own order (the highshelf is `Filter_6`). In `headbox.yml`
the bands are ordered by frequency, lowshelf first and highshelf last, so band 1 and band 10 are
always the shelves (requirement of `paramtetriceq.md`):

| Band | Filter | Type | Fc (Hz) | Q | Gain (dB) | AutoEq |
|---|---|---|---|---|---|---|
| 1 | `PEQ_1` | Lowshelf | 105 | 0.70 | 6.4 | Filter_1 |
| 2 | `PEQ_2` | Peaking | 54 | 3.82 | 0.7 | Filter_9 |
| 3 | `PEQ_3` | Peaking | 71 | 3.10 | -0.4 | Filter_10 |
| 4 | `PEQ_4` | Peaking | 158 | 0.60 | -1.9 | Filter_3 |
| 5 | `PEQ_5` | Peaking | 2021 | 0.76 | 1.9 | Filter_2 |
| 6 | `PEQ_6` | Peaking | 3899 | 6.00 | -1.5 | Filter_8 |
| 7 | `PEQ_7` | Peaking | 4692 | 5.99 | 1.7 | Filter_7 |
| 8 | `PEQ_8` | Peaking | 6326 | 5.14 | -4.2 | Filter_4 |
| 9 | `PEQ_9` | Peaking | 9212 | 2.87 | -2.8 | Filter_5 |
| 10 | `PEQ_10` | Highshelf | 10000 | 0.70 | 1.9 | Filter_6 |

Overall gain `PEQ_Gain`: -6.3 dB (the AutoEq text says -6.4 dB, the yml export -6.3 dB; the yml
value is used).

## Findings / decisions

- **Position in the pipeline.** The PEQ corrects the headphone, so it comes after everything that
  shapes the signal (crossfeed, room) and before the balance: the last step before the output.
  The room source (`ir_hpcf`) had a headphone correction at the same place, which was excluded in
  the BRIR plan; the PEQ takes over that role.
- **Overall gain.** The preamp is part of the PEQ: when the EQ is switched off the -6.3 dB goes
  too, otherwise switching the EQ off would only make it quieter. The level jump when switching is
  expected (the preamp prevents clipping from the +6.4 dB lowshelf).
- **One step, both channels.** One filter step `peq` with `channels: null` and the names
  `PEQ_Gain`, `PEQ_1` … `PEQ_10`. At that point the pipeline has 2 channels again (after
  `brr_out` / `xf_out`).
- **Switching.** On/off is the `bypassed` flag of the `peq` step. The generic branch of
  `_set_pipeline_status` (jsonpath on the description) already does this, no special case needed
  like for MS, crossfeed and room.
- **Sample rate.** Biquads are calculated by CamillaDSP for the running rate (44100 Hz), the
  48 kHz of the AutoEq file doesn't matter.
- **Preset setting.** `peq_enabled` is part of the preset (stored, restored, makes the preset
  dirty), like the other on buttons.
- **CPU.** 11 biquads on 2 channels, negligible next to the room convolutions.

## Phase 1: working configuration

### `config/headbox.yml`

Filters `PEQ_Gain` (Gain, dB, -6.3) and `PEQ_1` … `PEQ_10` (Biquad, values from the table above).

Pipeline, after `brr_out` and before the balance:

| Step (description) | Type | Channels | Names | EQ on | EQ off |
|---|---|---|---|---|---|
| `peq` | Filter | null (all) | `PEQ_Gain`, `PEQ_1` … `PEQ_10` | active | bypassed |

`headbox.yml` is stored in the off state (`peq` bypassed); the backend switches it on. The
description in the yml header gets a `* parametric EQ` line.

### Backend (`headbox`)

- `configuration.py`: `HeadBoxPreset.peq_enabled: bool = False`. Old state files without the key
  get the default (`_from_dict`).
- `cdsp.py`: `CDSPPipeline.PEQ = "peq"`; `_apply_preset` also sets `CDSPPipeline.PEQ` with
  `preset.peq_enabled`.
- `eventhandlers.py`: socket.io event `peq_enabled` (like `gain_enabled`): store in the preset,
  `preset_changed('peq_enabled')`, `set_pipeline_status(CDSPPipeline.PEQ, …)`. On connect it is
  sent with the rest of the preset (`resend_config`).
- Optional: warn when the active config has no `peq` step (an older `headbox.yml`), the jsonpath
  update otherwise does nothing silently.

### UI (`headboxui`, Svelte)

- `src/lib/backend/state.svelte.ts`: `peq_enabled: boolean` in `HeadboxState` and `defaults`
  (`false`). The socket binds every state key, so no change in `socket.ts`.
- `src/lib/backend/emit.ts`: `setPeqEnable(value)` → `send('peq_enabled', value)`.
- New view `src/views/Eq.svelte`: `Box` with title `eq`, the `on` `LedSwitch` at the bottom on the
  same height as the other views (same spacer approach as `Gain.svelte`). Space above it stays
  empty for now (later: profile name / band display).
- `src/App.svelte`: `<Eq />` directly before `<Preset />`, in place of the `Headphone` view:
  `<Headphone />` is commented out (like `<!-- <Target /> -->`), the import stays. This keeps the
  number of columns the same, so the row still fits the 1920 x 550 display.

The React app (`headboxui.react`) is not changed; the backend serves the Svelte build.

## Phase 2: editor

Design preview: https://claude.ai/artifact/9YFE57FJpMDCQxFoijBbVn (board "A · Band editor" for the
editor, "EQ view in the main row" for the EQ view).

### EQ view (main row)

The EQ view gets more than the on button:

| Part | Content |
|---|---|
| display | small black display with the total EQ curve (20 Hz – 20 kHz, ±12 dB) |
| text | profile name (`HD 800 S`, `rtings · 10 bands`) and the preamp (`Preamp -6.3 dB`) |
| `edit` button | black button, opens the editor |
| `on` switch | as in phase 1 (`peq_enabled`), bottom aligned with the other views |

### Editor

Full screen (1920 x 550) on top of the main row, in the same style (red panel, boxes with a light
legend, Nord buttons and LEDs, the dB knobs). Three boxes:

| Box | Width | Content |
|---|---|---|
| `EQ · <profile>` | 1150 px | response graph and band selection |
| `Band <n> · <type>` | 500 px | the knobs of the selected band, reset and band on |
| `Output` | 200 px | preamp knob and EQ on (kept simple) |

**Response graph** (black display, 1120 x 330):
- frequency axis 20 Hz – 20 kHz logarithmic, labels 20, 50, 100 … 20k; level axis ±15 dB, labels
  every 6 dB, 0 dB line brighter.
- white line: the total response of all enabled bands (without the preamp). When the EQ is off it
  stays visible as a grey dashed line, so a setting can be prepared with the EQ off (the small
  curve in the EQ view is flat when the EQ is off: what is heard).
- the selected band's own response shaded red.
- a numbered dot per band at (frequency, gain); tapping a dot selects the band. The selected dot
  is red, a disabled band has a dashed dot.

**Band selection** (below the graph): 10 buttons like the preset buttons, with the number and type
(`LS`, `PK`, `HS`) above and the frequency below. The LED shows the band is enabled, the selected
band has the light (grey) button.

**Band box:**
- three knobs (no − / + buttons below them), the existing knob with the look of the preview (see
  UI below):

  | Knob | Range | Scale | Shown as |
  |---|---|---|---|
  | Freq | 20 – 20000 Hz | logarithmic | `105`, `2021`, `10.0k` (whole Hz below 10 kHz) |
  | Q | 0.1 – 10 | logarithmic | `0.70` |
  | Gain | -12 – +12 dB | linear | `+6.4` |

- `reset`: back to the values of the profile (the phase 1 values of `headbox.yml`).
- `band on`: enables / disables the band.
- The type is fixed per band: band 1 lowshelf, bands 2–9 peaking, band 10 highshelf.

**Output box:** preamp knob (-12 – 0 dB) and the `EQ on` switch (the same `peq_enabled` as the EQ
view), nothing else.

**Entering a value exactly** (freq, Q, gain and preamp): long press on the knob (touch) or double
click (mouse) opens an input bar at the top, over the graph, so the on screen keyboard of the
browser (Qt virtual keyboard) doesn't cover it and the knobs stay visible.
- Long press: a touch only starts turning once the finger moved 8 px, so holding still never
  changes the value; after 500 ms the knob lights up, releasing opens the input bar. A short tap
  does nothing. The browser's own long press reaction (context menu) is blocked on the knob.
- Built in the shared `Knob.svelte` as the option `onedit`; without it a knob behaves as before
  (the main row is unchanged).
- The input bar (`EqValueEntry.svelte`): a number input (`type="number"`, `inputmode="decimal"`,
  for the number layout of the keyboard), the range, `ok` and `cancel`. `Enter` or `ok` applies
  (clamped and rounded like the backend), `Escape`, `cancel` or leaving the field cancels.
- Double tap on touch is kept free, e.g. for a later "reset to default".
- To check on the Pi: the Qt keyboard opens with its number layout.

**Open / close:** the `edit` button of the EQ view opens it; the open state is local to the ui
(each client its own), not a backend setting.

**Layout of the right side** (preview "Alt 4"): the band box and the output box are half height
(like mode / balance in the main row), with 100 px knobs (main row size). `reset` and `on` are on
one row below the band knobs, `on` below the preamp. Below both boxes an `eq` box of the same
width with a red `done` (like `store`) at the bottom right, at the height of the bottom buttons of
the main row; `done` closes the editor. The rest of that box is free (e.g. profile selection in
phase 3).

### Decisions

- **Band values are part of the preset.** With several headphones the correction must change with
  the preset: band values, preamp and `peq_enabled` are in `HeadBoxPreset`. Changing a band makes
  the preset dirty and is kept with `store`, like every other preset setting. Drawback: presets
  for the same headphone each have their own copy of the bands. Phase 3 keeps this (a preset is a
  snapshot) and adds profiles as a library to load from and store to.
- **Disabled band = 0 dB gain.** A peaking or shelf filter with 0 dB gain is flat, so a disabled
  band only changes its gain in the config; the pipeline (names of the `peq` step) stays the same.
- **Config updates, throttled.** Band values and the preamp are filter parameters, every change is
  a config update (all 4 aux faders are in use, so no fader for the preamp). While a knob turns the
  updates are throttled like the balance (`PEQ_UPDATE_INTERVAL_S` 0.1 s, latest value wins).
- **The graph is calculated in the ui** with the biquad formulas CamillaDSP uses (Audio EQ
  Cookbook, at 44100 Hz), so it follows the knob without a round trip.
- **Defaults** are the phase 1 profile (HD 800 S); `reset` and a state file without PEQ values use
  them. The backend sends them to the ui (read-only), so the ui has no copy of its own.

### Backend (`headbox`)

- `peq.py` (new): `PeqBand` (`freq`, `q`, `gain`, `enabled`; frozen, presets share the list after
  `replace()`), the profile defaults (types, values, preamp; later replaced by `peq.yml` in phase
  3) and the validation: values clamped and rounded (freq 1 Hz, Q 0.01, gain and preamp 0.1 dB).
- `configuration.py`: `HeadBoxPreset.peq_bands: list[PeqBand]` (10) and
  `HeadBoxPreset.peq_gain: float`, defaults from the profile. `load_state` checks them for the
  current preset and the stored presets (10 bands, numbers in range); missing (presets stored
  before phase 2) or invalid → defaults, invalid with a warning.
- `cdsp.py`: `set_peq(bands, gain)` sets `filters.PEQ_<n>.parameters.freq/q/gain` (gain 0 when
  disabled) and `filters.PEQ_Gain.parameters.gain` with one config update; also in
  `_apply_preset`, in the same config update as the rest of the preset (switching presets switches
  the correction). Warn when a `PEQ_<n>` filter is missing.
- `eventhandlers.py`:
  - `peq_bands` (ui → backend: the whole list of 10): validate (types, ranges, clamp), store in
    `hbPreset`, `preset_changed('peq_bands')` (marks the preset dirty), throttled `set_peq`.
  - `peq_gain`: same for the preamp.
  - on connect: `peq_bands` and `peq_gain` are sent with the preset (`resend_config`), plus
    read-only `peq_profile` (name, band types, default values, default preamp).
  - `is_preset_dirty` compares the bands too (dataclass equality, `PeqBand` is a dataclass).

### UI (`headboxui`, Svelte)

- `src/lib/backend/state.svelte.ts`: `peq_bands` and `peq_gain` state keys; `peq_profile` as a
  read-only info event (like `cdsp_status`).
- `src/lib/backend/emit.ts`: `setPeqBands(bands)`, `setPeqGain(value)`.
- `src/lib/peq.ts`: biquad coefficients and magnitude response (lowshelf, peaking, highshelf),
  response curve as an svg path; with unit tests.
- knobs: the existing knob (`src/lib/knob/Knob.svelte`) for the interaction (relative dragging,
  precise mode, arrow keys after a drag), with the editor look of the preview:
  - `skinEq.ts`, a new skin next to `skinS10.ts`: dark round knob with a white pointer line, the
    value as text in the middle (skin label);
  - `KnobRing.svelte`: a ring around the knob showing the value as a light arc over a dark 270°
    track;
  - `KnobLog.svelte`: wrapper for frequency and Q that maps the value logarithmically onto the
    knob steps (like `KnobDb` maps dB), with the display format of the table above;
  - gain and preamp: `KnobDb` with the new skin and ring (the 0 dB tick and detent are useful for
    a band gain; its dB mapping is linear in dB);
  - `src/components/EqKnob.svelte` puts knob, ring, min / max text and label together.

  The knobs of the main row keep their current look (`skinS10`); only the editor and its output
  box use the new skin.
- `src/components/EqGraph.svelte`: the response graph, full size in the editor, compact in the EQ
  view.
- `src/views/Eq.svelte`: display with the small curve, profile text, `edit` button.
- `src/views/EqEditor.svelte`: the editor (graph, band selection, band box, output box), shown on
  top of the main row by `App.svelte` while open.

### Test

1. `peq.ts`: a peaking band gives exactly its gain at its frequency; shelves reach their gain far
   from the frequency; 0 dB gain is flat.
2. Turning a knob: the graph follows directly, the config gets the value (throttled), no clicks or
   dropouts while turning (listen on the Pi).
3. Band on/off and reset; preamp knob; EQ on in the editor and in the EQ view stay the same.
4. Restart the backend: band values and preamp restored; old state file without PEQ values →
   defaults.
5. Two clients: a change in one shows in the other.
6. Presets: changing a band dims the preset LED (dirty), `store` keeps it; two presets with
   different bands switch the correction.

## Phase 3: profiles

Design preview: https://claude.ai/artifact/SQKWYMWYBkyyGMUjvadRDK (the editor board is interactive;
one board per state: changed, store armed, naming, invalid name, delete armed; the EQ view).

### Model

| | Holds | Role |
|---|---|---|
| working EQ | band values and preamp of the current preset (`hbPreset`) | what is heard and edited |
| preset | its own copy of bands and preamp, `peq_enabled` and the profile it is based on (`peq_profile`) | snapshot, restored as stored |
| profile | name, 10 bands and preamp | library: load into the working EQ, store from it |

- **Selecting a profile** copies its bands and preamp into the working EQ and makes it the
  preset's `peq_profile`. The preset becomes dirty (as with every change), `store` keeps it.
- **Selecting a preset** loads its own stored values, also when the profile it refers to changed
  since. Selecting the current preset again restores its stored values (already so in
  `preset_selection`).
- **Tapping the selected profile again** reloads its values: the "revert" of the working EQ, no
  separate button.
- **Storing a profile** changes only the profile. Presets based on it keep their values and then
  show the differences. The correction of a headphone is no longer in one place (the original
  phase 3 goal): an improved profile has to be loaded into each preset and stored. Accepted: a
  stored preset never changes by itself.
- **No dialogs**, like a real device: switching a preset or profile with changed values simply
  loads the new values; the dimmed preset LED and the difference marks were the warning. Storing
  and deleting are two-step (arm, then pick the target), names are entered in the input bar of the
  editor.

### Profile file: `data/peq.yml`

All profiles are in one file, `data/peq.yml`, next to `state.yml`: runtime data, not committed
(a store on the Pi never conflicts with a `git pull`). All profiles are equal: an AutoEq import is
added by hand like any other profile, and every profile can be loaded, stored into, renamed and
deleted from the ui. `source` is only an informative text.

```yaml
# Parametric EQ profiles (PEQ_PLAN.md phase 3), written by the headbox backend.
# Bands ordered by frequency: band 1 lowshelf, bands 2..9 peaking, band 10 highshelf.
# Can be edited by hand while the backend is stopped; comments are not kept.
- id: hd800s-rtings
  name: HD 800 S
  source: rtings
  gain: -6.3
  bands:
    - { freq: 105, q: 0.7, gain: 6.4 }
    - { freq: 54, q: 3.82, gain: 0.7 }
    # ... 10 bands, enabled optional (default true)
```

- **Load and write.** The backend reads the file at start and writes it (atomically, fixed header
  comment) after every store, rename and delete, like `state.yml`. A change by hand applies after
  a restart.
- **First start.** When `data/peq.yml` doesn't exist, the backend creates it with the phase 1
  profile (HD 800 S, rtings, id `hd800s-rtings`; the values stay in `peq.py` for this).
- **Ids.** A preset refers to a profile by id, so renaming is safe. An entry added by hand without
  an `id` gets one from the backend (`p<n>`, one higher than the highest in use) and the file is
  written. Deleting clears all references first, so a reused id never points at the wrong profile.
- **Validation.** Each entry with `parse_bands` / `parse_gain`; invalid entries are skipped with a
  warning (and dropped at the next write; the warning says so).
- **Limits.** At most 20 profiles. A name is trimmed, 1 – 20 characters (check on the display that
  20 fit in the list) and unique.

### In memory and to the ui

The ui only needs the names for the list and the values of one profile for the comparison:

| Event (backend → ui, info) | Content | Sent |
|---|---|---|
| `peq_profiles` | the band types and per profile `id`, `name`, `source` (no values) | on connect, after store / rename / delete |
| `peq_profile_ref` | the profile of the preset's `peq_profile` with its values, or `null` | on connect, when `peq_profile` changes, when that profile is stored, renamed or deleted |

The backend keeps the file contents in memory (small); loading a profile copies its values from
there. `peq_profile_ref` replaces the read-only `peq_profile` info of phase 2 (name, types,
defaults for `reset`).

### Difference with the profile (editor only)

The working EQ is compared with `peq_profile_ref`, per value after the rounding of the backend
(freq 1 Hz, Q 0.01, gain and preamp 0.1 dB), so a knob turned back shows as equal again. A band
differs when freq, Q, gain or enabled differ.

The marks are only in the editor; the main row stays as it is (the preset dirty LED keeps its
meaning: changed against the stored preset).

| Where in the editor | Shown |
|---|---|
| title of the graph box | `eq · <profile>` with an amber LED when anything differs |
| band buttons | the frequency below the band amber with an amber mark when the band differs |
| graph | the profile's curve as a faint line behind the working curve |
| output box | the preamp label marked when the preamp differs |
| profile list | the amber LED on the referenced profile's row |

`reset` (band box) sets the selected band to the profile's value, so it only changes a marked
band. Without a profile (`peq_profile` is `null`, see below) there are no marks and `reset` is
disabled.

### Editor: the `eq` box

The free `eq` box below the band and output boxes (phase 2) gets the profile list and is renamed
to `profiles`:

- **Profile list**: a black display with one row per profile (name and source; a `new` row while
  storing); the referenced profile is lit. Tap selects. Scrolls by swiping when the rows don't fit.
- **Buttons** in the bottom row, at the height of the main row's bottom buttons: `store` (red,
  like the preset `store`), `delete` (black) and `done` (red, phase 2).

Actions:

| Action | Steps | Result |
|---|---|---|
| load | tap a profile | values into the working EQ, preset dirty |
| store | `store` (all rows and `new` light up) → tap the target | target overwritten with the working EQ; `new` creates a profile |
| cancel store / delete | press `store` / `delete` again | back to normal |
| name a new profile | after storing into `new`, the input bar opens with the automatic name selected | `ok` renames, `cancel` keeps the automatic name (already stored) |
| rename | long press (touch) / double click (mouse) on a profile | input bar with the name selected |
| delete | `delete` (all rows light up) → tap the profile | profile removed |

This is the preset store pattern (`preset_store`: arm, then the slot is the target), no timeout.
After storing, the target becomes the preset's `peq_profile`, so the difference marks are gone.
A new profile gets the name of the profile it is based on with a number, `HD 800 S (2)`, or
`EQ (n)` without one.

**Input bar, text mode** (`EqValueEntry`): a text field (`type="text"`) instead of the number
field, the current name selected. `ok` / `Enter` applies, `cancel` / `Escape` / leaving the field
cancels. An invalid name (empty, too long, already used) is not clamped like a number: `ok` is
disabled and the bar shows a short red hint (`empty`, `name exists`).

### EQ view (main row)

The profile name and source of `peq_profile_ref` (`custom` without one), the small curve and
`edit` as in phase 2. No difference marks and no selection in the main row: profiles are chosen in
the editor.

### Deleted or unknown profile

- Deleting a profile sets `peq_profile` to `null` in the current preset and in the stored presets
  that refer to it; their band values stay. They show `custom`, without marks.
- A `peq_profile` in the state file that doesn't exist (any more) → `null`, with a warning.
- Deleting the last profile is allowed; the list then only has `new` while storing.

### Migration

Presets keep their phase 2 band values. `peq_profile` is new; its default is `hd800s-rtings`, so
presets stored before phase 3 refer to the profile they came from and the difference marks work
directly. The first start creates `data/peq.yml` (see above).

### Backend (`headbox`)

- `peq.py`: `PeqProfile` (`id`, `name`, `source`, `bands`, `gain`), the phase 1 profile as the
  seed of a new file, `load_profiles()` / `write_profiles()` for `data/peq.yml` (validation, ids,
  atomic write), `check_name(name, profiles, own_id)` (trim, length, unique), `next_profile_id()`
  and the automatic name.
- `configuration.py`:
  - `HeadBoxPreset.peq_profile: str | None = 'hd800s-rtings'` (the preset's "based on").
  - `HeadBoxConfig.peq_profile_store: bool` and `peq_profile_delete: bool`, the armed states,
    reset on load like `preset_store`, mutually exclusive.
- `eventhandlers.py`:
  - at start: load the profiles; check `peq_profile` of the current and stored presets against the
    known ids.
  - `peq_profile` (ui → backend: an id or `'new'`), like `preset_selection`:
    - delete armed: remove the profile, clear references, disarm, write `peq.yml`;
    - store armed: overwrite the profile or create a new one (`'new'`) from `hbPreset`, set
      `hbPreset.peq_profile`, disarm, write `peq.yml`; send `peq_profile_created` (id) to the
      sender only when new, so only that client opens the input bar;
    - otherwise: copy bands and gain into `hbPreset`, set `peq_profile`, `preset_changed` for
      `peq_bands`, `peq_gain` and `peq_profile`, apply with `set_peq` right away (no throttle).
  - `peq_profile_store`, `peq_profile_delete`: arm / disarm (arming one disarms the other).
  - `peq_profile_rename` (`{id, name}`): `check_name`; invalid → warning, ignored (the ui checks
    first); write `peq.yml`.
  - send `peq_profiles` and `peq_profile_ref` as in the table above.

### UI (`headboxui`, Svelte)

- `state.svelte.ts`: `peq_profile` (string or null), `peq_profile_store`, `peq_profile_delete` in
  `HeadboxState`; `peq.profiles` (from `peq_profiles`) and `peq.ref` (from `peq_profile_ref`)
  replace `peq.profile`; the band types come with `peq_profiles`.
- `emit.ts`: `setPeqProfile(id | 'new')`, `setPeqProfileStore(value)`,
  `setPeqProfileDelete(value)`, `renamePeqProfile(id, name)`.
- `src/lib/peq.ts`: `profileDiff(bands, gain, ref)` → per band changed, preamp changed, any
  changed (compares rounded values); with unit tests.
- `EqGraph.svelte`: optional reference curve, drawn faint behind the working curve (editor only).
- `EqValueEntry.svelte`: text mode (label, value, `validate(name)` → hint or ok, `apply`).
- `src/components/EqProfileList.svelte` (new): the list display with the store / delete modes,
  long press for rename (same long press handling as the knob).
- `EqEditor.svelte`: the `eq` box with list, `store`, `delete`, `done`; marks in the title, on the
  band buttons and the preamp; `reset` from `peq.ref`; opens the input bar on
  `peq_profile_created`.
- `Eq.svelte`: profile name / `custom` from `peq.ref`, no marks.

### Test

1. `profileDiff`: equal after rounding, one changed band marked, enabled counts, preamp separate.
2. Select a profile: values and graph change, preset LED dims, no marks; turn a knob: the band
   gets its mark, the faint curve shows the difference; tap the profile again: back, marks gone.
   The main row shows no marks.
3. Store into an existing profile and into `new`: the input bar opens only on that client,
   `cancel` keeps `HD 800 S (2)`; marks gone; `data/peq.yml` written.
4. Rename: empty, too long and an existing name keep `ok` disabled; a preset referring to the
   profile shows the new name.
5. Delete: presets that referred to it show `custom`, values unchanged.
6. Two presets based on one profile: store the profile changed, the other preset shows marks after
   selecting it, its sound unchanged.
7. Restart: profiles, references and the working EQ restored; state file from phase 2 → presets
   based on `hd800s-rtings`; no `data/peq.yml` → created with HD 800 S; an entry without `id`
   gets one.
8. Qt keyboard on the Pi: letter layout for the name, number layout for values; the bar stays
   visible.

## Phase 4: AutoEq import

Search the [AutoEq](https://github.com/jaakkopasanen/AutoEq) results on the display and import the
parametric EQ of a headphone as a new profile. Nothing of AutoEq is bundled: the backend downloads
the list of recommended results and the one file it needs, when needed.

### Why the result files, not the `autoeq` package

The `ParametricEQ.txt` of every AutoEq result has the same shape as the headbox bands: one low
shelf (LSC, 105 Hz, Q 0.7), one high shelf (HSC, about 10 kHz) and 8 peaking filters (PK), plus a
preamp. The Rtings result of the HD 800 S has exactly the phase 1 values. Importing is parsing,
no calculation.

| | Download the result file (chosen) | Python package `autoeq` |
|---|---|---|
| On the Pi | one HTTP fetch of a few hundred bytes | numpy, scipy, matplotlib, Pillow, soundfile |
| Dependencies | none new (aiohttp is there) | pinned to old versions (`scipy~=1.10`, `numpy~=1.24`) that don't install on Python 3.13 |
| Speed | instant | an optimisation per headphone, seconds to minutes on a Pi |
| Target | the AutoEq default per source (Harman over-ear / in-ear) | free choice, bass and tilt adjustments |

The package is only worth it for an own target. That is not part of this phase; if it comes, it
runs on a desktop (or through the autoeq.app API, a third-party service without guarantees) and
its result is imported like any other file.

### AutoEq results

| File (in `results/`) | Size | Content | Use |
|---|---|---|---|
| `README.md` | 490 kB | recommended list: per model the most accurate measurement, ~6000 models | the search |
| `<path>/<model> ParametricEQ.txt` | < 1 kB | `Preamp: -6.3 dB`, `Filter 1: ON LSC Fc 105 Hz Gain 6.4 dB Q 0.70`, … | the import |

`INDEX.md` (860 kB, every source per model) is not used, see the open points.

A line of the recommended list:
`- [Sennheiser HD 800 S](./oratory1990/over-ear/Sennheiser%20HD%20800%20S)`

| Part | From | Example |
|---|---|---|
| model | the link text | `Sennheiser HD 800 S` |
| source | first part of the path | `oratory1990` |
| rig and type | second part of the path | `over-ear`, `Bruel & Kjaer 5128 over-ear`, `711 in-ear` |
| file to import | the path (url decoded) + `/<model> ParametricEQ.txt` | |

The other lines of the file (title, text, headings) don't have this shape and are skipped.

### Decisions

- **The backend downloads, the ui asks.** The ui sends a search text and a choice; the backend
  fetches, converts and writes `peq.yml`. One place for "no internet", and the boundary stays.
- **Source of the files:** `HEADBOX_AUTOEQ_URL`, default
  `https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results`. The deployed Pi uses
  the default; AutoEq is not on its disk. A local directory is accepted too, only for development
  (e.g. the clone `C:\data\work\AutoEq\results` on a pc without internet). One setting, so a
  change in AutoEq's layout or pinning a commit is one change.
- **Internet on the Pi:** needed for the first search (the list) and for every import (the
  `ParametricEQ.txt` files are not cached). With a cached list the search works offline, the
  import doesn't. HTTPS uses the system's certificates with the default verification (never
  switched off); a wrong clock (a Pi has no battery clock, before its time sync) makes it fail
  with "certificate not accepted: check the date and time of the Pi". No network, DNS or a proxy
  shows up as the 10 s timeout. The rate limit of raw.githubusercontent.com is no issue at a few
  fetches per import.
- **`master`, not a pinned commit:** new headphones come with a refresh. The cached list can be
  older than `master`: a result renamed or removed since gives a 404 on import, shown as "not
  found, refresh the list". Pinning a commit (list and files always match, no new headphones)
  stays possible through `HEADBOX_AUTOEQ_URL`.
- **A Pi without internet:** run the script (4a) on a pc, against GitHub or a clone, and copy the
  entry it writes to `data/peq.yml` on the Pi while the backend is stopped.
- **Only the recommended list:** one result per model, so one tap on a result imports it.
- **Cache:** `data/autoeq/README.md`, stored as downloaded (atomic write), at the first search,
  then used offline. Its file date is the date of the list, shown in the search. Refreshed by
  hand (a `refresh` row in the search results), no automatic refresh. No converted copy (json,
  database): the original is enough to search and shows what the backend saw.
- **No list in memory:** the list is only needed while searching in the editor, and the Pi is an
  embedded device. Every search reads the cached file line by line and only takes apart the lines
  that match; nothing stays in memory between searches, nothing has to be loaded, released or
  timed out.
  - Kept in memory the list would be about 2.5 – 3.5 MB (~6000 entries of ~400 bytes: name,
    normalised name, path, the object), about 5 % of the backend; Python doesn't reliably give
    that back to the system after releasing it.
  - A search reads 490 kB of text, after the first time from the Linux page cache, not the SD
    card: a few tens of milliseconds on the Pi, behind the 300 ms typing pause. Memory during a
    search: a line and at most 50 results.
  - Fallback when it turns out slow: the parsed list in memory, released 5 minutes after the
    last search.
- **Search rules:**
  - compared normalised: case, spaces and punctuation ignored (`hd800s`, `HD 800 S` and
    `hd-800-s` find `Sennheiser HD 800 S`);
  - every word of the search text must match (`senn 800` finds HD 800 and HD 800 S, not the
    Momentum);
  - order: first how well the whole search text matches: the model itself, with or without the
    brand (`hd800s` → "Sennheiser HD 800 S"), then in one piece on word boundaries, then in one
    piece anywhere ("HD 800 **(s**ample 1)"), then only word by word; then words matching at the
    start of a word (`800`: "HD **800**" before "HD 6**800**"); then the shortest name, then
    alphabetical; at most 50 results;
  - from 2 characters.
- **Conversion:** LSC → band 1, HSC → band 10, the PK filters sorted by frequency → bands 2 – 9,
  `Preamp` → preamp, all enabled. Not exactly 1 LSC, 1 HSC and 8 PK → refused with a message, no
  guessing (phase 4c relaxes this to at most 1 + 1 + 8, missing filters disabled). Values outside the headbox ranges (AutoEq allows ±20 dB) are clamped like any value
  (`parse_band`) with a warning in the message: a clamped boost makes the preamp too small.
- **The import is a new profile,** like storing into `new`: name = the model name, source = the
  measurement source (`Rtings`, `oratory1990`). It doesn't change the EQ; load it to hear it. The
  name bar opens directly (the phase 3 naming after a new store), because model names are often
  longer than 20 characters: the proposal is the name without the brand, shortened to 20
  (`Sennheiser HD 800 S` → `HD 800 S`), a number added when it exists.
- **Credits:** AutoEq (MIT) in the README; the measurement source is in `source` of the profile.

### Phase 4a: import function and script

Usable before the ui exists, and replaces adding a profile to `peq.yml` by hand.

- `backend/headbox/autoeq.py` (new):
  - `parse_line(line)` → entry (`model`, `path`, `source`, `rig`) or None for other lines;
  - `search(file, text)` → the matches by the search rules, reading the file line by line;
  - `download_list()` → `data/autoeq/README.md` (atomic) and its date;
  - `parse_parametric_eq(text)` → bands and preamp in headbox order, or the reason it is refused;
    clamped values give warnings;
  - `fetch(path)` → text, from `HEADBOX_AUTOEQ_URL` (aiohttp, 10 s timeout) or the local
    directory;
  - `profile_name(model, profiles)` → the proposed name (brand off, 20 characters, `auto_name`
    when it exists).
- `backend/tools/autoeq_import.py`: `autoeq_import.py "HD 800 S" [--from <dir or url>]`
  lists the matches or, with one match, adds the profile to `data/peq.yml`. Only while the
  backend is stopped (the backend writes `peq.yml` from memory). Without `--from` it uses the
  same source as the backend (`HEADBOX_AUTOEQ_URL` or its default), so it works on the Pi as is;
  `--from` is for a pc with a clone.
- Test data in the repository (`backend/tests/autoeq/`, a few kB): some real lines of
  `README.md` (one and two part rigs, url encoded paths, other lines) and the `ParametricEQ.txt`
  of the Rtings and oratory1990 HD 800 S, plus a broken one (9 PK). The tests use only these, not
  the clone or the internet; `pytest`, the first automated tests of the backend.
- Measured on the Pi: time per search and peak memory during a search (`tracemalloc`), with the
  whole list; the numbers go into this plan. On the development pc (6033 lines): 7 – 8 ms per
  search, peak 50 – 145 kB (most for 50 results); on the Pi still to measure (expected a few
  tens of ms).
- Found while building: all 6033 recommended results have exactly 1 LSC, 1 HSC and 8 PK and a
  preamp in range, but 476 (8 %) have a filter beyond ±12 dB (up to ±20; 744 filters), often a
  pair that partly cancels (Meze 99 Classics: -20 dB at 232 Hz, +15.7 dB at 320 Hz). Those are
  clamped with a warning as planned; see the open point "Gain range".

### Phase 4b: import from the editor

**Profiles box:** an `autoeq` button below `store`, on one row with `done` (two by two: `store`
`delete` / `autoeq` `done`). Black like `delete` (nothing changes until a result is chosen), label
and led above it like `store` and `delete`; the led is lit while searching.
- First built as an `autoeq` row at the end of the profile list (like `+ new` while storing),
  changed to the button: with more profiles than the ~5 rows the display shows, the row scrolled
  out of view; an action is a button, a row is a profile (`+ new` stays a row: it is a target to
  choose, not an action); the mode shows on the button like `store` and `delete`.
- One mode at a time: `autoeq` disarms `store` / `delete`, arming one of those ends the search.
- Pressing `autoeq` again ends the search, like `cancel` in the search bar.

**Search:**
- Pressing `autoeq` opens the input bar (search mode) with the last search; typing searches
  (from 2 characters, 300 ms after the last key) and the profile list shows the matches:
  model, source, rig. The status line shows the date of the cached list and `refresh`.
- Tap a match: it is imported, the bar switches to the name of the new profile (OK renames,
  CANCEL keeps the proposal).
- `cancel` (or Escape) or `autoeq` again returns to the profile list.
- Errors (no internet and no cached list, download failed, certificate not accepted: check the
  date and time, not found: refresh the list, file refused) are shown in the bar's hint, the
  profiles don't change.

**Events:**

| Event | Direction | Content |
|---|---|---|
| `peq_autoeq_search` | ui → backend | search text |
| `peq_autoeq_results` | backend → sender | `{query, list_date, results: [{path, model, source, rig}]}` |
| `peq_autoeq_import` | ui → backend | `path` of a result |
| `peq_autoeq_refresh` | ui → backend | download the list again, then `peq_autoeq_results` for the last search |
| `peq_autoeq_message` | backend → sender | an error, or after an import the values that were changed to fit (shown in the list's status line) |

An import adds the profile like `_store_peq_profile` with `'new'` (without changing the preset):
`peq_profiles` to all, `peq_profile_created` (id) to the sender, so the name bar opens on that
client only. Results go only to the client that searches.

**UI:**
- `EqValueEntry` text mode gets `oninput` (live search) and a search mode label (`search autoeq`).
- `EqProfileList` gets an `import` mode: the results instead of the profiles.
- `EqEditor.svelte`: the `autoeq` button (`toggleSearch`), the search state and the debounce.
- `state.svelte.ts`: `peq.autoeq` (results, list date, error, busy) from the info events.
- `emit.ts`: `searchAutoEq`, `importAutoEq`, `refreshAutoEq`.

### Phase 4c: upload a ParametricEQ file

[autoeq.app](https://autoeq.app/) makes a correction with an own target (bass, tilt, limits) and
exports it as a ParametricEQ file. Uploading that file from a pc gives own targets without the
`autoeq` package on the Pi, and a profile without internet on the Pi.

**File format:** the Equalizer APO parametric EQ format, the same as the `ParametricEQ.txt` of
the AutoEq results: a `Preamp: -6.3 dB` line and `Filter n: ON PK Fc 2021 Hz Gain 1.9 dB Q 0.76`
lines. Other formats (GraphicEQ, Wavelet, convolution) are refused.

**Settings in autoeq.app** (README): equalizer *Equalizer APO*, parametric EQ, the default 10
filters (1 low shelf 105 Hz, 8 peaking, 1 high shelf 10 kHz: exactly the headbox bands), maximum
gain 12 dB (then nothing is clamped).

**Browse button in the search bar, only with a mouse:**
- In search mode (after `autoeq`) the bar gets a `browse` button between the search field and
  `cancel`, label above it like `cancel`; the note below the label gets a second line `or browse
  an autoeq.app file`.
- Shown only when the main pointer is a mouse, `@media (pointer: fine)`: on a pc yes, on the touch
  screen of the Pi not (also not with a mouse plugged into the Pi: the main pointer stays the
  touch screen; `any-pointer` would show it and open a file dialog of the Pi's own disk).
- `browse` opens the file dialog of the browser, filtered to `.txt`. Dropping a file on the bar or
  on the profile list (while searching) does the same.
- After choosing a file the same as tapping a search result: the search stays until the profile
  exists, then the name bar opens; errors show in the status line, the search stays open.
- Not a long press on `autoeq`: hidden, long press already means "enter a value" (knob value,
  rename), and with a mouse it is a double click on a button.

**Relaxed filter check** (for uploads and downloads, `parse_parametric_eq`): at most 1 LSC, at
most 1 HSC and at most 8 PK, instead of exactly 1 + 1 + 8.
- LSC → band 1, HSC → band 10, the PK sorted by frequency → bands 2 – 9 from band 2 on.
- A missing shelf, or a band without a PK, is a disabled band (its values the phase 1 defaults,
  gain 0 dB: a disabled band is flat).
- Refused, with a message that names the settings to use: more than 1 LSC or HSC, more than 8 PK,
  other filter types (LP, HP, notch …), no preamp, no filter at all.
- The recommended AutoEq results are all 1 + 1 + 8, so the downloads don't change.

**Name and source:** the name proposal from the file name, with the rule of the search import
(`Sennheiser HD 800 S ParametricEQ.txt` → model `Sennheiser HD 800 S` → `HD 800 S`); source
`autoeq.app`. The name bar opens on the uploading client, the pc, where typing is easy.

**Safety:** the browser reads only a text file of at most 16 kB; the backend parses it like a
download and stores only the resulting profile, never the file. The same limit of 20 profiles
and the same messages.

**Event:** `peq_autoeq_upload` (ui → backend): `{file_name, text}`; answered like
`peq_autoeq_import` (`peq_profiles` to all, `peq_profile_created` to the sender,
`peq_autoeq_message` for errors and clamped values).

**Code:**
- `autoeq.py`: `parse_parametric_eq` with the relaxed check; `model_from_file_name(name)`.
- `eventhandlers.py`: `peq_autoeq_upload`, sharing the end of `peq_autoeq_import`.
- `EqValueEntry.svelte`: search mode gets an optional `onfile` → the `browse` button and a hidden
  `<input type="file" accept=".txt">`, shown with `(pointer: fine)`.
- `EqEditor.svelte`: reads the file (`File.text()`, size check), sends `uploadAutoEq`.
- `emit.ts` / `socket.ts`: `uploadAutoEq(fileName, text)`, the action event.

Built and checked on the development pc (headless Chrome against a sandbox backend with the clone
as source): with a mouse `browse` shows and a 9 filter file named
`Sennheiser HD 650 ParametricEQ.txt` became `HD 650` (source `autoeq.app`, band 10 disabled), the
name bar opened; with touch emulation (`pointer: coarse`) `browse` is hidden. While uploading the
status line says `busy …` (it said `searching …`, also used for search and import).

### Test

Tests 1 – 3 are automated (`pytest`, the test data of 4a, no clone, no internet); the others are
manual.

1. `parse_parametric_eq` with the Rtings HD 800 S file → exactly the phase 1 bands and preamp;
   the oratory1990 file → bands sorted by frequency; 9 PK or no HSC → refused; a gain of 15 dB →
   12 dB with a warning.
2. `parse_line`: lines with a one and a two part rig (`over-ear`, `Bruel & Kjaer 5128 over-ear`),
   url encoded paths (`&`, `(`, spaces), other lines of the file → None.
3. `search`: `hd800s`, `HD 800 S` and `hd-800-s` give the same results; `senn 800` needs both
   words; start of a word first; at most 50.
4. Script on the pc against the local clone (`--from C:\data\work\AutoEq\results`): adds
   `HD 800 S` with source `oratory1990`, a second import gets `(2)`. On the Pi without `--from`:
   the same from GitHub.
5. On the Pi: time per search and peak memory (see 4a).
6. Ui: `autoeq` (led on, an armed `store` / `delete` switches off), search `hd 800`, import; the
   name bar opens only on this client; `autoeq` again ends a search; the new profile loads
   and sounds like the AutoEq file.
7. No internet: with a cached list the search works and the import shows the error; without a
   cache the search shows the error.
8. A result path that doesn't exist (an edited cached list) → "not found, refresh the list".

Phase 4c (9 – 10 automated, test files in `backend/tests/autoeq/files/`):

9. `parse_parametric_eq` relaxed: a 9 filter file without HSC → band 10 disabled; a 5 filter
   file (1 LSC, 4 PK) → bands 6 – 10 disabled; 9 PK, 2 LSC or an LP filter → refused with the
   settings message.
10. `model_from_file_name`: `Sennheiser HD 800 S ParametricEQ.txt` → `Sennheiser HD 800 S`; a
   name without ` ParametricEQ` → the name without `.txt`.
11. Ui on the pc: `browse` in the search bar, choose an autoeq.app export; the name bar opens on
   the pc only; a file of 20 kB is refused in the browser. On the Pi's touch screen no `browse`.

## Phase 5: graphic EQ mode (GEQ)

Some users are put off by a parametric EQ: frequency, Q and band types are a lot to understand for
"a bit more bass". The GEQ mode is a second way to edit the same 10 bands: fixed frequencies and Q,
10 sliders, only the gain to set. CamillaDSP doesn't change: the same filters `PEQ_1` … `PEQ_10`
and `PEQ_Gain`, no change to `headbox.yml`.

### Decisions

- **GEQ replaces the PEQ**, it isn't a second layer on top of it: both use the same 10 bands, so a
  GEQ has no headphone correction. A layer on top would need 10 more filters and a config upgrade.
- **Sliders, with the response curve above them.** Also tried in an interactive preview: dragging
  the band markers in the full size graph. The sliders are the form people know; the curve stays
  for the visual feedback, smaller and lined up with the sliders.
- **Frequency, Q and band on are hidden,** not disabled: greyed out controls still look complicated.
- **The preamp is fully automatic** in GEQ mode, without a manual override.
- **The mode is stored in the profile and in the preset.** A preset has its own copy of the bands
  and may have no profile (CUSTOM), so it can't take the mode from its profile. Not derived from
  the band values: a PEQ could have the GEQ values by accident.

### Bands

One octave apart, Q 1.41 (a bandwidth of one octave). The band types stay fixed, so the outer two
are shelves. A shelf has half its gain at its frequency, so these are placed between the two
outer sliders (45 Hz, 11.3 kHz): most of the gain is then reached at 31 Hz and 16 kHz.

| Band | Slider | Type | Fc (Hz) | Q |
|---|---|---|---|---|
| 1 | 31 | Lowshelf | 45 | 0.70 |
| 2 | 63 | Peaking | 63 | 1.41 |
| 3 | 125 | Peaking | 125 | 1.41 |
| 4 | 250 | Peaking | 250 | 1.41 |
| 5 | 500 | Peaking | 500 | 1.41 |
| 6 | 1k | Peaking | 1000 | 1.41 |
| 7 | 2k | Peaking | 2000 | 1.41 |
| 8 | 4k | Peaking | 4000 | 1.41 |
| 9 | 8k | Peaking | 8000 | 1.41 |
| 10 | 16k | Highshelf | 11300 | 0.70 |

The gain stays ±12 dB, all bands are enabled. The backend enforces these values in GEQ mode, not
only the ui.

### Model

- `peq_mode: 'peq' | 'geq'` in `HeadBoxPreset`, default `peq`: part of the preset, so a change
  makes it dirty.
- `mode` in `PeqProfile` and in `data/peq.yml`. Missing → `peq`, so existing files stay valid and
  need no migration; an unknown mode → `peq` with a warning.
- `mode: geq` with other frequencies or Q (edited by hand) → set to the GEQ values with a warning;
  a band that is off → on with gain 0. The preamp is calculated again.

```yaml
- id: p4
  name: Bass boost
  source: ''
  mode: geq
  gain: -5.6
  bands:
  - {freq: 45, q: 0.7, gain: 5.0, enabled: true}
  # ... 10 bands
```

- **Load** a profile: also sets the mode, so most users don't need the GEQ button.
- **Store:** the profile gets the mode of the current EQ, also when it overwrites a profile of the
  other mode.
- **Changed** compares the values only, not the mode: after GEQ → PEQ nothing is marked until a
  value changes.
- **AutoEq** import and upload always give a `peq` profile, also while in GEQ mode. A file with
  exactly the GEQ frequencies and Q can be switched to GEQ with the button and stored.

### Switching

| From → to | When | Result |
|---|---|---|
| GEQ → PEQ | always | at once, all values kept, the same sound |
| PEQ → GEQ | frequencies and Q are the GEQ values | at once, gains kept; an off band gets gain 0 (the same sound) |
| PEQ → GEQ | anything else | press again to confirm, then flat |

- The second row makes an accidental switch to PEQ harmless: press again to go back.
- **No volume jump** (decided): a switch to GEQ never makes the music louder. From a correction with
  a preamp of -6.3 dB to flat (0 dB) would be up to 6 dB; the old preamp stays until a slider
  moves (see "Automatic preamp"). A preamp that is too high for the bands is lowered at once.
- A PEQ is never converted to a GEQ: the result would only be an approximation.
- **Confirm** like store and delete, no popup: the first press arms the button and the status line
  of the profile list says `geq starts flat, replaces HD 800 S · press again`, or when the EQ
  differs from its profile (or has none) `geq starts flat, changes are lost · press again`. Loading,
  store, delete, autoeq, a changed value, another preset or closing the editor cancels it.
- After starting flat the preset refers to no profile (CUSTOM).

### Automatic preamp

- The preamp is minus the highest point of the total response, 0 dB when nothing is boosted,
  rounded down to 0.1 dB (never less than needed).
- From the total response, not the highest slider: neighbouring boosts add up.
- The backend calculates it (it owns the state) and sends it in the same config update as the
  bands. This needs the formulas of `ui/src/lib/peq.ts` in Python, at the same 44.1 kHz.
- A lower preamp than needed (kept at the switch, or a boost turned down) goes up in steps of 0.5 dB
  per config update (0.1 s) after a slider moves; down is always at once, so it never clips. Loading
  a profile sets its automatic preamp directly, storing one stores the automatic value.
- The preamp stops at -12 dB. With several large boosts next to each other more is needed; the
  output box then shows `at its limit` in amber.
- A `peq_gain` event in GEQ mode is ignored and answered with the current value.

### Editor in GEQ mode

The same boxes and positions as the PEQ editor:

- **EQ box:** the response graph (1100 × 150 px) with the total, the curve of the last touched band
  and the dashed profile curve; below it 10 sliders at the frequency positions of the graph, the
  gain above and the frequency below each slider.
  - Only the handle drags (for a finger 44 px high). A tap on it selects the band.
  - A click or tap in the column (100 px) above the handle: 0.1 dB up, below it: 0.1 dB down. On
    release; moving there does nothing. First built with the whole column as the drag area.
  - Steps of 0.1 dB. The slider hangs at 0 dB: 0.4 dB of extra travel on both sides, after it the
    gain goes on from 0, so no value is skipped. First built with steps of 0.5 dB: too coarse.
  - Double tap or double click on the handle: 0 dB (not beside it: two quick steps).
  - No value editor: built first on hold, it opened unexpectedly while a slider was held. Only if
    0.1 dB turns out hard to set it comes back, in another way.
  - A gain that differs from the profile is amber, with the mark.
- **Bands box:** the size and place of the band box of the PEQ editor, with `all flat` (all sliders to
  0 dB) at the bottom right, below `low vol`.
  Above it four **starting points** (`GEQ_STARTERS` in `ui/src/lib/peq.ts`):

  | Button | 31 | 63 | 125 | 250 | 500 | 1k | 2k | 4k | 8k | 16k | Preamp |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | `bass` | 5 | 4 | 2.5 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | -5.7 |
  | `warm` | 2 | 2 | 2 | 1.5 | 0.5 | 0 | -0.5 | -1.5 | -2 | -2 | -2.9 |
  | `clear` | -1 | -1 | -1.5 | -1 | 0 | 1 | 2 | 2.5 | 2 | 1 | -3.2 |
  | `low vol` | 5 | 3.5 | 1.5 | 0 | -0.5 | 0 | 0 | 0.5 | 2 | 3.5 | -5.1 |

  - The values are a first proposal, to tune by ear.
  - One tap sets all sliders. The led is lit while the sliders are exactly at it; tap it again: the
    gains from before it (kept in this ui only; unknown, e.g. after a reload: flat). From one to another
    keeps those gains, to compare.
  - Buttons, not profiles in `peq.yml`: everybody gets them and they can't be deleted.
- **Output box:** the size and place of the PEQ editor, with the preamp as a display
  (`preamp · auto`) and the EQ `on` at the same place. First built over the width of both boxes: too
  empty.
- **Title and list:** the profile list shows a PEQ or GEQ tag per profile.

**Profiles box,** in both editors: three rows of buttons, so nothing moves when the mode changes.
The profile list keeps its width.

```
store    delete
autoeq   geq
         close
```

- `close` stays where it is, the rows are about 69 px apart: `store` and `delete` move up about
  14 px, `autoeq` to the middle row. This replaces the two by two layout of phase 4b.
- `geq` has an led like the others: lit in GEQ mode. If testers take it for an action instead of a
  mode, the button becomes grey while on, like a selected band.

### Events

| Event | Direction | Content |
|---|---|---|
| `peq_mode` | both | `peq` or `geq`; the ui asks, the backend decides and answers with the mode |
| `peq_mode_confirm` | backend → ui | true while waiting for the second press, to all clients like `peq_profile_store` |
| `peq_profiles` | backend → ui | per profile also `mode` |

`peq_bands` and `peq_gain` don't change. `peq_bands` in GEQ mode: the gains are used, the
frequencies and Q are set to the GEQ values.

### Backend (`backend/headbox`)

- `peq.py`: `GEQ_BANDS`, `geq_bands()`, `is_geq(bands)`, `to_geq(bands)`, the response formulas and
  `auto_preamp(bands)`; `mode` in `PeqProfile`, its parsing, `create`, `store_into`, the yaml and
  `profiles_info`; `peq_mode` in `sanitize_preset_peq`.
- `configuration.py`: `peq_mode` in `HeadBoxPreset`, `peq_mode_confirm` in `HeadBoxConfig` (not
  kept over a restart).
- `eventhandlers.py`: `peq_mode` with the switching rules; the mode in `_load_peq_profile` and
  `_store_peq_profile`; the preamp in `peq_bands` and `_step_preamp`; other PEQ actions cancel the confirm.

### UI (`ui`)

- `state.svelte.ts`, `emit.ts`: `peq_mode`, `peq_mode_confirm`, `setPeqMode`.
- `EqSliders.svelte` (new): the 10 sliders.
- `EqGraph.svelte`: `markers={false}`, without the dots and frequency labels, for the lower height.
- `EqEditor.svelte`: the left and top right boxes per mode, the three button rows.
- `EqProfileList.svelte`: the tag and the confirm text.

### Test

Automated (`pytest`):

1. A `peq.yml` without `mode` → all `peq`, the values unchanged; `mode: geq` with a wrong
   frequency → corrected with a warning; an unknown mode → `peq`.
2. `auto_preamp`: flat or only cuts → 0; one boost → at least that gain; two neighbouring boosts →
   more than the highest; all at +12 dB → -12.
3. Switching: each row of the table; confirm, then another action → not switched.
4. `peq_bands` with other frequencies in GEQ mode → the GEQ values; `peq_gain` is ignored.
5. Load and store set the mode of the preset and the profile.

Also checked on the built ui in headless Chromium with the real handlers and a fake CamillaDSP: the
confirm, tap, drag and double tap by touch and mouse, the preamp, store, GEQ → PEQ → GEQ.

`vitest`: the Python and TypeScript response give the same values for a few fixed bands.

Manual, on the Pi:

6. Sliders by touch: a tap on the handle changes nothing, 0 dB is easy to find, neighbours aren't touched.
7. GEQ → PEQ → GEQ: no audible change, no confirm. HD 800 S → GEQ: confirm, then flat.
8. A slider moved fast with music: no clicks, no clipping.
9. Presets of both modes: switching between them shows the right editor and sound.
10. Let a few people who avoid the PEQ try it.

## Open points

- **Headphone view.** Commented out in phase 1 (decided: the EQ view takes its place). Phase 3
  puts the profile choice in the editor; the headphone view (brand, model, measurement) is not
  needed for that and stays out.
- **Gain range.** The band gain is ±12 dB (knob, backend), AutoEq uses up to ±20 dB: 8 % of the
  recommended results are clamped on import, which changes their correction. Widening the band
  gain to ±20 dB (knob scale, `GAIN_MIN` / `GAIN_MAX` in `peq.py` and `peq.ts`) would import them
  unchanged; CamillaDSP has no limit there.
- **Other sources of a model.** Not planned: `INDEX.md` (860 kB) has every source per model
  (`by oratory1990`, `by Rtings on B&K 5128`); a second step after choosing a model could offer
  them. Phase 4 only uses the recommended list.
- **Own target.** Phase 4c: made in autoeq.app and uploaded as a file. The `autoeq` package (or the
  autoeq.app API) on the headbox itself is not planned.
- **Closing the editor.** Decided: a red `done` at the bottom right of the new `eq` box below band
  and output. Tried before: `done` in the band box (not a band setting) and `‹ back` in the graph
  box title bar; other options in the preview were `done` in the output box and a `✕` in the top
  right corner.
- **Knob resolution.** The freq knob has 1080 steps (about 1/108 octave, 0.64 %: ~13 Hz at
  2 kHz, a quarter degree per step), Q and gain 270. Check on the display whether the freq knob
  can still be set precisely by touch; if not, 540 steps or a `fine` button (narrow range around
  the value) are the alternatives.

## Test

1. Load `headbox.yml` in CamillaDSP by hand, check it validates with `peq` bypassed and active.
2. EQ on/off from the ui: `peq` bypassed flag changes in the active config, audible difference.
3. Store in a preset, switch presets, restart the backend: state restored and applied.
4. All other sections (crossfeed, room, balance) still work with the extra step.
