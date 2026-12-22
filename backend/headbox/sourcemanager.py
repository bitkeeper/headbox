# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" Which source plays (docs/USB_OTG_PLAN.md, phases 9 and 10): the sources this installation supports, the switch
    to the one the user selects, the fallback to the home source when a switch fails, and the selected Alsa source's
    unit following its card. The handoff itself is sources.Switcher.

    The ui always gets the source that plays (`source_id`). The stored source_selection may differ: a stored source
    that isn't available here plays as the home source, but stays stored.
"""

from os import path
from typing import Any, Awaitable, Callable
import asyncio
import logging
import os

import sources
from files import write_file_atomic
from settings import STATE_DIR
from sources import SourceConfig, SourceError, Switcher

# set while MPD was playing when an Alsa source took over: play again on the switch back (phase 9)
MPD_RESUME_FILE = path.join(STATE_DIR, 'mpd_resume')

Emit = Callable[[str, Any], Awaitable[None]]

class SourceManager:

    def __init__(self, configured: list[SourceConfig], switcher: Switcher, cdsp_host: str, emit: Emit,
                 on_back_home: Callable[[str], None], mpd_resume_file: str = MPD_RESUME_FILE,
                 manages_local_units: Callable[[str], bool] = sources.manages_local_units,
                 available_sources: Callable[..., list[SourceConfig]] = sources.available_sources,
                 absent_reason: Callable[[SourceConfig], str | None] = sources.absent_reason,
                 source_status: Callable[[list[SourceConfig]], dict[str, bool]] = sources.source_status):
        # all configured sources; the available ones are checked by start
        self._configured = configured
        self._switcher = switcher
        self._cdsp_host = cdsp_host
        # sends an event to all ui clients
        self._emit = emit
        # a failed switch went back to the home source: the stored selection becomes its id
        self._on_back_home = on_back_home
        self._mpd_resume_file = mpd_resume_file
        self._manages_local_units = manages_local_units
        self._available_sources = available_sources
        self._absent_reason = absent_reason
        self._source_status = source_status
        # the sources this installation supports (checked by start) and the one that plays
        self.sources: list[SourceConfig] = []
        self.source: SourceConfig | None = None
        # sources are only switched with a local CamillaDSP and systemd (start)
        self.manages_units = False
        # whether the selected Alsa source waits for its device: selected, its unit not started (phase 10)
        self._waiting = False
        # per source id whether it can play now: its ALSA card is there, for the gadget a pc too (event
        # 'source_status', phases 5 and 10). Read in the monitor; a led is orange when false
        self.status: dict[str, bool] = {}
        # one source change at a time: a user switch and the monitor's start or stop of a waiting source
        self._lock = asyncio.Lock()

    @property
    def source_id(self) -> str:
        """ the id of the source that plays, '' when there is none """
        return self.source.id if self.source is not None else ''

    def infos(self) -> list[dict]:
        """ for the ui (event 'sources'): id and label of the sources this installation supports """
        return [source.info() for source in self.sources]

    def available(self, source_id: Any) -> SourceConfig | None:
        return next((source for source in self.sources if source.id == source_id), None)

    def home(self) -> SourceConfig | None:
        """ the source that plays when the stored one isn't available or a switch failed: the base (Stdin) source,
            else the first available one """
        return next((source for source in self.sources if source.is_base), self.sources[0] if self.sources else None)

    def alsa_source_playing(self) -> bool:
        """ an Alsa source plays (selected, not waiting for its card): its CamillaDSP may exit at any rate change of
            the sender, the monitor checks soon. Also while the status is still ACTIVE: the backend only notices a
            lost connection at a check (phase 12, measured: up to 1.4 s later with the 2 s check) """
        source = self.source
        return self.manages_units and source is not None and not source.is_base and not self._waiting

    def cdsp_owns_main_fader(self) -> bool:
        """ whether CamillaDSP's main volume and mute win when the headbox config becomes active: moOde starts its
            CamillaDSP with a statefile (moOde's volume); an Alsa source's CamillaDSP starts muted without one, its
            volume is headbox's (phase 13) """
        source = self.source
        return not (self.manages_units and source is not None and not source.is_base)

    async def start(self, stored_id: str):
        """ at startup: check which sources this installation supports (event 'sources') and hand the DAC to the
            stored source. A stored source that isn't available here plays as the home source, but stays stored """
        try:
            self.manages_units = self._manages_local_units(self._cdsp_host)
            self.sources = await asyncio.to_thread(self._available_sources, self._configured, self._cdsp_host)
            await self._emit('sources', self.infos())
            stored = self.available(stored_id)
            if stored is None:
                stored = self.home()
                logging.info('sources: the stored source "%s" isn\'t available here, playing %s (the choice stays '
                             'stored)', stored_id, stored.id if stored else 'none')
            # also with the base source: a unit left running from before is stopped, its capture removed
            await self.switch(stored, user=False)
        except Exception as exp:
            logging.exception('sources: start failed: %s', exp)

    async def switch(self, source: SourceConfig | None, user: bool):
        """ hand the DAC to the source and send the source that plays to the ui clients. user: the user selected
            it, only then MPD plays again when it was playing before. An Alsa source whose device isn't there is
            selected without starting its unit: it waits, the monitor starts it when the device comes (phase 10).
            When the switch fails: back to the home source, also stored, so the ui never shows a source that
            doesn't play """
        async with self._lock:
            previous = self.source
            try:
                waiting = False
                # without switching (remote CamillaDSP, no systemd) only the base source is available: nothing to do
                if self.manages_units and source is not None:
                    resume = user and source.is_base and bool(source.mpd) and self._mpd_resume()
                    missing = None if source.is_base else await asyncio.to_thread(self._absent_reason, source)
                    waiting = missing is not None
                    if waiting:
                        logging.info('sources: %s selected, its device isn\'t there: %s', source.id, missing)
                    was_playing = await self._switcher.select(source, leaving=previous, resume_mpd=resume,
                                                              start=not waiting)
                    if source.is_base:
                        # back on the base source: resumed or not, the flag is used up
                        await asyncio.to_thread(self._set_mpd_resume, False)
                    elif was_playing is not None:
                        await asyncio.to_thread(self._set_mpd_resume, was_playing)
                self.source = source
                self._waiting = waiting
            except SourceError as exp:
                await self._back_home(source, exp)
        await self._emit('source_selection', self.source_id)
        # right away, not at the next monitor check
        await self.update()

    async def update(self):
        """ in the monitor: per source whether it can play now, sent to the ui clients on a change (event
            'source_status'): its ALSA card is there and, for the gadget, a pc too (cable pulled or pc asleep). Its
            led is orange when not. And the selected Alsa source's unit follows its card (phase 10): started when
            the card comes, stopped when it goes; the selection stays """
        status = await asyncio.to_thread(self._source_status, self.sources)
        # a card that went may come back as another device: its pitch control is read again (phase 11)
        gone = await asyncio.to_thread(lambda: [source.id for source in self.sources if self._absent_reason(source)])
        for source_id in gone:
            self._switcher.forget_pitch(source_id)
        if status != self.status:
            for source_id, ok in status.items():
                if ok != self.status.get(source_id):
                    logging.info('sources: %s %s', source_id, 'there' if ok else 'not there (no device or no pc)')
            self.status = status
            await self._emit('source_status', status)
        if self.manages_units:
            async with self._lock:
                await self._follow_device()

    async def _follow_device(self):
        """ start or stop the selected Alsa source's unit when its card came or went """
        source = self.source
        if source is None or source.is_base:
            return
        missing = await asyncio.to_thread(self._absent_reason, source)
        if self._waiting and missing is None:
            logging.info('sources: %s, its device is there, starting %s', source.id, source.unit)
            try:
                await self._switcher.start(source)
                self._waiting = False
            except SourceError as exp:
                await self._back_home(source, exp)
                await self._emit('source_selection', self.source_id)
        elif not self._waiting and missing is not None:
            logging.info('sources: %s, its device went: %s', source.id, missing)
            try:
                await self._switcher.stop(source)
            except SourceError as exp:
                logging.warning('sources: %s', exp)
            # also when the stop failed: the unit restarts until the card is back, then it's started again
            self._waiting = True

    async def _back_home(self, source: SourceConfig | None, exp: SourceError):
        """ a switch to the source or the start of its unit failed: hand the DAC to the home source, also stored.
            Called with the lock held """
        home = self.home()
        logging.error('sources: %s failed, back to %s: %s', source.id if source else 'none',
                      home.id if home else 'none', exp)
        self.source = home
        self._waiting = False
        if home is not None:
            self._on_back_home(home.id)
        # no play on this way back: MPD stays stopped or paused
        await asyncio.to_thread(self._set_mpd_resume, False)
        if home is not None and home is not source:
            try:
                await self._switcher.select(home)
            except SourceError as home_exp:
                logging.error('sources: back to %s: %s', home.id, home_exp)

    def _mpd_resume(self) -> bool:
        return path.exists(self._mpd_resume_file)

    def _set_mpd_resume(self, resume: bool):
        """ on disk: a backend restart while an Alsa source plays keeps it """
        try:
            if resume:
                write_file_atomic(self._mpd_resume_file, 'MPD was playing when an Alsa source took over\n')
            elif path.exists(self._mpd_resume_file):
                os.remove(self._mpd_resume_file)
        except OSError as exp:
            logging.warning('sources: "%s" not updated: %s', self._mpd_resume_file, exp)
