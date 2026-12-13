# Headbox UI

Touch control surface for **headbox**, a headphone DSP built on CamillaDSP. The UI shows ten
sections in a row (source, mode, MS-matrix, gain, crossfeed, room, headphone, target, preset,
volume) with hardware-style buttons, LEDs and rotary dB knobs. All state lives in the backend
and is synchronised over socket.io, so every connected screen shows the same thing.

- Svelte 5 (runes) + TypeScript + Vite, a plain single-page app (no SvelteKit, no routing)
- Fixed layout for a **1920×550** display
- Backend: [`../backend`](../backend) in this repository (Python, aiohttp + python-socketio, port 9090)
- Ported 1:1 from the React app in `headboxui.react`. The layout is pixel-identical and the knob interaction is identical down to the emitted values.

---

## Quick start

Requirements: Node.js **20.19+ or 22.12+** (developed with Node 26) and a running headbox backend.

```sh
npm install
npm run dev              # http://localhost:5173
```

The dev server proxies `/ws` (socket.io) to `http://localhost:9090`, so start the backend
first. To point at a backend elsewhere, for example the device on the network:

```sh
HEADBOX_BACKEND=http://192.168.178.33:9090 npm run dev
```

## Commands

| Command | What it does |
|---|---|
| `npm run dev` | Dev server with hot reload on port 5173 |
| `npm run build` | Production build into `dist/` |
| `npm run preview` | Serves `dist/` on port 4173, with the same `/ws` proxy |
| `npm run check` | svelte-check + TypeScript |
| `npm test` | Unit tests (Vitest), once |
| `npm run test:watch` | Unit tests in watch mode |

## Deployment

The headbox backend serves the UI itself:

1. `npm run build` in this directory.
2. (Re)start the backend: `python headbox/main.py` in `../backend` (with its venv).
3. Open `http://<device>:9090/`.

The backend serves `ui/dist` in this repository. The path is resolved from `main.py`, not the
working directory. Set `HEADBOX_UI_DIR` to serve a build from another location. If no build is
found, the backend logs a warning and serves socket.io only.

In production the UI connects to socket.io on the **same origin** (`/ws/socket.io`), so no URL
needs to be configured.

## Configuration

These are build-time settings. Copy [.env.example](.env.example) to `.env.local`, which is not committed.

| Variable | Default | Meaning |
|---|---|---|
| `VITE_BACKEND_URL` | *(empty)* | socket.io backend. Empty means same origin: the backend in production, the dev proxy in development. |
| `VITE_SWIPE_URL` | `http://192.168.178.33/` | Page opened on a vertical swipe (the moOde UI) |
| `HEADBOX_BACKEND` | `http://localhost:9090` | Dev server only: where the `/ws` proxy points |

---

## How it works

```
 backend (headbox)                          UI
 ─────────────────                          ──
 on connect: emit every state key  ───────▶  socket.ts: one handler per key
                                             sets hb[key] = value
                                                  │
                                                  ▼
                                             state.svelte.ts: hb ($state)
                                                  │  read directly by the views
                                                  ▼
 handler updates state, then emits  ◀───────  emit.ts: send(key, value)
 the new value to all clients                 (button press, knob turn)
```

- **The backend owns the state.** A button press only *requests* a change. The UI updates when
  the backend emits the value back. There is no optimistic update, and that is what keeps
  multiple screens in sync.
- **One key = one socket.io event = one state field**, in both directions. The list of keys
  comes from the defaults in `lib/backend/state.svelte.ts`, and `socket.ts` binds a handler for each of them.
- Handlers are registered **before** `connect()`, because the backend pushes the full state
  from its connect handler.
- `initSocket()` is called once in `main.ts`. HMR disconnects the old socket, so hot reloads
  don't leave duplicate connections.

### State and events

| Key | Type | Section | Notes |
|---|---|---|---|
| `source_selection` | number | Source | index into moOde / USB / TOSLINK |
| `mono`, `phase_invert` | boolean | Mode | |
| `ms_enabled`, `ms_width` | boolean, dB | MS-matrix | knob −12…+12 dB |
| `gain_enabled`, `gain_level` | boolean, dB | Gain | knob −30…+6 dB |
| `crossfeed_enabled`, `crossfeed_selection`, `crossfeed_feedback` | boolean, number, dB | Crossfeed | knob −12…+12 dB |
| `room_enabled`, `room_selection` | boolean, number | Room | |
| `target_enabled`, `target_selection` | boolean, number | Target | |
| `preset_selection` | number \| null | Preset | null until a preset is chosen |
| `preset_store` | boolean | Preset | store mode: the next preset button saves into that slot |
| `volume_level`, `mute_enabled` | dB, boolean | Volume | knob −60…0 dB, 600 steps |

For `crossfeed_selection`, `room_selection` and `target_selection` the backend **ignores the
value sent** and cycles to the next entry. The backend takes the number of crossfeeds and rooms
from `config/crossfeed.yml` and `config/rooms.yml`, and has 4 targets hardcoded. The views
hardcode their labels (5, 5, 4), so keep them in sync with those files.

