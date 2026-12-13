# Binaural Room Impulse Response (BRIR) – plan

Add the room acoustics of an ASH-IR binaural room response to `config/headbox.yml`. The ROOM view's
on button switches it on and off. Room selection follows later.

Prefix of all CamillaDSP parts: `BRR` (binaural room response), like `XF` is the crossfeed.

## Phases

1. **Working configuration** – one room (R02 Control Room) in `headbox.yml`, switched with the
   ROOM on button. Goal: listen and decide whether it works.
2. **Room selection** – the ROOM select button picks a room by number; the room files (left and
   right speaker) and an optional room gain are listed in `config/rooms.yml`, at most 5 rooms.
3. **Backend rules** (done) – crossfeed and room mutually exclusive (both simulate the sound reaching the
   other ear, together they double it).
4. **Sample rate in the file name** (done, with phase 6) – the room files go in `coeffs/rooms/` with
   the sample rate in their name, and the filters use CamillaDSP's `$samplerate$` token, so the file
   follows the rate moOde starts CamillaDSP with. The config file keeps the room bypassed, and a
   rejected update is sent again without the room, so a rate without files never stops the sound.
5. **Download the room files** – at startup the backend downloads, in the background, the files
   of the rooms in `rooms.yml` that are missing in `HEADBOX_COEFFS_DIR`, from the `url` of the room.
   The room view shows a room whose files are missing. `--download-rooms` downloads them once
   from the command line.
6. **Resample with sox** (done, with phase 4) – the backend makes the room files for the rates in
   `HEADBOX_ROOM_RATES` (default 48000, 88200, 96000) from the 44.1 kHz originals, after the
   download.

## Source: `config/V4-ASH-IR R02 Control Room.yml`

| Part | Content | Used |
|---|---|---|
| `ir_l_input_l_ear`, `ir_l_input_r_ear` | Conv, `BRIR_R02_P1_E0_A-30.wav` channel 0 / 1 (left speaker, -30°) | yes |
| `ir_r_input_l_ear`, `ir_r_input_r_ear` | Conv, `BRIR_R02_P1_E0_A30.wav` channel 0 / 1 (right speaker, +30°) | yes |
| `XF_IN` | mixer 2 → 4, -6 dB per path | yes, as `BRR_IN` |
| `XF_OUT` | mixer 4 → 2, 0 dB | yes, as `BRR_OUT` |
| `ir_hpcf` | Conv, headphone correction HD800S | **no** (excluded) |
| `mastergain` | Gain -18 dB | no, not used in its pipeline either |

The room file uses the old CamillaDSP key names (`adjust_period`, `volume_ramp_time`, …); only the
filters and mixers are taken over, `headbox.yml` keeps its own (v5) devices section.

### Channels between `BRR_IN` and `BRR_OUT`

| Channel | Input | Filter | To ear |
|---|---|---|---|
| 0 | L | `BRR_L_in_R_ear` | right (cross) |
| 1 | L | `BRR_L_in_L_ear` | left (direct) |
| 2 | R | `BRR_R_in_R_ear` | right (direct) |
| 3 | R | `BRR_R_in_L_ear` | left (cross) |

`BRR_OUT`: left ear = ch 1 + ch 3, right ear = ch 2 + ch 0. This is the same layout as the crossfeed
(`XF_IN` / `XF_OUT`, cross on 0 and 3, direct on 1 and 2).

### Impulse responses

| File | Format | Length |
|---|---|---|
| `BRIR_R02_P1_E0_A-30.wav` | 2 ch (left / right ear), 44.1 kHz, 24 bit PCM | 22050 samples, 500 ms |
| `BRIR_R02_P1_E0_A30.wav` | same | same |

### Speaker angles

The rooms use a stereo speaker setup at ±30° (a standard stereo triangle), the angle is in the
file name (`A…` = azimuth). This is the angle of a normal speaker setup at home or in a studio,
with the listener and the two speakers in an equilateral triangle. That is why it was chosen: the
sound on the headphones is placed where you are used to hear speakers, so it should feel natural.

| Speaker | Angle | File name | Used for |
|---|---|---|---|
| left | -30° | `BRIR_<room>_P1_E0_A-30.wav` | `left` in `rooms.yml` |
| right | +30° | `BRIR_<room>_P1_E0_A30.wav` | `right` in `rooms.yml` |

The right speaker is `A30`, without a `+` (an earlier version of this plan wrote `A+30`, which was
wrong). The names in `rooms.yml` must match the files on the Pi exactly. `P1` and `E0` are taken
as they are in the dataset (the same for all rooms).

## Findings

- **Switching off: bypass everything.** The room is switched off by bypassing all `brr_*` steps,
  the mixers included. CamillaDSP does not check the channel numbers of bypassed steps: with
  `BRR_IN` (2 → 4) bypassed, the filter steps on channels 2 and 3 are accepted (validated on
  CamillaDSP 5.0.0, and loaded by hand). The earlier assumption that the mixers must stay active
  (with mutes on the cross channels) was wrong.
  Note: bypassing only the convolutions with the mixers active is not "off": the cross paths then
  pass unfiltered and `BRR_OUT` sums left and right into mono.
