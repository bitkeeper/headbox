# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The sources of the SOURCE view (docs/USB_OTG_PLAN.md, phases 3, 8, 9 and 10), configured in sources.yml.

    Two types:
    Stdin: the CamillaDSP config's own capture, on moOde alsa_cdsp's Stdin. Headbox doesn't define it, it only
    keeps it: selecting it stops the running source's unit and puts the saved base capture back in headbox.yml.
    Always available, also with a remote CamillaDSP. Optionally the source is MPD (`mpd: stop|pause`).
    Alsa: a capture device of this computer, the USB gadget or another one. Selecting it stops MPD (when the base
    source has `mpd`), waits until the base CamillaDSP has left the websocket port, swaps the source's device
    keys into headbox.yml and starts its CamillaDSP unit (headbox-source@<id>.service). One config file: moOde,
    the CamillaDSP GUI and the running config always agree.

    An Alsa source is only available when this installation supports it (`unavailable_reason`): checked once at startup.
    Its device may come and go (`absent_reason`, phase 10): a source without its ALSA card stays listed and can be selected,
    the backend starts its unit when the card is there and stops it when the card goes.
    Every check catches its errors and answers "not available", so this module imports and runs on Windows too.
"""

import asyncio
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field, replace
from typing import Awaitable, Callable, Iterable

from yaml import safe_dump, safe_load, YAMLError

from files import write_file_atomic

# CamillaDSP on this computer: only then its sources can be switched from here
LOCAL_HOSTS = ('127.0.0.1', '::1', 'localhost')

# the USB device controllers; one exists with dtoverlay=dwc2,dr_mode=peripheral
UDC_DIR = '/sys/class/udc'
# the ALSA cards: /proc/asound/<name> and /proc/asound/card<n>
ASOUND_DIR = '/proc/asound'

# how long the base source's CamillaDSP may take to leave the websocket port after MPD stopped
PORT_FREE_TIMEOUT_S = 5.0
PORT_POLL_INTERVAL_S = 0.2
# after the start: CamillaDSP fails within ~0.1 s when it can't open a device (DAC busy) and the unit restarts it
# after RestartSec (0.1 s). Checked after this time: still active and not restarted since the start (NRestarts)
START_CHECK_S = 1.5
# timeout of one mpc or systemctl call
COMMAND_TIMEOUT_S = 10.0

# the source view has 4 buttons
MAX_SOURCES = 4
STDIN = 'Stdin'
ALSA = 'Alsa'
MPD_ACTIONS = ('stop', 'pause')
# the gadget's rate control: the rate the pc chose, read by headbox-source.sh at the start. When the pc changes it,
# CamillaDSP stops (CaptureFormatChange) and exits, and its unit starts it again at the new rate
GADGET_RATE_CONTROL = 'Capture Rate'

# the gadget's ALSA device: its source is also orange without a pc (phase 5)
GADGET_DEVICE = 'hw:UAC2Gadget'
# HEADBOX_USB_BITS (phase 7): the gadget's sample size, and so the capture format of its source. The same check
# as in headbox-gadget.sh, so both sides never pick a different depth
USB_FORMATS = {'16': 'S16_LE', '24': 'S24_3_LE', '32': 'S32_LE'}
DEFAULT_USB_BITS = '24'
# HEADBOX_USB_VOLUME (phase 6): the gadget's volume and mute controls (the kernel's u_audio.c names them
# "PCM %s Volume" / "PCM %s Switch"), linked to CamillaDSP's main fader, in both directions
GADGET_VOLUME_CONTROL = 'PCM Capture Volume'
GADGET_MUTE_CONTROL = 'PCM Capture Switch'
USB_VOLUME_ON = ('yes', 'true', 'on', '1')
USB_VOLUME_OFF = ('no', 'false', 'off', '0')
# HEADBOX_USB_RATES: at most the kernel's UAC_MAX_RATES (u_audio.h) rates in the gadget's c_srate
MAX_USB_RATES = 10
# the keys of `devices` an Alsa source changes in headbox.yml; the rest (playback, filters) is never touched
SWAPPED_KEYS = ('capture', 'samplerate', 'capture_samplerate', 'enable_rate_adjust', 'resampler')
# the capture defaults of an Alsa source, its `capture` keys go over them
CAPTURE_DEFAULTS = {'channels': 2, 'format': 'S32_LE'}
# without a pitch control: CamillaDSP's Slip resampler follows the sender's clock. It inserts or drops a single
# frame now and then, under a short crossfade: no delay, no roll-off, almost no CPU. It needs samplerate equal to
# capture_samplerate, which an Alsa source always has (it runs at the sender's rate, no capture_samplerate)
SLIP_RESAMPLER = {'type': 'Slip'}
# the pitch controls CamillaDSP adjusts itself, so the samples pass unchanged (the USB gadget, the ALSA Loopback).
# Looked up on the device's card at the switch (`amixer -c <card> controls`), as CamillaDSP does
PITCH_CONTROLS = ('Capture Pitch 1000000', 'PCM Rate Shift 100000')
DEFAULT_SAMPLERATE = 44100

# an id: also the instance name of the unit and part of a file name
ID_PATTERN = re.compile(r'^[A-Za-z0-9-]{1,32}$')
# a device or control name: written into the unit's environment file and passed to amixer
NAME_PATTERN = re.compile(r'^[A-Za-z0-9_:,=. -]{1,64}$')

class SourceError(Exception):
    """ a switch failed: the caller goes back to the home source """

@dataclass
class SourceConfig:
    """ one entry of sources.yml """
    id: str
    label: str
    type: str
    # Stdin: 'stop' or 'pause' when the source is MPD, else None
    mpd: str | None = None
    # Alsa: the capture device, more capture keys, the rate control, the fixed rate, the pitch control
    device: str | None = None
    capture: dict = field(default_factory=dict)
    rate_control: str | None = None
    samplerate: int = DEFAULT_SAMPLERATE
    # not from sources.yml: whether the device has a pitch control, detected at the switch (Switcher)
    pitch: bool = False

    @property
    def is_base(self) -> bool:
        return self.type == STDIN

    @property
    def is_gadget(self) -> bool:
        return self.device == GADGET_DEVICE

    @property
    def unit(self) -> str:
        return f'headbox-source@{self.id}.service'

    @property
    def card(self) -> str | None:
        """ the ALSA card of the device (hw:UAC2Gadget,0 → UAC2Gadget, hw:CARD=X,DEV=0 → X), None when not a
            card device (a pcm name without ':') """
        if not self.device or ':' not in self.device:
            return None
        card = self.device.split(':', 1)[1].split(',', 1)[0]
        return card[len('CARD='):] if card.startswith('CARD=') else card or None

    def devices(self) -> dict:
        """ the device keys this source swaps into headbox.yml """
        return {
            # with a rate control the start script passes the sender's rate (-r), read again at every restart
            'samplerate': self.samplerate,
            'capture_samplerate': None,
            # the clock drift: the device's pitch control (the gadget), else the Slip resampler
            'enable_rate_adjust': True,
            'resampler': None if self.pitch else dict(SLIP_RESAMPLER),
            'capture': {'type': ALSA, 'device': self.device, **CAPTURE_DEFAULTS, **self.capture},
        }

    def info(self) -> dict:
        """ for the ui (event 'sources') """
        return {'id': self.id, 'label': self.label}

# without sources.yml: moOde and the USB gadget (offered when its card exists)
DEFAULT_SOURCES = [
    SourceConfig('moode', 'moOde', STDIN, mpd='stop'),
    SourceConfig('usb', 'USB', ALSA, device=GADGET_DEVICE,
                 capture={'format': 'S24_3_LE', 'stop_on_inactive': False},
                 rate_control=GADGET_RATE_CONTROL),
]

def _parse_source(entry, number: int, ids: set[str], has_base: bool, file_name: str) -> SourceConfig | None:
    """ one entry of sources.yml, None (with a warning) when it isn't valid """
    def skip(reason: str) -> None:
        logging.warning('sources: source %d in "%s" %s, skipped', number, file_name, reason)

    if not isinstance(entry, dict):
        return skip('is not a mapping')
    source_id = entry.get('id')
    if not isinstance(source_id, str) or not ID_PATTERN.match(source_id):
        return skip('needs an id of letters, digits and -')
    if source_id in ids:
        return skip(f'has the id "{source_id}" of an earlier source')
    source_type = entry.get('type')
    if source_type not in (STDIN, ALSA):
        return skip(f'has type {source_type!r}, not {STDIN} or {ALSA}')
    label = entry.get('label', source_id)
    source = SourceConfig(source_id, str(label), source_type)

    if source_type == STDIN:
        if has_base:
            return skip(f'is a second {STDIN} source (the config has one own capture)')
        mpd = entry.get('mpd')
        if mpd is not None and mpd not in MPD_ACTIONS:
            logging.warning('sources: source %d in "%s": mpd %r is not stop or pause, MPD is left alone',
                            number, file_name, mpd)
            mpd = None
        source.mpd = mpd
        return source

    device = entry.get('device')
    if not isinstance(device, str) or not NAME_PATTERN.match(device):
        return skip('needs a device (letters, digits and _:,=. -)')
    source.device = device
    capture = entry.get('capture', {})
    if not isinstance(capture, dict):
        logging.warning('sources: source %d in "%s": capture is not a mapping, using the defaults', number, file_name)
        capture = {}
    for key in ('type', 'device'):
        if key in capture:
            logging.warning('sources: source %d in "%s": capture %s is ignored, it is set by the source',
                            number, file_name, key)
    source.capture = {key: value for key, value in capture.items() if key not in ('type', 'device')}
    rate_control = entry.get('rate_control')
    if rate_control is not None:
        if not isinstance(rate_control, str) or not NAME_PATTERN.match(rate_control):
            logging.warning('sources: source %d in "%s": invalid rate_control, the rate is fixed', number, file_name)
            rate_control = None
    source.rate_control = rate_control
    samplerate = entry.get('samplerate', DEFAULT_SAMPLERATE)
    if isinstance(samplerate, bool) or not isinstance(samplerate, int) or samplerate <= 0:
        logging.warning('sources: source %d in "%s": invalid samplerate, using %d', number, file_name,
                        DEFAULT_SAMPLERATE)
        samplerate = DEFAULT_SAMPLERATE
    source.samplerate = samplerate
    if 'rate_adjust' in entry:
        logging.warning('sources: source %d in "%s": rate_adjust is ignored, the pitch control is detected at the '
                        'switch', number, file_name)
    return source

