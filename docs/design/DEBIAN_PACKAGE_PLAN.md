# Debian package – plan

Install headbox on a Pi (Debian Trixie / moOde) with `sudo apt install ./headbox_<version>_all.deb`.
The backend runs as a systemd service on the system Python with Debian's packages, without a
venv and without pip. The UI is installed as a finished build. Packaging follows mweb
(`../mweb/debian`, `../mweb/plan.md` §13): a native package (`3.0 (native)`) with `debian/` in the
root of this repository, debhelper compat 13.

## Status (2026-10-25)

Done:

- The code changes of 1: all `HEADBOX_*` variables in `settings.py`, the config and state folders
  for systemd, `127.0.0.1` as CamillaDSP default (commit 41bc89e).
- One version, `VERSION` in `settings.py` (0.1.0); `main.py --version` prints it (7).
- `LICENSE` (GPL v3 only); `debian/copyright` with the BSD-3-Clause port `calc_filters` in
  `bs2b.py`, the MIT knob skin and the AutoEq test data (MIT).
- The `debian/` skeleton of 8, with the build output in `.gitignore`. Checked without a build:
  the scripts' shell syntax, the version check in `rules` (a mismatch stops the build),
  `systemd-analyze verify` of the unit. Port 9090 is free on moOde.

- First build `headbox_0.1.0_all.deb` (9c, 9d): pytest (17) and vitest (173) pass with the Debian
  packages, the contents and conffiles match 3, lintian `-EvIL +pedantic` is clean.

Next:

1. 9b: the backend on the Debian Python packages, the real test of the older versions (2).
2. Install, upgrade and purge tests (9e, 9f), README (9g).

Open:

- Remove `asyncify`, `click` and `aiofiles` from `requirements.txt` (2).
- Running the installed `main.py` by hand, outside systemd: the defaults relative to the code then
  point to `/usr/share/config` and `/usr/share/data`. Either set `HEADBOX_CONFIG_DIR` and
  `HEADBOX_STATE_DIR` by hand, or only use those defaults in a repository checkout. To decide.

## 1. Before packaging: code changes

The package can't be built as long as the backend finds its files relative to the code. These
changes come from [CONFIGURATION_PLAN.md](CONFIGURATION_PLAN.md), "Deployment: connection and
locations", and are needed first:

| Done | Was | Change | Where now |
|---|---|---|---|
| ✅ | `data/state.yml` relative to the code | `state.yml` in `HEADBOX_STATE_DIR`, else `$STATE_DIRECTORY`, else `data/` | `eventhandlers.py` (`HEAD_STATE_FILE`) |
| ✅ | `data/peq.yml` relative to the code | the same state folder | `peq.py` (`PROFILES_FILE`) |
| ✅ | `data/autoeq/` relative to the code | the same state folder (see 7) | `autoeq.py` (`CACHE_DIR`) |
| ✅ | `config/` relative to the code | `HEADBOX_CONFIG_DIR`, else `$CONFIGURATION_DIRECTORY`, else `config/` | `settings.py` (`CONFIG_DIR`) |
| ✅ | CamillaDSP host `192.168.178.33` | default `127.0.0.1`; the development host goes in `backend/.env` | `settings.py` (`CDSP_HOST`) |
| ✅ | `/usr/share/camilladsp/coeffs` fixed | `HEADBOX_COEFFS_DIR`, same default | `settings.py` (`COEFFS_DIR`) |
| ✅ | port 9090 fixed | `HEADBOX_PORT`, default 9090 | `settings.py` (`PORT`) |
| ✅ | `tools/autoeq_import.py` writes `data/peq.yml` | the same state folder | `peq.py` (`PROFILES_FILE`) |

The CONFIGURATION_PLAN only names `state.yml`. `peq.yml` and `data/autoeq/` were added later and
must move along, or the service writes into `/usr/share`.

`tools/autoeq_import.py` writes `data/peq.yml` directly. It should use the same rule, so that
`HEADBOX_STATE_DIR=/var/lib/headbox` points it at the installed state.

Done (commit 41bc89e). All variables, with the rule for `CONFIG_DIR` and `STATE_DIR`, are in `settings.py`, used by
all modules and the tool. The room and crossfeed lists moved from `settings.py` to `selections.py`. The
development host is in `backend/.env` (copy of `backend/.env.example`), which VS Code loads for the
terminal and the debugger.