- **Sample rate.** The responses are 44.1 kHz and `headbox.yml` runs at 44100 Hz. CamillaDSP does
  not resample impulse responses; at another rate the room sounds wrong.
- **CPU (Pi 5).** 4 convolutions of 22050 taps, chunksize 1024 → about 22 FFT segments per channel.
  No problem for a Pi 5; check the processing load in CamillaDSP after loading.
- **Level.** The convolution changes the loudness a lot, the source uses -6 dB per path in its
  input mixer. The room gain is the gain of the `BRR_IN` paths (no separate gain filter), starting
  at -6 dB. A bypassed mixer does not affect the signal, so the room gain stays in the config.
- **Crossfeed and room.** A BRIR already contains the cross-ear paths. Using both doubles it;
  phase 3 makes them mutually exclusive in the backend. For phase 1 just switch the crossfeed off
  while listening to the room.
- **File paths.** Kept as in the source (`../coeffs/…`), the WAV files are placed on the Pi next to
  the other coefficients.

## Phase 1: working configuration

### `config/headbox.yml`

Filters:

| Filter | Type | Parameters |
|---|---|---|
| `BRR_L_in_L_ear` | Conv Wav | `../coeffs/BRIR_R02_P1_E0_A-30.wav`, channel 0 |
| `BRR_L_in_R_ear` | Conv Wav | `../coeffs/BRIR_R02_P1_E0_A-30.wav`, channel 1 |
| `BRR_R_in_L_ear` | Conv Wav | `../coeffs/BRIR_R02_P1_E0_A30.wav`, channel 0 |
| `BRR_R_in_R_ear` | Conv Wav | `../coeffs/BRIR_R02_P1_E0_A30.wav`, channel 1 |

Mixers `BRR_IN` (2 → 4) and `BRR_OUT` (4 → 2), mapping as in the table above, nothing muted.
`BRR_IN` holds the room gain: -6 dB on all 4 paths. `BRR_OUT` is 0 dB.

Pipeline, after the crossfeed (`xf_headroom`) and before the balance:

| Step (description) | Type | Channels | Room on | Room off |
|---|---|---|---|---|
| `brr_in` | Mixer `BRR_IN` | | active | bypassed |
| `brr_room` | Filter `BRR_L_in_R_ear` | 0 | active | bypassed |
| `brr_room` | Filter `BRR_L_in_L_ear` | 1 | active | bypassed |
| `brr_room` | Filter `BRR_R_in_R_ear` | 2 | active | bypassed |
| `brr_room` | Filter `BRR_R_in_L_ear` | 3 | active | bypassed |
| `brr_out` | Mixer `BRR_OUT` | | active | bypassed |

`headbox.yml` is stored in the off state (all `brr_*` steps bypassed); the backend switches it on.

### Backend

- `cdsp.py`: `CDSPPipeline.ROOM` ("room") switches the `bypassed` flags of `brr_in`, `brr_room` and
  `brr_out` together, in one config update, the same mechanism as the MS and crossfeed sections.
- `eventhandlers.py`: the `room_enabled` handler calls `set_pipeline_status(CDSPPipeline.ROOM, …)`.
- `_apply_preset`: includes the room status, `room_enabled` is a preset setting.

### Steps

- [x] Add filters, mixers and pipeline steps to `headbox.yml`
- [x] Validate the config on CamillaDSP (`config.validate()`, read only): room off and room on both
      valid (room on once the WAV files were on the Pi)
- [x] Backend: room on / off as above
- [x] Copy the two WAV files to the Pi (`../coeffs/` of the CamillaDSP config)
- [x] Load `headbox.yml` in CamillaDSP, restart the backend
- [ ] Listen test, crossfeed off:
  - [x] Room on / off works, no dropout or clicks
  - [ ] Stereo image in front (speakers at ±30°), left and right not swapped
  - [x] Level compared to room off, adjust the room gain in `BRR_IN`
  - [x] No clipping at normal volume
  - [x] CamillaDSP processing load

## Phase 2: room selection

The ROOM view selects the room by number (ROOM 1 … ROOM 5, the select button cycles through them).
The room files come from a config file instead of being hardcoded.

### `config/rooms.yml`

A list, the index is the room: the first entry is ROOM 1. Each room has the WAV file of the left
speaker and of the right speaker, file name only (no path), and an optional room gain:

```yaml
# binaural room responses, index 0 = ROOM 1, at most 5 rooms (more are ignored)
# label: name of the room, shown next to its led in the room view
# left: the response of the left speaker (-30°), right: of the right speaker (+30°)
# both files have 2 channels: 0 = left ear, 1 = right ear
# gain: optional room gain in dB on the BRR_IN paths, default -6
- label: Room 1
  left: BRIR_R02_P1_E0_A-30.wav
  right: BRIR_R02_P1_E0_A30.wav
- label: Room 2
  left: …
  right: …
  gain: -4.5
```

- `left`, `right`: required, a room without one of them is skipped with a warning.
- `gain`: optional, default -6 dB (the gain phase 1 started with).
- `label`: optional, default `Room <n>`. The label of its LED in the ROOM view (see CONFIGURATION_PLAN.md).
- At most 5 rooms (the 5 LEDs of the ROOM view); entries after the fifth are ignored with a
  warning.

