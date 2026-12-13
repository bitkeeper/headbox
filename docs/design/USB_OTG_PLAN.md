# USB OTG source – plan

Make the USB button of the SOURCE view work: the Pi becomes a USB sound card (UAC2 gadget) for a
pc, and Headbox processes that audio with the same CamillaDSP config as moOde's playback. The
moOde button gives the DAC back to moOde. TOSLINK is left out for now.

## Starting point

- moOde plays everything (MPD and the renderers) to the ALSA pcm `camilladsp` (alsa_cdsp,
  `/etc/alsa/conf.d/camilladsp.conf`). The plugin starts CamillaDSP per stream with `Stdin`
  capture and `-r <rate>`, websocket on port 1234, and stops it when the stream closes.
- `source_selection` (0 moOde, 1 USB, 2 TOSLINK) is stored and echoed to the UI, nothing more
  (`eventhandlers.py`).
- moOde is ALSA only: one process at a time can hold the DAC (`plughw:2,0`, the Cambridge C20).
- The Pi 5 is powered through a power/data splitter on the USB-C port, so the port is free for
  the gadget.

## Design: a handoff of the DAC

The selected source decides which CamillaDSP owns the DAC:

| Source | CamillaDSP | Capture | Started by |
|---|---|---|---|
| moOde | alsa_cdsp's, per stream | `Stdin` from MPD / renderers | alsa_cdsp, when something plays |
| USB | Headbox's own, always running | `Alsa`, `hw:UAC2Gadget` | `headbox-source@usb.service` |

Both listen on port 1234 and both run a config titled `Headbox`, so the backend's monitor (every
2 s) finds whichever runs and applies the complete state, as it does today. Nothing else in
`cdsp.py` has to know which one it talks to.

Rules:

- **Only what this installation supports.** Headbox also runs with a remote CamillaDSP, without
  a local moOde, or without USB OTG (no `dwc2` overlay, hardware without OTG, development on
  Windows). It then offers only the sources it can switch; moOde (the active CamillaDSP config)
  is always there. See phase 3, "What this installation supports".
- **USB selected:** the backend runs `mpc stop` (skipped without a local moOde), waits until
  port 1234 is free (alsa_cdsp's CamillaDSP has released the DAC), then starts
  `headbox-source@usb.service` (phase 9; was `headbox-usb.service`).
- **moOde selected:** the backend stops `headbox-source@usb.service`. MPD and the renderers get the DAC
  at their next play.
- **No automatic switching.** While USB is active, playback in moOde fails (device busy); the user
  selects moOde in Headbox first. This is intended.
- **Volume:** `mpd2cdspvolume` sets the main volume over the websocket on port 1234, so the moOde
  volume knob also works on the USB source. This is a feature. It shares the main fader with the
  Headbox volume, as on the moOde source.
- **At boot:** the backend restores the stored source; with USB it starts the service. Autoplay
  or resume in moOde then fails like any other play while USB is active.

## Phases

1. **Gadget** – `system/headbox-gadget.sh` (rewritten from `../uacgadget/create-usb-gadgets`) as
   `headbox-gadget.service`, with `dtoverlay=dwc2,dr_mode=peripheral` in `config.txt` (manual).
   Goal: the pc shows a "Headbox" sound card and `arecord -D hw:UAC2Gadget` on the Pi records
   what the pc plays.
2. **USB CamillaDSP by hand** – `headbox-usb.service` with a hand-made config, started with
   `systemctl`. Goal: listen; check rate switching, rate adjust and an unplugged / sleeping pc.
3. **Switching in the backend** – `sources.py`: what this installation supports, the generated
   config, the `source_selection` handler doing the handoff, restore at boot; the `sources` event
   and a SOURCE view showing only the supported sources.
4. **Packaging** – the units, the polkit rule and the dependencies in the .deb (0.4.0), and the
   move of the Pi from the hand install to the package.
5. **UI** (optional) – an orange USB LED when no pc is there (the gadget's `suspended`).
6. **PC volume** – the pc's volume and mute controls drive CamillaDSP (`HEADBOX_USB_VOLUME`). 
7. **Gadget settings** – the gadget's sample rates and bit depth in `/etc/headbox/headbox.conf`
   instead of in the script.
8. **One config file** – the USB source uses moOde's `headbox.yml` itself, with the gadget capture
   swapped in at the switch and moOde's put back at the switch back; no `headbox_usb.yml`.
9. **Source configuration** – the sources in `/etc/headbox/sources.yml`, like the rooms: a label
   and a type (`Stdin` or `Alsa`) per source; moOde becomes a label, stopping MPD an option.
10. **A source that isn't there yet** – an Alsa source whose device is off stays, orange, and plays
    when the device comes; its unit follows the ALSA card.
11. **The pitch control detected** – the clock drift of an Alsa source: the device's pitch control
    when it has one, looked up at the switch, else CamillaDSP's `Slip` resampler; `rate_adjust` goes.
12. **The wait at a track start on USB** – a temporary workaround (a shorter restart), the attempt
    to keep CamillaDSP running at a rate change (rolled back) and the problems found.
13. **The volume from CamillaDSP** (before phase 6) – when CamillaDSP's main volume or mute
    changes elsewhere (moOde's knob through `mpd2cdspvolume`, the CamillaDSP GUI, later the pc's
    slider), Headbox's volume follows.

## Phase 1: gadget

> **Manual step, for now.** The `dwc2` overlay must be switched on by hand in
> `/boot/firmware/config.txt`; nothing in Headbox does it, and a service can't, because the
> firmware reads overlays at boot. Uncomment the line at the end of the file (moOde's
> "Do not alter this section", under the `[all]` filter), then reboot:
>
> ```
> dtoverlay=dwc2,dr_mode=peripheral
> ```
>
> Keep moOde's section headers intact: when one is missing, moOde restores its default
> `config.txt` at boot, which has no `dwc2` line. Check the line after a moOde update too.
> Check after the reboot: `ls /sys/class/udc` lists a controller.

### The script

`../uacgadget/create-usb-gadgets` is copied into the repository as `system/headbox-gadget.sh` and
rewritten; the configfs approach and the uac2 attributes stay. `system/` is a new top-level folder
for the system parts (the script and the `headbox-gadget` / `headbox-source*` units): not backend,
not UI, and it runs as root at boot, apart from the backend.

- `headbox-gadget.sh start` / `stop`. No `sudo` inside: the unit runs it as root.
- `start` is idempotent: when the gadget exists it exits quietly. It runs `modprobe libcomposite`.
- `stop` removes the gadget in reverse order: empty `UDC`, remove the link in `configs/c.1`, then
  remove the folders (`functions/uac2.usb0`, the strings, `configs/c.1`, the gadget). So the
  attributes can change without a reboot.
- Binds one controller: `ls /sys/class/udc | head -n1` (not `ls > UDC`).
- The serial number is the Pi's own (`/sys/firmware/devicetree/base/serial-number`), not a fixed one.
- Removed: the MIDI part, the commented loop, `sudo`, and `create-usb-gadgets copy`.
- Strings: manufacturer `Bitlab`, product `Headbox`.
- IDs stay `0x1d6b:0x0104` (Linux Foundation, generic): fine for own use. Windows caches the
  device description by VID/PID: after changing rates or controls, raise `bcdDevice`, or uninstall
  the device in Device Manager.

Attributes of `functions/uac2.usb0`:

| Attribute | Value | Why |
|---|---|---|
| `c_chmask` | `3` | stereo from the pc |
| `c_srate` | `44100,48000,88200,96000,176400,192000` | all rates the pc may choose (comma-separated, the kernel's format) |
| `c_ssize` | `3` | 24 bit; CamillaDSP format `S24_3_LE` |
| `c_sync` | `async` | the kernel default, set explicitly: CamillaDSP's rate adjust through the pitch control needs the feedback endpoint of async mode |
| `c_mute_present`, `c_volume_present` | `0` | no volume control for the pc: Windows keeps its own (software) volume slider working. The link to CamillaDSP is phase 6 |
| `p_chmask` | `0` | no recording direction: the pc doesn't show a Headbox microphone, no unused stream on the bus |
| `function_name` | `Headbox` | name on the pc |

192 kHz × 2 ch × 3 bytes is about 1.2 MB/s, well within USB 2.0 high speed.

The gadget offers these rates whatever the DAC supports. Which rates the playback device plays
depends on that device; `plughw` converts a rate it doesn't support, as on the moOde source.

`system/headbox-gadget.service`: a oneshot unit (`RemainAfterExit=yes`,
`ExecStart=headbox-gadget.sh start`, `ExecStop=headbox-gadget.sh stop`), started at boot. It needs the `dwc2` overlay; without it the unit fails and the
rest of Headbox works as before.

The splitter: many cut the pc's 5 V on the data leg, so the Pi may not see the pc go away.
Checked with this splitter: `/sys/class/udc/*/state` stays `configured` (and `current_speed`
`high-speed`) with the pc's cable pulled. The controller state can't tell whether a pc is there;
see phase 5 for what can.

## Phase 2: the USB CamillaDSP

Status: units written, the config made by hand and checked with `camilladsp --check`. Tested on
the Pi (2026-11-17): listening, rate switching, rate adjust, the pc unplugged and asleep. Phase 9 made the units templates for every Alsa source:
`system/headbox-source@.service`, `headbox-source-setrate@.service` and `headbox-source.sh` (were
`headbox-usb.service`, `headbox-usb-setrate.service`, `headbox-usb.sh`); the text below names them
as they are now.

The gadget as seen on the Pi: ALSA card `UAC2Gadget` (`hw:UAC2Gadget`), controls
`Capture Pitch 1000000` (rate adjust) and `Capture Rate` (camilladsp-setrate).

`headbox-source@usb.service` (not enabled; `After=headbox-gadget.service`; the `Requires=` of
`headbox-usb.service` went with the template, the availability check covers the gadget's card):

- `ExecStart=system/headbox-source.sh` (installed in `/usr/share/headbox/system/`), with the
  environment the backend writes in `/var/lib/headbox/source-usb.env`: reads the gadget's
  `Capture Rate` and runs
  `camilladsp -m -r <rate> -p 1234 -a 0.0.0.0 /usr/share/camilladsp/configs/headbox.yml`: moOde's
  own `headbox.yml`, with the gadget's capture swapped in by the backend (phase 8). The gadget only
  accepts the rate the pc has chosen (first test: the pc at 48 kHz, CamillaDSP at the config's
  44.1 kHz, `snd_pcm_hw_params_set_rate` failed with Invalid argument). camilladsp-setrate only
  follows changes after the start. Without a rate yet (`0`) it starts at 44.1 kHz.
- `-m`: starts muted. The backend applies the Headbox volume and mute within 2 s once it sees the
  config (title `Headbox`); without a backend it stays silent instead of starting at 0 dB.
- No statefile: the backend owns the state, and moOde's `/var/lib/cdsp/statefile.yml` (with its
  `config_path`) stays alsa_cdsp's.
- `Wants=headbox-source-setrate@usb.service`: `camilladsp-setrate -d hw:UAC2Gadget -p 1234`, with
  `BindsTo=` / `After=` on `headbox-source@usb.service`, so it starts and stops with it. When the pc
  changes the rate it sets `samplerate` in the running config, so the Headbox state stays.
- `User=headbox`, `SupplementaryGroups=audio`, `LimitRTPRIO=95`. The room files are readable for
  others (`roomfiles.repair_rooms_dir`).
- `Restart=always`, `RestartSec=1` (was 5, see phase 5: the restart delays every playback
  start), `StartLimitIntervalSec=0`: CamillaDSP exits with status 0
  on a capture error (seen in the first test), so `on-failure` never restarts it. Without a
  start limit it comes back by itself when the pc is back; `systemctl stop` still stops it. A DAC
  still held by alsa_cdsp makes it retry every second; the backend reports that (phase 3).

The USB source runs with moOde's installed `headbox.yml`; while USB plays the backend swaps these
keys of `devices` into it (phase 8), the rest stays unchanged (title `Headbox`, filters, mixers,
pipeline, playback). Changed keys only:

```yaml
devices:
  samplerate: 44100            # camilladsp-setrate follows the pc
  capture_samplerate: null
  enable_rate_adjust: true     # the gadget's pitch control: no resampler needed
  resampler: null
  capture:
    type: Alsa
    device: hw:UAC2Gadget
    channels: 2
    format: S24_3_LE           # CamillaDSP 5's name; c_ssize 3
    stop_on_inactive: true
  # playback: unchanged from moOde's copy
```

The playback device comes from moOde's installed copy, never from `config/headbox.yml`: the card
number of the DAC changes (the C20 was card 2, after a reboot with the gadget card 0) and moOde
updates its configs to it (`plughw:0,0`).

Windows: in shared mode Windows mixes everything at the device's Default Format (48 kHz unless
changed in Sound settings → Headbox → Properties → Advanced), so the rate never changes. The pc
only plays a file at its own rate in exclusive mode (WASAPI exclusive, e.g. foobar2000 or
MusicBee). Found in the first listening test: a fixed 48 kHz was this, not the gadget.

Results so far: playback works; CamillaDSP starts at the pc's rate and rate adjust is active
(`Capture device supports rate adjust`, factor about 0.99998).

To check in this phase:

- rate adjust uses the gadget's `Capture Pitch 1000000` control (no drift or xruns after an hour).
- a rate switch with a player in exclusive mode: camilladsp-setrate logs the change and
  CamillaDSP follows.
- what CamillaDSP does when the pc stops sending, sleeps or is unplugged, and that playback
  resumes without restarting the service. Unplugged (checked): CamillaDSP stops with a capture
  error, the unit restarts it 5 s later, and it starts without a pc (`Capture Rate` 0, so at the
  44.1 kHz fallback) and stays `STALLED`. Sleep and replugging still to check.
- the gap at a rate switch.
- the CPU load at 192 kHz.

## Phase 3: switching in the backend

Status: implemented (`backend/headbox/sources.py`, `eventhandlers.py`, `main.py`, the `sources`
event and `views/Source.svelte`), unit tested with fakes. The polkit rule is brought forward from
phase 4 as `system/50-headbox.rules`. Tested on the Pi: switching works.

Found in the test and fixed: with `HEADBOX_USB_SOURCE=off` and USB stored, `headbox-usb.service`
kept running from before the restart. The backend didn't touch it (no USB support), so it kept
the DAC and port 1234 and moOde didn't play. Now, without USB support, the backend stops the
unit once at startup when it still runs (`Switcher.stop_leftover`, best effort: a refusal is a
warning, never an error), but only when CamillaDSP is local and there is systemd
(`sources.manages_local_units`): with a remote CamillaDSP the local unit isn't its DAC.

Differences from the text below, as built:

- The USB config is moOde's `headbox.yml` itself (`HEADBOX_CDSP_CONFIG`, the path in the unit's
  `ExecStart`), with the gadget's capture swapped in: phase 8. A backend that can't write it fails
  the switch and stays on moOde.
- With only moOde the source buttons are hidden, not the whole box: the box also holds the
  CamillaDSP status LED.
- After `systemctl start` the backend checks after 1.5 s that the unit is still `active` and
  wasn't restarted since the start (`NRestarts`, read right after the start and at the check):
  with `Restart=always` a CamillaDSP that can't open a device (DAC busy) would otherwise retry
  every second unnoticed, and with `RestartSec=1` it may be active again at the check. Otherwise
  the unit is stopped and the switch fails. The gadget opens without
  a pc (checked), so USB stays selectable while the pc is away.
- USB already running (`is-active`): the handoff is skipped.
- Local means `127.0.0.1`, `::1` or `localhost` only. A backend on the Pi pointed at the Pi's own
  network address (192.168.178.33) sees CamillaDSP as remote and offers no USB.

### What this installation supports

Headbox must keep running, without the unsupported part, when:

- CamillaDSP is remote (`HEADBOX_CDSP_HOST` another computer): its sources can't be switched from
  here.
- moOde isn't local: there is no MPD to stop.
- USB OTG isn't available: no `dwc2` overlay, hardware without OTG, or development on Windows.

Two layers:

- **Static: can this installation do USB at all?** Checked once at startup (`sources.check()`),
  with one log line naming the available sources and, for USB, the first failed condition:

  | Condition | Check | Not met |
  |---|---|---|
  | CamillaDSP is local | `HEADBOX_CDSP_HOST` is `127.0.0.1`, `::1` or `localhost` | no USB |
  | Linux with systemd | `sys.platform == 'linux'` and `systemctl` found (`shutil.which`) | no USB |
  | Units installed | `systemctl show -p LoadState --value headbox-usb.service` is `loaded` | no USB |
  | Gadget possible | `/sys/class/udc` has a controller | no USB |

  `HEADBOX_USB_SOURCE=auto` (default) runs these checks; `off` switches USB off without checking.
  Phase 9: per Alsa source of `sources.yml`, the template `headbox-source@.service` loaded and
  the source's ALSA card present instead of the controller; `HEADBOX_USB_SOURCE` is gone (no usb
  entry in `sources.yml` = no USB). Same pattern as `HEADBOX_ROOM_DOWNLOAD=auto`, which only acts when the coeffs folder is local.
