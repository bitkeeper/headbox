# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" What this installation offers, read once when the app starts: the rooms and crossfeed modes of the views
    (rooms.yml, crossfeed.yml), the room file download and rates (HEADBOX_ROOM_DOWNLOAD, HEADBOX_ROOM_RATES), the
    configured sources (sources.yml with HEADBOX_USB_BITS and HEADBOX_USB_VOLUME) and the redraw limit of the level
    meters (HEADBOX_METER_FPS)
"""

from dataclasses import dataclass
from os import path
import logging

import roomfiles
import sources
from selections import CrossfeedMode, Room, load_crossfeed_modes, load_rooms
from settings import CONFIG_DIR, METER_FPS, USB_BITS, USB_RATES, USB_VOLUME
from sources import SourceConfig

SOURCES_FILE = path.join(CONFIG_DIR, 'sources.yml')

# redraws per second of the level meters, the same as in ui/src/lib/meterfps.svelte.ts
DEFAULT_METER_FPS = 30
MAX_METER_FPS = 60

def meter_fps(value: str = METER_FPS) -> int:
    """ HEADBOX_METER_FPS: 1 to 60, 0: the meters are off (docs/design/VU_METER_PLAN.md 4.11) """
    try:
        fps = int(value)
    except ValueError:
        fps = -1
    if fps < 0:
        logging.warning('HEADBOX_METER_FPS %r is not a whole number from 0 to %d, using %d', value, MAX_METER_FPS,
                        DEFAULT_METER_FPS)
        return DEFAULT_METER_FPS
    if fps > MAX_METER_FPS:
        logging.warning('HEADBOX_METER_FPS %d is too high, using %d', fps, MAX_METER_FPS)
        return MAX_METER_FPS
    return fps

@dataclass
class Installation:
    rooms: list[Room]
    """ binaural room responses for the room view """
    crossfeed_modes: list[CrossfeedMode]
    """ crossfeed modes for the crossfeed view """
    room_download: str
    """ download of the missing room files: auto, on or off """
    room_rates: list[int]
    """ sample rates of the room files: 44100 (the originals) and HEADBOX_ROOM_RATES """
    sources: list[SourceConfig]
    """ all configured sources; the available ones are checked at startup (SourceManager.start) """
    meter_fps: int = DEFAULT_METER_FPS
    """ redraws per second of the level meters in the UI, 0: off """

    @classmethod
    def load(cls) -> 'Installation':
        installation = cls(load_rooms(), load_crossfeed_modes(), roomfiles.download_mode(), roomfiles.room_rates(),
                           sources.load_sources(SOURCES_FILE, USB_BITS, USB_VOLUME), meter_fps())
        installation.log_usb_rates_without_rooms()
        return installation

    @property
    def room_download_enabled(self) -> bool:
        """ the room files are on this computer and may be downloaded and repaired """
        return roomfiles.download_enabled(self.room_download)

    def room_missing(self) -> list[bool]:
        """ per room: True when its left or right file is missing in COEFFS_DIR/rooms at one of the rates, all False
            when COEFFS_DIR isn't on this computer (CamillaDSP on another one) or not checked """
        return roomfiles.check_rooms(self.rooms, self.room_download, self.room_rates)

    def log_usb_rates_without_rooms(self, usb_rates: str = USB_RATES):
        """ the rates the pc may choose for the gadget's source (HEADBOX_USB_RATES, phase 7): at one without room
            files the room is off """
        if not any(source.is_gadget for source in self.sources):
            return
        no_rooms = sources.rates_without_rooms(sources.usb_rates(usb_rates), self.room_rates)
        if no_rooms:
            logging.warning('sources: no room files for the USB rates %s (HEADBOX_ROOM_RATES): the room is off at '
                            'those rates', ', '.join(str(rate) for rate in no_rooms))
