# CLAUDE.md – backend

Python backend of headbox: aiohttp + python-socketio on port 9090, socket.io path `/ws/socket.io`.
It owns all state, drives CamillaDSP over its websocket (`camilladsp` package) and serves the UI
build from `../ui/dist`.

## Commands

```sh
.venv/Scripts/activate                               # venv in backend/.venv
pip install -r requirements.txt -c constraints.txt
pip install -r requirements-dev.txt                  # pytest
python headbox/main.py                               # from backend/
python -m pytest tests                               # from backend/
python tools/autoeq_import.py "HD 800 S"             # import an AutoEq result (backend stopped)
```

The modules import each other script style (`from eventhandlers import ...`, not
`from headbox.eventhandlers import ...`), so `main.py` runs as a script, not with `python -m`;
`tests/conftest.py` and the tools put `headbox/` on the path the same way.

Tests: `tests/test_autoeq.py`, with the test data in `tests/autoeq/` (a few AutoEq files), no clone
and no internet needed, `tests/test_peq.py` (the graphic EQ bands, preamp and mode), `tests/test_configuration.py` (the checks of the values from the UI and the
state file), `tests/test_installation.py` (`HEADBOX_METER_FPS`), `tests/test_state.py` (loading `state.yml` and `peq.yml`, the delayed store),
`tests/test_eventhandlers.py` (the handlers with a fake socket.io and a fake CamillaDSP),
`tests/test_sourcemanager.py` (switching, the fallback and a waiting source, with a fake `Switcher`),
`tests/test_cdsp_*.py` (the config changes on the real `headbox.yml` with a fake client),
`tests/test_roomfiles.py` (the room file download, from a local aiohttp test server) and
`tests/test_sources.py` (the source checks, `sources.yml`, the capture swap in `headbox.yml` and the
handoff, with `systemctl`, `mpc`, the port and `/sys` as fakes). For a local AutoEq source while
developing, `HEADBOX_AUTOEQ_URL=tests/autoeq/results` has a few results.

## Structure