def usb_format(bits: str) -> str:
    """ the capture format of the gadget's source for HEADBOX_USB_BITS; an invalid value gives 24 bit, as the
        gadget script refuses it (it doesn't start) """
    value = str(bits).strip()
    if value not in USB_FORMATS:
        logging.warning('sources: HEADBOX_USB_BITS "%s" is not 16, 24 or 32, using %s (headbox-gadget.service '
                        'refuses it)', bits, DEFAULT_USB_BITS)
        value = DEFAULT_USB_BITS
    return USB_FORMATS[value]

def usb_rates(value: str) -> list[int]:
    """ HEADBOX_USB_RATES: the rates the pc may choose, empty when the value isn't valid (the gadget script refuses
        it then, with the same check) """
    items = value.strip().split(',')
    if not all(item.isdigit() and int(item) > 0 for item in items) or len(items) > MAX_USB_RATES:
        logging.warning('sources: HEADBOX_USB_RATES "%s" is not a comma separated list of at most %d rates '
                        '(headbox-gadget.service refuses it)', value, MAX_USB_RATES)
        return []
    return [int(item) for item in items]

def usb_volume(value: str) -> bool:
    """ HEADBOX_USB_VOLUME: whether the gadget has a volume and mute control for the pc's slider; an invalid value
        gives yes, as the gadget script does """
    setting = str(value).strip().lower()
    if setting in USB_VOLUME_OFF:
        return False
    if setting not in USB_VOLUME_ON:
        logging.warning('sources: HEADBOX_USB_VOLUME "%s" is not yes or no, using yes', value)
    return True