The directory of the files is a constant in the backend for now:
`BRR_COEFFS_DIR = '/usr/share/camilladsp/coeffs'` (the path the WAV files are in on the Pi).

### Mapping to the config

| Part | Set to | Channel |
|---|---|---|
| Filter `BRR_L_in_L_ear` | `left` | 0 |
| Filter `BRR_L_in_R_ear` | `left` | 1 |
| Filter `BRR_R_in_L_ear` | `right` | 0 |
| Filter `BRR_R_in_R_ear` | `right` | 1 |
| Mixer `BRR_IN`, all 4 paths | `gain` | |

For the filters only the `filename` changes (`BRR_COEFFS_DIR` + file name), the channels stay as
they are. The gain is set on all sources of `BRR_IN`
(`mixers.BRR_IN.mapping[*].sources[*].gain`).

### Backend

- Load `config/rooms.yml` at startup (next to `headbox.yml`, the same way the state file is read):
  missing or invalid file → log a warning, no rooms; entries without `left` or `right` are skipped
  with a warning; only the first 5 rooms are used, more are ignored with a warning.
- `room_selection` handler: cycle through the rooms of `rooms.yml` (now hardcoded `>= 5`), send the
  selection to the UI and set the room in CamillaDSP. Without rooms the selection does not change.
- `cdsp.py`: `set_room_selection(room)` sets the `filename` of the four `BRR_*_ear` filters and the
  room gain on the `BRR_IN` paths, then one config update. Warn when a filter or the mixer is
  missing in the running config (as for the crossfeed).
- The room is also set when it is off: bypassed convolutions are not loaded (validated before the
  files were on the Pi) and a bypassed mixer does not change the signal, so this costs nothing and
  the room is right when switched on.
- `_apply_preset`: set the room of the preset's `room_selection`, `room_selection` is a preset
  setting. A stored selection beyond the number of rooms falls back to room 1.
- Changing the impulse responses with the room on reloads the convolution; expect a short dropout.

### UI

- The ROOM view keeps its 5 LEDs (ROOM 1 … ROOM 5). With fewer rooms in `rooms.yml` the select
  button only cycles over the rooms that exist; the LEDs after them stay off.

### Steps

- [x] `config/rooms.yml` with R02 Control Room as ROOM 1, more rooms when the WAV files are there
- [x] Backend: load `rooms.yml` (max 5, optional gain), `BRR_COEFFS_DIR` (`rooms.py`)
- [x] Backend: `room_selection` cycles over the rooms and sets the four filter files and the gain
- [x] Backend: room in `_apply_preset`
- [ ] Copy the WAV files of the other rooms to the Pi (`BRR_COEFFS_DIR`)
- [ ] Listen test: switch rooms with the room on and off, check dropouts and set the gain per room

### Later: load the room after a pause in selecting

Now every press of the select button loads the room files right away: going from ROOM 1 to
ROOM 4 loads ROOM 2 and ROOM 3 on the way, each with a convolution reload (and a short dropout with
the room on).

Maybe later: the select button only moves the selection (LED, state), and the room is loaded once
no new room has been selected for x seconds (for example 1 s). Cycling through the rooms then loads
only the room you stop at. Same pattern as the delayed store of the state (`schedule_store`): every
press restarts the timer, a preset selection or room on/off loads directly.

## Phase 3: backend rules

- [x] Crossfeed and room mutually exclusive: switching one on switches the other off. Both
      changes are sent to the UI and switched in CamillaDSP with one config update
      (`set_pipeline_statuses`).
- [x] State and presets stored before this rule with both on: at startup the room stays on and
      the crossfeed is switched off (`make_exclusive`), so applying a preset never switches both on.
- The crossfeed-off error ("Use of non existing channel 3") is not explained by the channel count:
  a fully bypassed crossfeed validates fine. Retry with the current config; if it happens again,
  check the CamillaDSP log for the step.

## Phase 4: sample rate in the file name

Done together with phase 6 (one release): the `$samplerate$` token only works when the files for
the other rates exist, and the generated files only matter once the filters pick them by rate.

The responses only sound right at the rate they were recorded at (see Findings), and CamillaDSP
does not resample them. There is one file per room, speaker and sample rate. CamillaDSP picks the
file for the running rate.

### Checked (2026-11-10, CamillaDSP 5.0.0, offline with `camilladsp -c` and a local test instance)

- **The rate follows the track.** moOde runs CamillaDSP through the ALSA plugin `alsa_cdsp`
  (`/etc/alsa/conf.d/camilladsp.conf`, `config_cdsp 1`). The plugin restarts CamillaDSP with
  `-r <rate>` when the rate of the source changes. Its `rates` list goes up to 384000 Hz.
  `$samplerate$` resolves to that `-r` rate, not to `devices.samplerate` in the file.
- **A missing file for the running rate:**
  - **Room bypassed:** the file is not read, and the config is valid.
  - **Room active, config loaded at the CamillaDSP start:** CamillaDSP doesn't start
    (`Can't read wav file`). That means **no sound** for that track.
  - **Room active, config sent by the backend:** CamillaDSP rejects the whole config update. The
    room stays off, and so does everything else in the same update (PEQ, crossfeed, …).
