# Configuration plan

Which values are fixed in the code but should be configurable, because they differ per setup or
per user. Findings from a scan of `backend/` and `ui/` (October 2026), most useful first.

## Worth making configurable

### 1. Crossfeed and room labels on the screen

The UI hardcodes the names: `crossfeeds` in `ui/src/views/CrossFeed.svelte` and `rooms` in
`ui/src/views/Room.svelte`. `config/crossfeed.yml` and `config/rooms.yml` already have a `label`
per entry, but nothing uses it. A file with fewer than five entries still shows five LEDs, and
the last ones do nothing.

Proposal: the backend sends the labels on connect, like it sends `peq_profile` (backend -> UI
only). The views draw one LED per label. Then editing the yml files changes the screen, and the
README no longer has to explain that the labels are ignored.

Done: the backend sends `crossfeed_labels` and `room_labels` on connect, the views draw them.

### 2. EQ profile

The profile the EQ starts from (HD 800 S, rtings) is in the code: `PROFILE_NAME`,
`PROFILE_SOURCE`, `DEFAULT_GAIN` and `DEFAULT_BANDS` in `backend/headbox/peq.py`. Other headphones
need a change in Python.

Proposal: `config/peq.yml` with the name, source, preamp and the 10 bands, close to the AutoEq
format. Several profiles to choose from can come later; the Headphone view
(`ui/src/views/Headphone.svelte`, now a placeholder) is the natural place for that choice.

### 3. Sources

moOde, USB and TOSLINK are fixed in `sources` in `ui/src/views/Source.svelte`. The backend only
stores `source_selection` (`eventhandlers.py`); selecting a source changes nothing in CamillaDSP.

First decide what a source does in CamillaDSP (for example another capture device). Then a
`config/sources.yml` with a label and those settings per source follows the pattern of the
other lists.

### 4. Targets

The same situation: four names in `targets` in `ui/src/views/Target.svelte`, and the backend
counts up to 4 in `target_selection` (`eventhandlers.py`) without effect on the audio. When
targets work, a `config/targets.yml` like `rooms.yml` fits.

### 5. Directory of the room WAV files

`BRR_COEFFS_DIR = '/usr/share/camilladsp/coeffs'` in `backend/headbox/settings.py`. An
environment variable `HEADBOX_COEFFS_DIR` is enough, next to the existing `HEADBOX_CDSP_*`
variables.

Done: `HEADBOX_COEFFS_DIR`.

### 6. Backend port

Port 9090 is fixed in `backend/headbox/main.py`. A `HEADBOX_PORT` variable lets the backend run
next to other services. The UI dev proxy (`ui/vite.config.ts`) and `VITE_BACKEND_URL` would
follow it.

Done: `HEADBOX_PORT` in the backend. The dev proxy still assumes 9090.

## Deployment: connection and locations

On a Linux install the backend runs as a service, with its settings in `/etc` and its state in
`/var/lib`. The code now finds `config/` and `data/` relative to itself, which only suits a
checkout of the repository.

### Rule for locations

One rule for every location: an environment variable, else the systemd variable, else the
default in the repository.

| What | Environment variable | systemd (unit setting → variable) | Default |
|---|---|---|---|
| config folder | `HEADBOX_CONFIG_DIR` | `ConfigurationDirectory=headbox` → `$CONFIGURATION_DIRECTORY` | `config/` |
| state folder | `HEADBOX_STATE_DIR` | `StateDirectory=headbox` → `$STATE_DIRECTORY` | `data/` |
| UI build | `HEADBOX_UI_DIR` (exists) | – | `ui/dist` |

Development keeps working without any setting, and a Linux install works with a unit file and
`/etc/headbox/headbox.conf` (see DEBIAN_PACKAGE_PLAN.md). The code itself doesn't need to know
`/etc` or `/var/lib`.

Done: `CONFIG_DIR` and `STATE_DIR` in `settings.py`. The state folder holds `state.yml`, `peq.yml` and
`autoeq/`; the default CamillaDSP host is `127.0.0.1`, the development host is in `backend/.env`.

### CamillaDSP connection