def with_gadget_capture(configured: list[SourceConfig], bits: str | None,
                        volume: str | None = None) -> list[SourceConfig]:
    """ the gadget's source with the capture format of HEADBOX_USB_BITS (None: as configured): it must match the
        gadget's sample size, a format in sources.yml that differs is replaced with a warning. volume:
        HEADBOX_USB_VOLUME (None: as configured), the gadget's
        volume and mute controls linked to CamillaDSP's main fader (phase 6); off: written as null, so the capture
        swap takes them out of headbox.yml (it only compares the keys the source sets) """
    result = []
    for source in configured:
        if source.is_gadget:
            capture = dict(source.capture)
            if bits is not None:
                capture_format = usb_format(bits)
                configured_format = source.capture.get('format')
                if configured_format not in (None, capture_format):
                    logging.warning('sources: %s: capture format %s replaced by %s, the gadget\'s HEADBOX_USB_BITS',
                                    source.id, configured_format, capture_format)
                capture['format'] = capture_format
            if volume is not None:
                linked = usb_volume(volume)
                capture['link_volume_control'] = GADGET_VOLUME_CONTROL if linked else None
                capture['link_mute_control'] = GADGET_MUTE_CONTROL if linked else None
            source = replace(source, capture=capture)
        result.append(source)
    return result

def rates_without_rooms(rates: list[int], room_rates: list[int]) -> list[int]:
    """ the USB rates without room files: the room is off at those rates """
    return [rate for rate in rates if rate not in room_rates]

def load_sources(file_name: str, usb_bits: str | None = None,
                 usb_volume_setting: str | None = None) -> list[SourceConfig]:
    """ the sources of sources.yml, at most MAX_SOURCES valid ones; the defaults when the file is missing, not
        valid or has no valid source. usb_bits: HEADBOX_USB_BITS, the capture format of the gadget's source;
        usb_volume_setting: HEADBOX_USB_VOLUME, its volume and mute linked to CamillaDSP's main fader. Each one
        None: the gadget's source as configured """
    configured = _load_sources(file_name)
    if usb_bits is None and usb_volume_setting is None:
        return configured
    return with_gadget_capture(configured, usb_bits, usb_volume_setting)

def _load_sources(file_name: str) -> list[SourceConfig]:
    try:
        with open(file_name, encoding='utf-8') as handle:
            entries = safe_load(handle)
    except FileNotFoundError:
        logging.info('sources: no "%s", using the default sources', file_name)
        return list(DEFAULT_SOURCES)
    except (OSError, YAMLError) as exp:
        logging.warning('sources: "%s" not readable, using the default sources: %s', file_name, exp)
        return list(DEFAULT_SOURCES)
    if not isinstance(entries, list):
        if entries is not None:
            logging.warning('sources: "%s" is not a list, using the default sources', file_name)
        return list(DEFAULT_SOURCES)

    loaded: list[SourceConfig] = []
    for number, entry in enumerate(entries, start=1):
        source = _parse_source(entry, number, {source.id for source in loaded},
                               any(source.is_base for source in loaded), file_name)
        if source is None:
            continue
        if len(loaded) == MAX_SOURCES:
            logging.warning('sources: "%s" has more than %d valid sources, the rest is ignored', file_name,
                            MAX_SOURCES)
            break
        loaded.append(source)
    if not loaded:
        logging.warning('sources: "%s" has no valid source, using the default sources', file_name)
        return list(DEFAULT_SOURCES)
    logging.info('sources: %d loaded from "%s"', len(loaded), file_name)
    return loaded

