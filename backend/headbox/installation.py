# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" What this installation offers, read once when the app starts: the rooms and crossfeed modes of the views
    (rooms.yml, crossfeed.yml), the room file download and rates (HEADBOX_ROOM_DOWNLOAD, HEADBOX_ROOM_RATES) and the
    configured sources (sources.yml with HEADBOX_USB_BITS and HEADBOX_USB_VOLUME)
"""

from dataclasses import dataclass
from os import path
import logging

import roomfiles
import sources
from selections import CrossfeedMode, Room, load_crossfeed_modes, load_rooms
from settings import CONFIG_DIR, USB_BITS, USB_RATES, USB_VOLUME
from sources import SourceConfig

SOURCES_FILE = path.join(CONFIG_DIR, 'sources.yml')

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

    @classmethod
    def load(cls) -> 'Installation':
        installation = cls(load_rooms(), load_crossfeed_modes(), roomfiles.download_mode(), roomfiles.room_rates(),
                           sources.load_sources(SOURCES_FILE, USB_BITS, USB_VOLUME))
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