- **`config.active()` returns the resolved name** (`…_44100.wav`), not the token. That is harmless:
  a rate change is always a restart, and after it the config is read again (see below).
- **CamillaDSP mostly doesn't run.** `alsa_cdsp` starts it when a track plays and stops it after,
  so the backend can't know the rate in advance.

### Folder `rooms/` in `HEADBOX_COEFFS_DIR`

With one file per rate, 5 rooms × 2 speakers × 4 rates makes 40 files, so they get their own
folder: `HEADBOX_COEFFS_DIR/rooms/`. It is a fixed name, not a new setting. The other files in
`coeffs/` (HpCF and so on) stay where they are.

```
/usr/share/camilladsp/coeffs/rooms/BRIR_R02_P1_E0_A-30_44100.wav   (downloaded, original)
/usr/share/camilladsp/coeffs/rooms/BRIR_R02_P1_E0_A-30_48000.wav   (made with sox)
…
```

- The token is the rate in **Hz** (`44100`), so the file names use Hz.
- `rooms.yml` stays as it is: file names **without** the rate (`BRIR_R02_P1_E0_A-30.wav`), which
  are also the download names. One function maps a name and a rate to the local name
  (`roomfiles.local_name(name, rate)`, now `room_file_name`). The filter path is
  `<COEFFS_DIR>/rooms/<stem>_$samplerate$.wav` (`Room.left_file` / `right_file` in `selections.py`).
- The backend creates `rooms/` when it is missing, but only when the download is enabled
  (`HEADBOX_ROOM_DOWNLOAD`, phase 5). `ReadWritePaths=` on `coeffs` also covers the subfolder,
  so the unit doesn't change.
- `--download-rooms` with `sudo` creates root-owned files, and the service can't add a rate to them
  later. When the cli runs as root and the user `headbox` exists, it hands `rooms/` and the files
  it wrote to `headbox`.
- **0.2.x files** in `coeffs/` (without a rate, not in `rooms/`) are left alone and not migrated.
  The new names are downloaded again, about 1.3 MB. Other configs may still use the old files
  (`V4-ASH-IR R02 Control Room.yml`), so they are never moved or deleted. The README says they can
  be removed by hand.

### moOde removes the execute bit of `rooms/` (found on the Pi, 2026-11-10)

