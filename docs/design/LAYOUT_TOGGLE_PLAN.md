# HeadboxUI: layout toggle (classic / meters), design and plan

Status: **implemented** (2026-11-28).
Scope: `ui/` (layout, views) and one system key in `backend/` (the chosen layout).

Design reference: the canvas "Headbox Layout Preview" (claude.ai artifact
`P8ACd6X5Z3siEg582h5zk1`): artboard "Current layout" is the classic layout, artboard
"New layout, vu meters on top" is the meters layout. `docs/images/main2.png` is the classic
layout as it runs today.

---

## 1. Goal

A hidden toggle switches between two layouts: a tap on the version label (`HEADBOX x.y.z`) in
the Volume box. The two layouts:

- **classic**: the layout as it is now (`docs/images/main2.png`), LED bars in a single Levels
  column.
- **meters**: more room for the analog VU meters (`VuNeedle`). The Levels box is half
  height and four columns wide, on top of Balance, Mode, Gain and MS-Matrix, which are half
  height.

Hard requirement: **classic stays pixel-identical to the current build at 1920×550**
(`ui/CLAUDE.md`, "Fidelity constraints"). All new layout code is only on the meters path.

## 2. The two layouts

Both are 10 columns wide, so the overall row width does not change.

```
classic:
| Source | Mode    | Gain | MS | Crossfeed | Room | Levels | EQ | Preset | Volume |
|        | Balance |      |    |           |      | (bars) |    |        |        |

meters:
| Source | Levels (needles, half height, 4 columns)  | Crossfeed | Room | EQ | Preset | Volume |
|        | Balance | Mode   | Gain     | MS-Matrix  |           |      |    |        |        |
```

What changes in the meters layout, compared with classic:

| Box | classic | meters |
|---|---|---|
| Levels | full height, 1 column, LED bars, IN/OUT at the bottom | half height, 4 columns, two needles side by side, IN/OUT at the right of the needles |
| Balance | half height, below Mode | half height, first in the bottom row |
| Mode | half height, top of column 2 | half height, second in the bottom row |
| Gain | full height | half height: knob, "Gain", ON switch |
| MS-Matrix | full height | half height: knob, "Width", ON switch |
| Crossfeed, Room | columns 5 and 6 | columns 6 and 7, unchanged inside |
| Source, EQ, Preset, Volume | | unchanged; the version label in Volume looks the same and is the hidden toggle in both layouts |

## 3. Where the choice lives: a backend system key

New key **`ui_layout`**: `'classic' | 'meters'`, default `'classic'`.

It is a system setting (`HeadBoxConfig`), not part of a preset: switching presets must not
change the layout.

Why the backend and not `localStorage`:

- The kiosk display has no easy way to clear or set browser storage, and the backend already
  restores all state after a reboot.
- Every screen follows the backend, as for all other keys (`ui/CLAUDE.md`: the UI never updates
  optimistically). All open UIs switch together.

The alternative, a per-screen choice (for example a desktop browser in meters and the kiosk in
classic), is §8, open question 1.

The key does not affect audio. That makes it safe to test against the live backend, unlike the
audio keys listed in `ui/CLAUDE.md`.

## 4. The toggle control

> **Replaced.** The version label is plain text again. Above it in the Volume box is a LED / VU
> selector like the IN / OUT one of the levels: two leds, the lit one the current layout, and a
> button that switches (`Volume.svelte`). The labels stay fixed, as on a real device.
> The text below is the original design.

The toggle is **hidden**: a tap on the version label (`HEADBOX 0.5.3`) at the bottom of the
**Volume** box switches to the other layout. There is no extra button, LED or label.

```
VOLUME
   ( -5.3 )
 -60      0
  VOLUME
 ● MUTE [   ]

 HEADBOX 0.5.3     <- tap: classic <-> meters
```

- The Volume box is the same in both layouts, so the label stays in the same place when you
  switch, and a second tap switches back.
- The label looks exactly as it does now. Make it a `<button>` styled as the current text (no
  border, background or focus ring that shows on the kiosk), not a `<div>` with a click
  handler, so it also works with the keyboard and screen readers. Give it an `aria-label` such as
  "headbox 0.5.3, switch layout".
- The hit area is the label text plus some padding (at least 44 px high) for a finger on the
  touch screen. It must not overlap the mute button above it.
