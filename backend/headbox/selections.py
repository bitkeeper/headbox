# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" Selection lists of the views, from the yml files in the config folder:
    - rooms.yml: binaural room responses of the room view (BRIR_PLAN.md phase 2)
    - crossfeed.yml: crossfeed modes of the crossfeed view
"""

from dataclasses import dataclass
from os import path
import logging
import posixpath

from yaml import safe_load, YAMLError

from settings import CONFIG_DIR, COEFFS_DIR
from values import is_number, is_url

ROOMS_FILE = path.join(CONFIG_DIR, 'rooms.yml')
CROSSFEED_FILE = path.join(CONFIG_DIR, 'crossfeed.yml')

# the room and crossfeed views have 5 leds
MAX_ENTRIES = 5

DEFAULT_ROOM_GAIN_DB = -6.0

# the room files are in this folder of COEFFS_DIR, one file per room, speaker and sample rate (BRIR_PLAN.md phase 4)
ROOMS_SUBDIR = 'rooms'
# CamillaDSP replaces it in a filter file name with the sample rate it runs at, in Hz
SAMPLERATE_TOKEN = '$samplerate$'

def rate_name(name: str, rate: int | str) -> str:
    """ the file name of a room file at a sample rate: BRIR.wav at 44100 → BRIR_44100.wav """
    stem, extension = posixpath.splitext(name)
    return f'{stem}_{rate}{extension}'

@dataclass
class Room:
    label: str
    """ name of the room, the label of its led in the room view """
    left: str
    """ WAV file of the left speaker (-30°), channel 0 = left ear, 1 = right ear """
    right: str
    """ WAV file of the right speaker (+30°), channel 0 = left ear, 1 = right ear """
    gain: float = DEFAULT_ROOM_GAIN_DB
    """ room gain in dB on the BRR_IN paths """
    url: str | None = None
    """ base url of the left and right file, downloaded when missing (BRIR_PLAN.md phase 5), None: no download """

    @property
    def left_file(self) -> str:
        """ the filter file name in CamillaDSP, which picks the file of the rate it runs at """
        return posixpath.join(COEFFS_DIR, ROOMS_SUBDIR, rate_name(self.left, SAMPLERATE_TOKEN))

    @property
    def right_file(self) -> str:
        return posixpath.join(COEFFS_DIR, ROOMS_SUBDIR, rate_name(self.right, SAMPLERATE_TOKEN))

@dataclass
class CrossfeedMode:
    label: str
    """ name of the mode, the label of its led in the crossfeed view """
    freq: float
    """ cut frequency of the lowpass filter of the cross path (Hz) """
    level: float
    """ crossfeed level in dB, positive like bs2b """

def is_file_name(name: str) -> bool:
    """ a plain WAV file name: the backend writes it in COEFFS_DIR/rooms, so no folder and no hidden file """
    return (name == posixpath.basename(name) and '\\' not in name and not name.startswith('.')
            and name.lower().endswith('.wav'))

def load_list(list_file: str, what: str) -> list:
    """ read a yml list of at most MAX_ENTRIES entries, empty when missing or invalid """
    try:
        with open(list_file, encoding='utf-8') as handle:
            entries = safe_load(handle) or []
    except FileNotFoundError:
        logging.warning('no %s file "%s", no %s', what, list_file, what)
        return []
    except (OSError, YAMLError) as exp:
        logging.warning('%s file "%s" not readable, no %s: %s', what, list_file, what, exp)
        return []

    if not isinstance(entries, list):
        logging.warning('%s file "%s" is not a list, no %s', what, list_file, what)
        return []

    if len(entries) > MAX_ENTRIES:
        logging.warning('%s file "%s" has %d entries, only the first %d are used', what, list_file, len(entries), MAX_ENTRIES)
        entries = entries[:MAX_ENTRIES]
    return entries

def load_rooms(rooms_file: str = ROOMS_FILE) -> list[Room]:
    """ load the rooms, entries without a left and right file are skipped with a warning """
    rooms: list[Room] = []
    for idx, entry in enumerate(load_list(rooms_file, 'rooms')):
        if not isinstance(entry, dict) or not isinstance(entry.get('left'), str) or not isinstance(entry.get('right'), str):
            logging.warning('room %d in "%s" needs a left and right file, skipped (the next rooms move up)',
                            idx + 1, rooms_file)
            continue
        if not is_file_name(entry['left']) or not is_file_name(entry['right']):
            logging.warning('room %d in "%s" needs a file name (*.wav) without folder for left and right, skipped '
                            '(the next rooms move up)', idx + 1, rooms_file)
            continue
        url = entry.get('url')
        if url is not None and not is_url(url):
            logging.warning('room %d in "%s" has an invalid url (http:// or https://), its files are not downloaded',
                            idx + 1, rooms_file)
            url = None
        gain = entry.get('gain', DEFAULT_ROOM_GAIN_DB)
        if not is_number(gain):
            logging.warning('room %d in "%s" has an invalid gain, using %.1f dB', idx + 1, rooms_file, DEFAULT_ROOM_GAIN_DB)
            gain = DEFAULT_ROOM_GAIN_DB
        rooms.append(Room(str(entry.get('label', f'Room {idx + 1}')), entry['left'], entry['right'], float(gain), url))

    logging.info('%d rooms loaded from "%s"', len(rooms), rooms_file)
    return rooms

def load_crossfeed_modes(crossfeed_file: str = CROSSFEED_FILE) -> list[CrossfeedMode]:
    """ load the crossfeed modes, entries without a positive freq and level are skipped with a warning """
    modes: list[CrossfeedMode] = []
    for idx, entry in enumerate(load_list(crossfeed_file, 'crossfeed modes')):
        values = [entry.get(key) if isinstance(entry, dict) else None for key in ('freq', 'level')]
        if not all(is_number(value) and value > 0 for value in values):
            logging.warning('crossfeed mode %d in "%s" needs a positive freq and level, skipped (the next modes move up)',
                            idx + 1, crossfeed_file)
            continue
        modes.append(CrossfeedMode(str(entry.get('label', f'mode {idx + 1}')), float(values[0]), float(values[1])))

    logging.info('%d crossfeed modes loaded from "%s"', len(modes), crossfeed_file)
    return modes