def usb_connected(udc_dir: str = UDC_DIR) -> bool:
    """ whether a pc is there (phase 5): the gadget isn't suspended. A connected, awake host sends a start of frame
        every millisecond, also when nothing plays; without it (cable pulled, pc asleep) the device goes into
        suspend. The controller's `state` can't tell: behind a power/data splitter it stays 'configured' with the
        pc unplugged. True when it can't be read: no warning on a guess """
    try:
        controllers = sorted(os.listdir(udc_dir))
        if not controllers:
            return True
        device_dir = os.path.join(udc_dir, controllers[0], 'device')
        gadgets = sorted(name for name in os.listdir(device_dir) if name.startswith('gadget'))
        if not gadgets:
            return True
        with open(os.path.join(device_dir, gadgets[0], 'suspended'), encoding='ascii') as handle:
            return handle.read().strip() != '1'
    except (OSError, UnicodeDecodeError):
        return True

def _unit_loaded(systemctl: str, service: str) -> bool:
    try:
        result = subprocess.run([systemctl, 'show', '-p', 'LoadState', '--value', service],
                                capture_output=True, text=True, timeout=COMMAND_TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError) as exp:
        logging.debug('sources: systemctl show %s: %s', service, exp)
        return False
    return result.stdout.strip() == 'loaded'

def _card_exists(card: str, asound_dir: str = ASOUND_DIR) -> bool:
    name = f'card{card}' if card.isdigit() else card
    return os.path.exists(os.path.join(asound_dir, name))

def manages_local_units(cdsp_host: str, platform: str = sys.platform,
                        which: Callable[[str], str | None] = shutil.which) -> bool:
    """ True when the source units on this computer may hold the DAC this headbox controls: CamillaDSP is local and
        there is systemd. Only then sources are switched: a unit left running must be stopped, also when its source
        isn't available anymore (it would keep the DAC from the base source) """
    return cdsp_host in LOCAL_HOSTS and platform.startswith('linux') and which('systemctl') is not None

def unavailable_reason(source: SourceConfig, cdsp_host: str, platform: str = sys.platform,
                which: Callable[[str], str | None] = shutil.which,
                unit_loaded: Callable[[str, str], bool] = _unit_loaded) -> str | None:
    """ why this installation can't switch to the source, None when it can. A Stdin source always can. Only reasons
        that don't change while headbox runs: a missing ALSA card is `absent_reason`, the source stays """
    if source.is_base:
        return None
    if cdsp_host not in LOCAL_HOSTS:
        return f'CamillaDSP is on another computer ({cdsp_host})'
    if not platform.startswith('linux'):
        return f'not Linux ({platform})'
    systemctl = which('systemctl')
    if systemctl is None:
        return 'no systemd'
    if not unit_loaded(systemctl, source.unit):
        return 'headbox-source@.service is not installed'
    return None

def absent_reason(source: SourceConfig, card_exists: Callable[[str], bool] = _card_exists) -> str | None:
    """ why the source's device isn't there now, None when it is (phase 10). A Stdin source and a device without a
        card name (an ALSA pcm) are always there """
    card = source.card
    if source.is_base or card is None or card_exists(card):
        return None
    if source.is_gadget:
        return f'no ALSA card {card} (dtoverlay=dwc2,dr_mode=peripheral in config.txt, headbox-gadget.service)'
    return f'no ALSA card {card}'

def source_status(configured: Iterable[SourceConfig], card_exists: Callable[[str], bool] = _card_exists,
           connected: Callable[[], bool] = usb_connected) -> dict[str, bool]:
    """ per source id whether it can play now, the LED's orange when not (event 'source_status'): its ALSA card is
        there and, for the gadget, a pc too (phase 5) """
    result = {}
    for source in configured:
        result[source.id] = absent_reason(source, card_exists) is None and (not source.is_gadget or connected())
    return result

def available_sources(configured: list[SourceConfig], cdsp_host: str, card_exists: Callable[[str], bool] = _card_exists,
          **checks) -> list[SourceConfig]:
    """ the sources this installation supports, in the order of sources.yml, logged once. A source whose device
        isn't there yet stays (phase 10) """
    available = []
    for source in configured:
        reason = unavailable_reason(source, cdsp_host, **checks)
        if reason:
            logging.info('sources: %s not available: %s', source.id, reason)
            continue
        available.append(source)
        missing = absent_reason(source, card_exists)
        if missing:
            logging.info('sources: %s waits for its device: %s', source.id, missing)
    logging.info('sources: %s', ', '.join(source.id for source in available) or 'none')
    return available