moOde's `CamillaDsp` class runs `fixFileRights()` in its constructor (every CamillaDSP page):
`chmod 666 /usr/share/camilladsp/coeffs/*`. The `*` also matches the `rooms/` folder, which then
has no execute bit, so CamillaDSP (user `mpd`) can't open any room file: `Permission denied
(os error 13)`. The files in the folder keep their mode.

- **Headbox repairs it** (`roomfiles.repair_rooms_dir`, it owns the folder): it only adds the
  missing bits (folder 755, files 644). It runs at startup (before the download) and when CamillaDSP
  rejects an update with the room on and "Permission denied": repair, then the same update again
  with the room. Only when that fails too is the room switched off. Only with the download enabled
  (`HEADBOX_ROOM_DOWNLOAD`), like everything headbox writes in `rooms/`.
- **moOde fix** (in the moOde repository, not committed): `fixFileRights()` only changes the files,
  `find coeffs configs -maxdepth 1 -type f -exec chmod 666 {} +`.

### Backend: no rate check

The backend doesn't check the running rate. CamillaDSP only runs while a track plays: `alsa_cdsp`
starts it when playback opens and stops it when playback closes, so the backend often can't see it.
It also gets a new rate at every track start. A check before switching the room on would be out
of date or impossible most of the time. The protection is in the config file and in how
CamillaDSP answers:

- **`headbox.yml` (installed) keeps the room bypassed.** The 4 `BRR_*` filenames become the
  token path in `rooms/` (now `…/coeffs/BRIR_R02_P1_E0_A+30.wav`, an old V3 name). The room steps
  stay `bypassed: true`. moOde starts CamillaDSP from this file at every track start, so
  CamillaDSP always starts, whatever the rate. The backend switches the room on about 2 s later,
  when it applies the state (`became_active`).
  Risk: someone saves the active config over this file from moOde's CamillaDSP page with the room
  on. A track at a rate without files then has no sound. Say so in the README.
- **Retry without the room when CamillaDSP rejects the update.** When an update with the room on
  is rejected, the backend sends it again with the `brr_*` steps bypassed and logs one line
  (`room off: CamillaDSP rejected the room files (rate without files? HEADBOX_ROOM_RATES)`).
  Without that retry, CamillaDSP would reject the whole update and PEQ, crossfeed and the rest
  would be lost too. `room_enabled` stays `true` in the state, so the room comes back on at the
  next start of a track at a rate that has its files. The retry needs no rate and also works with
  CamillaDSP on another computer.
- **No fix for the resolved name in the cache.** `config.active()` returns `…_44100.wav`, not the
  token, but that doesn't matter: a rate change is always a CamillaDSP restart, and after a restart
  the backend reads the config again. A resolved name in the cache is always the running rate.
  `set_room_selection` writes the token when it applies the state.
- **`room_missing` stays as in phase 5:** a file is missing on disk. That now counts the 44100
  original and every rate of `HEADBOX_ROOM_RATES`. It is checked at startup and after a download or
  a generated file.
- **What the user sees** at a rate without files: the room is off, and the LED stays red. Only the
  log says why. That is acceptable when `HEADBOX_ROOM_RATES` covers what is played. If a sign in
  the UI is wanted later, the retry is the place to send one.

### Steps

- [x] `roomfiles.py`: `rooms/` subfolder, `local_name(name, rate)`, the download writes
      `<stem>_44100.wav`; create `rooms/`; the cli hands the files to `headbox` when run as root;
      the missing check counts all rates
- [x] `selections.py`: `left_file` / `right_file` → `<COEFFS_DIR>/rooms/<stem>_$samplerate$.wav`
- [x] `cdsp.py`: send the update again without the room when it is rejected with the room on. The
      wanted room state is kept (`_room_enabled`): the next room selection switches the room on
      again, also after the files of the selected room arrived
- [x] `config/headbox.yml`: token paths in `rooms/` (room 1 of `rooms.yml`), room steps bypassed.
      Also fixed: `BRR_R_in_R_ear` read channel 0 (left ear) of the right speaker since phase 1, now
      channel 1 like `ir_r_input_r_ear` in the source
- [x] Tests: local name, token path, missing check over the rates, retry without the room after
      a rejected update (fake client, `tests/test_cdsp_room.py`)
- [x] Check with `camilladsp -c -r <rate>` (offline, scratch config, 2026-11-10): the shipped config
      with the room on is valid at 44100, 48000, 88200 and 96000, rejected at 192000; with the room
      bypassed valid at 192000. Against a local CamillaDSP (stdin/stdout): at 48000 the room goes
      on with the `_48000` file, at 192000 the update is sent again without the room and the PEQ
      still applies
- [ ] On the Pi (with go-ahead): play 44.1 / 48 / 96 kHz with the room on → it plays and the room
      is on; 192 kHz → it plays, the room is off, the rest of the state is applied, and there is a
      log line
- [x] README: don't save the active config over `headbox.yml` with the room on
- [x] Update the comment in `rooms.yml` (file names without the rate, stored in `rooms/`)

## Phase 5: download the room files

The room files are not in this repository (the dataset is CC BY-NC-SA 4.0, and the WAVs would
only bloat the repo). The backend downloads the files the rooms in `rooms.yml` need, so a new Pi or a
new room in `rooms.yml` needs no copying by hand.

This replaces the earlier plan of a separate script run with `sudo`. The backend stays
offline-safe: the download runs in the background, never delays the startup, and gives up after
5 minutes without network.

The service user (`headbox`) has write permission in `HEADBOX_COEFFS_DIR`: on moOde the folder is
`drwxrwxrwx root root` (checked on the Pi, 2026-11-09), so the package does not change its owner or
mode. Files the backend downloads are owned by `headbox`.

### `headbox.service`: write access to the coeffs folder

`ProtectSystem=strict` makes all of `/usr` read-only for the service, so the coeffs folder must be
listed in `ReadWritePaths=`, whatever its permissions are:

```ini
# room files downloaded by the backend (HEADBOX_COEFFS_DIR, BRIR_PLAN.md phase 5)
ReadWritePaths=-/usr/share/camilladsp/coeffs
```

- The `-` prefix: a missing folder (CamillaDSP not installed yet) does not stop the service from
  starting; the download then fails and is reported like any other write error.
- systemd does not expand environment variables in `ReadWritePaths=`, so the unit has the default
  path. With another `HEADBOX_COEFFS_DIR` in `/etc/headbox/headbox.conf`, add that path with a
  drop-in (`sudo systemctl edit headbox`):

  ```ini
  [Service]
  ReadWritePaths=-/other/coeffs
  ```

  Document this in the README and next to `HEADBOX_COEFFS_DIR` in `headbox.conf`.
- A write error (read-only file system, permission denied) is not retried: it is logged once with
  a hint to `ReadWritePaths=` and the folder permissions, the room stays missing.

### Source

The ASH-IR dataset on GitHub, `ShanonPearce/ASH-IR-Dataset`, folder `BRIRs/<room>/`, 2 channels,
44.1 kHz:

```
https://raw.githubusercontent.com/ShanonPearce/ASH-IR-Dataset/<commit>/BRIRs/R02/BRIR_R02_P1_E0_A-30.wav
https://raw.githubusercontent.com/ShanonPearce/ASH-IR-Dataset/<commit>/BRIRs/R02/BRIR_R02_P1_E0_A30.wav
```

- `<commit>`: a fixed commit, not `master`, so the files cannot change under us. Now
  `af0d3f51e19cf74dc77a603fd3135a14d8aeb29e` (2024-06-14), part of the `url` in `rooms.yml`.
- The folder is the room number, **not** the whole prefix of the file name: `BRIR_R05A_…` is in
  `BRIRs/R05/`. With a `url` per room this needs no rule in the code, the `url` names the folder.
- Checked in the dataset (2026-10-25): all files of the current `rooms.yml` exist under these
  names (`R01` … `R04`, `R05/BRIR_R05A_…`), the right speaker is `A30`.

### `config/rooms.yml`

New optional field per room: `url`, the base url of the room's files. The file is downloaded from
`<url>/<left>` and `<url>/<right>` and stored under the same name in `HEADBOX_COEFFS_DIR`.

```yaml
# url: optional, the base url of the left and right file, they are downloaded at startup when
#   missing in HEADBOX_COEFFS_DIR. Without a url nothing is downloaded (copy the files by hand).
- label: Room 1
  left: BRIR_R01_P1_E0_A-30.wav
  right: BRIR_R01_P1_E0_A30.wav
  url: https://raw.githubusercontent.com/ShanonPearce/ASH-IR-Dataset/af0d3f51e19cf74dc77a603fd3135a14d8aeb29e/BRIRs/R01