- The label only shows once the backend has sent the version (`about.version`). Until then
  there is no toggle. That is fine: the layout comes from the backend state anyway.
- A single tap is enough. A double tap or long press would make an accidental switch less likely,
  but it is hard to discover even for someone who knows about it, and an accidental switch is
  harmless (tap again).

Alternatives considered: a `VU` LED button in the Source box (visible, but uses room and is
not wanted on the panel) and a long press on the Levels legend (the Levels box moves between
the layouts). Both are rejected.

## 5. UI changes

### 5.1 State and emit

- `ui/src/lib/backend/state.svelte.ts`: `ui_layout: 'classic' | 'meters'` in `HeadboxState`,
  default `'classic'`. `socket.ts` binds the handler in its loop with no other changes.
- `ui/src/lib/backend/emit.ts`: `setUiLayout = (v) => send('ui_layout', v)`.

### 5.2 App.svelte

One `{#if hb.ui_layout === 'meters'} ... {:else} ... {/if}` around the content of the
`Container`. The `{:else}` branch is the current markup, unchanged. The meters branch:

```svelte
<Source />
<div class="Meters-block">              <!-- 4 columns wide, 2 rows -->
  <Levels meter="needle" wide />
  <div class="hbox">
    <Balance row /> <Mode row /> <Gain half /> <MsMatrix half />
  </div>
</div>
<CrossFeed /> <Room /> <Eq /> <Preset /> <Volume />
```

Only one `Levels` instance is mounted at a time. Its `onMount` starts and stops the level
reader (`levels.start()` / `levels.stop()`), so a switch restarts the reader. That is correct
and costs nothing noticeable.

### 5.3 Box sizes (check in the browser first)

`Box` is `width: 200px` plus `padding-right: 4px` and `margin: 10px`, so 224 px per column.
Ten of those do not fit in 1920 px. The boxes shrink (flex-shrink with
`min-width: min-content`) to about 171 px, as in `main2.png`. So:

- The four-column block must shrink the same way as four single columns. Of a single box only
  its width (200 px) shrinks, not its padding and margins (24 px). The block's base width is
  `4 × 224 = 896px` and shrinks as a whole, so it gets `flex-shrink: 0.8929` (`4 × 200 / 896`).
  It also needs `min-width: 0`: the boxes in it have a fixed width, so without it the block
  can't shrink below their sum. Built this way, Crossfeed, Room, EQ, Preset and Volume are at
  the same x in both layouts at 1920×550.
- The half boxes use the same height and gap as Mode and Balance now: `height: 245px`, 20 px
  between the rows.

### 5.4 Views

| View | Change |
|---|---|
| `Gain.svelte`, `MsMatrix.svelte` | New prop `half` (default `false`). When true, the Box style is `height: 245px; width: auto` with the margins Mode uses now. Knob, label and `bottom` stay the same: the knob block fits above the ON switch, as the preview shows. |
| `Mode.svelte`, `Balance.svelte` | New prop `row` (default `false`) for the margins in a horizontal row. Today they carry the margins for the vertical stack (`margin: 0 -4px 20px 0`, `0 -4px 0 0`). |
| `Levels.svelte` | New prop `wide` (default `false`). When true: Box `height: 245px` at the block width, the needles in a row (`flex-direction: row`), each `flex: 1` up to 300 px wide (`VuNeedle` with `width="100%"`, its height follows the 200:130 view box, at most 195 px). A fixed 300 px set the box's minimum width (`min-width: min-content`), so it stuck out past MS-Matrix. The IN/OUT LEDs and button go in a column at the right, not in `bottom`. The ballistics stay `vu` for the needles. |
| `Volume.svelte` | The version label becomes the hidden toggle (§4): a `<button>` that looks like the current label and calls `setUiLayout(hb.ui_layout === 'meters' ? 'classic' : 'meters')`. Its position and size stay as they are now (`.Volume-version`), so classic stays pixel-identical. |
| `Source.svelte` | No change. |

With all props at their defaults, every view renders as it does now, which keeps classic
unchanged.

## 6. Backend changes

- `backend/headbox/configuration.py`: `ui_layout: str = 'classic'` in `HeadBoxConfig`.
- `backend/headbox/eventhandlers.py`: `@socketio_event async def ui_layout(self, sid, data)`.
  It accepts only `'classic'` and `'meters'`; any other value goes to `self._invalid(...)`, like
  `balance_enabled`. It stores the value and calls `config_changed('ui_layout')`. It does not
  call CamillaDSP.