def _devices_of(config, file_name: str) -> dict:
    devices = config.get('devices') if isinstance(config, dict) else None
    if not isinstance(devices, dict):
        raise SourceError(f'CamillaDSP config "{file_name}" has no devices')
    return devices

def _read_yaml(file_name: str):
    with open(file_name, encoding='utf-8') as handle:
        return safe_load(handle)

class CaptureSwap:
    """ headbox.yml as the config of the playing source (phases 8, 9): with an Alsa source its device keys, with the
        base source the file's own, saved on disk while an Alsa source plays. `ensure` writes only when the file
        isn't right yet """

    def __init__(self, cdsp_config: str, saved_file: str, backup_file: str, shipped_config: str | None,
                 swap_devices: Iterable[str] = ()):
        # moOde's headbox.yml, written in place: owner and mode stay moOde's (www-data, 0666)
        self._cdsp_config = cdsp_config
        # the base device keys while an Alsa source plays; on disk, so a power loss then doesn't lose them
        self._saved_file = saved_file
        # a copy of headbox.yml before each write
        self._backup_file = backup_file
        # the shipped headbox.yml: the base capture when the saved keys are lost
        self._shipped_config = shipped_config
        # the capture devices of the Alsa sources: one of them in the file means it is swapped. The gadget always,
        # also when it isn't configured anymore
        self._swap_devices = set(swap_devices) | {GADGET_DEVICE}

    def is_swapped(self, devices: dict) -> bool:
        """ whether the capture of these devices is an Alsa source's, not the base """
        capture = devices.get('capture')
        return isinstance(capture, dict) and capture.get('device') in self._swap_devices

    def ensure(self, source: SourceConfig | None):
        """ headbox.yml with the device keys of the source, None or a Stdin source: the base; raises SourceError.
            Without the file the base has nothing to restore: no error then """
        to_base = source is None or source.is_base
        try:
            config = _read_yaml(self._cdsp_config)
        except FileNotFoundError as exp:
            if to_base:
                return
            raise SourceError(f'CamillaDSP config "{self._cdsp_config}" not readable: {exp}') from exp
        except (OSError, YAMLError) as exp:
            raise SourceError(f'CamillaDSP config "{self._cdsp_config}" not readable: {exp}') from exp
        devices = _devices_of(config, self._cdsp_config)
        if to_base:
            self._restore(config, devices)
        else:
            self._swap(config, devices, source)

    def _swap(self, config: dict, devices: dict, source: SourceConfig):
        wanted = source.devices()
        if self._has_source_keys(devices, wanted):
            return
        if not self.is_swapped(devices):
            # the base keys, missing ones left out: they're removed again on the restore. Not over another Alsa
            # source's keys (switch between two of them, or after a crash): the earlier saved base stays
            self._save({key: devices[key] for key in SWAPPED_KEYS if key in devices})
        devices.update(wanted)
        self._write(config)
        logging.info('sources: %s capture in %s', source.id, self._cdsp_config)

    @staticmethod
    def _has_source_keys(devices: dict, wanted: dict) -> bool:
        """ the source's keys are in the file. Not samplerate (the start script sets it with -r, a GUI save stores it),
            and only the source's capture keys (a GUI save adds CamillaDSP's defaults) """
        capture = devices.get('capture')
        if not isinstance(capture, dict):
            return False
        if any(capture.get(key) != value for key, value in wanted['capture'].items()):
            return False
        return all(devices.get(key) == wanted[key] for key in ('capture_samplerate', 'enable_rate_adjust',
                                                                'resampler'))

    def _restore(self, config: dict, devices: dict):
        if not self.is_swapped(devices):
            self._remove_saved()
            return
        original = self._saved() or self._shipped()
        for key in SWAPPED_KEYS:
            if key in original:
                devices[key] = original[key]
            else:
                devices.pop(key, None)
        self._write(config)
        self._remove_saved()
        logging.info('sources: base capture back in %s', self._cdsp_config)

    def _save(self, keys: dict):
        try:
            write_file_atomic(self._saved_file, safe_dump({'devices': keys}, sort_keys=False))
        except OSError as exp:
            raise SourceError(f'base devices not saved in "{self._saved_file}": {exp}') from exp

    def _saved(self) -> dict | None:
        """ the saved base keys, None when missing or not valid """
        try:
            keys = _devices_of(_read_yaml(self._saved_file), self._saved_file)
        except FileNotFoundError:
            return None
        except (OSError, YAMLError, SourceError) as exp:
            logging.warning('sources: saved base devices not readable: %s', exp)
            return None
        if not isinstance(keys.get('capture'), dict) or self.is_swapped(keys):
            logging.warning('sources: saved base devices in "%s" not valid', self._saved_file)
            return None
        return keys

    def _shipped(self) -> dict:
        """ the fallback: the base keys of the shipped headbox.yml """
        if self._shipped_config:
            try:
                devices = _devices_of(_read_yaml(self._shipped_config), self._shipped_config)
                if not self.is_swapped(devices):
                    logging.warning('sources: no saved base devices, using the capture of "%s"',
                                    self._shipped_config)
                    return {key: devices[key] for key in SWAPPED_KEYS if key in devices}
            except (OSError, YAMLError, SourceError) as exp:
                logging.warning('sources: shipped CamillaDSP config not readable: %s', exp)
        raise SourceError(f'no base capture to restore in "{self._cdsp_config}": '
                          f'"{self._saved_file}" and the shipped config are missing')

    def _remove_saved(self):
        try:
            os.remove(self._saved_file)
        except FileNotFoundError:
            pass
        except OSError as exp:
            logging.warning('sources: "%s" not removed: %s', self._saved_file, exp)

    def _write(self, config: dict):
        """ in place (same file, owner and mode), after a copy to the backup file. Not atomic: a replace would make
            the file headbox's and needs write access to moOde's folder. Only written at a switch """
        text = safe_dump(config, sort_keys=False)
        try:
            shutil.copyfile(self._cdsp_config, self._backup_file)
        except OSError as exp:
            # best effort: the swap itself matters more than its copy
            logging.warning('sources: no backup of "%s": %s', self._cdsp_config, exp)
        try:
            with open(self._cdsp_config, 'r+', encoding='utf-8') as handle:
                handle.truncate(0)
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exp:
            raise SourceError(f'CamillaDSP config "{self._cdsp_config}" not written: {exp}') from exp