## Project structure

```
src/
  main.ts                 initSocket(), mounts App
  App.svelte              the ten sections in a row; swipe up/down opens VITE_SWIPE_URL
  app.css                 global styles: page, .button-black / .button-grey, list spacing
  lib/
    backend/              connection to the headbox backend
      state.svelte.ts     HeadboxState type, defaults, reactive `hb` and `connection`
      socket.ts           socket.io client, binds every state key to its event
      emit.ts             send() plus named helpers (setMono, setGainLevel, …)
    knob/
      KnobDb.svelte       dB knob used by the views: Knob + dB mapping, range limit, crossover guard
      Knob.svelte         generic rotary knob (port of react-rotary-knob 3 + d3-drag 3)
      knobMath.ts         angle and value geometry
      skinS10.ts          knob artwork (SVG)
    swipe.ts              use:swipe action (port of react-swipeable 7)
    dbconv.ts             lin2db / db2lin, the logarithmic knob mapping
    helpers.ts            isEqual for floats
  components/
    Box.svelte            section frame (fieldset with title bar)
    Container.svelte      horizontal row
    Led.svelte            LED with label on the right
    LedToggle.svelte      label with LED below
    LedSwitch.svelte      LedToggle + button (the "ON" switches)
  views/                  one component per section (Source.svelte … Volume.svelte)
public/                   favicon, icons, manifest, LED images
```

## The knob

The knob copies the React version's behaviour exactly, so it feels the same on the touchscreen.

- **Relative drag.** The knob turns by how much the pointer's angle around the centre changes.
  It does not jump to where you point.
- **Unlock circle.** The angle is only tracked once the pointer is at least 16 px from the
  centre. While dragging, an overlay shows the drag radius (grey, green once unlocked), the
  dashed 16 px circle and an arrow in the value direction.
- **dB mapping.** `KnobDb` maps dB onto linear knob steps (270 by default, 600 for volume)
  with a logarithmic curve. The travel is 270°, symmetric around 12 o'clock.
- **Crossover guard.** Moves that would jump from max to min, or back, through the 90° dead
  zone are ignored. A value is only sent when it changes by at least 0.01 dB.
- **Keyboard.** After a drag, a hidden range input has focus, so arrow keys change the value
  by one step and PageUp/PageDown by 10 %.
- **Input events.** It listens to `mouse*` and `touch*` events rather than pointer events, the
  same as d3-drag. That gives the same coordinates (mouse in whole pixels) and the same touch
  behaviour. Knob touches are stopped with `stopImmediatePropagation`, so a knob drag never
  counts as a swipe.
- **Known quirk, kept on purpose:** the rotation centre is the centre of the knob box
  *including* its 20 px top padding, so it sits 10 px above the knob's visual centre.

The knob only shows the value the backend echoed back, so while you turn it, it follows the
backend.

## Adding a control

1. Add the key with its type and default to `HeadboxState` in `lib/backend/state.svelte.ts`. The socket
   handler is created automatically.
2. Add a `setXxx` helper in `emit.ts` (optional, `send('key', value)` also works).
3. Use `hb.key` and the helper in a view, for example
   `<LedSwitch active={hb.key} onclick={() => setXxx(!hb.key)} />`.
4. Add the matching handler in the backend (`eventhandlers.py`, a method named after the key
   with `@socketio_event`) and the field in `configuration.py`.

## Testing

- `npm test` runs the unit tests for the dB mapping and the knob geometry. The knob scale was
  cross-checked against d3-scale.
- `npm run check` must report 0 errors and 0 warnings.
- For visual changes, compare against a screenshot at 1920×550. The layout uses tuned spacer
  heights, so small CSS changes can move things.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Blank page in dev, code on disk looks fine | Vite served a stale module. Restart `npm run dev`. |
| UI shows default values and buttons do nothing | Backend not reachable. Check that it runs on 9090 (or `HEADBOX_BACKEND`), and look for `socket.io connect error` in the browser console. |
| `http://device:9090/` shows "Socket.IO server is running!" | No build found. Run `npm run build`, or check `HEADBOX_UI_DIR`. |
| `npm run dev` fails with "port 5173 is in use" | An old dev server is still running. Stop it, or use `npm run dev -- --port 5174`. |
| svelte-check errors after upgrading TypeScript | svelte-check 4.x supports TypeScript 5–6 only. TypeScript is pinned to 6.x for that reason. |

## Known limitations

- **Headphone** section: brand, model and measurement are placeholders stored only in the
  UI. The select button does nothing yet.
- Option labels (sources, crossfeeds, rooms, targets) are hardcoded in the views.
- There is no visible offline indicator (`connection.connected` is tracked but not shown).

## Credits

The knob artwork is skin "s10" from
[react-rotary-knob-skin-pack](https://github.com/hugozap/react-rotary-knob-skin-pack),
MIT, © 2018 Hugo Zapata. The knob interaction is ported from
[react-rotary-knob](https://github.com/hugozap/react-rotary-knob) (MIT).
