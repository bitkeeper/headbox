# <img src="ui/public/logo.svg" alt="" width="40" height="40" align="top" hspace="8">Headbox

- [Headbox](#headbox)
  - [Features](#features)
  - [CamillaDSP setup](#camilladsp-setup)
  - [Crossfeed modes and rooms](#crossfeed-modes-and-rooms)
    - [Crossfeed modes: `config/crossfeed.yml`](#crossfeed-modes-configcrossfeedyml)
    - [Rooms: `config/rooms.yml`](#rooms-configroomsyml)
  - [Sources](#sources)
    - [Buttons and LEDs](#buttons-and-leds)
    - [`config/sources.yml`](#configsourcesyml)
  - [USB sound card (USB OTG)](#usb-sound-card-usb-otg)
  - [Layout](#layout)
  - [Development](#development)
  - [Debian package](#debian-package)
  - [Credits](#credits)

Headbox is a touch control surface for listening with headphones, built on
[CamillaDSP](https://github.com/HEnquist/camilladsp) 5.x.

I wanted to change the sound easily while listening: switch on crossfeed, put the music in a room, adjust the EQ or the stereo width,
and hear the result right away. CamillaDSP can do all of that, but its user interface is too
technical for quick changes in the middle of a song. Headbox puts these settings on one screen
and stores favourite combinations as presets.

The interface looks like a piece of hardware, with knobs, buttons and LEDs. That is because the
touch screen was first meant as a prototype for a real, physical device. The touch screen turned
out to work well, and it allows things a physical device can't, such as the EQ editor, so it
stayed. The style is based on the well-known red Nord keyboards and synthesizers.

It runs on a 1920×550 touch display. A Python backend keeps the settings and drives CamillaDSP;
the UI in the browser shows them and sends the changes.

## Features

![The main screen](docs/images/main.png)

From left to right on the main screen:

**Listening**
- **Mode**: mono and phase invert.
- **Gain**: extra gain from -12 to +6 dB.
- **MS matrix**: makes the stereo image wider or narrower (±12 dB).
- **Crossfeed**: blends some of each channel into the other ear for a more natural stereo image.
  There are five modes, from Mild to Strong (including Jan Meijer and Chu Moy), and a feedback
  knob of ±12 dB for fine tuning. Crossfeed and room exclude each other: switching one on
  switches the other off.
- **Room**: hear your headphones as speakers in a real room. Choose one of five rooms.
- **EQ**: a 10-band parametric EQ (low shelf, 8 peaking bands, high shelf) with a preamp.  Each band's frequency, Q and
  gain can be changed in the EQ editor, with a live frequency response graph. Single bands can
  be switched off or reset to the profile. Or use it as a simple graphic EQ with ten sliders.

**Control**
- **Status**: an LED shows whether CamillaDSP is offline, running another configuration, or
  running the headbox configuration (see [CamillaDSP setup](#camilladsp-setup)).
- **Source**: switch between up to four audio sources, by default moOde and USB (the Pi as a USB
  sound card for a pc). See [Sources](#sources).
- **Balance**: ±12 dB between left and right.
- **Volume and mute**. They follow CamillaDSP: a change with moOde's volume knob or in the
  CamillaDSP GUI shows in headbox within half a second.
- **Presets**: six presets. One holds all the listening settings above. STORE saves the current
  settings in a slot. The preset LED dims when the settings differ from the stored preset.
- **Levels**: live left/right level meters with peak hold, for the input (before processing) or the output (after processing).


**PEQ Editor**

![The EQ editor](docs/images/peq-editor.png)

Open the editor with EDIT in the EQ box on the main screen; CLOSE returns to the main screen.

- **Graph**: the response of the whole EQ (white line) from 20 Hz to 20 kHz, ±12 dB, and the
  curve of the selected band (red, with the area to 0 dB filled). Every band has a numbered
  marker at its frequency and gain; tap a marker to select the band. When the EQ is off, the
  white line is dashed grey.
- **Bands**: below the graph, the 10 bands with their type (LS low shelf, PK peaking, HS high
  shelf), frequency and an LED that shows whether the band is on. The button below a band
  selects it.
- **Selected band**: three knobs for frequency (20 Hz to 20 kHz), Q (0.1 to 10) and gain (±12 dB).
  ON switches the band on or off, RESET puts it back to the value of the profile.
- **Output**: the preamp (-12 to 0 dB) and ON, which switches the whole EQ on or off.
- **Exact values**: long press a knob (or double click it with a mouse) to type in a value.
- **Profiles**: the list of named EQ settings, with STORE and DELETE (see Profiles below).

All changes are heard right away and are stored in the preset, like every other setting: the
preset LED dims when the EQ differs from the stored preset.

**GEQ Editor**

![The graphic EQ editor](docs/images/geq-editor.png)

A simpler way to edit the same 10 bands: a graphic EQ with ten sliders from 31 Hz to 16 kHz, with
only the gain to set. GEQ in the editor switches to it and back. It takes the place of the parametric
EQ, because both use the same bands.

- **Graph**: the response of the whole EQ, as in the PEQ editor, above the sliders.
- **Sliders**: drag the handle, in steps of 0.1 dB (±12 dB); it hangs at 0 dB. A tap above the handle
  is 0.1 dB up, below it 0.1 dB down. A double tap on the handle sets it to 0 dB.
- **Bands**: four starting points, to adjust from there: BASS (more low end), WARM (softer, less
  sharp), CLEAR (voices and detail) and LOW VOL (for listening at a low volume). The LED shows the one
  the sliders are at; tap it again to go back to your sliders from before. ALL FLAT sets all sliders
  to 0 dB.
- **Output**: the preamp is set automatically, so boosting doesn't clip; a boost makes the music a bit
  softer overall. ON switches the whole EQ on or off.
- **Switching**: from GEQ to PEQ all values stay, and GEQ goes back as long as no frequency or Q is
  changed. From another parametric EQ it starts flat: press GEQ twice. The volume doesn't jump: the
  old preamp stays until you move a slider.
- **Profiles**: each profile keeps its mode (the PEQ or GEQ tag in the list), and loading it switches
  to that mode.

**Profiles**

A profile is a named set of the 10 bands and the preamp, for example the AutoEq correction of a
headphone. A preset keeps its own copy of the EQ values and remembers the profile they are based
on, shown in the title of the graph and in the EQ box of the main screen (CUSTOM when there is
none).

- **Load**: tap a profile in the list. Its values replace the current EQ; tap it again to undo
  your changes.
- **Changed**: when the EQ differs from its profile, the editor shows an amber CHANGED in the graph
  title and in the list, an amber frequency on each band that differs, an amber mark at the preamp
  and the curve of the profile as a dashed line behind the white one. RESET on a band only changes
  something on a marked band. These marks are only in the editor.
- **Store**: press STORE (its LED lights), then tap a profile to overwrite it, or + NEW to make a
  new one. A new profile gets a numbered name (HD 800 S (2)) and the name bar opens at once; OK
  renames it, CANCEL keeps the numbered name. Press STORE again to cancel.
- **Rename**: long press a profile (or double click it with a mouse) and type the name: 1 to 20
  characters, not used by another profile.
- **Delete**: press DELETE, then tap the profile. Presets that were based on it keep their values
  and show CUSTOM.
- **AutoEq**: press AUTOEQ (its LED lights) and type a model (`hd 800 s`, `hd800s` or
  `senn 800`). The list shows the matching [AutoEq](https://github.com/jaakkopasanen/AutoEq)
  results, the recommended measurement per model, with the measurement source; tap one to
  import it as a new profile. The search bar closes, and once the profile is created the list
  shows the profiles again, the new one named after the model without the brand; hold it to
  rename it. The import doesn't change the EQ: load the profile to hear it. CANCEL in the search
  bar, or AUTOEQ again, returns to the profiles.

Storing a profile doesn't change the presets that are based on it: a stored preset never changes by
itself. Load the profile in such a preset and store the preset to take over the new values.

The profiles are in `data/peq.yml` (not in git). The backend creates it with the HD 800 S (rtings)
profile when it doesn't exist. An entry without an `id` gets one at the next start.

**AutoEq import**

The Pi needs internet to search and import AutoEq. Nothing of AutoEq is installed: at the first
search the backend downloads the list of recommended results (about 0.5 MB) to
`data/autoeq/README.md`; REFRESH in the search downloads it again, its date is shown. Searching
works without internet once the list is there, importing a result downloads its parametric EQ
(less than 1 kB). The AutoEq filters fit the headbox bands one to one: band 1 the low shelf, bands
2 to 9 the peaking filters by frequency, band 10 the high shelf. A gain beyond ±12 dB is set to
±12 dB, and the search shows which values were changed (about 8% of the AutoEq results have such a
filter).

Without internet on the Pi, import on a pc and copy the entry to `data/peq.yml` on the Pi while
the backend is stopped:

```sh
cd backend
python tools/autoeq_import.py "HD 800 S"                                # from GitHub
python tools/autoeq_import.py "HD 800 S" --from C:\data\work\AutoEq\results   # from a clone
python tools/autoeq_import.py "hd 800" --pick 3 --name "HD800 SDR"      # one of several matches
```

`HEADBOX_AUTOEQ_URL` sets where the backend gets the AutoEq results: GitHub by default, a
different url (e.g. a fixed commit) or a local directory.

**Own AutoEq profile from autoeq.app**

[autoeq.app](https://autoeq.app/) makes a correction with your own target (bass, tilt, limits).
Upload its export with BROWSE in the AutoEq search bar, or drop the file on the bar or the list.
BROWSE only shows when the headbox is used with a mouse, so from a pc, not on the touch screen.
The Pi doesn't need internet for this. Settings in autoeq.app:

- **Equalizer:** *Equalizer APO*, parametric EQ. The headbox reads that format only: a
  `Preamp: … dB` line and `Filter n: ON PK Fc … Hz Gain … dB Q …` lines (the same as the
  `ParametricEQ.txt` of the AutoEq results). GraphicEQ and other formats are refused.
- **Filters:** the default 10 filters: a low shelf at 105 Hz, 8 peaking filters and a high shelf
  at 10 kHz, exactly the headbox bands. Fewer also work: at most 1 low shelf, 1 high shelf and
  8 peaking filters; a band without a filter is switched off. More peaking filters, or other
  filter types (low pass, high pass, notch), are refused.
- **Maximum gain:** 12 dB, then nothing has to be changed to fit the ±12 dB of the bands.

The profile is named after the file (`Sennheiser HD 800 S ParametricEQ.txt` → HD 800 S) and its
source is autoeq.app; hold it (or double click it) to change the name. Files larger than 16 kB
are refused (a parametric EQ file is less than 1 kB).

An entry of `data/peq.yml`, with the bands ordered by frequency:

```yaml
- id: hd800s-rtings
  name: HD 800 S
  source: rtings
  gain: -6.3
  bands:
  - {freq: 105, q: 0.7, gain: 6.4, enabled: true}
  - {freq: 54, q: 3.82, gain: 0.7, enabled: true}
  # ... 10 bands
```


All screens show the same state, so a change on one appears everywhere. The settings are kept
across restarts.

## CamillaDSP setup

Headbox only works with its own CamillaDSP configuration. Copy or import `config/headbox.yml`
into CamillaDSP and make it the active configuration. Headbox recognizes it by its title
(`Headbox`) and leaves other configurations alone.

The CAMILLADSP LED on the main screen shows the status:

| LED | Meaning |
|---|---|
| gray | no connection with CamillaDSP. With the moOde source this is also the case when no audio is playing; with an Alsa source (such as USB) CamillaDSP runs all the time, so the LED stays green. |
| orange | CamillaDSP is running, but `headbox.yml` is not the active configuration |
| green | CamillaDSP is running with `headbox.yml`; the headbox settings are applied |

## Crossfeed modes and rooms

The crossfeed modes and the rooms are read from two files in `config/`. Both are a list in which
the first entry is the first LED on the screen. Some rules apply to both:

- At most five entries are used; the rest is ignored.
- An invalid entry is skipped and the entries after it move up one LED. The backend log names
  the entry.
- The `label` of an entry is the name next to its LED. The screen shows one LED per entry.
- The files are read when the backend starts. Restart the backend after a change.

### Crossfeed modes: `config/crossfeed.yml`

Crossfeed works like [bs2b](https://bs2b.sourceforge.net/): a low-passed copy of each channel is
mixed into the other ear, the way you hear speakers. Each mode has two values:

| Field | Meaning |
|---|---|
| `label` | name of the mode |
| `freq` | cut frequency of the low-pass filter on the cross path, in Hz. Typical values are 650 to 700. |
| `level` | crossfeed level in dB, a positive number as in bs2b. A lower value gives a stronger crossfeed. |

```yaml
- label: Chu Moy
  freq: 700
  level: 6
```

Both values must be positive. The feedback knob on the screen adjusts the level of the selected
mode by ±12 dB: turned up, the crossfeed gets stronger (a lower level). The level stays within
bs2b's range of 1 to 15 dB, so at the ends of the knob some modes don't change any further.
Headbox lowers the volume automatically so that the crossfeed never clips.

### Rooms: `config/rooms.yml`

A room makes your headphones sound like a pair of speakers in a real room. It uses binaural room
impulse responses (BRIRs): recordings, at both ears, of how a speaker in that room sounds. Each
room needs two WAV files, one for each speaker:

| Field | Meaning |
|---|---|
| `label` | name of the room |
| `left` | WAV file of the left speaker, at -30° |
| `right` | WAV file of the right speaker, at +30° |
| `gain` | optional room gain in dB, default -6. Lower it if the room clips. |
| `url` | optional base url of the two files, see below |

```yaml
- label: Room 1
  left: BRIR_R01_P1_E0_A-30.wav
  right: BRIR_R01_P1_E0_A30.wav
  gain: -6
  url: https://raw.githubusercontent.com/ShanonPearce/ASH-IR-Dataset/af0d3f51e19cf74dc77a603fd3135a14d8aeb29e/BRIRs/R01
```

Each WAV file has two channels: channel 0 is the left ear, channel 1 the right ear. Give only the
file name (`*.wav`, no folder). The files are 44.1 kHz.

**Sample rates.** A room only sounds right at the sample rate it was recorded at, and moOde starts
CamillaDSP at the rate of each track. So there is one file per room file and rate, in
`/usr/share/camilladsp/coeffs/rooms` on the CamillaDSP device (`HEADBOX_COEFFS_DIR` + `rooms/`),
with the rate in Hz in the name: `BRIR_R01_P1_E0_A-30_44100.wav`, `BRIR_R01_P1_E0_A-30_48000.wav`, …
CamillaDSP picks the file of the rate it runs at (`$samplerate$` in the file name of the filter).
`rooms.yml` keeps the name without the rate.

Headbox makes the files for the other rates with `sox` from the 44.1 kHz original, at startup,
after the download: 48000, 88200 and 96000 Hz by default. `HEADBOX_ROOM_RATES` in
`/etc/headbox/headbox.conf` sets the list (comma separated, out of 48000, 88200, 96000, 176400,
192000, 352800 and 384000; 44100 is always there). For the room at a higher rate, add it and
restart headbox; check the CamillaDSP processing load at that rate. Files of a rate you remove from
the list are kept. Without sox only the 44.1 kHz files are there.

At a rate without files the room switches off: CamillaDSP refuses a config with a missing file,
so headbox sends the config again without the room, and the rest of the settings still apply.
`headbox.yml` keeps the room switched off in the file, so CamillaDSP always starts, whatever the
rate; headbox switches the room on after the start. **Don't save the active config over
`headbox.yml` from moOde's CamillaDSP page while the room is on:** a track at a rate without room
files would then have no sound.

moOde runs `chmod 666` on everything in `coeffs/` (its CamillaDSP pages do this), which also hits
the `rooms/` folder: without its execute bit CamillaDSP can't open any room file. Headbox repairs
that: at startup, and when CamillaDSP rejects the room with "Permission denied" it restores the
folder's access and loads the room again. By hand: `sudo chmod 755 /usr/share/camilladsp/coeffs/rooms`.

Headbox 0.2 stored the room files in `coeffs/` itself, without the rate. They aren't used any more
and can be removed by hand (`BRIR_*.wav` in `/usr/share/camilladsp/coeffs`, not in `rooms/`).

**Downloading the files.** At startup headbox downloads, in the background, the files of the rooms
with a `url` that are missing: `<url>/<left>` and `<url>/<right>`, stored as
`rooms/<name>_44100.wav`. Each download is checked (a WAV file with 2 channels at 44.1 kHz) before
CamillaDSP can use it, and so is each file sox makes. Without network headbox retries for
5 minutes after starting, then it stops until the next restart. A file that is not found is not
retried. Without a `url`, copy the 44.1 kHz files to `rooms/` yourself, named `<name>_44100.wav`;
headbox makes the other rates.

To download them by hand, for example when the service can't write to the folder, run the
download once from the command line. It only downloads and makes the files of the other rates (no
server), and exits with 0 when no room file is missing afterwards, else with 1. Run with `sudo`,
it gives `rooms/` and its files to the `headbox` user, so the service can add files later. It ignores `HEADBOX_ROOM_DOWNLOAD`, but stops with 1 when
the folder doesn't exist on this computer:

```sh
sudo env HEADBOX_CONFIG_DIR=/etc/headbox python3 /usr/share/headbox/backend/main.py --download-rooms
```

Add `HEADBOX_COEFFS_DIR=...` after `env` when you changed it in `/etc/headbox/headbox.conf`; the
command line doesn't read that file. Restart headbox afterwards, so the room view shows the new files.

In the room view, a room whose files are missing (at one of the rates) gets a broken-link icon
next to its name. When
that room is selected, its LED is orange instead of red: the room can't be used yet. When the files
of the selected room arrive, headbox loads the room. A file you copy by hand shows after a restart.

**CamillaDSP on another computer.** Headbox only checks and downloads the room files when
`HEADBOX_COEFFS_DIR` exists on the computer headbox runs on. When it doesn't, headbox assumes
CamillaDSP runs on another computer: it leaves the files alone and the room view shows no
broken-link icons. Put the files in `rooms/` on that computer yourself, one per rate:
`sox <name>_44100.wav -b 24 <name>_<rate>.wav rate -v <rate>`. `HEADBOX_ROOM_DOWNLOAD` in `/etc/headbox/headbox.conf` changes this:

| Value | Meaning |
|---|---|
| `auto` | default: check and download only when `HEADBOX_COEFFS_DIR` exists here |
| `on` | always check, download and make the other rates; a missing folder is reported as an error |
| `off` | never download or make files; the files are still checked when the folder exists here |

The service may write only to `/usr/share/camilladsp/coeffs` (`ReadWritePaths=` in the unit). If you
set another `HEADBOX_COEFFS_DIR`, give headbox write access to it as well:

```sh
sudo systemctl edit headbox
# add:
# [Service]
# ReadWritePaths=-/other/folder
```

## Sources

Headbox can switch between up to four audio sources, with one button each in the SOURCE view.
The sources are configured in `config/sources.yml` (installed as `/etc/headbox/sources.yml`).
Headbox comes default with:

- **moOde**: everything moOde plays (MPD, AirPlay, Spotify Connect and the other renderers),
  through moOde's CamillaDSP.
- **USB**: the Pi as a USB sound card for a pc (USB OTG, see
  [USB sound card](#usb-sound-card-usb-otg)).

Other sources are capture devices of the Pi, such as a TOSLINK receiver or a USB audio interface
with a turntable on it. Every source plays through the same `headbox.yml`, so the crossfeed, room,
EQ and the other settings stay the same when you switch.

### Buttons and LEDs

![The source LEDs: red when the selected source plays, orange when its device isn't there](docs/images/source-leds.png)

Press a button to switch to that source. Its LED shows the state:

| LED | Meaning |
|---|---|
| red | the selected source; it plays |
| orange | the selected source, but it can't play now: its device is off or unplugged, or for USB the pc is gone (cable pulled, pc asleep). It plays by itself when the device is back |
| dark | not selected, also when its device is off |

- When you switch away from moOde, headbox pauses (or stops) MPD; when you switch back, MPD plays
  again if it was playing.
- Other players (AirPlay, Spotify Connect and others) are not stopped: one that starts while
  another source plays fails on the busy DAC. Stop it yourself before you switch.
- When a switch fails, for example because the DAC is busy, headbox goes back to moOde.
- With only one source the SOURCE view shows no buttons.
- Your choice is kept across restarts. A source whose device is off at boot waits, orange.

### `config/sources.yml`

A list of at most four sources, in the order of the buttons. Restart headbox after a change;
without the file the default is moOde and USB. The shipped file:

```yaml
- id: moode
  label: moOde
  type: Stdin
  mpd: pause
- id: usb
  label: USB
  type: Alsa
  device: hw:UAC2Gadget
  capture: {stop_on_inactive: false}
  rate_control: Capture Rate
```

| Key | For | Meaning |
|---|---|---|
| `id` | all | letters, digits and `-`; stored as your choice and used in the unit name `headbox-source@<id>.service` |
| `label` | all | the button's label, default the `id` |
| `type` | all | `Stdin` or `Alsa`, see below |
| `mpd` | `Stdin` | optional, `stop` or `pause`: the source is MPD; stopped or paused when another source takes the DAC, played again on return |
| `device` | `Alsa` | the ALSA capture device. Use the card's name, not its number, which changes with the order devices are plugged in: `hw:CARD=<name>,DEV=0` or `hw:<name>` (the names in `arecord -l`) |
| `capture` | `Alsa` | optional, more CamillaDSP capture keys; default `format: S32_LE`, `channels: 2`. The USB gadget's `format` comes from `HEADBOX_USB_BITS` (see [USB sound card](#usb-sound-card-usb-otg)) |
| `rate_control` | `Alsa` | optional, the ALSA control with the rate the sender chose (the gadget's `Capture Rate`), read at the start; when the sender changes the rate, CamillaDSP restarts at the new one |
| `samplerate` | `Alsa` | optional, the fixed rate without `rate_control`, default 44100 |

The two types:

- `Stdin`: CamillaDSP's own capture; on moOde the players through `alsa_cdsp`. At most one, and
  always available.
- `Alsa`: a capture device of the Pi. Headbox swaps its capture into `headbox.yml` and starts its
  own CamillaDSP (`headbox-source@<id>.service`); switching back puts the original capture back.
  It needs CamillaDSP on the Pi and the source units and polkit rule of `system/` (see
  [USB sound card](#usb-sound-card-usb-otg)); without them only moOde is shown.

The sender's clock and the DAC's drift apart a little. At the first switch headbox looks up whether
the device has a pitch control (the USB gadget has one): then CamillaDSP adjusts the device itself and
the samples pass unchanged. Without one (a USB audio interface, a TOSLINK receiver) CamillaDSP's
`Slip` resampler follows the sender's clock: now and then it inserts or drops a single sample under
a short crossfade, without delay and nearly without CPU. There is nothing to set; an old
`rate_adjust` in `sources.yml` is ignored.

A third source, for example a USB audio interface:

```yaml
- id: turntable
  label: Turntable
  type: Alsa
  device: plughw:AVB
  capture: {format: S24_3_LE}
  samplerate: 48000
```

This interface has no `Capture Rate` control (see `amixer -c AVB controls`), so it runs at the fixed
`samplerate`; `rate_control` is only for a device that reports the sender's rate, as the gadget does.

The comment at the top of the file repeats these options. The design is in
[docs/USB_OTG_PLAN.md](docs/USB_OTG_PLAN.md) (phases 9, 10 and 11).

## USB sound card (USB OTG)

The Pi can be a USB sound card for a pc: the pc plays to "Headbox Audio Device" (stereo, by
default 24 bit and 44.1 to 192 kHz), and headbox processes that audio with the same CamillaDSP configuration as moOde.
This is the USB source of the SOURCE view. It needs a Pi with USB OTG on its USB-C port (Pi 4, Pi 5)
and a power/data splitter, so the Pi gets its power on one leg and the pc's data on the other.

**1. The `dwc2` overlay, by hand.** Nothing in headbox changes `config.txt`, which belongs to moOde.
In `/boot/firmware/config.txt`, at the end of the file (moOde's "Do not alter this section", under
`[all]`), add or uncomment:

```
dtoverlay=dwc2,dr_mode=peripheral
```

Keep moOde's section headers intact: when one is missing, moOde restores its default `config.txt`
at boot, without this line. Check the line again after a moOde update. Reboot, then
`ls /sys/class/udc` lists a controller.

**2. The package.** The [Debian package](#debian-package) installs the gadget, the source units
and the polkit rule, and enables `headbox-gadget.service`. After the reboot of step 1:

- `headbox-gadget.service` makes the gadget at boot; `arecord -l` then shows the card `UAC2Gadget`,
  and the pc a new sound card. Without a USB device controller (no `dwc2` overlay, no USB OTG) it
  is skipped: `systemctl status headbox-gadget` says so, and the USB source waits, orange.
- `headbox-source@<id>.service` is the CamillaDSP of an Alsa source. It is not enabled: headbox
  starts and stops it when you switch, which the polkit rule allows the `headbox` user.
- When the pc changes the rate, CamillaDSP stops and the unit starts it again at the new rate,
  read with `amixer` (`alsa-utils`); the music plays again within about 0.7 s. `mpc` is needed for
  `mpd:` in `sources.yml`. The package recommends both, and `polkitd`.

The same units serve every Alsa source of `sources.yml`, not only USB.

**Installed by hand before 0.4.0?** Remove those copies before you install the package: the ones in
`/etc/systemd/system` would hide the package's, and the old polkit rule would stay next to the new.

```sh
sudo systemctl stop headbox 'headbox-source@*'
sudo systemctl disable headbox-gadget.service
sudo rm -f /etc/systemd/system/headbox-gadget.service \
    /etc/systemd/system/headbox-source@.service /etc/polkit-1/rules.d/50-headbox.rules
sudo rm -rf /etc/systemd/system/headbox.service.d /usr/share/headbox/system
sudo systemctl daemon-reload
```

Look in `/etc/systemd/system/headbox.service.d` first: remove only what you added there for
headbox's sources.

**3. Rates, bit depth and the pc's volume, optional.** In `/etc/headbox/headbox.conf`:

| Setting | Default | Meaning |
|---|---|---|
| `HEADBOX_USB_RATES` | `44100,48000,88200,96000,176400,192000` | the sample rates the pc may choose, comma separated, at most 10 |
| `HEADBOX_USB_BITS` | `24` | `16`, `24` or `32`; headbox uses the matching capture format for the USB source |
| `HEADBOX_USB_VOLUME` | `yes` | `yes`: the pc's volume slider and mute drive headbox's volume (-60 to 0 dB in 0.25 dB steps, the knob's range), and headbox's knob moves the pc's slider; the pc sends the audio unchanged. `no`: the pc scales the audio in software, headbox's volume is separate |

There is no resampler: the DAC must play every rate in the list, and at a rate without room files
(`HEADBOX_ROOM_RATES`) the room is off; headbox logs those rates at startup. After a change:

```sh
sudo systemctl stop headbox 'headbox-source@*'
sudo systemctl restart headbox-gadget
sudo systemctl start headbox
```

The pc sees the changed gadget as a new device, so Windows reads the new formats and the volume
control without uninstalling the old one. An invalid value stops the gadget with the reason in
`systemctl status headbox-gadget`.

## Level meters and CPU load

The level meters are redrawn at most 30 times per second. On a slower Pi with a local display a lower
limit leaves more CPU for the audio: set `HEADBOX_METER_FPS` in `/etc/headbox/headbox.conf` (1 to 60,
for a Pi 3 try 20 or 15; 0 switches the meters off) and restart headbox. To change it for one screen
only, add it to the url: `http://<device>:9090/?meter_fps=15`.

## Layout

```
backend/      Python backend (aiohttp + python-socketio, port 9090), see backend/README.md
ui/           touch UI (Svelte 5 + TypeScript + Vite), see ui/README.md
system/       the parts that run as root or as systemd units: the USB gadget, the source units, the polkit rule
config/       CamillaDSP configuration and the selection lists (rooms.yml, crossfeed.yml, sources.yml)
data/         runtime state (state.yml, not committed; state.example.yml shows the format)
debian/       the Debian packaging
docs/         plans and design notes
```

The backend and the UI only talk through socket.io (`/ws/socket.io`). Neither imports code from
the other, so another UI can be built against the same backend. `config/` and `data/` are the
device's configuration and state, not code, so they sit at the root. Only the backend reads and
writes them.

## Development

Each part has its own README with the setup:

- [backend/README.md](backend/README.md#setup): the venv, pycamilladsp and the requirements, the
  `HEADBOX_*` settings.
- [ui/README.md](ui/README.md#quick-start): the dev server on :5173, which proxies `/ws` to the
  backend on :9090, and the build into `ui/dist`, which the backend serves on :9090.

To install headbox on the device, use the Debian package below.

## Debian package

Headbox is a Debian package (`headbox_<version>_all.deb`) for a Pi with moOde (Debian Trixie). It runs the backend as the systemd service `headbox` on the system Python, without a
venv or pip. The packaging is in `debian/`, the design in
[docs/DEBIAN_PACKAGE_PLAN.md](docs/DEBIAN_PACKAGE_PLAN.md).

**Building.** Build on the Pi (or another Debian Trixie machine) with internet: the build runs
`npm ci` for the UI. Install the build tools and the Build-Depends of `debian/control` once.
`nodejs` must be 20.19 or newer; Trixie's own is older, so use the nodesource package.

```sh
sudo apt install build-essential devscripts debhelper dh-python python3 \
    python3-pytest python3-aiohttp python3-yaml
# Node.js >= 20.19, e.g. from nodesource

cd headbox                         # the repository root
dpkg-buildpackage -us -uc -b
```

The `.deb` lands in the parent folder, next to the `.buildinfo` and `.changes`. The build runs
the backend tests (pytest) and the UI tests (vitest); `DEB_BUILD_OPTIONS=nocheck
dpkg-buildpackage -us -uc -b` skips them. Check the result with `lintian ../headbox_*_all.deb`.

**Version.** The version is in three places, and the build stops when they differ:
`debian/changelog`, `VERSION` in `backend/headbox/settings.py` and `version` in
`ui/package.json`. For a release, change all three; `dch -v <version>` adds the changelog entry.

**Installing.**

```sh
sudo apt install ./headbox_<version>_all.deb
```

`python3-camilladsp` comes from the moOde repository, not from Debian, so the package only
installs where that repository is set up. The install creates the `headbox` user, enables and
starts the service, and copies `headbox.yml` to `/usr/share/camilladsp/configs`; make it the active
configuration (see [CamillaDSP setup](#camilladsp-setup)). Every upgrade copies `headbox.yml` again,
because the backend depends on its pipeline: a copy with local changes is kept as
`headbox.yml.dpkg-old`. While an Alsa source (such as USB) plays, Headbox has its capture in that
same `headbox.yml`; selecting moOde, an upgrade and a remove put moOde's capture back.

**Set the output device once, after the first install.** The copied `headbox.yml` has the playback
device of the shipped file (`plughw:2,0`), which doesn't have to be your DAC: without it CamillaDSP
plays to the wrong device or doesn't start.

- **moOde:** open the CamillaDSP configuration screen and press **Apply**. moOde writes the output
  device it has selected into the active configuration.
- **Otherwise:** set `devices.playback.device` in `/usr/share/camilladsp/configs/headbox.yml` by
  hand, or in the CamillaDSP GUI, and apply it.

An upgrade keeps the output device (and its format) of the `headbox.yml` it replaces, so this isn't
needed again. When you choose another DAC in moOde later, press Apply as before.

It also installs the USB gadget, the source units and the polkit rule (see
[USB sound card](#usb-sound-card-usb-otg)); only the `dwc2` overlay in `config.txt` is yours to set.
`polkitd`, `mpc` and `alsa-utils` are recommended: without them the Alsa sources, MPD's pause or
reading the pc's rate for the USB source don't work.

| Where | What |
|---|---|
| `/etc/headbox/headbox.conf` | settings of the service; restart with `sudo systemctl restart headbox` |
| `/etc/headbox/rooms.yml`, `crossfeed.yml`, `sources.yml` | the rooms, crossfeed modes and sources; local changes are kept on upgrade |
| `/var/lib/headbox` | presets (`state.yml`), EQ profiles (`peq.yml`), the AutoEq list, and while an Alsa source plays the base capture of `headbox.yml` (`base_devices.yml`) |
| `/usr/share/headbox` | the backend, the UI build, the shipped `headbox.yml` and `system/` (the gadget and source scripts) |
| `/usr/lib/systemd/system` | `headbox.service`, `headbox-gadget.service` (enabled), `headbox-source@.service` (started by headbox) |
| `/usr/share/polkit-1/rules.d/50-headbox.rules` | lets headbox start and stop the source units |

`sudo apt purge headbox` also removes `/var/lib/headbox` and the copied `headbox.yml`.

## Credits

- [CamillaDSP](https://github.com/HEnquist/camilladsp) by Henrik Enquist does all the audio
  processing.
- [pycamilladsp](https://github.com/HEnquist/pycamilladsp), the CamillaDSP Python library by
  Henrik Enquist, is how the backend controls CamillaDSP.
- The headphone corrections imported in the EQ editor come from
  [AutoEq](https://github.com/jaakkopasanen/AutoEq) by Jaakko Pasanen (MIT license), with the
  measurements of the source shown with each profile (oratory1990, crinacle, Rtings and others).
- The room impulse responses (the BRIR files in `config/rooms.yml`) come from the
  [ASH-IR-Dataset](https://github.com/ShanonPearce/ASH-IR-Dataset) by Shanon Pearce
  (CC BY-NC-SA 4.0). They are not part of headbox: the device downloads them from the dataset.
- The crossfeed filter parameters are calculated as in the `parameter_computation.pl` script of
  [camilladsp-crossfeed](https://github.com/Wang-Yue/camilladsp-crossfeed) by Wang Yue.
- The rotary knob is a Svelte port of
  [react-rotary-knob](https://github.com/hugozap/react-rotary-knob) by Hugo Zapata (MIT license),
  with the input handling of [d3-drag](https://github.com/d3/d3-drag) by Mike Bostock (ISC
  license). The knob skin is the "s10" skin of
  [react-rotary-knob-skin-pack](https://github.com/hugozap/react-rotary-knob-skin-pack) by Hugo
  Zapata (MIT license).

## License

headbox is licensed under the GNU General Public License, version 3 only (GPL-3.0-only); the
full text is in [LICENSE](LICENSE). A few parts carry their own licenses, listed in
[debian/copyright](debian/copyright): the `calc_filters` port in `backend/headbox/bs2b.py`
(BSD-3-Clause), the knob in `ui/src/lib/knob/` (`Knob.svelte` and `knobMath.ts`: MIT and ISC;
`skinS10.ts`: MIT) and the AutoEq test data in `backend/tests/autoeq/` (MIT).
