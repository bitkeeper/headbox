# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The settings of the backend: environment variables, the same list as the README table and
    /etc/headbox/headbox.conf. Read once at import.
"""

from os import path, environ
from pathlib import Path

# version of headbox: backend, UI and Debian package together (debian/rules checks they agree)
VERSION = '0.7.4'

REPO_DIR = path.abspath(path.join(path.dirname(__file__), '..', '..'))

def location(variable: str, systemd_variable: str, default: str) -> str:
    """ a folder: the headbox variable, else the one systemd sets for the unit, else the folder in the
        repository, so development works without any setting """
    return environ.get(variable) or environ.get(systemd_variable) or path.join(REPO_DIR, default)

# CamillaDSP websocket, used by the backend and published to the ui clients (event 'cdsp_location')
CDSP_HOST = environ.get('HEADBOX_CDSP_HOST', '127.0.0.1')
CDSP_PORT = int(environ.get('HEADBOX_CDSP_PORT', '1234'))
# title of the cdsp config controlled by the headbox, the state is only applied when it's active
CDSP_TITLE = environ.get('HEADBOX_CDSP_TITLE', 'Headbox')

# port of the UI and socket.io
PORT = int(environ.get('HEADBOX_PORT', '9090'))

# redraws per second of the level meters in the UI, 1 to 60; 0: the meters are off. Checked in installation.py
METER_FPS = environ.get('HEADBOX_METER_FPS', '30')

# directory of the room WAV files on the camilladsp machine
COEFFS_DIR = environ.get('HEADBOX_COEFFS_DIR', '/usr/share/camilladsp/coeffs')
# download of the missing room files to COEFFS_DIR: auto (when COEFFS_DIR exists on this computer), on or off
ROOM_DOWNLOAD = environ.get('HEADBOX_ROOM_DOWNLOAD', 'auto')
# sample rates (Hz) the room files are made for with sox, besides the 44100 Hz originals; checked in roomfiles
ROOM_RATES = environ.get('HEADBOX_ROOM_RATES', '48000,88200,96000')

# the sources are in sources.yml in the config folder (docs/USB_OTG_PLAN.md phase 9)
# moOde's copy of headbox.yml, also the config of the Alsa sources: the backend swaps their capture in while one
# plays (phases 8, 9), the path in the units' environment. moOde keeps its playback device up to date
CDSP_CONFIG = environ.get('HEADBOX_CDSP_CONFIG', '/usr/share/camilladsp/configs/headbox.yml')
# the shipped headbox.yml: the package's copy, else the repository's. Its capture is moOde's when the saved one is
# lost. Not a setting
SHIPPED_CDSP_CONFIG = next((file for file in (path.join(path.dirname(path.abspath(__file__)), '..', 'camilladsp',
                                                        'headbox.yml'),
                                              path.join(REPO_DIR, 'config', 'headbox.yml'))
                            if path.isfile(file)), None)
# mpc, for a source with `mpd` in sources.yml: stop or pause before an Alsa source takes the DAC, play on return
MPC = environ.get('HEADBOX_MPC', 'mpc')
# the USB gadget (docs/USB_OTG_PLAN.md phase 7), also read by headbox-gadget.sh: the rates the pc may choose, and
# the bit depth, which is also the capture format of the gadget's source. Checked in sources.py
USB_RATES = environ.get('HEADBOX_USB_RATES', '44100,48000,88200,96000,176400,192000')
USB_BITS = environ.get('HEADBOX_USB_BITS', '24')
# the pc's volume slider and mute (docs/USB_OTG_PLAN.md phase 6), also read by headbox-gadget.sh: yes, the gadget has
# a volume and mute control and CamillaDSP's main fader follows them (link_volume_control); no, the pc scales in
# software. Checked in sources.py
USB_VOLUME = environ.get('HEADBOX_USB_VOLUME', 'yes')

# AutoEq results: url or local directory (a clone, for development without internet)
DEFAULT_AUTOEQ_URL = 'https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results'
AUTOEQ_URL = environ.get('HEADBOX_AUTOEQ_URL', DEFAULT_AUTOEQ_URL)

# Svelte UI build (`npm run build` in ui/)
UI_DIR = Path(environ.get('HEADBOX_UI_DIR', path.join(REPO_DIR, 'ui', 'dist')))

# read only: rooms.yml, crossfeed.yml (systemd: ConfigurationDirectory=)
CONFIG_DIR = location('HEADBOX_CONFIG_DIR', 'CONFIGURATION_DIRECTORY', 'config')
# written by the backend: state.yml, peq.yml, autoeq/ (systemd: StateDirectory=)
STATE_DIR = location('HEADBOX_STATE_DIR', 'STATE_DIRECTORY', 'data')