def make_capture_swap(cdsp_config: str, state_dir: str, shipped_config: str | None,
              configured: list[SourceConfig]) -> CaptureSwap:
    return CaptureSwap(cdsp_config, os.path.join(state_dir, 'base_devices.yml'),
                       os.path.join(state_dir, 'headbox.yml.bak'), shipped_config,
                       [source.device for source in configured if not source.is_base and source.device])

def restore_base_cli() -> int:
    """ main.py --restore-base-capture (the package's prerm): the base capture back in headbox.yml when an Alsa
        source's is still in it, without the server. Exit code 0 when headbox.yml has the base capture afterwards,
        else 1 """
    from settings import CDSP_CONFIG, CONFIG_DIR, STATE_DIR, SHIPPED_CDSP_CONFIG, USB_BITS, USB_VOLUME
    swap = make_capture_swap(CDSP_CONFIG, STATE_DIR, SHIPPED_CDSP_CONFIG,
                     load_sources(os.path.join(CONFIG_DIR, 'sources.yml'), USB_BITS, USB_VOLUME))
    try:
        swap.ensure(None)
    except SourceError as exp:
        logging.error('sources: %s', exp)
        return 1
    return 0

def unit_environment(source: SourceConfig, cdsp_config: str) -> str:
    """ the environment file of the source's unit (headbox-source@<id>.service): the values are checked against
        NAME_PATTERN, so they need no escaping beyond the quotes """
    lines = {
        'HEADBOX_SOURCE_DEVICE': source.device or '',
        'HEADBOX_SOURCE_CARD': source.card or '',
        'HEADBOX_SOURCE_RATE_CONTROL': source.rate_control or '',
        'HEADBOX_SOURCE_SAMPLERATE': str(source.samplerate),
        'HEADBOX_SOURCE_CONFIG': cdsp_config,
    }
    return ''.join(f'{key}="{value}"\n' for key, value in lines.items())

# (returncode, output) of a command; raises OSError when it can't run, TimeoutError after the timeout
Runner = Callable[[list[str], float], Awaitable[tuple[int, str]]]
PortOpen = Callable[[str, int], Awaitable[bool]]

async def run_command(args: list[str], timeout: float) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                                   stderr=asyncio.subprocess.STDOUT)
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise
    return process.returncode, output.decode(errors='replace').strip()