- label: Room 5
  left: BRIR_R05A_P1_E0_A-30.wav
  right: BRIR_R05A_P1_E0_A30.wav
  url: https://raw.githubusercontent.com/ShanonPearce/ASH-IR-Dataset/af0d3f51e19cf74dc77a603fd3135a14d8aeb29e/BRIRs/R05
```

- `url`: optional, `http://` or `https://`, a trailing `/` is allowed. Without a `url`, or with an
  invalid one (warning), the room's files are not downloaded.
- `left`, `right`: now that the backend writes them, they must be plain file names: no `/`, no
  `..`, ending in `.wav`. A room with another name is skipped with a warning (also without `url`).
- Remote name and local name are the same now. When phase 4 is picked up the local name becomes
  `<stem>_44100.wav`; keep that mapping in one function so phase 4 only changes that.

### Backend: download at startup

New module `backend/headbox/roomfiles.py`:

- **Missing:** a file that does not exist in `HEADBOX_COEFFS_DIR`, or is empty (0 bytes). Each
  file once, also when two rooms share it.
- **Start:** a background task at startup, the same way as `cdsp_monitor` (aiohttp `cleanup_ctx`
  in `main.py`), cancelled on shutdown. Nothing missing, or no `url`, → the task ends right away.
- **Download:** aiohttp, binary, one file at a time, with a timeout per file. `autoeq.fetch` is for
  text; the download is a small own function with the same error handling.
- **Atomic:** write to `.<name>.part` in `HEADBOX_COEFFS_DIR`, check it, then `os.replace` to the
  final name, so CamillaDSP never reads a half file. Leftover `.part` files are removed at start.
- **Check:** Python's `wave` module: a valid WAV with 2 channels and 44100 Hz. Otherwise the
  file is discarded and reported.
- **Retry, 5 minutes:** a network error (no connection, DNS, timeout) is retried with a growing
  delay (15 s, 30 s, 60 s, …) until 5 minutes after the startup; then the task gives up until the
  next restart. No retries without network after that, to save resources. A 404 or an invalid
  file is not retried (it does not get better), the other files go on.
- **Log:** one line per downloaded or failed file, and one summary at the end
  (`3 room files downloaded, 1 failed, 1 still missing`).
- **After a room's files arrived:**
  - send the new missing state to the UI (see below);
  - when it is the selected room, call `set_room_selection` again: the earlier config update with
    the missing file was rejected by CamillaDSP, now the room loads without a user action.

### Backend → UI: missing state

- New event `room_missing` (backend → UI): a list of booleans, one per room in the order of
  `room_labels`, `true` when one or both files of the room are missing.
- Sent on connect (next to `room_labels`) and to all clients when it changes (a download finished).
- The state is checked at startup (file exists and not empty) and updated by the download task.
  Without download (no `url`) it is only checked at startup; a file copied by hand shows after a
  restart.

### UI: room view

- **Broken icon:** right of the room label, a small "broken" icon (inline SVG, for example a broken
  link or a file with a cross) when `room_missing[index]` is `true`. Tooltip: "room files missing".
- **Orange LED:** the LED of the selected room is orange instead of red when its files are missing
  (the room cannot be loaded). LEDs of rooms that are not selected stay off, with the icon only.
- `Led.svelte`: new optional prop `warning` (orange when on). The LEDs are images
  (`ledred_s.png`, `ledredoff_s.png`), so add `ledorange_s.png`, made from `ledred_s.png` with a
  hue shift (ImageMagick `-modulate`), so it looks the same as the red one.
- `state.svelte.ts` / `socket.ts`: `labels.roomMissing`, filled from `room_missing`.

### `--download-rooms`

For when the service user cannot write in `HEADBOX_COEFFS_DIR`, or to download by hand:

```
sudo env HEADBOX_CONFIG_DIR=/etc/headbox python3 /usr/share/headbox/backend/main.py --download-rooms
```

`HEADBOX_CONFIG_DIR` is needed because outside systemd the installed `main.py` doesn't find
`/etc/headbox` (the open point "running the installed `main.py` by hand" in
DEBIAN_PACKAGE_PLAN.md).

- Parsed in `main.py` before `eventhandlers` is imported, like `--version` (no state is loaded,
  no server is started).