## 2. Python dependencies

The backend runs on `/usr/bin/python3` (3.13 on Trixie). `requirements.txt` lists more than the
code imports. What the code really uses, with the Trixie package:

| Import | Debian package | Trixie | Pinned in `constraints.txt` |
|---|---|---|---|
| `camilladsp` | `python3-camilladsp (>= 5.0.0)` | 5.0.0-1moode1~dev1 (moOde repo) | git `next5` |
| `aiohttp` | `python3-aiohttp` | 3.11.16 | 3.14.5 |
| `socketio` | `python3-socketio` | 5.12.1 | 5.17.0 |
| `yaml` | `python3-yaml` | 6.0.2 | 6.0.3 |
| `jsonpath_ng` | `python3-jsonpath-ng` | 1.7.0 | 1.12.0 |
| `anyio` | `python3-anyio` | 4.8.0 | 4.15.1 |

Not imported anywhere, so not a dependency: `asyncify`, `click`, `aiofiles`. Remove them from
`requirements.txt` as well. Open.

Points:

- **Older versions.** Every Trixie package is older than the version developed against. The
  backend has never run on these versions. A test run on the system Python (step 9b) is the real
  check, before the package is built. aiohttp 3.11 and python-socketio 5.12 are the ones to watch.
- **anyio** is only used for `to_thread.run_sync` in `cdsp.py`. `asyncio.to_thread` does the same
  and is already used in `eventhandlers.py` and `autoeq.py`. Replacing it drops a dependency.
  Optional.
- **python3-camilladsp version.** `(>= 5.0.0)` accepts `5.0.0-1moode1~dev1`, because the compare
  is on upstream version 5.0.0 plus a revision. A pre-release named `5.0.0~rc1` would *not* match;
  write `(>= 5.0.0~)` if such a version must be accepted.
- **python3-camilladsp comes from the moOde repository**, not from Debian. On a plain Trixie
  image without that repository the package can't be installed. That is acceptable for a moOde
  box; mention it in the README.
- Keep `requirements.txt` and `constraints.txt` for development on a pc (Windows, venv).
  ✅ Done: `constraints.txt` converted from UTF-16 to UTF-8, and the spelling `contstraints.txt` in
  the README and `backend/CLAUDE.md` fixed.

## 3. Package layout

| Source | Installed as | Notes |
|---|---|---|
| `backend/headbox/*.py` | `/usr/share/headbox/backend/*.py` | private modules, not in `dist-packages`; byte-compiled by `dh_python3` |
| `ui/dist/` | `/usr/share/headbox/ui/` | the UI build, `HEADBOX_UI_DIR` |
| `config/rooms.yml`, `config/crossfeed.yml` | `/etc/headbox/` | conffiles: local edits survive upgrades |
| `config/headbox.yml` | `/usr/share/headbox/camilladsp/headbox.yml` | read by CamillaDSP, not by the backend; copied to the CamillaDSP configs folder, see 5 |
| `debian/headbox.conf` (new) | `/etc/headbox/headbox.conf` | conffile, `EnvironmentFile` of the service, see 4 |
| `debian/headbox.service` (new) | `/usr/lib/systemd/system/headbox.service` | |
| `config/sources.yml` | `/etc/headbox/` | conffile, the sources (USB_OTG_PLAN.md phase 9) |
| `system/headbox-gadget.sh`, `system/headbox-source.sh` | `/usr/share/headbox/system/` | the USB gadget and the start script of an Alsa source (USB_OTG_PLAN.md phase 4) |
| `system/headbox-gadget.service` | `/usr/lib/systemd/system/` | enabled; skipped without a USB device controller |
| `system/headbox-source@.service` | `/usr/lib/systemd/system/` | templates, not enabled: the backend starts an instance per Alsa source |
| `system/50-headbox.rules` | `/usr/share/polkit-1/rules.d/` | the `headbox` user may start / stop `headbox-source@<id>.service` |
| – | `/var/lib/headbox/` | `StateDirectory=headbox`: `state.yml`, `peq.yml`, `autoeq/` |
| `README.md` | `/usr/share/doc/headbox/` | |