- The state goes to `data/state.yml` with the rest of `HeadBoxConfig`. An old `state.yml`
  without the key loads with the default.
- Tests in `backend/tests/`: a valid value is stored and broadcast, an invalid value is
  rejected, an old state file loads.

UI and backend change in the same commit (root `CLAUDE.md`).

## 7. Steps

1. Backend key, handler and tests (§6).
2. UI state, emit and the tap on the version label (§4, §5.1). Switching changes only the key
   yet. Check that the label still looks the same in a 1920×550 screenshot.
3. `half` / `row` props on Gain, MsMatrix, Mode and Balance (§5.4), with defaults that change
   nothing. Check: `npm run check`, then a 1920×550 screenshot of classic matches the previous
   build.
4. `wide` on Levels (§5.4).
5. The meters branch in `App.svelte` (§5.2) and the block width (§5.3). Check with a 1920×550
   screenshot against the preview artboard.
6. Test the switch on the device: both directions, a page reload, a backend restart (the page
   reloads itself, `lib/backend/restart.ts`), and two open UIs that switch together.

## 8. Open questions

1. **Per screen or for all?** §3 makes it one setting for all screens. If a desktop browser
   should be able to show meters while the kiosk stays on classic, add a local override, for
   example a URL parameter `?layout=meters` that takes precedence over `ui_layout`.
2. **LED bars in the meters layout?** For now the meters layout always uses the needles and
   classic always uses the bars. A third option (needles in classic) is not planned.
3. **`RESPONSIVE_PLAN.md`** assumes 10 single columns that can wrap into rows. The four-column
   block wraps as one unit, so `pickLayout` must count it as 4 columns that stay together.
   Settle this when either plan is built.
4. **The narrow needle mode** (`meter="needle"` without `wide`: two needles stacked in one
   column) is no longer used; `App.svelte` has it only as a commented-out line. Drop it in the
   split of §9, unless the needles should also be possible in the classic layout (question 2).

## 9. Follow-up: split `Levels.svelte`

Status: **implemented** (2026-11-28), after 0.6.0.

With the meters layout, `Levels.svelte` holds two views in one file. Almost every line is in one
of the two branches, and the props combine awkwardly (`meter="bar"` with `wide` means nothing).

| | Bar (classic) | VU (meters) |
|---|---|---|
| Box | full height, 1 column | half height, 4 columns |
| Meters | `VuBar` ×2 with `VuScale` between them | `VuNeedle` ×2 side by side |
| IN/OUT selector | at the bottom of the box (`bottom` snippet) | at the right of the needles |
| Ballistics | `rms` | `vu` |
| CSS | `.Levels-meters` | `.Levels-wide*` |

Shared: starting and stopping the level reader (`levels.start()` / `stop()` in `onMount`), the
IN/OUT choice and its selector, and the offline look (dimmed, the error as a tooltip).

**Decision: split into `LevelsBar.svelte` and `LevelsVu.svelte`.**

- The classic bar must stay pixel-identical (§1). In a file of its own, a change to the meters
  view can't shift it by accident.
- `App.svelte` gets `<LevelsBar />` and `<LevelsVu />`, with no `meter` and `wide` props.

**How:**

1. `LevelsSides.svelte`: the IN/OUT LEDs and button. Both views place it where they need it.
2. The IN/OUT choice moves out of the component into a small shared state next to `levels` in
   `lib/camilladsp`. Today it lives in the component, so every layout switch remounts it and
   resets the choice to OUT. With the shared state the choice survives a switch. It stays local
   to the UI, not a backend key.
3. `LevelsBar.svelte` and `LevelsVu.svelte` each call `levels.start()` / `stop()` in their
   `onMount`. Only one of them is mounted at a time, so the reader never starts twice.
4. The bar markup and its CSS move over unchanged. The narrow needle mode is dropped (§8,
   question 4).
5. Check: `npm run check` and `npm test`, then a 1920×550 screenshot of each layout, compared
   with the 0.6.0 build: neither may differ by a single pixel. Then on a page: choose IN, switch
   the layout twice, and IN must still be selected.

**When not to split:** if a third layout comes that mixes the two (bars wide, or needles narrow),
one component with a `layout` prop could age better. Nothing points that way now.