- Uses the same `roomfiles.py`: loads `rooms.yml`, downloads what is missing, one attempt, no
  5-minute retry; prints a line per file and the summary.
- Exit code 0 when no room file is missing afterwards (also of a room without `url`), otherwise 1.
- Only downloads: no state, no server, nothing else is written (`roomfiles.download_rooms_cli`).
- A running service does not notice the new files until it is restarted (the missing state is
  only checked at startup, see above).

### CamillaDSP on another computer (0.2.1)

Headbox may run on another computer than CamillaDSP (`HEADBOX_CDSP_HOST`). `HEADBOX_COEFFS_DIR` is
then a folder on the CamillaDSP computer: headbox only passes it to CamillaDSP. 0.2.0 checked and
downloaded into that path on its own computer: without that folder every room showed the broken
icon (and the orange LED), with it the files went to the wrong computer.

**Detection: does `HEADBOX_COEFFS_DIR` exist on this computer?** If it does, the room files are
here; if not, CamillaDSP is on another computer. Not detected from `HEADBOX_CDSP_HOST` (for
example by binding to its address): CamillaDSP is often not running, which would give wrong
results. Checked once at startup, like the missing state.

**Setting `HEADBOX_ROOM_DOWNLOAD`** (`settings.py`, `headbox.conf`, README):

| Value | Download | Missing check (icon, orange LED) |
|---|---|---|
| `auto` (default) | when `HEADBOX_COEFFS_DIR` exists | when `HEADBOX_COEFFS_DIR` exists |
| `on` | always; a missing folder is a write error (logged, not retried) | always; a missing folder: all rooms missing |
| `off` | never | when `HEADBOX_COEFFS_DIR` exists |

- Another value: warning, `auto`.
- No check: `room_missing` sends `false` for every room, the room view looks like 0.1.0.
- `auto` without the folder: one info line in the log (`no room download: "<dir>" doesn't exist
  on this computer, CamillaDSP is on another one`).
- `--download-rooms` is an explicit request and ignores the setting. Without the folder it does not
  try: an error line and exit code 1.