The modules import each other script style (`from eventhandlers import ...`), so `main.py` is
started as a script: `ExecStart=/usr/bin/python3 /usr/share/headbox/backend/main.py`. Python then
puts `/usr/share/headbox/backend` on the path itself; no `PYTHONPATH` and no change to the imports
needed. Turning the backend into a real package (`python3 -m headbox`) is not needed for this and
stays out of scope.

All locations are set in the unit, not derived from the layout. The code keeps its
repository defaults for development.

No `/usr/bin/headbox`: nobody starts it by hand on the device.

## 4. Service

```ini
[Unit]
Description=Headbox headphone control surface for CamillaDSP
After=network.target camilladsp.service

[Service]
Type=simple
EnvironmentFile=-/etc/headbox/headbox.conf
Environment=HEADBOX_UI_DIR=/usr/share/headbox/ui
User=headbox
Group=headbox
ConfigurationDirectory=headbox
StateDirectory=headbox
ExecStart=/usr/bin/python3 /usr/share/headbox/backend/main.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

- **User.** A fixed system user `headbox`, created by `debian/headbox.sysusers` →
  `/usr/lib/sysusers.d/headbox.conf`, as in mweb:
  `u headbox - "Headbox backend" /var/lib/headbox`. No extra groups: the backend needs no device
  access (no audio, no GPU, no input), it only talks to CamillaDSP over the network and reads the
  coeffs folder. `StateDirectory=` creates `/var/lib/headbox` owned by `headbox`, so `peq.yml`
  can be edited by hand. Needs `dh-sequence-installsysusers` in Build-Depends: in compat 13
  `dh_installsysusers` doesn't run without it (mweb plan, finding in 9b).
- **Hardening**: `ProtectSystem=strict`, `ProtectHome=yes`, `PrivateTmp=yes`,
  `NoNewPrivileges=yes`. `ProtectSystem=strict` still allows the `StateDirectory`.
- **Enabled and started on install** (unlike mweb). The service is the whole package and harmless
  without CamillaDSP (gray LED). `dh_installsystemd` with its defaults does this, and restarts the
  service on upgrade.
- ✅ **Port 9090.** Free on moOde (checked on the development Pi).

### Settings file `/etc/headbox/headbox.conf`

The environment variables are of two kinds:

- **Locations** are set by the package and are not settings. `HEADBOX_UI_DIR` is in the unit;
  the config and state folders come from `ConfigurationDirectory=` and `StateDirectory=`
  (`$CONFIGURATION_DIRECTORY`, `$STATE_DIRECTORY`), so `HEADBOX_CONFIG_DIR` and
  `HEADBOX_STATE_DIR` stay unset under systemd. Those two are for running outside systemd.
- **Settings** that differ per setup go in `/etc/headbox/headbox.conf`, the `EnvironmentFile`
  of the unit. It sits next to `rooms.yml` and `crossfeed.yml` in the folder of
  `ConfigurationDirectory=headbox`, so all headbox settings are in one place, the same as
  `/etc/mweb/mweb.conf` for mweb (instead of `/etc/default/headbox`).

The packaged file has every line commented out with its default, so it only shows what can be
changed:

```sh
# /etc/headbox/headbox.conf: settings of the headbox service.
# Uncomment a line to change it, then: sudo systemctl restart headbox

# CamillaDSP websocket. On moOde CamillaDSP runs on the same machine.
#HEADBOX_CDSP_HOST=127.0.0.1
#HEADBOX_CDSP_PORT=1234

# Title of the CamillaDSP config that headbox controls. Other configs are left alone.
#HEADBOX_CDSP_TITLE=Headbox

# Port of the headbox UI and socket.io: http://<device>:9090/
#HEADBOX_PORT=9090

# Folder with the room (BRIR) WAV files, as CamillaDSP sees it.
#HEADBOX_COEFFS_DIR=/usr/share/camilladsp/coeffs

