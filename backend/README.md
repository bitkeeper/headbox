# Headbox backend

Python backend of headbox (aiohttp + python-socketio, port 9090). It owns all state, drives
CamillaDSP over its websocket and serves the UI build. The UI connects with socket.io on
`/ws/socket.io`.

## Setup

Developed with Python 3.13. The venv lives in this directory.

Install `camilladsp` (pycamilladsp) directly from the `next5` branch on GitHub before installing
the requirements.

```sh
python -m venv .venv
.venv/Scripts/activate            # Linux: source .venv/bin/activate
pip install git+https://github.com/HEnquist/pycamilladsp.git@next5
pip install -r requirements.txt -c constraints.txt
python headbox/main.py
```

Without settings `config/`, `data/` and `ui/dist` in the repository root are used, found relative to
the code, so the working directory does not matter.

For development, copy `.env.example` to `.env` and set `HEADBOX_CDSP_HOST` to the CamillaDSP of the
development device. VS Code loads `backend/.env` for the terminal and the debugger.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `HEADBOX_CDSP_HOST` | `127.0.0.1` | CamillaDSP websocket host |
| `HEADBOX_CDSP_PORT` | `1234` | CamillaDSP websocket port |
| `HEADBOX_CDSP_TITLE` | `Headbox` | Title of the CamillaDSP config the backend controls. The state is only applied while that config is active. |
| `HEADBOX_PORT` | `9090` | Port of the UI and socket.io |
| `HEADBOX_METER_FPS` | `30` | Redraws per second of the level meters in the UI, `1` to `60`; `0`: the meters are off. `?meter_fps=15` in the UI's url overrides it for one screen |
| `HEADBOX_COEFFS_DIR` | `/usr/share/camilladsp/coeffs` | Folder of the room WAV files on the CamillaDSP machine; missing files with a `url` in `rooms.yml` are downloaded to it |
| `HEADBOX_ROOM_DOWNLOAD` | `auto` | Download of the missing room files: `auto` (when `HEADBOX_COEFFS_DIR` exists on this computer), `on` or `off` |
| `HEADBOX_ROOM_RATES` | `48000,88200,96000` | Sample rates the room files are made for with sox, besides the 44100 Hz originals |
| `HEADBOX_CDSP_CONFIG` | `/usr/share/camilladsp/configs/headbox.yml` | moOde's copy of `headbox.yml`, also the config of the Alsa sources of `sources.yml`: their capture is swapped in while one plays |
| `HEADBOX_MPC` | `mpc` | mpc, for a source with `mpd` in `sources.yml`: stop or pause before an Alsa source takes the DAC, play on return |
| `HEADBOX_USB_RATES` | `44100,48000,88200,96000,176400,192000` | The USB gadget's rates (also read by `headbox-gadget.sh`); the backend warns about rates without room files |
| `HEADBOX_USB_VOLUME` | `yes` | The pc's volume slider and mute (also read by `headbox-gadget.sh`): the gadget's `PCM Capture Volume` / `PCM Capture Switch` linked to CamillaDSP's main fader (`link_volume_control` / `link_mute_control` in the gadget source's capture); `no`: written as null |
| `HEADBOX_USB_BITS` | `24` | The USB gadget's bit depth (`16`, `24`, `32`, also read by `headbox-gadget.sh`); the capture format of the gadget's source (`S16_LE`, `S24_3_LE`, `S32_LE`), over a `format` in `sources.yml` |
| `HEADBOX_AUTOEQ_URL` | AutoEq results on GitHub | Where AutoEq is searched and imported from: a url or a local folder |
| `HEADBOX_UI_DIR` | `ui/dist` | UI build served on `/` |
| `HEADBOX_CONFIG_DIR` | `$CONFIGURATION_DIRECTORY`, else `config/` | Read-only settings: `rooms.yml`, `crossfeed.yml`, `sources.yml` |
| `HEADBOX_STATE_DIR` | `$STATE_DIRECTORY`, else `data/` | Written by the backend: `state.yml`, `peq.yml`, `autoeq/`; while an Alsa source plays `base_devices.yml` (the base capture), `headbox.yml.bak`, `source-<id>.env` and `mpd_resume` |

`$CONFIGURATION_DIRECTORY` and `$STATE_DIRECTORY` are set by systemd for a unit with
`ConfigurationDirectory=` and `StateDirectory=`.

## Code

| File | What it does |
|---|---|
| `headbox/main.py` | aiohttp app: socket.io on `/ws/socket.io`, the UI build on `/` |
| `headbox/eventhandlers.py` | one socket.io handler per state key, the CamillaDSP monitor, `data/state.yml` |
| `headbox/configuration.py` | the state and preset dataclasses |
| `headbox/cdsp.py` | CamillaDSP control |
| `headbox/settings.py` | the environment variables above, read once at start |
| `headbox/selections.py` | `config/rooms.yml` and `config/crossfeed.yml` |
| `headbox/sources.py` | `config/sources.yml`, the capture swap in `headbox.yml` and the switch between sources |
| `headbox/roomfiles.py` | the missing room files: check, background download at startup, `main.py --download-rooms` |
| `headbox/peq.py` | parametric EQ bands and preamp |
| `headbox/xfbsb2settings.py` | bs2b crossfeed filter settings |