- `main.py`: the aiohttp app, socket.io and the static UI build (`index.html` with
  `Cache-Control: no-cache`, so a reload gets the new asset names). `HEADBOX_UI_DIR` overrides the
  build location. `web.run_app` handles SIGINT and SIGTERM: the background tasks are cancelled and a
  store still waiting is written first (`store_pending`). `SHUTDOWN_TIMEOUT_S` (1 s) keeps the stop
  short: aiohttp waits that long twice for the open requests, and a connected UI's websocket never
  ends by itself (with aiohttp's default of 60 s a stop took 45 to 60 s).
- `eventhandlers.py`: `SioEventHandler`, one method per state key. Methods marked with
  `@socketio_event` are registered as socket.io events **by their name**, so the method name is
  the event name and the state key. Also the CamillaDSP monitor. The handler only turns events
  into calls; everything comes in through its constructor, built by `create_handler(sio)` when the
  app starts (importing the module loads nothing).
- `state.py`: `State` (`config`, `preset`, `presets`, `profiles`), loaded by `State.load` from
  `data/state.yml` and `data/peq.yml`, and `StateStore`, the delayed and atomic write.
- `installation.py`: `Installation`, what the yml files and the settings offer, read once at the
  start: rooms, crossfeed modes, the room download and rates, the configured sources, the meters' redraw limit.
- `sourcemanager.py`: `SourceManager`, which source plays: the startup selection, the switch, the
  fallback to the home source, the selected Alsa source following its card, the MPD resume flag.
- `values.py`: `is_number`, `clamp`, `is_url`, shared by the modules.
- `configuration.py`: `HeadBoxPreset` (settings stored per preset) and `HeadBoxConfig` (main
  settings: volume, mute, source, balance, preset selection, the UI layout `ui_layout`), and the checks of their values:
  `parse_bool`, `parse_level` with `LEVEL_RANGES` (the knobs' ranges) and `sanitize_values` for the
  state file.
- `cdsp.py`: `CamillaDSPController`. Its sync `_x` methods do the work under a lock (a `_locked`
  method expects the caller to hold it), the async `x` wrappers run them in a thread. Only the
  `async` wrappers are called from the handlers. `with_client` builds one on another client (the
  offline one of `warm_parse_cache`, the fakes in the tests).
- `settings.py`: all environment variables (`HEADBOX_*`) with their defaults, and the config and
  state folders. Read once at import; nothing else reads `environ`.
- `selections.py`: `config/rooms.yml` and `config/crossfeed.yml`. `peq.py`: the parametric EQ bands
  and the profiles in `data/peq.yml` (`PeqProfileStore`). `autoeq.py`: search and import of AutoEq results.
  `files.py`: `write_file_atomic`. `roomfiles.py`: which rooms miss a file in
  `HEADBOX_COEFFS_DIR/rooms` (one file per name and sample rate, `<stem>_<rate>.wav`), the
  background download of the missing 44.1 kHz originals from the room's `url` at startup (retried
  for 5 minutes without network), then the files of the other rates (`HEADBOX_ROOM_RATES`) made
  with sox, started from `main.py` like the CamillaDSP monitor. The filters use `$samplerate$`;
  when CamillaDSP rejects an update with the room on (no file for its rate), `cdsp.py` sends it
  again without the room. On "Permission denied" it first repairs the folder
  (`roomfiles.repair_rooms_dir`: moOde runs `chmod 666 coeffs/*`, which removes the execute bit of
  `rooms/`) and tries again with the room. CamillaDSP may
  run on another computer: with `HEADBOX_ROOM_DOWNLOAD=auto` (default) the files are only checked
  and downloaded when `HEADBOX_COEFFS_DIR` exists on this computer.
- `sources.py`: the sources of the SOURCE view (`docs/USB_OTG_PLAN.md`, phases 3, 7, 8, 9, 10), from
  `config/sources.yml` (`load_sources`, at most 4, the defaults without a valid file). The gadget's
  source gets its capture format from `HEADBOX_USB_BITS` (`with_gadget_capture`, phase 7: it must
  match the gadget's sample size, which `system/headbox-gadget.sh` sets from the same setting) and,
  with `HEADBOX_USB_VOLUME` (phase 6, default yes), `link_volume_control` / `link_mute_control` for
  the gadget's `PCM Capture Volume` / `PCM Capture Switch` (null when no, so the swap writes them
  out; the gadget script presents the controls from the same setting; a linked control the card
  doesn't have is logged when the controls are read for the pitch control); the
  USB rates without room files are logged at the start (`Installation.log_usb_rates_without_rooms`). A source is a
  `SourceConfig`: type `Stdin` (the config's own capture, the base; at most one; optional `mpd:
  stop|pause`) or `Alsa` (a capture device: `device`, `capture`, `rate_control`, `samplerate`;
  `pitch` isn't configured: `Switcher._has_pitch` looks it up at the switch with `amixer -c <card>
  controls`, phase 11: with a pitch control no resampler, else CamillaDSP's `Slip`; read once per
  session and source, a failed read not kept, dropped by the monitor when the card goes,
  `forget_pitch`). `available_sources()` at startup: Stdin always, an Alsa source only with a local CamillaDSP,
  Linux with systemd and `headbox-source@.service` loaded; a missing ALSA card doesn't drop it
  (`absent_reason()`, phase 10: the device may come later). `source_status()` per source whether it can play now
  (its card, for the gadget a pc too). Every check
  answers "not available" instead of raising, so it runs on Windows. `Switcher.select` hands the
  DAC over: to an Alsa source `mpc status` and `stop`/`pause` when MPD plays (only when the base
  source has `mpd`), stop the other source units, wait until port 1234 is free, swap its capture
  into moOde's `headbox.yml` (`HEADBOX_CDSP_CONFIG`), write `source-<id>.env` in the state folder,
  `systemctl start headbox-source@<id>.service` (allowed by the polkit rule
  `system/50-headbox.rules`); to the base source stop the units, put the base capture back and
  `mpc play` when asked to resume. `CaptureSwap.ensure(source)` writes `headbox.yml` in place
  (owner and mode stay moOde's) and only when it isn't right yet; the base device keys
  (`SWAPPED_KEYS`) are saved in `data/base_devices.yml` while an Alsa source plays, the shipped
  `headbox.yml` is the fallback. `main.py --restore-base-capture` does the restore for the
  package's prerm. `SourceManager.start` / `switch` (`sourcemanager.py`) use it, started from
  `main.py`: sources are only switched with a local CamillaDSP and systemd
  (`manages_local_units`), and at startup the stored source is selected, which also stops a unit
  left running. MPD plays again (`data/mpd_resume`, set when it was playing at the switch away)
  only on a switch back the user made, not at startup or on the fallback after a failed switch.
- `tools/autoeq_import.py`: the AutoEq import as a script, writes `data/peq.yml` directly.
  `bs2b.py`: the bs2b crossfeed filter calculation.

The config and state folders come from `settings.py` (`CONFIG_DIR`, `STATE_DIR`): `HEADBOX_CONFIG_DIR`
/ `HEADBOX_STATE_DIR`, else the folder systemd sets (`$CONFIGURATION_DIRECTORY` /
`$STATE_DIRECTORY`), else `config/` / `data/` in the repository root, found relative to the module
files (`..`, `..`), never relative to the working directory. `ui/dist` the same with
`HEADBOX_UI_DIR`. The `data/...` paths below are in the state folder, `config/...` in the config
folder.

## State

- The state is a `State` (`state.py`: `config`, `preset`, `presets`, `profiles`), loaded from
  `data/state.yml` and `data/peq.yml` when the app starts (`create_handler`). Missing values or values of the wrong type fall back to the
  dataclass defaults, levels out of range are clamped (`sanitize_values`).
- Every handler checks the value it gets: a value of the wrong type (or a `preset_selection`
  outside 0..5) is ignored and the current value goes back to the sender only (`_invalid`); a level
  out of range is clamped. A volume from the UI is clamped to the knob's -60..0 dB, a volume
  followed from CamillaDSP is kept as it is.
- A handler sets the value, then calls `preset_changed(key)` or `config_changed(key)`. That emits
  the value back to **all** clients (the UI only updates on this echo), schedules a store and,
  for preset keys, updates `preset_dirty`. Then the handler applies the change to CamillaDSP.
- `data/state.yml` is written `STORE_DELAY_S` after the last change, atomically (temp file,
  fsync, replace), so a knob turn results in one write and a power loss never leaves half a file.
- `crossfeed_selection`, `room_selection` and `target_selection` ignore the value sent and cycle
  to the next entry. Crossfeed and room cycle through the entries of their yml file, target
  through a fixed 4. The labels of those entries go to the UI on connect (`crossfeed_labels`,
  `room_labels`, backend -> UI only), one LED per label. `room_missing` (backend -> UI only, on
  connect and after a download) has per room whether its files are missing; when the selected
  room's files arrive, the room is set in CamillaDSP again.
- Crossfeed and room are mutually exclusive: switching one on switches the other off.
- `source_selection`: the id of a source in `sources.yml` (a string; a number stored before
  phase 9 is read as `moode` / `usb`). The UI always gets the source that **plays**
  (`SourceManager.source`), also in `send_state`, which may differ from the
  stored `config.source_selection`: a stored source that isn't available here plays as the home
  source (the Stdin source, else the first available) but stays stored. An unavailable id is
  ignored and the playing source is sent back; a failed switch goes back to the home source, also
  stored. `sources` (backend -> UI only, on connect and after the startup check) lists
  `{id, label}` of the available sources. `source_status` (backend -> UI only, `{id: bool}`, on
  connect and on a change, read in the monitor `update_sources`): per source whether it can play now:
  its ALSA card is there and, for the gadget's source (`hw:UAC2Gadget`), a pc too
  (`sources.usb_connected`: the gadget's `gadget.0/suspended` is not 1; the controller's `state`
  can't tell, behind the power/data splitter it stays `configured` with the pc unplugged, and
  CamillaDSP's state is the same for a stopped player and a pulled cable); the UI's LED is orange
  when false. A selected Alsa source whose card is missing waits (`SourceManager._waiting`, phase 10): the handoff is
  done (`Switcher.select(start=False)`: MPD, all units stopped, the capture swapped) without starting
  its unit; the monitor starts it when the card comes (`Switcher.start`, a failure goes back to the
  home source) and stops it when the card goes (`Switcher.stop`), the selection stays. Also at
  startup: a stored source whose card is missing is selected and waits. The manager's lock keeps a user
  switch and the monitor's start / stop apart.
- PEQ profiles (`state.profiles`, a `PeqProfileStore`) live in `data/peq.yml`, created with the HD 800 S profile when
  missing and written directly after every store, rename and delete. A preset keeps its own band
  values; `peq_profile` is only the id of the profile they are based on. The `peq_profile` event
  loads that profile, or stores into / deletes it when `peq_profile_store` / `peq_profile_delete`
  is armed (like `preset_store`).
- Graphic EQ (`peq_mode` `'geq'`, in the preset and the profile; `docs/design/PEQ_PLAN.md` phase 5): the same bands with
  the frequencies and Q of `GEQ_BANDS`, forced on every `peq_bands` event, and an automatic preamp (`auto_preamp`,
  the same formulas as `ui/src/lib/peq.ts`: change both, the tests compare them). `peq_mode_confirm` waits for the
  second press that starts it flat. The preamp goes down at once and up in steps (`_step_preamp`), never up at a switch.
- AutoEq import (`peq_autoeq_*` events, answered only to the client that sent them): the list of
  recommended results is downloaded at the first search into `data/autoeq/README.md` and each
  search reads that file line by line (nothing kept in memory). `HEADBOX_AUTOEQ_URL` is the
  source: GitHub by default, or a local directory such as the AutoEq clone
  `C:\data\work\AutoEq\results`. Use the clone while developing and testing, so GitHub isn't
  loaded with test traffic. `peq_autoeq_upload` takes a ParametricEQ file (Equalizer APO format,
  at most 1 LSC, 1 HSC and 8 PK) uploaded from a pc; it needs no internet.
- `meter_fps` (backend -> UI only, on connect, before `cdsp_location`): the redraw limit of the level
  meters, `HEADBOX_METER_FPS` checked by `installation.meter_fps` (0: off;
  `docs/design/VU_METER_PLAN.md` 4.11).
- `backend_id` (backend -> UI only, the first event on connect): `BACKEND_ID`, a new uuid at every
  start. An open UI that sees another id on a reconnect reloads the page (a deployment reaches the
  browsers).
- Fast changes (balance, the crossfeed feedback, the PEQ editor knobs) are throttled to one CamillaDSP update per 0.1 s
  with the latest value.

## CamillaDSP

- The backend only touches CamillaDSP while the active config has the title `HEADBOX_CDSP_TITLE`
  (default `Headbox`). The monitor checks every 2 s, every 0.25 s while an Alsa source plays
  (`_alsa_source_playing`: its CamillaDSP exits and restarts at every rate change of the sender,
  `docs/USB_OTG_PLAN.md` phase 12), and when that config becomes active it applies the complete
  state; the log line has the apply's time. Other configs are left alone.
- The main volume and mute follow CamillaDSP (`docs/USB_OTG_PLAN.md` phase 13): while the headbox
  config is active the monitor checks every 0.5 s and `follow_main_fader` reads the main fader
  (`cdsp.read_main_fader`: `GetFaderVolume` gives the target, not the ramp); a change elsewhere
  (moOde's knob through `mpd2cdspvolume`, the CamillaDSP GUI) of more than 0.1 dB, or of the mute,
  goes into `state.config`, to the UI clients and the state file, not back to CamillaDSP. Not within
  1 s after headbox set them itself (`_own_main_change`, the `volume_level` / `mute_enabled`
  handlers and the apply). When the headbox config becomes active (`_apply_on_start`): on the moOde
  source CamillaDSP's main volume and mute win (moOde's statefile) and the apply leaves the main
  fader alone (`apply_state(main_fader=False)`); on an Alsa source headbox's are applied (its
  CamillaDSP starts muted, without a statefile). The UI shows a value outside the knob's -60..0 dB
  at its end.
- The config is changed through jsonpath expressions (`cdsp.parse`, cached with `lru_cache`: a
  parse takes ~20 ms on the Pi and an apply uses 63 of them, 1.3 s uncached). `warm_parse_cache`,
  started in the background from `main.py` (`warm_up`), fills it after the start with the same
  config changes on the shipped `headbox.yml` and an offline client, so the first apply is fast too.
- Features are switched by setting `bypassed` on pipeline steps, found by their `description`
  (`CDSPPipeline` in `cdsp.py`), and levels go through the volume sliders (`CDSPSliders`). The
  filter names have a prefix per feature: `XF` crossfeed, `BRR` room, `PEQ` parametric EQ,
  `BAL` balance. The config itself is `config/headbox.yml`.

## Live hardware

`HEADBOX_CDSP_HOST` defaults to `127.0.0.1`; `backend/.env` (from `.env.example`) points it at the
real device, 192.168.178.33. Running the backend against it changes the audio as soon as the
Headbox config is active. Don't start it against the device
or send audio-affecting events (mono, phase, gain, MS, crossfeed, room, PEQ, volume, mute,
source, presets) without the user's go-ahead. Point `HEADBOX_CDSP_HOST` elsewhere for experiments.