# Where the AutoEq results are downloaded from: a url or a local folder.
#HEADBOX_AUTOEQ_URL=https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results
```

`HEADBOX_PORT`, `HEADBOX_COEFFS_DIR` and the default `127.0.0.1` are in the code (1, done). The
code reads all these variables in `backend/headbox/settings.py`, in the same order.

**Customizing.** Edit `/etc/headbox/headbox.conf` in place; there is no separate local copy. It
is a conffile: dpkg keeps the edits on an upgrade, and only asks keep-or-replace when the
packaged file changed too. Because all lines are commented out, the packaged file rarely
changes. The `-` in `EnvironmentFile=-` lets the service start when the file was deleted.

Alternative for who prefers it: `sudo systemctl edit headbox` with `Environment=` lines in
`/etc/systemd/system/headbox.service.d/override.conf`. These override the settings file and are
never touched by dpkg, but put settings in a second place. Mention it in the README only.

The UI's `VITE_*` variables are not part of this: Vite writes them into the build.

## 5. CamillaDSP config and room files

**`headbox.yml`.** The package ships it in `/usr/share/headbox/camilladsp/headbox.yml`. When the
moOde CamillaDSP configs folder `/usr/share/camilladsp/configs` exists, `postinst` copies it
there, on install and on every upgrade, and overwrites the file that is there. The backend
depends on the pipeline steps and filter names in this file, so a new headbox version must come
with its own `headbox.yml`. Without moOde (no configs folder) nothing is copied and the user
imports the file, as the README describes now.

- The copy is done by `postinst`, not by `headbox.install`: the folder belongs to moOde, and
  dpkg must not own a file there.
- **Overwriting loses local edits.** A change made in the moOde CamillaDSP editor and saved as
  `headbox.yml` is gone after an upgrade. When the file in the configs folder differs from the
  shipped one, `postinst` first keeps it as `headbox.yml.dpkg-old` and logs a line. Say in the
  README that local changes belong in a config with another name (which headbox then ignores, by
  its title) or in the headbox settings.
- **Active config.** When `headbox.yml` is the active CamillaDSP config, CamillaDSP keeps
  running the old version until it is loaded again. Check in 9f whether moOde runs it from the
  file or from a copy (`working_config.yml`), and whether a reload is needed after an upgrade.
- **The output device** is kept on an upgrade: see 10.
- **Purge** removes `/usr/share/camilladsp/configs/headbox.yml` (and `.dpkg-old`); a plain
  remove leaves it.
- **Owner and mode** as moOde's own configs: `www-data:www-data 0666` (the folder is
  `root:root 0777`), so the moOde CamillaDSP editor can save it. `root` when there is no
  `www-data` user.

**Room WAVs.** `rooms.yml` refers to BRIR files in `/usr/share/camilladsp/coeffs`, from the
ASH-IR-Dataset. They aren't in this repository and aren't in the package: they come later with an
automatic download. Until then the rooms don't work after an install; the README says where to
get the files.

## 6. Building the UI

`ui/dist` is not in git and needs Node to build. `npm ci` downloads from the internet, which a
clean Debian build doesn't allow. The installed Node (24, from nodesource) is not Debian's either.

| Option | Pros | Cons |
|---|---|---|
| a. `debian/rules` runs `npm ci && npm run build` | one command builds everything | needs internet and Node on the build machine |
| b. build `ui/dist` first, `debian/rules` only copies it and stops with an error when it is missing | build needs no Node | two steps; risk of an old `dist` |
| c. commit `ui/dist` | simplest build | build output in git |

Chosen: a. The package is built on the development Pi, which has internet; reproducible builds
on a buildd aren't a goal. Node goes in `Build-Depends` as `nodejs (>= 20.19)` (vite 8), which
the nodesource package (24) satisfies.

## 7. Smaller decisions

- **AutoEq cache.** `data/autoeq/README.md` is a download that can be fetched again: by FHS a
  cache (`CacheDirectory=headbox` → `/var/cache/headbox`). Simpler: keep it in the state folder.
  ✅ Done: state folder, one location less (`autoeq/` in `STATE_DIR`).
- ✅ **`autoeq_import.py`.** Meant for a pc without internet on the Pi. On the device it is rarely
  needed: left out of the package.
- **Suggests.** `Suggests: camilladsp (>= 5.0.0~), mweb`. Neither is needed to install or run
  headbox: CamillaDSP can run on another host (`HEADBOX_CDSP_HOST`), and the UI works from any
  browser; mweb is only for the touch screen. apt installs neither by default (Suggests are only
  shown). On moOde `camilladsp` is already there, through `moode-player`. The version states that
  headbox needs CamillaDSP 5.x; `~` also accepts the `~dev` / `~rc` builds.
- **Purge.** `postrm purge` removes `/var/lib/headbox` and the copied `headbox.yml` (5). systemd
  doesn't do this. The `headbox` user stays, as with mweb.
- ✅ **Version.** One version for the whole package: backend, UI and package are released together.
  - `VERSION` in `backend/headbox/settings.py` (start: `0.1.0`, the version `ui/package.json` already
    has). It is the version of headbox, readable without the package, so development has it too.
  - `python3 main.py --version` prints it and stops (`argparse`, `action='version'`); the backend
    also logs it at start.
  - `debian/rules` stops the build when `debian/changelog`, `VERSION` and `ui/package.json` don't
    agree, as mweb does with `CMakeLists.txt`. A release changes the three together.
  - The changelog version is the Debian one (`0.1.0`, native, no revision), so they compare 1:1.
  - Optional, later: the backend sends it on connect and the UI shows it.
- **Tests at build.** `dh_auto_test` runs `pytest backend/tests` with the Debian packages and
  `npm test` (vitest). Build-Depends `python3-pytest` plus what the tests import (`python3-aiohttp`,
  `python3-yaml`); more runtime packages follow when there are tests for more modules. Skipped with
  `DEB_BUILD_OPTIONS=nocheck`.
- ✅ **License.** GPL-3.0-only (version 3 only, not "or later"), `LICENSE` in the repository root (the same text as mweb).
  `debian/copyright` also names:
  <!-- REUSE-IgnoreStart -->
  - `backend/headbox/bs2b.py`: only `calc_filters` is a port of
    `parameter_computation.pl` of camilladsp-crossfeed, Copyright (c) 2021, Yue Wang,
    BSD-3-Clause (compatible with GPL v3). The rest of the file is headbox's own, GPL-3.0-only. The
    file header says so, with the copyright line and `SPDX-License-Identifier: GPL-3.0-only AND
    BSD-3-Clause`.
  <!-- REUSE-IgnoreEnd -->
  - `ui/src/lib/knob/skinS10.ts`: the knob skin of react-rotary-knob-skin-pack, Hugo Zapata, MIT
    (built into the UI).
  - `backend/tests/autoeq/*`: AutoEq test data, Jaakko Pasanen, MIT (not installed).
- ✅ **`.gitignore`**: the build output in `debian/` (`files`, `*.substvars`, `*.debhelper*`,
  `debhelper-build-stamp`, `.debhelper/`, `headbox/`). The `.deb`, `.buildinfo` and `.changes` land
  in the parent folder, outside the repository.

## 8. Files in `debian/`

| File | Contents |
|---|---|
| `control` | `Source: headbox`, `Section: sound`, `Architecture: all`; Build-Depends `debhelper-compat (= 13), dh-sequence-python3, dh-sequence-installsysusers, python3, nodejs (>= 20.19), python3-pytest, python3-aiohttp, python3-yaml` (the last two for the tests); Depends `${misc:Depends}, ${python3:Depends}, python3-camilladsp (>= 5.0.0), python3-aiohttp, python3-socketio, python3-yaml, python3-jsonpath-ng, python3-anyio`; Recommends `sox, polkitd, mpc, alsa-utils` (`camilladsp-setrate` until 0.5.0, removed: USB_OTG_PLAN.md phase 12); Suggests `camilladsp (>= 5.0.0~), mweb` (7) |
| `rules` | UI build (6), version check, `dh_python3 /usr/share/headbox/backend`, install of the files of 3 |
| `headbox.install` | the table of 3 |
| `headbox.service`, `headbox.conf`, `headbox.sysusers` | 4 |
| `headbox.postinst` | copy `headbox.yml` to the CamillaDSP configs folder, keeping a changed one as `.dpkg-old` (5) |
| `headbox.prerm` | on remove stop the backend and the source units; on remove and upgrade put the base capture back in `headbox.yml` (`main.py --restore-base-capture`, USB_OTG_PLAN.md phases 8, 9) |
| `headbox.postrm` | purge of the state folder and the copied `headbox.yml` |
| `headbox.docs` | `README.md` |
| `headbox.lintian-overrides` | the UI's `index.html` and `robots.txt` are not documentation; `prerm` calls `systemctl` for the glob of the source instances |
| `changelog`, `copyright`, `source/format`, `source/options` | `3.0 (native)`; `tar-ignore` for `node_modules`, `ui/dist`, the venv and the runtime state; copyright: GPL-3 (version 3 only), the knob skin and the AutoEq test data (MIT) |

`${python3:Depends}` from `dh_python3` only adds `python3`; it doesn't detect the imports of
private modules. The packages above are listed by hand.

## 9. Steps

| Step | Done | What |
|---|---|---|
| 9a | ✅ | Code changes of 1. The development setup (venv, `data/`, `config/`) keeps working without variables, except the CamillaDSP host of the development device, now in `backend/.env`. |
| 9b | | Run the backend on the Pi with the system Python and the Debian packages: `sudo apt install python3-camilladsp python3-aiohttp python3-socketio python3-yaml python3-jsonpath-ng python3-anyio`, then `python3 -m pytest backend/tests` and `python3 backend/headbox/main.py` with `HEADBOX_CDSP_HOST` pointing to a test CamillaDSP. Fix what fails on the older versions. |
| 9c | ✅ | `debian/` files of 8, `dpkg-buildpackage -us -uc -b` (needs `python3-pytest`). |
| 9d | ✅ | Inspect: `dpkg-deb -c` matches 3; `conffiles` has `/etc/headbox/*.yml` and `/etc/headbox/headbox.conf`; `dpkg-deb -I` shows the Depends; `lintian` without errors. |
| 9e | | Install with `sudo apt install ./headbox_*_all.deb`. `id headbox` exists; `systemctl is-enabled headbox` = `enabled`, `is-active` = `active`; `/usr/share/camilladsp/configs/headbox.yml` is there. Open `http://<pi>:9090/`, the CamillaDSP LED turns green with `headbox.yml` active. State survives a restart; `/var/lib/headbox/state.yml` is owned by `headbox`. |
| 9f | | Upgrade: a local edit of `/etc/headbox/rooms.yml` and the presets in `state.yml` are kept; a changed `headbox.yml` in the configs folder is replaced and kept as `.dpkg-old`; the service runs afterwards. Check what CamillaDSP needs to pick up the new `headbox.yml` (5). Purge removes `/var/lib/headbox` and the copied `headbox.yml`. |
| 9g | | README: a "Install on moOde" section, including that `headbox.yml` is overwritten on upgrade; the Quick start stays for development. |
| 9h | | The sources and the USB gadget (0.4.0): the tests of USB_OTG_PLAN.md phase 4, after removing a hand install of the units. |

Findings of 9c and 9d:

- `postinst` has the sysusers snippet (`systemd-sysusers headbox.conf`), `py3compile` for
  `/usr/share/headbox/backend` and the systemd enable and start; `prerm` stops the service and runs
  `py3clean`.
- Depends as planned, plus the sysusers alternative from `dh_installsysusers` and `python3:any`
  from `dh_python3`.
- lintian: `unusual-interpreter /usr/bin/python` for `xfbsb2settings.py`; the shebang is removed
  (the file isn't executable, it's run as `python xfbsb2settings.py`).
  `package-contains-documentation-outside-usr-share-doc` for the UI's `index.html` and
  `robots.txt` is a false positive: overridden in `debian/headbox.lintian-overrides`.
- The build leaves the working tree clean: `ui/dist`, `ui/node_modules` and the `debian/` output
  are ignored.

## 10. Keep the output device on an upgrade

Status: implemented (`system/headbox-keep-playback.py`, `debian/headbox.postinst`,
`debian/headbox.install`), unit tested (`backend/tests/test_keep_playback.py`), the postinst
block run against a copy of the Pi's `headbox.yml` (its `plughw:0,0` kept, no `.dpkg-old`; with an
edit: `.dpkg-old`). Upgrade on the Pi to do. As built, differing from the text below:

- **The Stdin capture's format is kept too** (`devices.capture.format`, only when both captures
  are `Stdin`): moOde writes it (the Pi had `S32_LE`, the shipped file `S16_LE`). alsa_cdsp
  overrides it with `-f`, so it doesn't change the sound; without it every upgrade would leave a
  `.dpkg-old`.
- **A local change** is what the current file has and the new one hasn't: a key with another value
  or an extra key (not null). Keys only in the shipped file don't count: moOde and the GUI leave
  out the ones with a null or default value when they save (the Pi's file had no `extra_samples`,
  `labels`, `read_bytes`, `skip_bytes`).
- The script exits 0 (no local change), 3 (keep `.dpkg-old`, also for an unreadable or broken
  file, which then gets the shipped one) or 2 (usage). Any other failure of the script: `postinst`
  installs the shipped file as before, with the old `cmp` check for `.dpkg-old`.
- Nothing to carry over (first install, the same device): the shipped file byte for byte, its
  comments stay.

### Problem

`postinst` installs the shipped `headbox.yml` on every upgrade (5). Its playback device is the one
of the development device (`devices.playback.device: plughw:2,0`), not necessarily the DAC moOde
has selected. After an upgrade CamillaDSP plays to the wrong device or doesn't start, until the
user presses Apply in moOde's CamillaDSP screen (moOde writes its output device into the active
config) or sets the device by hand or in the CamillaDSP GUI. The README says so now.

### Design: `postinst` carries the playback device over

In the package, not in the backend: before installing the shipped file, `postinst` reads the old
`headbox.yml` and writes its output device into the new one.

- **What:** `devices.playback.device` and `devices.playback.format`, what moOde's Apply sets for
  the selected DAC. `channels` and `type` come from the shipped file: the pipeline's output depends
  on them and belongs to the version being installed.
- **How:** a small Python script in the package, `/usr/share/headbox/system/headbox-keep-playback.py`
  (from `debian/` or `system/`), called by `postinst` with the old, the shipped and the target
  file. `python3` and `python3-yaml` are `Depends`, so they are there when `postinst` runs. It
  loads the old file, takes the two values, loads the shipped file, sets them and writes the
  target; `postinst` then sets owner and mode as now (`www-data`, `0666`). A separate script is
  easier to read and to test than `python3 -c` in `postinst`, and stays out of the backend.
- **Format:** written through YAML (`safe_dump`, `sort_keys=False`): the shipped file's comments
  are lost. moOde and the CamillaDSP GUI rewrite the file the same way when they save, so that is
  acceptable. The alternative, a text replacement inside the `playback:` block, keeps the layout
  but is fragile.
- **`.dpkg-old`:** now kept whenever the old file differs from the shipped one. With moOde's own
  device in the old file that would be every upgrade. Instead: compare the old file with *the
  shipped file plus the old playback device*, and keep `.dpkg-old` only when something else
  differs (a real local change, e.g. an edit in the GUI).

### Cases

- **First install** (no old file): nothing to carry over, the shipped device stays: press Apply in
  moOde's CamillaDSP screen once, or set the device by hand (README). Possible later: take the
  device from the config moOde has active (the CamillaDSP statefile's `config_path`, its `playback`
  section), only when that is readable; left out for now, it depends on moOde's files.
- **The old file can't be read or has no `devices.playback`:** the shipped file as now, with a line
  in the `apt` output. The upgrade never fails on this.
- **An Alsa source was playing:** nothing extra. `prerm` has put the base capture back
  (USB_OTG_PLAN.md phase 8), only `playback` is carried over; the backend swaps the source's
  capture in again after its restart.
- **No moOde** (no configs folder): nothing is copied, as now.
- **Another DAC chosen in moOde later:** press Apply in moOde as before, unchanged.

### Files

- `system/headbox-keep-playback.py` (or `debian/`), installed to `/usr/share/headbox/system/`.
- `debian/headbox.postinst`: call it before the install of the shipped file, the new `.dpkg-old`
  check.
- README: the device only needs setting after the first install.

### Tests

- Unit tests of the script (`backend/tests` or its own): the old device and format end up in the
  new file, the rest comes from the shipped file; a missing, empty or broken old file; the
  `.dpkg-old` decision (only the device differs: none; another change: kept).
- On the Pi: an upgrade with a DAC other than `plughw:2,0` set in moOde: `devices.playback` keeps
  it, no `.dpkg-old`, CamillaDSP plays without pressing Apply. A first install: the shipped device,
  Apply needed once.

## Decisions

1. The service is enabled and started on install.
2. A fixed `headbox` user via sysusers.
3. `headbox.yml` is shipped in `/usr/share/headbox/camilladsp/` and copied to
   `/usr/share/camilladsp/configs` when that exists, overwritten on every upgrade.
4. The UI is built in `debian/rules`; the development Pi has internet.
5. The room WAVs come later, with an automatic download.
6. `camilladsp` and `mweb` are Suggests, not Recommends: neither is needed to run headbox.
7. One version for backend, UI and package; `main.py --version` prints it.
8. `autoeq_import.py` is not in the package.
9. License GPL-3.0-only.