- `on` without the folder: nothing is downloaded (it can't be stored), the files count as failed.
- Code: `roomfiles.download_mode()` (the setting, checked), `roomfiles.files_here()`,
  `roomfiles.check_rooms()` (the missing state, all `false` without check).

### Docs

- `README.md`: the `url` field of `rooms.yml`, the background download, the licence of the
  ASH-IR dataset (CC BY-NC-SA 4.0: the files are downloaded by the device, not distributed with
  headbox).
- `config/rooms.yml`: comment for `url`, `url` added to the current rooms.

### Steps

- [x] `rooms.yml`: `url` per room (fixed commit), comment
- [x] Backend: `url` and file-name check in `load_rooms`
- [x] Backend: `roomfiles.py`: missing check, download task (temporary file + rename, WAV check,
      5-minute retry), started from `main.py`
- [x] Backend: `room_missing` event, re-apply the selected room after its files arrived
- [x] UI: broken icon next to the label, orange LED (`ledorange_s.png`, `Led` prop `warning`)
- [x] Tests: missing / existing / empty file, 404, invalid WAV, rejected file name, network
      error retry until the 5-minute limit (local aiohttp test server, no internet)
- [ ] On the Pi: remove a room file, restart → downloaded, room loads; without network → icon and
      orange LED, task stops after 5 minutes
- [x] `headbox.service`: `ReadWritePaths=-/usr/share/camilladsp/coeffs`; note on the drop-in in
      `headbox.conf`
- [ ] Package test: install, remove a room file, restart → downloaded by the service (no
      read-only file system error)
- [x] Docs: README (also the drop-in for another `HEADBOX_COEFFS_DIR`)
- [x] Run from the repository with temporary folders (CamillaDSP not reachable): missing files
      downloaded from GitHub, 404 not retried, broken icon and orange LED shown, the selected room
      set again after its file arrived
- [x] `--download-rooms`
- [x] 0.2.1: `HEADBOX_ROOM_DOWNLOAD` (`auto` / `on` / `off`), no download and no missing check
      without `HEADBOX_COEFFS_DIR` on this computer (`auto`), `--download-rooms` stops without it
- [x] 0.2.1: tests (the three values, folder present and missing, the cli without the folder)
- [x] 0.2.1: docs (README, `headbox.conf`), version and package

## Phase 6: resample with sox

Done with phase 4. The backend makes the files for the other rates from the downloaded 44.1 kHz
originals. That happens in the same background task as the download (phase 5) and in
`--download-rooms`. There is no separate script, so a new rate or a new room needs no manual step.

### Setting `HEADBOX_ROOM_RATES`

In `headbox.conf` (`settings.py`, README):

```sh
# Sample rates (Hz) the room files are made for, besides the 44100 Hz originals (BRIR_PLAN.md
# phase 6). At a rate without files the room is off. Comma separated.
#HEADBOX_ROOM_RATES=48000,88200,96000
```

- **Default:** `48000,88200,96000`. 44100 is always there (the original) and doesn't have to be
  listed.
- **Allowed values:** `48000`, `88200`, `96000`, `176400`, `192000`, `352800` and `384000` (the
  `rates` of `alsa_cdsp`). Spaces are allowed and duplicates are ignored. Another value gets a
  warning and is skipped. An empty value means 44100 only.
- **Checked like `download_mode()`:** `roomfiles.room_rates()`. `settings.py` only reads the string.
- **Rates outside the list:** moOde still plays them, with the room off (the retry in phase 4). For the room
  at a higher rate (176400, 192000, …), add it to `HEADBOX_ROOM_RATES` in `headbox.conf` and
  restart. The missing files are made at startup. Check the CamillaDSP processing load at that
  rate (see Notes).
- **A rate taken out of the list:** its files stay. The backend never deletes room files.

### Generation

- **Which files:** for every `left` and `right` of `rooms.yml` and every rate:
  `rooms/<stem>_<rate>.wav` when it is missing or empty and `rooms/<stem>_44100.wav` is there. Each
  file once, also when two rooms share it.
- **Order:** after the downloads of the task, and also when nothing had to be downloaded. A changed
  `HEADBOX_ROOM_RATES` then works after a restart, even offline. With `HEADBOX_ROOM_DOWNLOAD=off`
  nothing is generated either: the setting covers everything the backend writes in `rooms/`.
- **sox, one file at a time,** `asyncio.create_subprocess_exec`, timeout 30 s:
  `sox <stem>_44100.wav -t wav -b 24 .<stem>_<rate>.wav.part rate -v <rate>`.
  `-t wav` because the `.part` name has no `.wav` extension. Then it is checked with `wave`
  (2 channels, the rate) and renamed with `os.replace`. Leftover `.part` files are already removed at
  start (phase 5).
- **Errors:** a sox error or a failed check is logged, and the other files go on. It is not retried
  (it won't get better). Without `sox` there is one warning (`sox not found: only 44100 Hz room
  files`), and the rest works as before.
- **sox in the package:** `Recommends: sox` in `debian/control`. moOde installs it anyway
  (`/usr/bin/sox`, also used by moOde itself), and headbox works without it at 44.1 kHz.
- **After a generated file:** like a download, `room_missing` is sent again, and the selected room
  is set again when its files are complete now (as in phase 5).
- **Log:** one line per file, and the summary of phase 5 gets the generated files
  (`10 room files downloaded, 30 made, 0 failed`).
- **CPU:** 30 sox runs of 0.5 s files take a few seconds on a Pi 5, in a subprocess, so the event
  loop isn't blocked. The service runs them at the normal priority. Use `nice` only if the audio
  stutters while they run.

### Notes

- **Level (measured 2026-11-10):** all 10 current files stay below 0.87 FS at 48 and 96 kHz with
  `rate -v`, so there is no clipping. sox's clip warning (stderr) is still logged. The room gain stays
  valid for all rates. Peak values differ a little per rate (the peak falls between samples), but
  the energy is the same.
- **Length:** the response stays 500 ms, so the number of taps grows with the rate: 22050 at
  44.1 kHz, 48000 at 96 kHz (2.2×), 96000 at 192 kHz. Check the processing load at 96 kHz, and at
  192 kHz if that is added. A larger chunksize may be needed at 192 kHz.
- **Upsampling adds nothing above 22 kHz.** That is fine: the room only has to sound the same at
  the other rates.
- **CamillaDSP on another computer:** nothing is generated there (the same rule as the download).
  The README says which files `rooms/` on that computer needs: `<stem>_<rate>.wav` for every rate,
  made with the sox command above.

### Steps

- [x] `settings.py` / `headbox.conf`: `HEADBOX_ROOM_RATES`, `roomfiles.room_rates()` with the check
- [x] `roomfiles.py`: generate after the download (task and cli), `.part` + check + rename,
      `room_missing` / re-apply after a generated file, summary
- [x] `debian/control`: `Recommends: sox`
- [x] Tests: the rate list (default, invalid, empty, duplicates), generation with a small test
      WAV (skipped without sox), existing files kept, sox missing, sox failure
- [x] Run from the repository with temporary folders (2026-11-10): `--download-rooms` downloaded
      the 10 originals and made 30 files in 3 s, `soxi`: 2 channels, 24 bit, 48000 samples at 96 kHz
- [ ] On the Pi: listen test at 48 kHz vs 44.1 kHz with the same room
- [ ] CamillaDSP processing load at 96 kHz
- [x] Docs: README (`rooms/`, `HEADBOX_ROOM_RATES`, 0.2.x files can be removed, remote
      CamillaDSP), `headbox.conf`

## Open questions

- ~~Is -6 dB a good starting point for the room gain?~~ Measured (2026-11-10): with -6 dB the rooms
  are 0.3 to 2 dB louder than without the room for centred sound (RMS of pink noise, the same in
  left and right; for uncorrelated left and right 0 to 1.5 dB softer). `rooms.yml` now has a gain per
  room that levels them: R01 -6.8, R02 -6.3, R03 -8.0, R04 -7.1, R05A -7.6 dB. Fine-tune by ear.
- Room list for phase 2: which ASH-IR rooms (and speaker angles)?