- **Runtime: can USB play now?** The pc is connected (`/sys/class/udc/*/state` is
  `configured`). Not a reason to hide USB: phase 5 dims it.

A missing local moOde is no reason to refuse USB: the MPD step of the handoff is best effort. No
`mpc`, or MPD not answering: logged at debug level, then the handoff waits for port 1234 as
usual. If something else still holds the DAC the start fails, and the failure rules below apply.

The moOde source is always available: it means "the active CamillaDSP config" and works with a
remote CamillaDSP too, as Headbox does today.

### `sources.py`

- `Source` (MOODE = 0, USB = 1, TOSLINK = 2), the index of `source_selection`.
- `check() -> list[Source]`: the static checks above; TOSLINK never (not supported).
- `async select(source)`: the handoff of the rules above, all with `asyncio` subprocesses:
  - USB: `mpc stop` (best effort); wait (at most 5 s) until port 1234 is free; swap the gadget's
    capture into `headbox.yml`; `systemctl start headbox-source@usb.service`.
  - moOde: `systemctl stop headbox-source@usb.service`, then moOde's capture back into `headbox.yml`
    (only when USB is supported).
- `CaptureSwap.ensure(source)` (phase 8): makes moOde's `headbox.yml`
  (`/usr/share/camilladsp/configs/headbox.yml`) the config of the source that plays, in place.
  A missing or invalid file: USB fails like a failed start.
- Imports and runs on Windows: no `/sys` reads or subprocesses at import, every check catches its
  errors and answers "not available".

### Rules for the stored value and the handler

- **Startup:** `main.py` runs `check()`, then `select(hbConfig.source_selection)`. A stored USB
  that isn't supported here runs as moOde, but the stored value stays: a development machine with
  a copied `state.yml` doesn't lose the choice. The UI gets the source that plays (moOde).
- **Unsupported index** (TOSLINK, or USB without support): ignored, the current value is echoed
  back, so the UI never shows a source that doesn't play.
- **Supported:** the handler sets the value, echoes it (`config_changed`), then calls `select`.
- **Runtime failure** (polkit refuses, DAC busy, port 1234 not free within 5 s, no source config):
  set moOde again, echo it, log the error.

### UI: only the supported sources

- New event `sources` (backend → UI only, on connect), like `room_labels`: the ids of the
  supported sources, e.g. `['moode', 'usb']`. In `HeadboxState` with default `['moode']`.
- The SOURCE view shows only those. With only moOde the source buttons are hidden: one LED says
  nothing. The CamillaDSP status LED in the same box stays.
- TOSLINK is never in the list until it is supported, so its button is hidden.

### Settings

New settings (`settings.py`):