async def port_open(host: str, port: int) -> bool:
    """ True when something listens on the port """
    try:
        _reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), 1.0)
    except (OSError, TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True

class Switcher:
    """ the handoff of the DAC between the base source's CamillaDSP and the Alsa sources' units. One switch at a
        time """

    def __init__(self, configured: list[SourceConfig], swap: CaptureSwap, mpc: str, cdsp_config: str,
                 env_dir: str, cdsp_host: str, cdsp_port: int, run: Runner = run_command,
                 is_port_open: PortOpen = port_open, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 systemctl: str | None = None, amixer: str = 'amixer'):
        # all configured sources, also the unavailable ones: a unit of one may still run from before
        self._configured = configured
        self._base = next((source for source in configured if source.is_base), None)
        self._swap = swap
        self._mpc = mpc
        self._cdsp_config = cdsp_config
        # the units' environment files: source-<id>.env, the path in headbox-source@.service
        self._env_dir = env_dir
        self._cdsp_host = cdsp_host
        self._cdsp_port = cdsp_port
        self._run = run
        self._is_port_open = is_port_open
        self._sleep = sleep
        self._systemctl = systemctl or shutil.which('systemctl') or 'systemctl'
        self._amixer = amixer
        # per source id whether its device has a pitch control, read once per session (phase 11). Only a
        # successful read is kept; forget_pitch drops it when the card goes
        self._pitch: dict[str, bool] = {}
        self._lock = asyncio.Lock()

    async def select(self, source: SourceConfig, leaving: SourceConfig | None = None,
                     resume_mpd: bool = False, start: bool = True) -> bool | None:
        """ hand the DAC to the source; raises SourceError when that fails. leaving: the source that played (None
            at startup). resume_mpd: send play to MPD (the base source, it was playing). start: False for an Alsa
            source whose device isn't there (phase 10): the handoff without starting its unit, see `start`.
            Returns whether MPD was playing when it was stopped or paused for this switch away from the base
            source, else None """
        async with self._lock:
            if source.is_base:
                await self._to_base(source, resume_mpd)
                return None
            return await self._to_alsa(source, leaving, start)

    async def start(self, source: SourceConfig):
        """ start the selected Alsa source's unit after the handoff without it: its device came (phase 10). Raises
            SourceError when that fails """
        async with self._lock:
            if await self._unit_active(source.unit):
                return
            await self._wait_port_free()
            await self._ensure_alsa(source)
            await self._start_unit(source)

    async def stop(self, source: SourceConfig):
        """ stop the selected Alsa source's unit, its device went (phase 10): it would only fail and restart every
            RestartSec. The capture in headbox.yml stays. Raises SourceError when that fails """
        async with self._lock:
            await self._run_systemctl('stop', source.unit)
            logging.info('sources: %s, its unit stopped until its device is back', source.id)

    async def _stop_units(self, keep: SourceConfig | None = None):
        """ stop the units of the other Alsa sources (stopping an inactive one is fine), in one call """
        units = [source.unit for source in self._configured if not source.is_base and source is not keep]
        if units:
            await self._run_systemctl('stop', *units)

    async def _to_base(self, source: SourceConfig, resume_mpd: bool):
        """ stop the units, then the base capture back: alsa_cdsp reads headbox.yml at every stream start. Restored
            also when the stop fails, the file follows the source that is said to play """
        stop_error = None
        try:
            await self._stop_units()
        except SourceError as exp:
            stop_error = exp
        await asyncio.to_thread(self._swap.ensure, source)
        if stop_error:
            raise stop_error
        if resume_mpd and source.mpd:
            await self._mpc_command('play')
        logging.info('sources: %s', source.id)

    async def _to_alsa(self, source: SourceConfig, leaving: SourceConfig | None, start: bool) -> bool | None:
        if start and await self._unit_active(source.unit):
            # after a backend restart, e.g. at a package upgrade that installed headbox.yml again
            await self._ensure_alsa(source)
            logging.info('sources: %s, %s already running', source.id, source.unit)
            return None
        was_playing = None
        if leaving is None or leaving.is_base:
            was_playing = await self._stop_mpd()
            if leaving is None:
                # at startup: nothing to resume later
                was_playing = None
        if not start:
            # its own unit too: one left from before would only fail and restart. No wait for the port, the start
            # waits when the device comes
            await self._stop_units()
            await self._ensure_alsa(source)
            logging.info('sources: %s, waiting for its device', source.id)
            return was_playing
        await self._stop_units(keep=source)
        await self._wait_port_free()
        await self._ensure_alsa(source)
        await self._start_unit(source)
        logging.info('sources: %s', source.id)
        return was_playing

    async def _ensure_alsa(self, source: SourceConfig):
        """ the Alsa source's capture in headbox.yml, with or without the Slip resampler as its device has a pitch
            control or not. A copy with `pitch` set: the configured source stays as it is """
        await asyncio.to_thread(self._swap.ensure, replace(source, pitch=await self._has_pitch(source)))

    def forget_pitch(self, source_id: str):
        """ the source's card went: its device may come back as another one (a card number taken over), so the
            pitch control is read again at the next switch """
        self._pitch.pop(source_id, None)

    async def _has_pitch(self, source: SourceConfig) -> bool:
        """ whether the device's card has a pitch control CamillaDSP adjusts (PITCH_CONTROLS), read once per session
            and source. False when it can't be read (no card yet, no amixer): the Slip resampler then, which works
            on every device; not kept, so the next switch or the start of a waiting source reads again """
        if source.id in self._pitch:
            return self._pitch[source.id]
        pitch = await self._read_controls(source)
        if pitch is None:
            return False
        self._pitch[source.id] = pitch
        logging.info('sources: %s %s', source.id, 'has a pitch control, CamillaDSP adjusts it' if pitch
                     else 'has no pitch control, the Slip resampler follows the clock')
        return pitch

    async def _read_controls(self, source: SourceConfig) -> bool | None:
        """ amixer -c <card> controls: whether one of PITCH_CONTROLS is there, None when it can't be read """
        card = source.card
        if card is None:
            # an ALSA pcm name, not a card: nothing to read, Slip for good
            return False
        try:
            returncode, output = await self._run([self._amixer, '-c', card, 'controls'], COMMAND_TIMEOUT_S)
        except (OSError, TimeoutError) as exp:
            logging.debug('sources: no amixer -c %s controls: %s', card, exp or type(exp).__name__)
            return None
        if returncode != 0:
            logging.debug('sources: amixer -c %s controls failed (%s): %s', card, returncode, output)
            return None
        # a linked volume or mute control that the card doesn't have: CamillaDSP silently doesn't link it (phase 6)
        for key in ('link_volume_control', 'link_mute_control'):
            name = source.capture.get(key)
            if name and f"name='{name}'" not in output:
                logging.warning('sources: %s: card %s has no control "%s", the volume doesn\'t follow it (for the '
                                'gadget: HEADBOX_USB_VOLUME changed? sudo systemctl restart headbox-gadget)',
                                source.id, card, name)
        return any(f"name='{name}'" in output for name in PITCH_CONTROLS)

    async def _start_unit(self, source: SourceConfig):
        """ write the unit's environment file, start it and check it keeps running """
        await self._write_environment(source)
        await self._run_systemctl('start', source.unit)
        # the restart counter right after the start: a restart takes at least RestartSec, so none yet
        _state, restarts = await self._unit_state(source.unit)
        await self._sleep(START_CHECK_S)
        if not await self._keeps_running(source.unit, restarts):
            # it would retry every RestartSec: stop it, the caller goes back to the home source
            try:
                await self._run_systemctl('stop', source.unit)
            except SourceError as exp:
                logging.warning('sources: %s', exp)
            raise SourceError(f'{source.unit} doesn\'t keep running (DAC busy? see journalctl -u {source.unit})')

    async def _write_environment(self, source: SourceConfig):
        file_name = os.path.join(self._env_dir, f'source-{source.id}.env')
        try:
            await asyncio.to_thread(write_file_atomic, file_name, unit_environment(source, self._cdsp_config))
        except OSError as exp:
            raise SourceError(f'"{file_name}" not written: {exp}') from exp

    async def _stop_mpd(self) -> bool | None:
        """ stop or pause MPD when the base source is MPD, so its CamillaDSP releases the DAC (alsa_cdsp frees the
            device on pause as well as on stop). Returns whether it was playing, None without MPD. Best effort:
            without MPD the switch goes on """
        if self._base is None or not self._base.mpd:
            return None
        output = await self._mpc_command('status')
        if output is None:
            return None
        was_playing = '[playing]' in output
        if was_playing:
            await self._mpc_command(self._base.mpd)
        return was_playing

    async def _mpc_command(self, command: str) -> str | None:
        """ an mpc command, its output; None when mpc is missing or fails (logged at debug level) """
        try:
            returncode, output = await self._run([self._mpc, command], COMMAND_TIMEOUT_S)
        except (OSError, TimeoutError) as exp:
            logging.debug('sources: no mpc %s: %s', command, exp or type(exp).__name__)
            return None
        if returncode != 0:
            logging.debug('sources: mpc %s failed (%s): %s', command, returncode, output)
            return None
        return output

    async def _wait_port_free(self):
        """ the base source's CamillaDSP (alsa_cdsp) leaves the websocket port when it stops, and with it the DAC """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + PORT_FREE_TIMEOUT_S
        while await self._is_port_open(self._cdsp_host, self._cdsp_port):
            if loop.time() >= deadline:
                raise SourceError(f'port {self._cdsp_port} still in use after {PORT_FREE_TIMEOUT_S:g} s: '
                                  'the base source\'s CamillaDSP didn\'t stop')
            await self._sleep(PORT_POLL_INTERVAL_S)

    async def _run_systemctl(self, verb: str, *units: str):
        args = [self._systemctl, '--no-ask-password', verb, *units]
        names = ' '.join(units)
        try:
            returncode, output = await self._run(args, COMMAND_TIMEOUT_S)
        except (OSError, TimeoutError) as exp:
            raise SourceError(f'systemctl {verb} {names}: {exp or type(exp).__name__}') from exp
        if returncode != 0:
            raise SourceError(f'systemctl {verb} {names} failed: {output}')

    async def _unit_state(self, unit: str) -> tuple[str | None, int | None]:
        """ ActiveState and NRestarts of the unit, None when not readable """
        args = [self._systemctl, 'show', '-p', 'ActiveState', '-p', 'NRestarts', unit]
        try:
            _returncode, output = await self._run(args, COMMAND_TIMEOUT_S)
        except (OSError, TimeoutError):
            return None, None
        properties = dict(line.split('=', 1) for line in output.splitlines() if '=' in line)
        restarts = properties.get('NRestarts', '')
        return properties.get('ActiveState'), int(restarts) if restarts.isdigit() else None

    async def _keeps_running(self, unit: str, restarts_at_start: int | None) -> bool:
        """ active and not restarted since the start: with RestartSec=100ms a CamillaDSP that fails at once may be
            active again at the check, the restart counter still shows it """
        state, restarts = await self._unit_state(unit)
        if state != 'active':
            return False
        return restarts is None or restarts_at_start is None or restarts <= restarts_at_start

    async def _unit_active(self, unit: str) -> bool:
        try:
            _returncode, output = await self._run([self._systemctl, 'is-active', unit], COMMAND_TIMEOUT_S)
        except (OSError, TimeoutError):
            return False
        return output == 'active'