`HEADBOX_CDSP_HOST`, `HEADBOX_CDSP_PORT` and `HEADBOX_CDSP_TITLE` (`eventhandlers.py`) are already
environment variables.

- The default host `192.168.178.33` is the address of one specific device on the developer's LAN.
  For anyone else it is wrong, and when the variable is forgotten a development machine drives
  the real device. Make the default `127.0.0.1`: on a deployed box (moOde) CamillaDSP runs on the
  same machine. For development set the variable in `backend/.env`, which VS Code loads
  (`python.terminal.useEnvFile`).
- The level meters connect to the CamillaDSP websocket directly, at the address the backend sends
  (`cdsp_location`). A loopback address is replaced by the host of the page, but meters on another
  device then only work when CamillaDSP listens on all interfaces, not only on localhost.
  Document this.
- For three values environment variables are enough; under systemd they go in an
  `EnvironmentFile` (`/etc/default/headbox`). A settings file only pays off when there are more
  settings.

### Config folder (`/etc/headbox`)

- `CONFIG_DIR` in `settings.py` becomes `HEADBOX_CONFIG_DIR` (see the rule above).
- The location of the config folder can't be set in a file inside it: it must come from an
  environment variable or a command line argument.
- `config/headbox.yml` doesn't belong there. The backend never reads it; CamillaDSP does. On a
  deploy it goes to the configs folder of CamillaDSP. `/etc/headbox` then only holds what the
  backend reads: `rooms.yml`, `crossfeed.yml` and later `peq.yml` and the like.
- The folder is read-only for the service and can stay owned by root.

### State folder (`/var/lib/headbox`)

- `HEAD_STATE_FILE` in `eventhandlers.py` becomes `state.yml` in `HEADBOX_STATE_DIR`, for
  example `/var/lib/headbox/state.yml` (FHS: variable data kept by a program).
- A folder, not a file, because the atomic write creates a temp file next to `state.yml` and
  replaces it: the service user needs write access to the folder. `StateDirectory=` creates it
  with the right owner.
- Config is read-only, state is writable: keep them in separate folders.

### To write

- An example systemd unit (`ConfigurationDirectory`, `StateDirectory`, `EnvironmentFile`) and an
  example `/etc/default/headbox`.
- A deployment section in the README that uses them.

## Possibly configurable

- **UI display options**: bar or needle meters (since 0.6.0 the backend key `ui_layout`,
  `docs/LAYOUT_TOGGLE_PLAN.md`) and the swipe to the moOde UI (disabled, with a hardcoded IP as
  fallback for `VITE_SWIPE_URL`). Both can become `.env` options.
- **Volume range**: the volume knob runs from -60 to 0 dB (`ui/src/views/Volume.svelte`). The
  useful range depends on headphones and amplifier; a configurable maximum also protects the
  ears.
- **Number of presets**: 6 in both `MAX_PRESETS` (`backend/headbox/eventhandlers.py`) and
  `presetCount` (`ui/src/views/Preset.svelte`). It is tied to the layout, but the backend could
  send the count so the two can't drift apart.

## Keep in the code

- Timing: `STORE_DELAY_S`, `BALANCE_UPDATE_INTERVAL_S`, `PEQ_UPDATE_INTERVAL_S` and
  `CDSP_CHECK_INTERVAL_S` in `eventhandlers.py`. These are tuning values, not user settings.
- EQ limits (`peq.py`, `ui/src/lib/peq.ts`), meter scale and ballistics (`ui/src/lib/vuscale.ts`,
  `ui/src/lib/ballistics.ts`), the knob geometry and the 1920×550 layout, which is pixel-tuned on
  purpose.
- `SAMPLE_RATE = 44100` in `ui/src/lib/peq.ts`: it only affects how the curve is drawn near
  20 kHz.

## Order

Start with 1 and 2. Both remove workarounds that the README now has to explain, and both follow
patterns the code already has (`peq_profile`, the yml lists in `config/`). 3 and 4 wait until
sources and targets have a function in CamillaDSP. 5 and 6 are small and can go any time.

For a Linux install, the deployment changes come first: the config and state folders and the
CamillaDSP default host. 5 (the WAV folder) and 6 (the port) fit in the same change, as they are
also environment variables.