| Variable | Default |
|---|---|
| `HEADBOX_USB_SOURCE` | `auto` (`off`: no USB); removed in phase 9 |
| `HEADBOX_USB_SERVICE` | `headbox-usb.service`; removed in phase 9 |
| `HEADBOX_CDSP_CONFIG` | `/usr/share/camilladsp/configs/headbox.yml` (also the USB source's config, phase 8) |
| `HEADBOX_MPC` | `mpc` |

Room files: `HEADBOX_ROOM_RATES` stays as it is. At a rate without room files the room can't be
used; `cdsp.py` already sends the update again without the room, so the sound never stops.

Tests: `tests/test_sources.py`, the generated `devices`, the static checks (remote host, no
systemd, unit not loaded, no controller, `off`), the handoff order and the failure rules, with
`mpc`, `systemctl`, the port and `/sys` replaced by fakes. They also run on Windows. No test
touches the device.

## Phase 4: packaging

Status: implemented in 0.4.0 (`debian/headbox.install`, `debian/control`, the gadget unit's
`ExecCondition`, `prerm`, the lintian override, the changelog). `dpkg-buildpackage -us -uc -b`
passes with the tests, `lintian` is clean, `dpkg-deb -c` and the generated maintainer scripts
checked (only `headbox.service` and `headbox-gadget.service` are enabled and started, the templates
not; the four files in `/etc/headbox` are conffiles). Installed on the Pi since 2026-11-17, after the
cleanup of the hand install below (which first wasn't complete, see phase 12, "Timing measured").
As built, differing from the text below:

- **The gadget's condition** is `ExecCondition=headbox-gadget.sh condition` instead of
  `ConditionDirectoryNotEmpty=/sys/class/udc`: it waits up to 10 s for the controller, which may
  appear just after the unit's turn at boot (the dwc2 module is loaded by udev), and then skips the
  unit with a log line. Without a controller the unit is skipped, not failed.
- **No `After=headbox-gadget.service` in `headbox.service`:** since phase 10 a gadget card that
  comes later is handled, and with the condition's wait the backend would start up to 10 s later
  on a Pi without OTG.
- **The units** are installed by `headbox.install` into `usr/lib/systemd/system`;
  `dh_installsystemd` without an override handles every unit there and leaves template units
  alone, so no `--no-enable` was needed and the templates need no lintian override.
- **`prerm` on remove** stops `headbox.service` too, before the source units and the restore: a
  running backend could otherwise start a waiting source again (phase 10). Its `systemctl` call
  (a glob of instances, which `deb-systemd-invoke` doesn't take) has a lintian override.
- On an upgrade `headbox-gadget.service` is restarted by the package like `headbox.service`: the
  gadget is made again and the USB source's unit waits for its card (phase 10) for a moment.
- Version 0.4.0, with a changelog entry for phases 3 to 10 and the UI reload.

### Files

| File | Installed as | State |
|---|---|---|
| `system/headbox-gadget.service` | `/usr/lib/systemd/system/` (enabled) | done |
| `system/headbox-gadget.sh` | `/usr/share/headbox/system/` | done |
| `system/headbox-source.sh` | `/usr/share/headbox/system/` | done |
| `system/headbox-source@.service` | `/usr/lib/systemd/system/` (not enabled, the backend starts an instance per Alsa source) | done |
| `system/headbox-source-setrate@.service` | same | done; removed again in 0.5.0 (phase 12) |
| `system/50-headbox.rules` | `/usr/share/polkit-1/rules.d/50-headbox.rules` | done |
| `config/sources.yml` | `/etc/headbox/` (conffile) | done (`headbox.install`, phase 9) |
| `debian/headbox.prerm` | maintainer script | done (phases 8 and 9) |

### Already done

- **`headbox.prerm`:** on remove first `systemctl stop 'headbox-source@*.service'` (a source unit
  would read the restored file at its next restart and fail); on remove, upgrade and deconfigure
  `main.py --restore-base-capture` as the `headbox` user with `headbox.conf` sourced, best effort.
  On an upgrade the restarted backend swaps the source's capture in again; without the restore
  `postinst` would keep the swapped `headbox.yml` as `.dpkg-old`.
- **`headbox.service`:** `ReadWritePaths=-/usr/share/camilladsp/configs`, the folder, not the file
  (moOde and `postinst` replace the file, a file mount would keep the old inode).
- **Purge** removes `/var/lib/headbox`, with it `base_devices.yml`, `headbox.yml.bak`,
  `source-<id>.env` and `mpd_resume`. Nothing more needed.

### Units

- Installed with `dh_installsystemd`, the units as `debian/headbox.<unit>` or with `--name`.
  `headbox-gadget.service` enabled and started. The two templates neither enabled nor started
  (`--no-enable --no-start`): the backend starts and stops their instances. They have no
  `[Install]`; a lintian override if lintian asks for one.
- `headbox-gadget.service` is enabled on every installation, also without USB OTG. Add a condition
  so it skips cleanly without a device controller instead of logging an error at every boot:
  `ConditionDirectoryNotEmpty=/sys/class/udc` (the controller only exists with
  `dtoverlay=dwc2,dr_mode=peripheral`; check that `/sys/class/udc` is filled before the unit runs,
  else `After=` on the module load stays the only order).
- `headbox.service`: `After=headbox-gadget.service`, only to keep the boot log clean. Since phase
  10 a gadget card that comes after the backend is handled anyway (the USB source waits, orange,
  and starts when the card is there). `After=` only orders: without the gadget unit Headbox still
  starts.
- Phase 10 adds no files: the card checks read `/proc/asound` and `/sys/class/udc`, both readable
  under `ProtectSystem=strict`.

### Polkit

- The rule allows the `headbox` user `start` / `stop` of `headbox-source@<id>.service` only
  (`org.freedesktop.systemd1.manage-units`, checked on `action.lookup("unit")`, the id pattern
  `[A-Za-z0-9-]+`). `systemctl` goes over D-Bus, so `NoNewPrivileges=yes` in `headbox.service`
  stays.
- In `/usr/share/polkit-1/rules.d/` (the package's place); `/etc/polkit-1/rules.d/` is for local
  rules.

### Dependencies

Since phase 9 every Alsa source and the `mpd` option are optional per source, so the tools behind
them are recommended, not required. Without one the source plays with less, or the switch fails
and Headbox goes back to the home source, with the reason in the log (see the table).

| Package | Field | Why |
|---|---|---|
| `polkitd` | `Recommends` | the backend may start / stop the source units; without it no Alsa source can be switched to |
| `mpc` | `Recommends` | the `mpd: stop\|pause` option of a `Stdin` source; without it MPD isn't stopped, and the switch fails when MPD keeps the port (and the DAC) |
| `camilladsp-setrate` | `Recommends` | `rate_control: Capture Rate` (the gadget): follows the sender's rate changes; without it the source plays at the rate of its start. Removed in 0.5.0: it doesn't speak CamillaDSP 5's protocol, CamillaDSP exits at a rate change and its restart reads the new rate (phase 12) |
| `alsa-utils` | `Recommends` | `amixer` in `headbox-source.sh`, reads the rate control at the start; without it the fixed `samplerate` |
| `camilladsp` | `Suggests` (as now) | an Alsa source runs the `camilladsp` binary itself; on moOde it is there. Without it the unit fails and Headbox stays on the base source |

`headbox-source.sh` could check `command -v camilladsp` and log a clear message instead of
systemd's "not found".

### The Pi: from the hand install to the package

The hand-installed files shadow (`/etc/systemd/system` before `/usr/lib/systemd/system`) or
duplicate the package's. Before the first install of the package:

```sh
sudo systemctl stop headbox 'headbox-source@*'
sudo systemctl disable headbox-gadget.service
sudo rm /etc/systemd/system/headbox-gadget.service \
        /etc/systemd/system/headbox-source@.service /etc/systemd/system/headbox-source-setrate@.service
sudo rm -r /etc/systemd/system/headbox.service.d   # phase8.conf: ReadWritePaths, now in the unit
sudo rm /etc/polkit-1/rules.d/50-headbox.rules
sudo rm -r /usr/share/headbox/system                # the package installs it again
sudo systemctl daemon-reload
```

The state (`/var/lib/headbox`: `state.yml`, `base_devices.yml`, `mpd_resume`) and
`/etc/headbox/sources.yml` stay; dpkg asks about `sources.yml` when it differs from the shipped
one. Check first that `/etc/systemd/system/headbox.service.d` only holds `phase8.conf`.

### Tests

- Build: lintian clean or with the overrides above; `dpkg -c` lists the units, the script and the
  rule in the places of the table.
- Install on the Pi (after the cleanup above): `systemctl is-enabled headbox-gadget` = `enabled`,
  the templates `static` / not enabled; `systemctl cat headbox-source@usb` comes from
  `/usr/lib/systemd/system`; the UI shows the sources of `/etc/headbox/sources.yml`; a switch to
  USB and back works (polkit).
- A Pi or other computer without the `dwc2` overlay: `headbox-gadget` skipped by its condition,
  no error in the boot log, the USB source waits orange.
- Upgrade while an Alsa source plays: `prerm` restores the base capture, `postinst` doesn't make a
  `.dpkg-old`, the restarted backend swaps the capture in again and the source plays.
- Remove while an Alsa source plays: the unit is stopped, `headbox.yml` has the base capture,
  moOde plays. Purge: `/var/lib/headbox` is gone.
- Without `mpc` / `camilladsp-setrate` / `alsa-utils`: the source still switches, with a log line.
- The `dwc2` overlay is not written by the package: `config.txt` belongs to the user / moOde. It
  stays the manual step of phase 1; the README repeats it.

## Phase 5: UI (optional)

Which sources are shown is phase 3 (`sources`); this phase adds whether a pc is there: with USB
selected and the pc's cable pulled the USB LED stays red, nothing tells that no audio can arrive.

Status: implemented as designed below (`sources.usb_connected`, `check_usb_connected` in the
monitor of `eventhandlers.py`, `labels.usbConnected`, `views/Source.svelte`), unit tested. Tested on
the Pi (2026-11-17; since phase 10 through `source_status`). A first version on the CamillaDSP processing state was replaced before it was
committed: the measurement below shows that state can't tell a stopped player from a pulled
cable.

### Measurement

Logged every 0.5 s on the Pi 5 with the power/data splitter (Windows pc, shared mode):

| Time | Event | udc `state` | `gadget.0/suspended` | `Capture Rate` | CamillaDSP |
|---|---|---|---|---|---|
| 15:36:49 | playing | `configured` | 0 | 44100 | `RUNNING` |
| 15:37:19 | playback stopped | `configured` | 0 | 0 | exits, restarted: `STALLED` |
| 15:37:37 | cable pulled | `configured` | **1** | 0 | `STALLED` |
| 15:37:50 | plugged in again | `configured` | 0 | 0 | `STALLED` |
| 15:38:13 | playing again | `configured` | 0 | 44100 | exits, `STARTING`, `RUNNING` at 15:38:20 |

- `/sys/class/udc/*/state` stays `configured`: the splitter keeps the 5 V, the controller sees no
  disconnect. Not usable.
- CamillaDSP is `STALLED` both for a stopped player and a pulled cable. `Capture Rate` is 0 in
  both. Neither tells whether a pc is there.
- `/sys/class/udc/*/device/gadget.0/suspended` does. A connected, awake host sends a start of
  frame every millisecond, also when nothing plays; without it for 3 ms the device goes into
  suspend. dwc2 on the Pi 5 updates the attribute (checked). Readable for everyone: no extra
  rights for the backend.
- Not measured yet: a pc asleep. It suspends the bus, so `suspended` 1 is expected.

### Design

- `usb_connected` (backend → UI only, on connect and on a change): false when
  `gadget.0/suspended` is 1, true otherwise (also when the attribute can't be read: no orange LED
  on a guess). Read in `cdsp_monitor`, every 2 s, only while USB plays; the controller is the one
  found by the startup check. True while moOde plays.
- The USB LED is **orange** (`Led` prop `warning`, as for a room with missing files) when USB is
  selected and `usb_connected` is false: no pc (cable pulled, pc asleep). Red when the pc is
  there, playing or not: it can start any time. USB stays selectable.
- A pulled cable and a pc asleep can't be told apart (both stop the frames); both mean "no pc".
- The CamillaDSP processing state isn't used for the LED. A switch to USB reads `suspended` right
  away: no CamillaDSP connection is needed, so no orange flash.
- Tests: `suspended` 0 / 1 / missing / unreadable, with a temporary folder as the controller.

### Found in the measurement: a delay at every playback start

When the pc opens a stream (15:38:13), CamillaDSP exits and the unit restarts it after
`RestartSec=5`: it runs again at 15:38:20, so about 7 s of every track start are lost. The same at
every stop and start of the player. To look into, separately from the LED:

- why CamillaDSP exits when the stream opens: a capture error, or a reload by camilladsp-setrate
  when the rate goes from 0 to 44100 (`journalctl -u headbox-usb -u headbox-usb-setrate` around
  15:38:13).
- Done as the first step: `RestartSec=1` in `headbox-usb.service` (was 5), so the gap is about
  1–2 s. The cause is still to analyse.
- Analysed, worked around and tried further in phase 12.

## Phase 6: PC volume

Status: implemented (`HEADBOX_USB_VOLUME` in `headbox.conf`, default yes; `settings.USB_VOLUME`,
`sources.usb_volume`, `with_gadget_format(..., volume)`; in `headbox-gadget.sh` the controls and
`bcdDevice` base `0x03`), unit tested, the gadget script's settings tried in a shell. Tested on the
Pi (2026-11-18): the pc's slider and Headbox's knob follow each other. As built, differing from the
text below:

- **The setting is in `headbox.conf`, not in `sources.yml`:** `HEADBOX_USB_VOLUME=yes|no`, one
  setting for the gadget script (the controls) and the backend (the link), like
  `HEADBOX_USB_BITS`. An invalid value is yes on both sides. Default yes.
- **The control names** from the kernel (`u_audio.c`: `PCM %s Volume`, `PCM %s Switch`):
  `PCM Capture Volume` / `PCM Capture Switch`.
- **The range: -60..0 dB in 0.25 dB steps** (`c_volume_min` -15360, `c_volume_max` 0,
  `c_volume_res` 64, in 1/256 dB), `bcdDevice` base `0x03`. First with the kernel's defaults,
  -100..0 dB in 1 dB steps (`0x02`): tested on the Pi, it works, but Headbox's knob stopped at -60 dB
  with the slider low, and the slider's top had few steps. Windows maps its slider as
  10 × log2(slider/100) dB (measured: 50 % is -10 dB, 85 % -2 dB, 100 % 0 dB): below -60 dB is only
  the bottom ~2 % of the slider, but 85..100 % covers only 2 dB, two steps of 1 dB. With 0.25 dB
  about 9 steps there; the bottom of the slider is the knob's end. Phase 13's tolerance (0.1 dB) is
  below a step, so every step reaches the knob.
- **CamillaDSP 5 links in both directions** (`docs/backend_alsa.md`): a volume headbox sets over the
  websocket moves the pc's slider too. With phase 13 headbox follows the pc's slider.
- **Off:** the keys are written as `null`, so the capture swap takes a link left in `headbox.yml`
  out (it only compares the keys the source sets).
- **A missing control** (the setting changed, the gadget not made again): CamillaDSP doesn't link
  it and gives no error (it only checks the names aren't empty); the backend logs it when it reads
  the card's controls for the pitch control (phase 11).
- **`bcdDevice` base `0x03`** (was `0x01`; `0x02` with the kernel's range): the default descriptor
  now has the volume control, the pc must read it as a new device (select it as output again); the
  setting is in the checksum too.
- At a start the backend applies headbox's volume to the USB source's CamillaDSP (phase 13), which
  then also moves the pc's slider: headbox's last volume wins, which is the pc's last slider value
  when it was followed.

The volume slider and mute of the pc drive CamillaDSP on the USB source.

- Gadget: `c_mute_present` and `c_volume_present` to `1` (range and step: the kernel defaults of
  `c_volume_min` / `c_volume_max` / `c_volume_res`, to check). Raise `bcdDevice`, so Windows reads
  the new description. Windows then hands its slider to the device and no longer scales in
  software: bit-perfect at 100 %.
- The gadget's capture (the `capture` of the usb entry in `sources.yml`, swapped into
  `headbox.yml`):
  `link_volume_control` and `link_mute_control` set to the gadget's
  ALSA controls (names from `amixer -c UAC2Gadget controls`, e.g. `PCM Capture Volume` /
  `PCM Capture Switch`). CamillaDSP follows them on its main fader.
- **The setting** (decided, see the status above): `HEADBOX_USB_VOLUME` in `headbox.conf`, default
  yes, not `volume_control` / `mute_control` per source in `sources.yml` as first designed. One
  setting for both sides: the gadget's controls (`c_volume_present`, `c_mute_present`) and the
  backend's link must agree, or Windows hands its slider to a control nothing follows.
- The main fader then has three sources: the Headbox volume, the moOde knob (`mpd2cdspvolume`) and
  the pc. The last change wins; since phase 13 Headbox follows the other two (the knob shows the
  pc's slider).
- To check: the pc's slider position after a reconnect or a rate switch, and that a pc at 100 %
  doesn't jump the Headbox volume to 0 dB when the USB source starts.

## Phase 7: gadget settings

Status: implemented (`HEADBOX_USB_RATES` / `HEADBOX_USB_BITS` in `headbox.conf`, `settings.py`,
`sources.usb_format` / `with_gadget_format` / `usb_rates`, the checks and `bcd_device()` in
`headbox-gadget.sh`, `EnvironmentFile=` in `headbox-gadget.service`), unit tested, the script's
checks and `bcdDevice` tried in a shell without configfs. Tested on the Pi (2026-11-17) with the
default settings (24 bit, the six rates, bcdDevice 0x0100). Still to test: 16 and 32 bit, and 10 vs
11 rates (the kernel's maximum). As built, differing from or adding to the text below:

- Written before phase 9: the format of the gadget's source is set in `load_sources(file, usb_bits)`
  for the source with `device: hw:UAC2Gadget`, over a `format` in its `capture` (a warning when it
  differs). The shipped `sources.yml` has no `format` for the gadget anymore; the one on the Pi
  (`S24_3_LE`) agrees with the default 24 bit.
- `bcdDevice` is `0x01` and in the low byte the `cksum` of `rates:bits` minus that of the defaults
  (mod 256): `0x0100` with the defaults, as before, so an existing installation isn't a new device
  for the pc. `BCD_DEVICE_BASE` is raised after a change of the fixed attributes.
- The maximum of 10 rates is the kernel's `UAC_MAX_RATES` (`u_audio.h`), not checked against the
  kernel headers here: to confirm on the Pi with 10 and 11 rates.
- **Applying a change** no longer needs another source first: stop headbox and the source units,
  restart the gadget, start headbox. At its start the stored USB source swaps the new format into
  `headbox.yml` and starts its unit (a running unit would keep the old config).
- With the default rates the backend logs at every start that 176400 and 192000 have no room files
  (the default `HEADBOX_ROOM_RATES` stops at 96000): true, and the room is off there.

The sample rates and the bit depth of the gadget are fixed in `system/headbox-gadget.sh`
(`CAPTURE_RATES`, `CAPTURE_SAMPLE_SIZE`). The script is installed in `/usr/share/headbox/system/`,
so an edit there is lost at the next upgrade without a warning. `/etc/headbox/headbox.conf` is a
dpkg conffile: dpkg keeps the user's edits and asks when the package changes it too.

### Settings

In the USB source section of `headbox.conf`, one file for the user:

| Variable | Default | Read by |
|---|---|---|
| `HEADBOX_USB_RATES` | `44100,48000,88200,96000,176400,192000` | gadget script |
| `HEADBOX_USB_BITS` | `24` (`16`, `24` or `32`) | gadget script and backend |

- `headbox-gadget.service`: `EnvironmentFile=-/etc/headbox/headbox.conf`. The script keeps the
  current values as defaults (`CAPTURE_RATES=${HEADBOX_USB_RATES:-...}`), so it also works without
  the file.
- The rest stays fixed in the script: VID/PID, manufacturer and product name, async sync, no
  volume / mute (phase 6), no recording direction. Those are design, not preference.

### The bit depth in two places

The gadget's sample size (`c_ssize`) and the capture `format` that the backend swaps into
`headbox.yml` (`format: S24_3_LE` of the usb entry in `sources.yml`, phase 9) must agree; otherwise CamillaDSP can't open the gadget. Both
come from `HEADBOX_USB_BITS`:

| `HEADBOX_USB_BITS` | `c_ssize` | CamillaDSP capture format |
|---|---|---|
| `16` | `2` | `S16_LE` |
| `24` | `3` | `S24_3_LE` |
| `32` | `4` | `S32_LE` |

`settings.py` gets `USB_BITS`; `sources.py` takes the format from it. An invalid value: the
backend logs a warning and uses 24, the script fails with a clear message (the same check on both
sides, so they never pick a different depth).

### Windows caches the description

Windows keeps the device description per VID/PID/`bcdDevice`; the script already says to raise
`BCD_DEVICE` after a change. A user editing `headbox.conf` won't know that. The script derives
`bcdDevice` from the settings (e.g. a small checksum of rates and bits in the low byte), so a
change shows up as a new device by itself. To check on Windows that a changed `bcdDevice` is
enough, without uninstalling the device.

### Checks in the script

- `HEADBOX_USB_BITS`: only `16`, `24`, `32`.
- `HEADBOX_USB_RATES`: comma separated numbers, at least one, at most the number of rates the
  kernel's `c_srate` takes (to look up). Otherwise a configfs write error in the journal or a
  device the pc rejects says little.
- On an error: log what is wrong and exit 1, so `systemctl status headbox-gadget` shows it.

### Rates and the rest of the chain

- The USB config has no resampler: the DAC must play every rate the pc may choose.
- At a rate without room files (`HEADBOX_ROOM_RATES`) the room is off. The backend logs a warning
  at startup for USB rates not in `HEADBOX_ROOM_RATES` (it reads both settings).
- The `headbox.conf` comment says both.

### Applying a change

Select another source first (the template unit has no `Requires=` on the gadget since phase 9),
then `sudo systemctl restart headbox-gadget`, then `sudo systemctl restart headbox` so the backend reads the new bit depth and starts USB again
when it is selected. The `headbox.conf` comment says this; README too.

### Tests

- `test_sources.py`: the swapped capture format per `HEADBOX_USB_BITS`, an invalid value gives 24,
  the warning for rates without room files.
- On the Pi: 16 and 32 bit and a shorter rate list, the pc shows the new formats after the
  restart (Windows: without uninstalling the device), playback works.

## Phase 8: one config file

Status: implemented (`sources.CaptureSwap`, `Switcher`, `main.py --restore-moode-capture`,
`debian/headbox.prerm`, the unit paths), unit tested. Tested on the Pi (2026-11-17): the swap at
the switch and back, the restore at an upgrade. Still to test: the open check at the end of this
phase (what Save in moOde's editor and in the CamillaDSP GUI writes while an Alsa source plays). As
built, differing from the text below:

- `headbox.service` gets `ReadWritePaths=-/usr/share/camilladsp/configs`, the folder, not the
  file: a file mount keeps pointing at the old file when moOde or the GUI replace it (new inode),
  the backend would then read and write a stale copy. In-place writes still need no write access
  to the folder itself; the unix permissions (`0666` file) decide.
- The package: a `prerm`, not the postrm. On remove, upgrade and deconfigure it runs
  `main.py --restore-moode-capture` as the `headbox` user (its files in `/var/lib/headbox` stay
  its own), after `systemctl stop headbox-usb.service` on a remove. The postrm runs after the
  backend is gone. This also settles the postinst question: during an upgrade the file is restored
  before postinst compares it, so no false `.dpkg-old`, and the restarted backend swaps the USB
  capture in again (`_start_usb`, unit already running).
- The fallback without saved keys is the shipped `headbox.yml` (`settings.SHIPPED_CDSP_CONFIG`:
  the package's `/usr/share/headbox/camilladsp/headbox.yml`, else the repository's
  `config/headbox.yml`), only its device keys; the playback device stays moOde's.
- The backup copy `headbox.yml.bak` is best effort: a failed copy is a warning, not a failed
  switch. A failed swap fails the switch (back to moOde).
- A swap is detected by `capture.device` being `hw:UAC2Gadget`, not by comparing all keys: a GUI
  save adds defaults to the capture, and camilladsp-setrate changes `samplerate`, without the file
  needing a rewrite.
- No `headbox.yml` with moOde selected: nothing to restore, no error (no moOde here).

### Problem

Phase 3 derived `/var/lib/headbox/headbox_usb.yml` from moOde's `headbox.yml` at every switch to
USB. moOde and the CamillaDSP GUI only know `headbox.yml` and always see it as the active config,
but on port 1234 they talk to the USB CamillaDSP while USB plays:

- **Apply** in the GUI sends `headbox.yml` with moOde's capture (Stdin, `alsa_cdsp`) to the USB
  CamillaDSP: USB stops.
- **Save** writes the running config, with the gadget capture, into `headbox.yml`: moOde's
  playback breaks, and the next derive copies the broken file.
- Changes to `headbox.yml` while USB plays (moOde's playback device, an edit) don't reach the
  snapshot until the next switch, nor after a backend restart (`_start_usb` returns early when the
  unit already runs) or a package upgrade.

### Design: `headbox.yml` is the USB config while USB plays

- **Switch to USB:** stop moOde's playback and wait for the port (as now), save moOde's device
  keys, write the gadget's into `headbox.yml`, start `headbox-usb.service` with
  `/usr/share/camilladsp/configs/headbox.yml`.
- **Switch back to moOde:** stop the unit, put moOde's device keys back into `headbox.yml`, then
  moOde may play. In this order: `alsa_cdsp` reads the file at every stream start.
- The file changes only at a switch (and at the checks below), not for anything else.

While USB plays the file, the running config and the GUI agree: Apply sends the gadget capture,
Save keeps it, and filter edits made during USB stay after the switch back, because only the
device keys are restored. No derive, no own port, no resending after a restart: `Restart=always`
reads the file again. `headbox_usb.yml` and `HEADBOX_USB_CONFIG` go away.

### The swapped keys

Only these keys of `devices`; the rest of the file, `playback` too, is never touched (moOde may
change the playback device in the meantime, that must stay):

| Key | USB | moOde |
|---|---|---|
| `capture` | the gadget (phase 2 block; phase 7: format from `HEADBOX_USB_BITS`; phase 6: the volume links) | saved original |
| `samplerate` | 44100 (`-r` and camilladsp-setrate set the real rate) | saved original |
| `capture_samplerate` | `null` | saved original |
| `enable_rate_adjust` | `true` | saved original |
| `resampler` | `null` | saved original |

A key missing in the original is removed again on the restore, not set to `null`.

### The saved original

- On disk in the state folder: `/var/lib/headbox/moode_devices.yml` (written with
  `write_file_atomic`, it's headbox's own file). Not in memory: after a power loss or crash during
  USB, `headbox.yml` still has the gadget capture and moOde would start `alsa_cdsp` with it.
- Saved at the switch to USB, **only when the file has no gadget capture** (`capture.device` is
  not `hw:UAC2Gadget`). A gadget capture in the file (after a crash) keeps the earlier original.
- Removed after a successful restore.
- No saved original and a gadget capture in the file (state folder lost): restore moOde's known
  capture as a fallback (to fill in from moOde's shipped configs: Stdin, format, channels) and log
  a warning.

### Make it so, instead of toggling

One method `CaptureSwap.ensure(source)` brings the file to the state of the playing source and
writes only when it differs, so the number of writes stays minimal:

- moOde plays: the file has moOde's device keys.
- USB plays: the file has the gadget's.

Called at the switch, after a failed switch (back to moOde), and at startup with the playing
source. That also covers:

- a package upgrade during USB: postinst installs the shipped `headbox.yml` (moOde's capture),
  the restarted backend sees USB playing and swaps the gadget's in again; the USB CamillaDSP
  reads it at its next restart.
- a stored USB that isn't supported anymore (`HEADBOX_USB_SOURCE=off`, no controller): moOde
  plays, so moOde's keys are restored (`stop_leftover` first).
- moOde rewriting the playback device during USB: not a swapped key, kept.

### Writing `headbox.yml`

- postinst installs it as `www-data:www-data 0666`, so moOde's editor and the GUI can save it. The
  backend writes it **in place** (truncate and write, with `fsync`): an atomic replace would make
  the file `headbox`'s and needs write access to the folder, which belongs to moOde. Owner and
  mode stay as they are. The small window of a half-written file (power loss during the write) is
  accepted, as it's only written at a switch. Before each write a copy goes to
  `/var/lib/headbox/headbox.yml.bak`; `ensure` at startup only rewrites a file it can
  parse, an unreadable one is logged with a pointer to the copy, not repaired.
- `headbox.service`: `ReadWritePaths=-/usr/share/camilladsp/configs/headbox.yml` under
  `ProtectSystem=strict` (the file, not the folder).
- The YAML is read and written with `safe_load` / `safe_dump(sort_keys=False)`, as the derive
  does now. Comments in `headbox.yml` are lost at the first swap; the moOde editor and the GUI
  drop them on save as well. To check that the shipped `headbox.yml` has nothing that matters in
  comments.

### Package

- postinst: during USB the installed file differs from the shipped one (gadget capture), so it would
  be kept as `.dpkg-old` as a "local change". Solved: `prerm` puts the base capture back before an
  upgrade (`--restore-base-capture`), and postinst compares through `headbox-keep-playback.py`,
  which only counts real local changes (`DEBIAN_PACKAGE_PLAN.md`, 10).
- postrm (remove and purge): restore the saved original into `headbox.yml` if the file still has
  the gadget capture, before `/var/lib/headbox` is removed; otherwise an uninstall during USB
  leaves moOde with a broken `headbox.yml`. On purge the file itself is removed anyway.
- `headbox-usb.sh`: default config `/usr/share/camilladsp/configs/headbox.yml`.

### Code changes

- `sources.py`: `usb_config` / `write_usb_config` replaced by the swap (`CaptureSwap.ensure`),
  the saved original, the in-place write. `Switcher`: the
  order of the switch back (stop unit, restore, done).
- `settings.py`: `HEADBOX_USB_CONFIG` out; `HEADBOX_CDSP_CONFIG` is now the file the USB source
  runs with too. `headbox.conf`, README tables, `backend/CLAUDE.md` along.
- `eventhandlers.py`: builds the `CaptureSwap`; at startup `start_sources` reaches it through
  `Switcher.select` / `stop_leftover`.
- `system/headbox-usb.sh`, `system/headbox-usb.service`: the config path.
- Phase 2/3/6/7 text of this plan: the USB config described as `headbox.yml` with the swapped
  capture.

### Tests

- `test_sources.py`: swap and restore keep `playback` and the filters; a key missing in the
  original is removed on restore; no new original saved over a gadget capture; `ensure`
  writes nothing when the file is right; startup with USB stored but unsupported restores moOde;
  the fallback without a saved original; the in-place write keeps the file's mode.
- On the Pi:
  - switch to USB and back, `ls -l` of `headbox.yml` unchanged (owner, mode), moOde plays.
  - during USB: an edit + Save in the CamillaDSP GUI and in moOde's editor, Apply in the GUI: USB
    keeps playing; after the switch back the edit is there and moOde plays.
  - during USB: change moOde's output device; after the switch back the new device stays.
  - power off during USB, boot with moOde selected: moOde plays.
  - `apt install --reinstall` of the package during USB: USB plays again after the next restart
    of CamillaDSP; the postinst message.

### Open in this phase

- Play pressed in moOde during USB: `alsa_cdsp` starts CamillaDSP with the gadget capture, on a
  busy DAC and port; it fails as it does now, with a less clear error. Possibly the backend
  switches to moOde when it sees mpd playing.
- How moOde's GUI and the CamillaDSP GUI decide the active file (statefile, `GetConfigFilePath`,
  own setting) and what Save writes (the loaded file or the running config): check on the Pi
  before building, the design assumes Save writes the running config into `headbox.yml`.

## Phase 9: source configuration

Status: implemented (`sources.load_sources`, `SourceConfig`, the generic `CaptureSwap` and
`Switcher`, `eventhandlers.py`, `config/sources.yml`, the template units, the polkit rule, the UI's
`sources` event with labels), unit tested (backend, UI check and tests). Tested on the Pi
(2026-11-17): moOde, USB and the MOTU as a third source, MPD paused and resumed. As built, differing
from or adding to the text below:

- Renamed from phase 8: `base_devices.yml` (was `moode_devices.yml`), `main.py
  --restore-base-capture` (was `--restore-moode-capture`), and the units `headbox-source@.service`,
  `headbox-source-setrate@.service`, `headbox-source.sh` (were `headbox-usb*`). On the Pi the
  hand-installed `/etc/systemd/system/headbox-usb.service` and the old polkit rule have to be
  replaced.
- **`rate_adjust`:** CamillaDSP's `enable_rate_adjust` is `true` for every Alsa source; `rate_adjust`
  only chooses how: `true` the device's pitch control (no resampler), `false` the async resampler
  (`AsyncSinc`, `Balanced`). To check with a real TOSLINK receiver. Replaced in phase 11: the pitch
  control is detected, and `Slip` instead of `AsyncSinc`.
- **`rate_control`:** `headbox-source.sh` reads any control (PCM, else mixer) at the start, but
  camilladsp-setrate only follows `Capture Rate` (fixed in its source, `ALSA_CONTROL_NAME`). The
  setrate unit runs only for that name (`ExecCondition=`); another name gives a warning when
  `sources.yml` is read.
- **Switching:** sources are only switched with a local CamillaDSP and systemd
  (`manages_local_units`); without them only the Stdin source is available. At startup the stored source is
  selected through the same `Switcher.select`, which stops every other source unit (one
  `systemctl stop` for all of them, also ones whose source isn't available anymore) and makes
  `headbox.yml` right: `stop_leftover` is gone.
- **MPD at startup:** with an Alsa source stored, MPD is stopped or paused as at a user switch
  (moOde may autoplay at boot), but no resume flag is stored.
- **The home source:** after a failed switch, or for a stored source that isn't available: the
  Stdin source, else the first available one. When the home source itself is the one that failed,
  it stays shown with the error in the log.
- **Recognising a swap:** the file's capture device is one of the configured Alsa devices, or the
  gadget's (also when the usb entry was removed from `sources.yml`). A switch between two Alsa
  sources keeps the saved base. A changed `capture` in `sources.yml` is written at the next switch
  (the source's own keys are compared, not samplerate).
- **Selecting the playing source again:** nothing happens (no second pause or play).
- **Values in the environment file:** `device` and `rate_control` are limited to letters, digits
  and `_:,=. -`, so `source-<id>.env` needs no escaping; `id` to letters, digits and `-` (unit
  instance and file name).
- **UI:** `labels.sources` is `[{id, label}]`, the fixed list in `Source.svelte` is gone; the
  orange warning is on the selected source's LED, as `usb_connected` is only false while the
  gadget's source plays.
- The shipped `sources.yml` uses `mpd: pause`; the default without the file `mpd: stop`.

The sources are fixed in the code now: moOde (`Stdin`, `alsa_cdsp`), USB (the gadget) and a hidden
TOSLINK. This phase puts them in `/etc/headbox/sources.yml`, like `rooms.yml`: a list of at most 4
sources, each entry at least a label and a type. "moOde" becomes the label of a source, stopping MPD an option of it.
Before the first release that has phase 8: the names below replace those of phase 8 (`prerm`,
state file), which are on installed devices after a release.

### `sources.yml`

```yaml
# Sources of the SOURCE view (USB_OTG_PLAN.md phase 9), in this order, at most 4 (more are ignored).
- id: moode
  label: moOde
  type: Stdin
  mpd: pause
- id: usb
  label: USB
  type: Alsa
  device: hw:UAC2Gadget
  capture: {format: S24_3_LE, channels: 2}
  rate_control: Capture Rate
  rate_adjust: true
```

| Key | Type | Meaning |
|---|---|---|
| `id` | all | stable name, stored as `source_selection`; letters, digits, `-` |
| `label` | all | shown in the SOURCE view |
| `type` | all | `Stdin` or `Alsa`, as CamillaDSP spells them |
| `mpd` | `Stdin`, optional | `stop` or `pause`: the source is MPD; see below |
| `device` | `Alsa` | the ALSA capture device, e.g. `hw:UAC2Gadget` |
| `capture` | `Alsa`, optional | more capture keys for CamillaDSP (`format`, `channels`, ...); defaults `S32_LE`, 2 |
| `rate_control` | `Alsa`, optional | the device's ALSA control with the rate the sender chose: the start rate and `camilladsp-setrate`. Without it the source runs at a fixed `samplerate` |
| `samplerate` | `Alsa`, optional | the fixed rate without `rate_control`, default 44100 |
| `rate_adjust` | `Alsa`, optional | `true`: the device has a pitch control (the gadget). `false` (default): the async resampler follows the sender's clock (a TOSLINK receiver) |

### The types

- **`Stdin`: the config's own capture.** Headbox doesn't define this capture: it is whatever
  `headbox.yml` has when no Headbox source has swapped its own in, on moOde `alsa_cdsp`'s Stdin.
  Selecting it stops the running source's unit and puts the saved capture back (phase 8). No
  `device` or capture keys; at most one `Stdin` source (the file has one original capture).
  Without a `Stdin` source the original is only restored at a remove (prerm).
- **`Alsa`: a capture device of this computer.** Selecting it swaps its device keys into
  `headbox.yml` (phase 8, now per source instead of `USB_DEVICES`) and starts its CamillaDSP
  unit. The USB OTG gadget is one; a TOSLINK receiver or another ALSA capture device another.

### The `mpd` option

With `alsa_cdsp` MPD frees the device on pause as well as on stop (checked), so both release the
DAC and port 1234 for the next source.

- Switching away from the source: read MPD's `status` first (playing or not), then `stop` or
  `pause`. Replaces the fixed `mpc stop` of phase 3, and only for a source with `mpd`.
- Switching back: `play` when it was playing. `pause` then resumes, `stop` restarts the track
  (one line in the comment of `sources.yml`).
- "Was playing" is stored in the state folder, not only in memory: a backend restart during USB
  would lose it.
- `play` only on a switch back the user made; not at startup and not on the fallback after a
  failed switch: music starting by itself, maybe hours later, is a surprise.
- Through `mpc` as now (`status`, `stop`, `pause`, `play`); best effort as now: without MPD the
  switch goes on.

### Gadget specific, not `Alsa` specific

- Availability: an `Alsa` source is offered when its ALSA card exists and the local CamillaDSP and
  systemd checks of phase 3 pass. For the gadget the card exists only with the controller and
  `headbox-gadget.service`, so that check is covered.
- The orange LED (phase 5, `gadget.0/suspended`): only for the gadget, recognised by its device
  (`hw:UAC2Gadget`). Other `Alsa` sources have no "connected" state for now.
- Phase 7 (the gadget's bit depth in `headbox.conf`): the gadget's `capture.format` must match
  `HEADBOX_USB_BITS`. Decided in phase 7: the backend takes the gadget's format from that setting,
  `sources.yml` leaves it out (`with_gadget_format`).

### Units

`headbox-usb.sh` reads the gadget's `Capture Rate`, `headbox-usb-setrate.service` has
`-d hw:UAC2Gadget`: tied to the gadget. One template unit per `Alsa` source:

- `headbox-source@<id>.service`, its parameters (device, rate control, fixed rate) in
  `/var/lib/headbox/source-<id>.env`, written by the backend before the start
  (`EnvironmentFile=`). `headbox-source-setrate@<id>.service` only with a `rate_control`.
- The polkit rule allows start / stop of `headbox-source@*.service` instead of the one unit.
- Only one runs at a time: selecting a source stops the other one first.

### Ids, backend and UI

- `source_selection` is stored as the `id` (a string), not the index: reordering `sources.yml`
  would otherwise switch the source. A stored number from before (0, 1) is read as `moode` /
  `usb` once.
- The event `sources` (backend → UI) sends `[{id, label}]` of the available sources, like
  `room_labels`; the fixed list in `views/Source.svelte` goes. `source_selection` carries the id
  both ways. Backend and UI in one commit.
- The USB LED warning (phase 5) is sent for the gadget source's id.

### Like `rooms.yml`

- `/etc/headbox/sources.yml`, a conffile in the config folder (`config/sources.yml` in the
  repository), read at startup.
- At most 4 sources, as the SOURCE view has room for: the entries after the 4th valid one are
  ignored with a warning, like the rooms after the 5th.
- An invalid entry (no id, a double id, unknown type, `Alsa` without `device`, a second `Stdin`)
  is skipped with a warning and doesn't count; a missing or empty file gives the default: moOde (`Stdin`,
  `mpd: stop`), plus USB when the gadget's card exists.
- The UI shows the available sources only; with one source no buttons (phase 3).

### Settings and names

- `HEADBOX_USB_SOURCE` and `HEADBOX_USB_SERVICE` go: the entries in `sources.yml` say which
  sources there are. `HEADBOX_MPC` stays as the path of `mpc`. `headbox.conf`, READMEs along.
- Names after the role, not after moOde or `alsa_cdsp`: the saved capture is the base capture
  (`base_devices.yml`, `main.py --restore-base-capture`, `restore_base_cli`), `Source.MOODE` /
  `USB` / `TOSLINK` and `SOURCE_IDS` go, a source is a `SourceConfig` from the file.

### Tests

- Reading `sources.yml`: valid file, every invalid entry, the default without a file, a 5th
  source ignored.
- The swap per `Alsa` source (its keys, `rate_adjust` true and false), the restore for `Stdin`.
- `mpd`: `status` before `stop` / `pause`, `play` only when it was playing and only on a user
  switch, the stored flag after a restart.
- The stored id, and a stored number from before.
- UI: the source buttons from `sources`.
- On the Pi: moOde ↔ USB with `pause` and with `stop`, a playing and a paused MPD; a second
  `Alsa` source if one is at hand.

### Note: other players

AirPlay, Spotify Connect, Squeezelite and other players also play through `alsa_cdsp`; the `mpd`
option doesn't stop them, so one of them starting during another source fails on the busy DAC
and port. Possibly later, not part of this phase: per source a stop, a start and a status
command, as general as `mpd` is for MPD.

## Phase 10: a source that isn't there yet

Status: implemented (`sources.absent`, `sources.status`, `Switcher.select(start=False)`,
`Switcher.start` / `stop`, `check_sources` in `eventhandlers.py`, the UI's `source_status`), unit
tested (backend, UI check and tests) and the handler flow smoke tested with fakes. Tested on the Pi
(2026-11-17): the orange LED and the recovery (USB without a pc, the gadget's card at a restart).
Still to test: the MOTU switched off at boot, and switched on and off while selected. As built,
differing from or adding to the text below:

- `unavailable()` keeps its name with only the installation reasons; `absent()` is the card check
  (with the gadget hint in its reason), `status()` the per-source result for the LEDs.
- The orange shows on the LED of the **selected** source only, as for a room whose files are
  missing (the `Led` warning is on a lit LED); an unselected absent source looks as before.
- Selecting without the device stops all source units, its own too (one left from before would
  restart), and doesn't wait for port 1234: `Switcher.start` waits for it when the device comes.
- The monitor's start runs in the monitor loop (port wait and start check, up to ~7 s); a user
  switch and the monitor are kept apart by a lock in the handler. A failed start goes back to the
  home source as a failed switch does (`_back_home`), also stored.

Since phase 9 an `Alsa` source whose ALSA card is missing at startup is left out of the SOURCE
view. A DAC or capture card that is switched off, unplugged or not up yet at boot (also the
gadget's card before `headbox-gadget.service`) then needs a restart of headbox once it is there.
This phase handles every `Alsa` source as the USB source already is handled without a pc (phase 5):
the button stays, its LED is orange while the device isn't there, and the source plays by itself
when the device comes.

### Two kinds of "not available"

`sources.unavailable()` mixes reasons that don't change while headbox runs with one that does:

| Reason | Kind | Result |
|---|---|---|
| CamillaDSP on another computer, not Linux, no systemd, `headbox-source@.service` not installed | installation | left out, as now |
| no ALSA card for `device` | device | listed, absent (orange) |

`check()` at startup only drops a source for an installation reason; a missing card is a state of
the source, not a reason to drop it.

### The state of a source

The monitor (every 2 s, as `check_usb_connected` now) checks each listed source:

- `Stdin`: always present.
- `Alsa`: its card exists (`/proc/asound/<card>`, a cheap `os.path.exists`).
- The gadget: its card exists and the gadget isn't suspended (`sources.usb_connected`, phase 5).

The event `source_status` (backend → UI, `{id: bool}`, on connect and on a change) replaces
`usb_connected`; the UI shows the orange warning on the LED of a source that is `false`, not only
on the gadget's. Backend and UI in one commit.

### Selecting and losing a device

- **Selecting an absent source** is allowed and stored, as USB without a pc: the LED goes orange,
  MPD is stopped / paused as at every switch away from the base source, the other source units are
  stopped and `headbox.yml` gets the source's capture. Its unit isn't started: it would only fail
  and restart every second. No fallback to the home source.
- **The card appears** while its source is selected: the monitor starts the unit through the
  normal start path (wait for port 1234, write `source-<id>.env`, start, the NRestarts check).
- **The card disappears** while its source plays: the monitor stops the unit, the selection stays,
  orange. Without this the unit restarts every second (`Restart=always`,
  `StartLimitIntervalSec=0`) with a failure in the journal each time; it would come back by
  itself, but without a warning in the UI.
- **The fallback to the home source** stays for real failures only: the card is there and the unit
  doesn't keep running (DAC busy, rate refused).
- `Restart=always` without a start limit stays: it covers the short capture errors with the card
  present (the gadget without a pc, a rate change).
- The gadget's "present, no pc" and "card missing" both show orange; the unit runs for the first
  (CamillaDSP waits for the pc, `stop_on_inactive`), not for the second.

### At startup

The stored source is selected also when its card is missing: it waits orange, as USB with the pc
off at boot. moOde stays silent until the device comes or another source is chosen; the orange LED
shows why. A stored source dropped for an installation reason plays as the home source, as now.

### Card names, not numbers

A card number (`hw:2`) can change when devices are plugged in another order, and the check then
looks at the wrong card. The comment in `sources.yml` and the README recommend the card name
(`hw:CARD=<name>` or `hw:<name>`, see `aplay -l` / `arecord -l`); `SourceConfig.card` already
takes names. A number is still accepted.

### Not in this phase

"Card present" doesn't mean a signal: a TOSLINK receiver that is on without input is present.
Detecting a missing signal, per device, is a separate topic.

### Code changes

- `sources.py`: `unavailable()` split into the installation check (used by `check()`) and
  `present(source)` (the card, plus the suspend check for the gadget).
- `Switcher`: selecting an absent `Alsa` source does the handoff without the unit start; a start
  and a stop of the selected source's unit on its own, for the monitor.
- `eventhandlers.py`: the monitor checks the presence of the selected source (the others too, for
  their LEDs), starts / stops its unit on a change and emits `source_status`; `usb_connected`
  goes, in state and handlers.
- UI: `labels.sourceStatus` instead of `labels.usbConnected`, the warning per source in
  `views/Source.svelte`.
- `config/sources.yml`, README, `backend/CLAUDE.md`, `ui/CLAUDE.md` along.

### Tests

- `check()`: a missing card keeps the source, an installation reason drops it.
- Selecting an absent source: MPD handoff and swap, no unit start, no fallback.
- The card appears: the unit starts; the card disappears: the unit stops, the selection stays.
- At startup with the stored source absent: selected, waiting.
- `source_status` per source, the gadget with and without a pc.
- UI: the orange LED per source.
- On the Pi: a USB DAC or capture card as a second `Alsa` source, switched off at boot, switched
  on and off while selected; the gadget with the cable pulled.

## Phase 11: the pitch control detected

Status: implemented (`sources.PITCH_CONTROLS`, `SLIP_RESAMPLER`, `Switcher._has_pitch` /
`_ensure_alsa`, `SourceConfig.pitch`, `SupplementaryGroups=audio` in `headbox.service`), unit
tested; `amixer -c <card> controls` as the `headbox` user with the group `audio` checked on the Pi.
Tested on the Pi (2026-11-17) with the package: the gadget with its pitch control, the MOTU
UltraLite AVB with `Slip`. As built, differing from the design below:

- **Read once per session and source**, not at every switch (`Switcher._pitch`): a pitch control
  belongs to the device. Only a successful read is kept; one that fails (no card yet, the gadget at
  boot, no `amixer`) gives `Slip` for that switch and is read again at the next switch or at the
  start of a waiting source. The monitor drops the value of a source whose card is gone
  (`forget_pitch`), so a device that comes back as another one (a card number taken over) is read
  again. A restart of headbox starts empty, which is also when `sources.yml` and the gadget settings
  change. The swap itself still runs at every switch, with the kept value.

### Problem

The capture device and the DAC have separate clocks, which drift apart: without a correction the
playback buffer runs empty (dropouts) or fills up (a growing delay). Since phase 9 `rate_adjust` in
`sources.yml` chose how CamillaDSP corrects it: `true` the device's pitch control (no resampler),
`false` the async resampler (`AsyncSinc`, `Balanced`). That is a property of the device, not a
preference, and easy to get wrong: the turntable entry on the Pi (the MOTU UltraLite AVB, card
`AVB`) had `rate_adjust: true`, but the card only has `Internal Clock Validity`. CamillaDSP then had
neither a pitch control nor a resampler, and its README says: "rate adjust requests cannot be
applied, so independent clocks will still drift over long runtimes".

### CamillaDSP 5.0

`enable_rate_adjust: true` corrects the drift in the first way available:

1. the capture device's pitch control: `Capture Pitch 1000000` (the USB gadget) or
   `PCM Rate Shift 100000` (the ALSA Loopback). The samples pass unchanged.
2. a resampler that can change its ratio: `AsyncSinc`, `AsyncPoly` or, new in 5.0, `Slip`.
3. neither: no correction.

`Slip` is meant for two clocks at the same nominal rate: it inserts or drops a single frame now and
then, hidden by a short crossfade; no delay, no high-frequency roll-off, almost no CPU. It requires
`samplerate` = `capture_samplerate`. An Alsa source always has that: it runs at the sender's rate
(`-r` from `headbox-source.sh`) and `capture_samplerate` stays unset. `AsyncSinc` resampled every
sample for a drift of a few ppm.

### Design

- At the switch to an Alsa source, and at the start of a waiting one (phase 10), the backend runs
  `amixer -c <card> controls` and looks for `PITCH_CONTROLS`, as CamillaDSP does itself (once per
  session, see above).
- With one: `resampler: null` (CamillaDSP adjusts the device). Without one, or when the controls
  can't be read (no card yet, no `amixer`): `resampler: {type: Slip}`, which works on every device.
- The result goes into a copy of the source (`pitch`) for the swap only; the configured source and
  `sources.yml` have no such option. `_is_right` compares `resampler`, so `headbox.yml` follows when
  the detection changes (a source selected without its card gets `Slip` first, its start writes
  `null` for the gadget).
- `rate_adjust` in `sources.yml` is ignored with a warning, so the old entry on the Pi still loads.
- `headbox.service` gets `SupplementaryGroups=audio`: the controls (`/dev/snd/controlC*`) are
  `root:audio 0660`. Without it every device looks like one without a pitch control, the gadget
  too: it would still work (CamillaDSP prefers the pitch control and leaves `Slip` at 1:1), but not
  as intended.

### Found on the Pi

- `amixer -c AVB controls`: only `Internal Clock Validity`. The MOTU entry on the Pi also has
  `rate_control: Capture Rate`, which the MOTU doesn't have: the start script falls back to the
  fixed `samplerate` (44100 by default) and the setrate unit watches a control that isn't there.
  Its entry should have no `rate_control` and the `samplerate` the MOTU runs at.
- `amixer -c UAC2Gadget controls` as `headbox` with the group `audio`: `Capture Pitch 1000000` and
  `Capture Rate`.

### Tests

- Unit: the gadget without `pitch` configured gets no resampler after the switch, a device without
  a pitch control `Slip`, unreadable controls `Slip`, the Loopback's `PCM Rate Shift 100000` counts,
  the start of a waiting source detects again, an old `rate_adjust` warns; one read per session, a
  failed read not kept, a read again after `forget_pitch`, a pcm device never read.
- On the Pi: USB and the MOTU, each for an hour or more: no dropouts, a stable delay; the log line
  "has a pitch control" / "has no pitch control" once per source; `headbox.yml` with `resampler: null` for USB and
  `type: Slip` for the MOTU.

## Phase 12: the wait at a track start on USB

Status: a workaround in 0.5.0 (a shorter restart, a fast check, cached jsonpath expressions, see
below), measured on the Pi on 2026-11-17: **0.6–0.7 s per rate change** (was 4.7 s). The
attempt to keep CamillaDSP running at a rate change was implemented, failed on the Pi and was rolled
back on 2026-11-17; its code, tests and notes are in the git stash "phase 12 attempt (wait mode,
backend follows the rate), rolled back 2026-11-17" (`git stash list`, `git stash show -p`).

### Problem

With the USB source the first track, and every track after a pause or at another rate, takes 3.5 to
5 s before it sounds. The journal of one rate change (44.1 → 192 kHz, 2026-11-16 21:19:50):

| Time | What | Cost |
|---|---|---|
| 50.948 | the pc closes or reopens its stream: CamillaDSP "Capture stopped" and **exits** | |
| 52.031 | systemd restarts the unit (`RestartSec=1`) | 1.1 s |
| 52.188 | the new CamillaDSP plays, **muted** (`-m`) until the backend applied volume and mute | |
| 52.039 → 54.044 | the backend lost its connection, retries at its next monitor check (2 s) | 2.0 s |
| 54.044 → 55.673 | the backend applies the whole state; at 192 kHz the room is rejected first and sent again without it | 1.6 s |

At 44.1 kHz (21:19:34) about 3.5 s. The whole chain starts again at every track: CamillaDSP exits,
systemd restarts it, it starts muted, the backend reconnects and applies everything.

### How CamillaDSP 5 handles the gadget

From its source (`src/alsa_backend/utils.rs`, the events of the gadget's `Capture Rate`) and
`docs/backend_alsa.md`. `stop_on_inactive` is a key of the **capture device** (default `false`),
not of `devices`; the `devices` keys `stop_on_rate_change` and `rate_measure_interval_s` are for
devices that don't report their rate and stay at their defaults.

| `Capture Rate` event | CamillaDSP |
|---|---|
| becomes `0` (the pc stops its stream: pause, end of a track) | stops **only with `stop_on_inactive: true`**, else it waits |
| back at the **same** rate | "Capture device resumed with unchanged sample rate": goes on |
| back at **another** rate | always stops (`CaptureFormatChange`), whatever `stop_on_inactive` says |

Without wait mode (`-w`) a stop means the process exits, and the unit restarts it. The first track
after selecting USB is a rate change too: when the unit starts without a stream, `Capture Rate` is
`0` and `headbox-source.sh` starts at the fallback `samplerate` (44100).

### The temporary workaround (0.5.0)

1. **`stop_on_inactive: false`** in the gadget's capture, in `/etc/headbox/sources.yml` on the Pi
   (`capture: {format: S24_3_LE, stop_on_inactive: false}`). A pause or the next track at the same
   rate no longer ends CamillaDSP: the music starts at once. Tried on the Pi, works. Write `false`,
   don't remove the key: `CaptureSwap._is_right` only compares the source's own capture keys, a
   `true` left in `headbox.yml` counts as right. The shipped `config/sources.yml` and the defaults
   in `sources.py` have `false` too (0.5.0, 2026-11-18).
2. **A shorter restart** for a rate change, which still goes through the exit and the restart:
   - `RestartSec=200ms` in `headbox-source@.service` (was 1 s): about 0.8 s less. On a real error
     (DAC busy, card gone) the unit retries 5 times a second until the start check or phase 10
     stops it; the start check (`NRestarts` after 1.5 s) still sees it.
   - The backend's monitor checks every 0.25 s instead of 2 s while an Alsa source is selected and
     its CamillaDSP isn't connected with the headbox config (`RECONNECT_INTERVAL_S`,
     `_reconnecting` in `eventhandlers.py`): 1 s less on average, up to 2 s.
   - Expected: a rate change in about 2.5 s instead of 4.7 s.
3. **Measuring the rest:** the apply's log line has its time, "headbox state applied to cdsp in
   1.42 s (GetConfig 0.05 s, SetConfig 1.30 s)". To measure with the room on and off, at 44.1 and
   192 kHz: when `SetConfig` is most of it and much shorter without the room, the remaining wait is
   CamillaDSP loading the room's convolution files.

Not done: starting CamillaDSP unmuted (without `-m`) for an earlier sound: it would play the file's
settings and audibly switch to the headbox settings (crossfeed, EQ, room) a second later, at a
volume the backend hasn't set yet.

### Problems found

1. **camilladsp-setrate 2.2.1 doesn't work with CamillaDSP 5.** CamillaDSP 5 has a new websocket
   protocol: a command is a JSON object (`{"command": "GetConfig"}`), a reply `{"reply": ...,
   "result": ..., "value": ...}`. setrate still sends the old plain strings (`"GetConfig"`);
   CamillaDSP answers `{"reply":"Invalid","error":"invalid type: string \"GetConfig\", expected
   internally tagged enum WsCommand ..."}`, setrate takes that for the config ("Error in the
   preparation of the command SetConfig. ret=-1"), exits with 255 and is restarted, at every rate
   change. It has never worked with CamillaDSP 5: a rate change only works because CamillaDSP exits
   and its restart reads the new rate with `amixer`. **Removed from headbox in 0.5.0**
   (`headbox-source-setrate@.service`, the `Wants=` in `headbox-source@.service`, `Recommends`, the
   README): it wasn't used. Even a version for CamillaDSP 5 wouldn't be: without wait mode
   CamillaDSP exits within ~20 ms of the rate change, before setrate can send a config; with wait
   mode it would run into the filled-in `$samplerate$` (problem 3) and change the running config
   behind the backend's back (the backend sends its own copy, with the old rate, at the next
   change). The installed `camilladsp-setrate` package isn't touched; nothing starts it anymore.
2. **Wait mode with setrate: silence.** `camilladsp -m -w` tried on the Pi: CamillaDSP stays alive
   after the rate change as it should, but nothing restarts it (1.). No sound after the first rate
   change; undone.
3. **Wait mode with the backend restarting the processing** (the stashed attempt): while an Alsa
   source plays the backend checks every 0.2 s; when CamillaDSP waits with `CaptureFormatChange` it
   sends `SetConfig` with the config that ran and the new samplerate. Found on the Pi:
   - **The rate in the stop reason is an estimate.** `CaptureFormatChange: 192000`, but at the
     restart the gadget refused 192000 (`snd_pcm_hw_params_set_rate`: Invalid argument, a
     `CaptureError`); its `Capture Rate` was 44100 again. CamillaDSP then waited with a capture
     error: silence. Fixed in the attempt by reading the gadget's `Capture Rate` at the restart
     (`amixer cget`), waiting while it is `0`, and retrying a capture error every 2 s.
   - **`GetPreviousConfig` has `$samplerate$` filled in** (`BRIR_..._44100.wav`): at 192 kHz the
     room asked for the 44.1 kHz file and was rejected. Fixed in the attempt by sending the
     backend's own config (the room files with `$samplerate$`), CamillaDSP's previous one only
     without it and then a complete apply.
   - **The second Pi test with both fixes still wasn't right**; the cause wasn't analysed. Rolled
     back to the restart path, which is slower but stable.
4. **Other risks of wait mode**, seen while designing: CamillaDSP doesn't exit on a device error
   either (DAC busy at the switch), so the unit stays active and the start check (`NRestarts`)
   passes: the attempt asked CamillaDSP itself (`GetState`, `GetStopReason`). And
   `stop_on_inactive: true` with wait mode leaves CamillaDSP waiting in silence after a pause (stop
   reason `Done`): the attempt forced `false` for every Alsa source.

Checked on the Pi while CamillaDSP waited after a rate change (read-only websocket commands):
`GetState` → `Inactive`; `GetStopReason` → `{"CaptureFormatChange": 192000}`; `GetConfig` → `null`;
`GetPreviousConfig` → the last running config (10.7 kB) with `$samplerate$` filled in. pycamilladsp 5
(`/usr/lib/python3/dist-packages/camilladsp`) has `general.state()`, `general.stop_reason()` (the rate
in `.data`), `config.previous()` and `general.subscribe_state()` (which takes the websocket for
itself).

### Timing measured on the Pi (2026-11-17)

**First measurement (19:35–19:38), with the 0.5.0 package installed:** a rate change took 2.8 s
(192 → 44.1 kHz at 19:38:31: CamillaDSP gone after 0.02 s, restarted after 1.18 s, connected after
0.1 s, applied after 1.46 s). The restart still took 1.2 s: systemd used the **old hand-installed
units** in `/etc/systemd/system` (`headbox-source@.service` with `RestartSec=1`,
`headbox-source-setrate@.service`, `headbox-gadget.service` without phase 7's settings and the
condition) and the drop-in `headbox.service.d/phase8.conf`, which shadow the package's in
`/usr/lib/systemd/system` (`systemctl show <unit> -p FragmentPath`). The cleanup of phase 4 ("The
Pi: from the hand install to the package") hadn't been done completely; done on 2026-11-17 19:42:

```sh
sudo systemctl stop headbox 'headbox-source@*'
sudo rm /etc/systemd/system/headbox-gadget.service \
        /etc/systemd/system/headbox-source@.service \
        /etc/systemd/system/headbox-source-setrate@.service
sudo rm -r /etc/systemd/system/headbox.service.d
sudo systemctl daemon-reload
sudo systemctl reenable headbox-gadget.service
sudo systemctl restart headbox-gadget
sudo systemctl start headbox
```

**Second measurement (19:43–19:45), with the package's units** (`RestartSec=200ms`, no drop-ins,
the gadget with phase 7's settings):

| Rate change | Stop → restart | Restart → connected | Apply | Total |
|---|---|---|---|---|
| 19:43:24, 44.1 → 192 kHz | 0.23 s | 0.21 s | 1.42 s | **1.86 s** |
| 19:43:28, 192 → 44.1 kHz | 0.25 s | 1.38 s | 1.42 s | **3.05 s** |
| 19:45:18, 44.1 → 192 kHz | 0.44 s | 1.45 s | 1.39 s | **3.29 s** |

Before: 2.8 s with the old units, 4.7 s originally.

1. **The restart** takes 0.2–0.45 s instead of 1.2 s: `RestartSec=200ms` works.
2. **The reconnect** takes 0.2 to 1.45 s. The fast check (`_reconnecting`) only starts once the
   backend's status is no longer `ACTIVE`, and the backend notices a lost connection at its next
   2 s check: in the first case that check came right after the restart, in the others it waited up
   to 1.4 s. The same after selecting USB: at 19:43:09 the backend connected 2 s after the switch.
3. **The apply** takes a constant ~1.4 s, of which `GetConfig` 0.1 s and `SetConfig` 0.02 s: not
   CamillaDSP (it answers a command in 0.1 ms) and not the room's convolution files. The rest is
   the backend itself: one apply parses **63 jsonpath expressions** (`jsonpath_ng.ext.parse` in
   `cdsp.py`: the pipeline steps, crossfeed, balance, room, the PEQ bands), about 20 ms each on the
   Pi, 1.3 s in all (measured offline with the real `headbox.yml` and a fake client: 1.30 s). The
   same expressions are parsed again at every apply and at every change from the UI.

### Proposal: about 0.5 s per rate change

Status: implemented (`cdsp.parse` with `lru_cache`, `_reconnecting` without the status condition),
unit tested (`tests/test_cdsp_cache.py`); offline on the Pi with the real `headbox.yml`: the first
apply after a backend start 1.24 s, every apply after it 0.006 s. Measured on the Pi, see below.

- **Check every 0.25 s while an Alsa source plays**, not only after the backend noticed the lost
  connection: `_reconnecting` true while an Alsa source is selected and not waiting for its card,
  whatever the status. A check is a 0.1 ms query (`GetConfigTitle`) and the source checks read
  `/proc` and `/sys`: no measurable load. The backend then notices an exit within 0.25 s, and a
  switch to USB connects within 0.25 s after the start check.
- **Cache the parsed jsonpath expressions** (`functools.lru_cache` around `parse` in `cdsp.py`;
  the expressions hold no data, `find` and `update` take the config as an argument). Measured
  offline: the first apply after a backend start 1.23 s (it fills the cache, 60 expressions), every
  apply after it 0.005 s. Every change from the UI gets faster too.
- Expected: 0.25 s restart + up to 0.25 s until noticed + 0.1 s connect + a few ms apply: about
  **0.4–0.6 s** per rate change, against 4.7 s originally.
- Tests: the cache (the same expression object for the same path, an apply's result unchanged);
  `_reconnecting` true while an Alsa source plays also when `ACTIVE`. On the Pi: the same
  measurement as above, rate changes in both directions and a switch to USB.

### Third measurement (2026-11-17 19:50), with the proposal

| Rate change | Stop → restart | Restart → connected | Apply | Total |
|---|---|---|---|---|
| 19:50:56, 44.1 → 192 kHz | 0.41 s | 0.12 s | 0.09 s (GetConfig 0.05 s, SetConfig 0.03 s) | **0.62 s** |
| 19:51:00, 192 → 44.1 kHz | 0.41 s | 0.24 s | 0.07 s (GetConfig 0.04 s, SetConfig 0.02 s) | **0.71 s** |

- **The apply** takes 0.07–0.09 s instead of 1.4 s: the cache works. The first apply after a
  backend start fills it and still takes about 1.2 s (selecting USB at 19:50:43: 1.14 s).
- **The reconnect** takes 0.12–0.24 s: the backend notices the exit at once ("lost connection"
  0.03 s and 0.13 s after the stop) and connects within the 0.25 s check.
- **The restart** is now the largest part: about 0.4 s, though `RestartSec` is 200 ms (0.23–0.44 s
  in the measurements). `RestartSec=100ms` might save 0.1–0.2 s more.

**Seen at the package upgrade (19:50:17–27), not caused by the timing changes:**

- The upgrade restarts `headbox-gadget.service` (`dh_installsystemd` restarts the enabled units
  after an upgrade) while USB played: the gadget's card was gone for a moment and CamillaDSP
  panicked (`snd_hctl_handle_events`: No such device), as it may when its card disappears.
- After it, the DAC refused to open for about 10 s (`Playback error: snd_pcm_open` failed with
  `Unknown errno (524)`, an error of the kernel's USB audio driver). The source unit restarted about
  70 times in 8 s ("Scheduled restart job immediately on client request": a `systemctl start` meets
  the unit waiting for its restart, systemd then doesn't wait `RestartSec`). The backend's start
  check caught it and fell back to moOde at 19:50:21; selecting USB again at 19:50:43 worked.
  Why the DAC refused is not known.

### Possible next steps

- ~~`RestartSec=100ms`~~: done (0.5.0).
- ~~Fill the jsonpath cache in the background when the backend starts~~: done (0.5.0,
  `cdsp.warm_parse_cache`, started from `main.py`: the jsonpath expressions of an apply parsed on
  the shipped `headbox.yml` without CamillaDSP, 60 in 1.27 s on the Pi; an apply after it parses
  nothing new).
- Don't restart the gadget at a package upgrade (`dh_installsystemd --no-restart-after-upgrade` for
  `headbox-gadget.service`): an upgrade then doesn't interrupt USB playback; a changed gadget script
  or setting applies at the next reboot or `systemctl restart headbox-gadget`.
- Look at the DAC's errno 524 after the gadget restart, if it comes back.
- ~~Put `stop_on_inactive: false` in the shipped `sources.yml`~~: done (0.5.0).
- The rate change without an exit, again: from the stash, with the second Pi test analysed first
  (its journal). The backend should do the restart itself (it owns the config), not a
  camilladsp-setrate for CamillaDSP 5: see problem 1.
- ~~Remove camilladsp-setrate from the package~~: done in 0.5.0 (problem 1).

## Phase 13: the volume from CamillaDSP

Status: implemented (`cdsp.read_main_fader`, `apply_state(main_fader=...)`; in `eventhandlers.py`
`follow_main_fader`, `_apply_on_start`, `_own_main_change`, the monitor at 0.5 s while the headbox
config is active; `views/Volume.svelte` shows a value outside -60..0 dB at the knob's end), unit
tested (`tests/test_cdsp_volume.py`), the handler side smoke tested with fakes (a change taken,
within 0.1 dB nothing, mute, the own change not read back, the start on moOde and on USB). Tested
on the Pi with the package (2026-11-18): works. As built:

- The monitor's interval is 0.5 s whenever the headbox config is active (a full check: the config
  title, the sources, the main fader; each a fraction of a millisecond), 0.25 s while an Alsa
  source plays (phase 12), else 2 s.
- The own change is a time window (1 s, `OWN_CHANGE_S`) set by the `volume_level` and `mute_enabled`
  handlers before they change anything, and by the apply on an Alsa source.
- Which source "owns" the main fader at the start: CamillaDSP's everywhere except an Alsa source
  that headbox started (`_cdsp_owns_main_fader`); a remote CamillaDSP counts as CamillaDSP's.
- The volume taken from CamillaDSP is stored rounded to 0.01 dB.

### Problem

The backend sets CamillaDSP's main fader (volume and mute) and assumes nobody else does. Others do:
moOde's volume knob through `mpd2cdspvolume` (MPD's volume to CamillaDSP), the CamillaDSP GUI, and
with phase 6 the pc's volume slider. The Headbox UI then shows a stale volume until the next change
in Headbox, which then jumps from the value it knew.

### Why before phase 6

CamillaDSP 5 can link its main fader to a volume and mute control of the capture device
(`link_volume_control` / `link_mute_control` on the capture, `docs/backend_alsa.md`, "Linking
volume control to device volume", meant for the USB gadget): an event of that control sets the
fader's target volume (`src/alsa_backend/device.rs`, `StatusMessage::SetVolume`). Phase 6 then is
mostly configuration: the gadget's volume and mute controls on (`c_volume_present`,
`c_mute_present`, a new `bcdDevice`) and the two keys in the USB source's `capture`. With this
phase Headbox's volume knob follows the pc's slider by itself.

### Found in CamillaDSP 5 and moOde

- `GetFaderVolume` returns the fader's **target** volume (`processing_params.target_volume`,
  `src/websocket_server/mod.rs`), not the value during a ramp (`volume_ramp_time_ms`): a poll never
  sees in-between values. A linked control sets the same target.
- No event for a volume change: CamillaDSP 5 has subscriptions for the state, the levels and the
  spectrum only. A subscription would also take the backend's only websocket connection. So: poll.
- moOde starts CamillaDSP per stream with a statefile (`/etc/alsa/conf.d/camilladsp.conf`:
  `cargs -s "/var/lib/cdsp/statefile.yml"`, all five faders and mutes): each new CamillaDSP of the
  moOde source starts with the volume moOde had. An Alsa source's CamillaDSP has no statefile and
  starts muted (`-m`), its volume comes from the backend.
- A query takes 0.1 ms on the local websocket (measured, phase 12).

### Design

- **Read the main fader** in the monitor while the headbox config is active: `GetFaderVolume` and
  `GetFaderMute` for fader 0 (`Main`). Every 0.5 s (a change in moOde or the GUI shows in the UI
  within half a second): the monitor's interval while the headbox config is active, or a separate
  light check between its full checks, as phase 12's fast check.
- **When it differs from `hbConfig`** (`volume_level` more than 0.1 dB, `mute_enabled`): take it
  into `hbConfig`, send it to the UI clients (the existing `volume_level` / `mute_enabled` events,
  so no change in the UI) and store it (`state.yml`). Not sent back to CamillaDSP.
- **Only the main fader.** The other faders (gain, MS, crossfeed, crossfeed headroom: `CDSPSliders`)
  belong to Headbox, nobody else changes them; balance is a filter, not a fader.
- **The backend's own changes:** the value the backend sent last is what it expects; a poll that
  still reads the old value right after a change (the knob being turned, the throttled updates)
  must not set it back. Ignore the poll for about a second after the backend set the volume or
  mute, or compare with the value sent last instead of `hbConfig`.
- **Which value wins when the headbox config becomes active** (`became_active`, today: the backend
  applies its whole state, its volume included):
  - **moOde source:** take CamillaDSP's volume and mute (from moOde's statefile) into `hbConfig`
    instead of applying Headbox's: a change in moOde while nothing played isn't overwritten at the
    next track. Apply the rest of the state as now.
  - **An Alsa source:** apply Headbox's volume and mute as now: its CamillaDSP starts muted without
    a statefile.
- **Range:** CamillaDSP's fader goes from −150 to +50 dB (or its `volume_limit`); the Headbox knob
  has its own range. A value outside it is shown at the knob's end, the real value is stored.

### Not in this phase

- **The other direction:** a change in Headbox doesn't move moOde's knob (`mpd2cdspvolume` only goes
  from MPD to CamillaDSP). moOde's knob shows MPD's volume, which may then differ from CamillaDSP's.
- **The pc's slider** is phase 6 (the gadget's controls, the linked capture keys).

### Code changes

- `cdsp.py`: read the main fader's volume and mute (`volume.volume(0)`, `volume.mute(0)` in
  pycamilladsp 5, or the queries), under the lock; the value sent last per fader.
- `eventhandlers.py`: the check in the monitor, the comparison, `hbConfig` updated, emitted and
  stored without a CamillaDSP update; the start rule above (`apply_state` without the main volume
  and mute for the moOde source, after taking CamillaDSP's).
- `ui/`: nothing, the knob follows the events.

### Tests

- Unit (a fake client): a changed fader is taken into the state and emitted, no update sent back;
  within 0.1 dB nothing; the backend's own change isn't read back during the knob turn; the moOde
  source takes CamillaDSP's volume at the start, an Alsa source gets Headbox's; mute too.
- On the Pi: moOde's knob, the CamillaDSP GUI's volume and mute: the Headbox knob follows within
  0.5 s; turning the Headbox knob doesn't jump; a change in moOde while nothing plays is kept at the
  next track; USB still starts at Headbox's volume.

## Open points

- **Headbox volume vs. moOde knob.** `mpd2cdspvolume` changes the main fader without the backend
  knowing; the Headbox UI shows its own last value until the next change. Phase 13 lets Headbox
  follow; the other direction (moOde's knob following Headbox) stays open.
