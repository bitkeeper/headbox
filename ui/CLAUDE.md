# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Svelte 5 (runes) + TypeScript + Vite single-page app, with no SvelteKit and no routing. It is the
touch control surface for the **headbox** headphone DSP backend in `../backend` in this repository
(Python, aiohttp + python-socketio on port 9090, socket.io path `/ws/socket.io`, which drives
CamillaDSP). It is a 1:1 port of the React app in `headboxui.react` (a separate repository). The
layout is fixed for a 1920×550 display. Plans such as `VU_METER_PLAN.md` are in `../docs/`.

## Commands

```sh
npm run dev                  # dev server :5173, proxies /ws to localhost:9090 (HEADBOX_BACKEND=... to change)
npm run build                # -> dist/ (served by the backend)
npm run preview              # serve dist/ on :4173 with the same proxy
npm run check                # svelte-check + tsc, must report 0 errors / 0 warnings
npm test                     # vitest run
npx vitest run src/lib/knob/knobMath.test.ts     # single file
npx vitest run -t "normalizeAngle"               # single test by name
```

- TypeScript is pinned to 6.x because svelte-check 4.x does not support TS 7. Don't upgrade it.
- If the dev server serves a blank page while the files on disk are fine, Vite has a stale
  module. Restart the dev server.
- Start background dev servers with `node node_modules/vite/bin/vite.js ...`, not `npx vite`.
  Stopping an `npx` task leaves the Vite process holding the port.

## Architecture

**The backend owns all state.** The flow is:

- `src/lib/backend/state.svelte.ts` holds one flat `$state` object `hb`. Every key in it is also a
  socket.io event name.
- `src/lib/backend/socket.ts` binds one handler per key, generated in a loop from the defaults. The
  handlers are registered *before* `connect()`, because the backend pushes the full state from
  its connect handler.
- `src/lib/backend/emit.ts` sends `send(key, value)`. The UI never updates optimistically: it changes
  only when the backend emits the value back, which keeps multiple screens in sync.

Adding a control means adding a field to `HeadboxState` with its default, optionally a helper in
`emit.ts`, and a matching `@socketio_event` handler plus a dataclass field in the backend
(`eventhandlers.py`, `configuration.py`).

For `crossfeed_selection`, `room_selection` and `target_selection` the backend ignores the value
sent and cycles to the next entry. The backend takes the crossfeed and room counts from
`config/crossfeed.yml` and `config/rooms.yml` and has 4 targets hardcoded. The crossfeed and
room views draw one LED per label from `labels` (events `crossfeed_labels` / `room_labels`,
backend -> UI only, sent on connect); the target view hardcodes its 4 labels. `labels.roomMissing`
(event `room_missing`) marks the rooms whose files are missing on the device: a broken-link icon
after the label, and an orange LED (`Led` prop `warning`) when that room is selected.
`labels.sources` (event `sources`) has id and label of the sources the installation supports, from
the backend's `sources.yml`: the source view shows only those, and none when there is only one
(the CamillaDSP status LED stays). The id is the `source_selection` value (a string).
`labels.sourceStatus` (event `source_status`) has per source id whether it can play now: its ALSA
device is there and, for the USB gadget, a pc too (cable pulled, pc asleep). When false the LED of
the selected source is orange; the backend starts the source when its device comes back.

After a backend restart the page reloads itself (`lib/backend/restart.ts`): the backend sends a new
id at every start as the first event on connect (`backend_id`); the first id a page sees is its
own, another one on a reconnect means a restart, so an open UI (also the kiosk display) always runs
the deployed build. At most one reload per id per tab (`sessionStorage`). A UI-only deployment
without a backend restart is only picked up at a manual reload.

In production the socket connects to the same origin, because the backend serves `dist/`.
`VITE_BACKEND_URL` overrides this (see `.env.example`).

## Fidelity constraints (deliberate, don't "clean up")

- **Knob** (`src/lib/knob/`): a line-for-line port of react-rotary-knob 3.0.3 + d3-drag 3.0.0.
  It was verified to emit bit-identical values to the React app. Keep these as they are:
  - It uses **mouse/touch events, not pointer events**. That gives whole-pixel mouse
    coordinates and Chrome's touch slop, the same as d3-drag.
  - Its listeners are native `addEventListener` calls (non-passive, capture on window), not
    Svelte `on*` attributes.
  - Dragging is relative, with a 16 px unlock circle, a drag overlay, a hidden range input for
    arrow keys, and the 500 ms ghost-click guard.
  - The rotation centre sits 10 px above the visual centre. This quirk is intentional.
  - `knobMath.ts` mirrors d3-scale exactly.
  - `skinS10.ts` is generated from `react-rotary-knob-skin-pack`. Keep the MIT notice.
- **Event delegation:** Svelte 5 delegates `on*` attributes to the root, which bypasses
  `stopImmediatePropagation`. The knob stops its touches that way, so its listeners must stay
  native. (The swipe to the moOde UI, `swipe.ts`, is gone: mweb does that now.)
- **Layout** is pixel-tuned (spacer divs with percentage heights, `<li>` outside `<ul>`, and the
  global `li:not(:last-child)` rule in `app.css`, which CRA also applied globally). CSS changes
  shift pixels, so compare against a 1920×550 screenshot of the React app or of the previous
  build.

## Layouts

The main page has two layouts, chosen by the backend key `ui_layout` (`docs/LAYOUT_TOGGLE_PLAN.md`):
`classic` (the pixel-tuned original, the `{:else}` branch in `App.svelte`) and `meters` (wide
needle meters over Balance, Mode, Gain and MS-Matrix at half height). A LED / VU selector above the version
label in the Volume box (two leds and a button, like IN / OUT) switches between them. The levels are two views, `LevelsBar` (classic) and `LevelsVu`
(meters), with the IN / OUT selector `LevelsSides` and its choice (`levelsSide`) shared, so it
survives a switch. The meters-only view props (`half`, `row`) default to the classic look, so classic must stay pixel-identical: compare a 1920×550 screenshot with the
previous build after a change to these views.

## Level meters

The meters draw on animation frames through `meterFrames` (`lib/meterframes.ts`), one limiter shared by
all of them: don't call `requestAnimationFrame` in a meter, and don't change what it shows outside its
`tick`. The limit is `meterFps()` (`lib/meterfps.svelte.ts`): the backend event `meter_fps`, or
`?meter_fps=` in the page url. 0 is off (the views don't start `levels`), null is not known yet. See
`../docs/design/VU_METER_PLAN.md` 4.11.

## Working against the live backend

The backend on :9090 drives real audio hardware (CamillaDSP at 192.168.178.33).

- Do not emit audio-affecting events while testing: mono, phase, gain, MS, crossfeed, room, PEQ,
  balance, volume, mute, source and presets.
- Target is UI-only on the backend side.
- For automated knob tests, intercept and swallow the knob events in the page (for example by
  wrapping `WebSocket.prototype.send`) so nothing reaches the backend.
- The user may be operating the UI at the same time, so don't assume the backend state is static.

## Known gaps

- The Headphone section is local-only placeholder state.
- There is no visible offline indicator (`connection.connected` is tracked but not shown).
