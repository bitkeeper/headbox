# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The socket.io events: one method per state key, marked with @socketio_event and registered by its name, so the
    method name is the event name and the state key. Also the CamillaDSP monitor.

    The handler only turns events into calls: the state is a State (state.py), stored by a StateStore, the sources
    are switched by a SourceManager (sourcemanager.py) and CamillaDSP is changed by a CamillaDSPController (cdsp.py).
    create_handler builds them from the files and the settings when the app starts.
"""

from typing import Callable, Any
from dataclasses import replace
import asyncio
import logging
import os
import uuid

from socketio import AsyncServer

import autoeq
import sources
from cdsp import CamillaDSPController, CDSPPipeline, CDSPSliders, CDSPStatus, warm_parse_cache
from configuration import parse_bool, parse_level, LEVEL_RANGES, UI_LAYOUTS, VOLUME_LEVEL_MIN, VOLUME_LEVEL_MAX
from files import write_file_atomic
from installation import Installation
from peq import (PeqProfile, parse_bands, parse_preamp, auto_preamp, geq_bands, is_geq, to_geq, MAX_PROFILES,
                 MODE_PEQ, MODE_GEQ, PEQ_MODES)
import roomfiles
from settings import (VERSION, STATE_DIR, CDSP_HOST, CDSP_PORT, CDSP_TITLE, AUTOEQ_URL, COEFFS_DIR, CDSP_CONFIG,
                      SHIPPED_CDSP_CONFIG, MPC)
from sourcemanager import SourceManager
from state import State, StateStore, MAX_PRESETS

# the target view cycles through a fixed number of targets (no target filters in headbox.yml yet)
TARGET_COUNT = 4

# minimum interval between balance config updates while the knob is turned
BALANCE_UPDATE_INTERVAL_S = 0.1

# minimum interval between crossfeed config updates while the feedback knob is turned
CROSSFEED_UPDATE_INTERVAL_S = 0.1

# minimum interval between peq config updates while a knob of the eq editor is turned
PEQ_UPDATE_INTERVAL_S = 0.1
# how much louder the automatic preamp of the graphic EQ gets per peq update; softer is at once, so it never clips
PREAMP_RAMP_DB = 0.5

# interval to check the cdsp connection and active config, and retry connecting
CDSP_CHECK_INTERVAL_S = 2.0
# while an Alsa source plays: its CamillaDSP exits and restarts at every rate change of the sender, notice that
# and find the new one soon so the track starts sooner (a check is a 0.1 ms query)
RECONNECT_INTERVAL_S = 0.25
# while the headbox config is active: how soon a change of CamillaDSP's main volume or mute made elsewhere (moOde's
# knob, the CamillaDSP GUI) shows in headbox (docs/USB_OTG_PLAN.md phase 13)
VOLUME_CHECK_INTERVAL_S = 0.5
# a difference of the main volume smaller than this isn't a change (rounding)
VOLUME_TOLERANCE_DB = 0.1
# after headbox itself set the main volume or mute: CamillaDSP may still have the old value, don't read it back
OWN_CHANGE_S = 1.0

# a new id at every start of the backend (event 'backend_id'): an open ui that sees another id on a reconnect
# reloads the page, so a deployment always reaches the browsers (also the kiosk display)
BACKEND_ID = uuid.uuid4().hex

def socketio_event(func: Callable[..., Any]) -> Callable[..., Any]:
    """ marks a method of SioEventHandler as a socket.io event, registered by its name """
    func._socketio_event = True
    return func

def create_handler(sio: AsyncServer) -> 'SioEventHandler':
    """ the handler with the state, the installation, CamillaDSP and the sources, from the files and the settings """
    installation = Installation.load()
    state = State.load()
    store = StateStore(state)
    cdsp = CamillaDSPController(host=CDSP_HOST, port=CDSP_PORT, config_title=CDSP_TITLE,
                                rooms=installation.rooms, crossfeed_modes=installation.crossfeed_modes,
                                repair_room_files=roomfiles.repair_rooms_dir
                                if installation.room_download_enabled else None)

    def back_home(home_id: str):
        # a failed switch went back to the home source: that is stored, so the ui never shows a source that
        # doesn't play
        if state.config.source_selection != home_id:
            state.config.source_selection = home_id
            store.schedule()

    swap = sources.make_capture_swap(CDSP_CONFIG, STATE_DIR, SHIPPED_CDSP_CONFIG, installation.sources)
    switcher = sources.Switcher(installation.sources, swap, MPC, CDSP_CONFIG, STATE_DIR, CDSP_HOST, CDSP_PORT)
    source_manager = SourceManager(installation.sources, switcher, CDSP_HOST,
                                   emit=lambda key, value: sio.emit(key, value), on_back_home=back_home)
    return SioEventHandler(sio, state, store, installation, cdsp, source_manager)

class SioEventHandler:

    def __init__(self, sio: AsyncServer, state: State, store: StateStore, installation: Installation,
                 cdsp: CamillaDSPController, source_manager: SourceManager) -> None:
        self.sio = sio
        self._state = state
        self._store = store
        self._installation = installation
        self._cdsp = cdsp
        self._sources = source_manager
        self._balance_task: asyncio.Task | None = None
        self._crossfeed_task: asyncio.Task | None = None
        self._peq_task: asyncio.Task | None = None
        # a slider of the graphic EQ moved: the preamp is on its way up to its automatic value
        self._preamp_ramp = False
        self._preset_dirty = state.is_preset_dirty()
        # per room: True when its files are missing (event 'room_missing'), updated after a download
        self._room_missing = installation.room_missing()
        # one download of the autoeq list at a time
        self._autoeq_lock = asyncio.Lock()
        # when headbox itself last set the main volume or mute (loop time): not read back from CamillaDSP right
        # after it (phase 13)
        self._own_main_change_at = float('-inf')
        self.register_handlers()

    def register_handlers(self) -> None:
        """ registers the methods marked with @socketio_event, by their name """
        for attr_name in dir(self):
            if attr := getattr(self, attr_name):
                if getattr(attr, "_socketio_event", False):
                    self.sio.on(attr.__name__)(attr)

    @property
    def _config(self):
        return self._state.config

    @property
    def _preset(self):
        return self._state.preset

    @property
    def _profiles(self):
        return self._state.profiles

    async def send_state(self, sid: str | None, preset_only=False):
        ''' send the preset and, unless preset_only, the main settings to the client sid, None: all clients '''
        for key, value in self._state.value_items(preset_only):
            await self.sio.emit(key, value, sid)
        if preset_only:
            await self.sio.emit('preset_selection', self._config.preset_selection, sid)
        else:
            # the source that plays, not the stored one
            await self.sio.emit('source_selection', self._sources.source_id, sid)

    async def preset_changed(self, key: str):
        ''' a preset setting changed: send it to the ui clients, store the state and update the dirty state '''
        await self.sio.emit(key, self._state.value(key))
        self._store.schedule()
        await self.update_preset_dirty()

    async def config_changed(self, key: str):
        ''' a main config setting changed: send it to the ui clients and store the state '''
        await self.sio.emit(key, self._state.value(key))
        self._store.schedule()

    async def update_preset_dirty(self):
        ''' send the preset dirty state to the ui clients (event 'preset_dirty') when it changed '''
        dirty = self._state.is_preset_dirty()
        if dirty != self._preset_dirty:
            self._preset_dirty = dirty
            await self.sio.emit('preset_dirty', dirty)

    async def _invalid(self, sid: str, key: str, data: Any):
        ''' a value from the ui that isn't valid: ignored, the current value goes back to the sender '''
        logging.warning('invalid %s from the ui, ignored: %r', key, data)
        await self.sio.emit(key, self._state.value(key), sid)

    async def emit_peq_profile_ref(self, sid: str | None = None):
        ''' send the profile the current preset is based on, with its values (event 'peq_profile_ref') '''
        await self.sio.emit('peq_profile_ref', self._profiles.ref_info(self._preset.peq_profile), sid)

    async def peq_profile_ref_changed(self):
        ''' the current preset refers to another profile '''
        await self.preset_changed('peq_profile')
        await self.emit_peq_profile_ref()

    async def peq_profiles_changed(self):
        ''' a profile was stored, renamed or deleted: send the list and the reference, write data/peq.yml '''
        await self.sio.emit('peq_profiles', self._profiles.info())
        await self.emit_peq_profile_ref()
        await asyncio.to_thread(self._profiles.write)

    async def set_peq_profile_mode(self, store: bool, delete: bool):
        ''' arm or disarm storing into / deleting a profile, at most one of both '''
        if store or delete:
            await self._cancel_mode_confirm()
        self._config.peq_profile_store = store
        self._config.peq_profile_delete = delete
        await self.sio.emit('peq_profile_store', store)
        await self.sio.emit('peq_profile_delete', delete)

    async def _set_mode_confirm(self, confirm: bool):
        ''' wait for the second press that starts the graphic EQ flat, or stop waiting '''
        if confirm != self._config.peq_mode_confirm:
            self._config.peq_mode_confirm = confirm
            await self.sio.emit('peq_mode_confirm', confirm)

    async def _cancel_mode_confirm(self):
        await self._set_mode_confirm(False)

    async def _set_peq_gain(self, gain: float):
        ''' a preamp headbox sets itself, sent only when it changes '''
        if gain != self._preset.peq_gain:
            self._preset.peq_gain = gain
            await self.preset_changed('peq_gain')

    async def store_pending(self):
        ''' at shutdown: a store still waiting is written now '''
        await self._store.store_pending()

    async def cdsp_monitor(self):
        ''' keep connected to cdsp, the complete headbox state is applied when the headbox config becomes active
            and status changes are sent to the ui clients (event 'cdsp_status')
        '''
        last_status = CDSPStatus.OFFLINE
        while True:
            status = last_status
            try:
                status, became_active = await self._cdsp.check_status()
                if became_active:
                    await self._apply_on_start()
                else:
                    await self.follow_main_fader()
                if status != last_status:
                    last_status = status
                    await self.sio.emit('cdsp_status', status.value)
                await self._sources.update()
            except Exception as exp:
                logging.exception('cdsp monitor: %s', exp)
            if self._sources.alsa_source_playing():
                interval = RECONNECT_INTERVAL_S
            elif status == CDSPStatus.ACTIVE:
                interval = VOLUME_CHECK_INTERVAL_S
            else:
                interval = CDSP_CHECK_INTERVAL_S
            await asyncio.sleep(interval)

    async def _apply_on_start(self):
        ''' the headbox config became active: apply the state. On the moOde source the main volume and mute are
            taken from CamillaDSP first (moOde's statefile: a change in moOde while nothing played stays) '''
        if self._sources.cdsp_owns_main_fader():
            await self.follow_main_fader(force=True)
            await self._cdsp.apply_state(self._config, self._preset, main_fader=False)
        else:
            self._own_main_change()
            await self._cdsp.apply_state(self._config, self._preset)

    def _own_main_change(self):
        ''' headbox sets the main volume or mute itself: don't read the old value back meanwhile '''
        self._own_main_change_at = asyncio.get_running_loop().time()

    async def follow_main_fader(self, force: bool = False):
        ''' CamillaDSP's main volume and mute into the state when they were changed elsewhere (moOde's knob through
            mpd2cdspvolume, the CamillaDSP GUI, a linked volume control): sent to the ui clients and stored, not sent
            back. Not right after headbox changed them itself (OWN_CHANGE_S), unless forced (phase 13) '''
        if not force and asyncio.get_running_loop().time() - self._own_main_change_at < OWN_CHANGE_S:
            return
        fader = await self._cdsp.read_main_fader()
        if fader is None:
            return
        volume, mute = fader
        if abs(volume - self._config.volume_level) > VOLUME_TOLERANCE_DB:
            logging.info('volume %.1f dB from CamillaDSP (was %.1f dB)', volume, self._config.volume_level)
            self._config.volume_level = round(volume, 2)
            await self.config_changed('volume_level')
        if mute != self._config.mute_enabled:
            logging.info('mute %s from CamillaDSP', 'on' if mute else 'off')
            self._config.mute_enabled = mute
            await self.config_changed('mute_enabled')

    async def start_sources(self):
        ''' at startup: which sources this installation supports, then the stored source takes the DAC '''
        await self._sources.start(self._config.source_selection)

    async def warm_up(self):
        ''' in the background after the start: parse the jsonpath expressions of an apply once, on the shipped
            headbox.yml (else moOde's copy), so the first apply isn't slow (phase 12) '''
        config_file = SHIPPED_CDSP_CONFIG or CDSP_CONFIG
        started = asyncio.get_running_loop().time()
        try:
            count = await asyncio.to_thread(warm_parse_cache, config_file, self._installation.rooms,
                                            self._installation.crossfeed_modes)
        except Exception as exp:
            logging.info('jsonpath cache not filled from "%s": %s', config_file, exp)
            return
        logging.info('jsonpath cache filled: %d expressions in %.2f s', count,
                     asyncio.get_running_loop().time() - started)

    async def update_room_files(self):
        ''' download the missing room files in the background (rooms.yml url, BRIR_PLAN.md phase 5), then make
            the files of the other sample rates with sox (phase 6)
        '''
        if self._installation.room_download == 'off':
            logging.info('room files: no download, HEADBOX_ROOM_DOWNLOAD is off')
            return
        if not self._installation.room_download_enabled:
            logging.info('room files: no download, "%s" doesn\'t exist on this computer: CamillaDSP is on another '
                         'one (HEADBOX_COEFFS_DIR, HEADBOX_ROOM_DOWNLOAD)', COEFFS_DIR)
            return
        try:
            await roomfiles.update_room_files(self._installation.rooms, self._installation.room_rates,
                                              self._room_files_changed)
        except Exception as exp:
            logging.exception('room files: download stopped: %s', exp)

    async def _room_files_changed(self):
        ''' a room file is downloaded or made: send the missing rooms to the ui clients (event 'room_missing'),
            and load the selected room again when its files are complete now: CamillaDSP rejected the
            config update with the missing file
        '''
        missing = await asyncio.to_thread(self._installation.room_missing)
        if missing == self._room_missing:
            return
        was_missing, self._room_missing = self._room_missing, missing
        await self.sio.emit('room_missing', self._room_missing)
        # a selection beyond the rooms is room 1, as in cdsp
        selection = self._preset.room_selection
        selection = selection if 0 <= selection < len(self._installation.rooms) else 0
        if was_missing[selection] and not missing[selection]:
            logging.info('room files: the files of the selected room are complete, loading the room')
            await self._cdsp.set_room_selection(self._preset.room_selection)

    def schedule_balance_update(self):
        ''' apply the balance at most every BALANCE_UPDATE_INTERVAL_S, with the latest value '''
        if self._balance_task is None:
            self._balance_task = asyncio.create_task(self._delayed_balance_update())

    async def _delayed_balance_update(self):
        await asyncio.sleep(BALANCE_UPDATE_INTERVAL_S)
        # changes from here on schedule a new update
        self._balance_task = None
        try:
            await self._cdsp.set_balance(self._config.balance_level, self._config.balance_enabled)
        except Exception as exp:
            # nobody awaits this task: log it here, not as "exception was never retrieved"
            logging.exception('balance update: %s', exp)

    def schedule_crossfeed_update(self):
        ''' apply the crossfeed feedback at most every CROSSFEED_UPDATE_INTERVAL_S, with the latest value '''
        if self._crossfeed_task is None:
            self._crossfeed_task = asyncio.create_task(self._delayed_crossfeed_update())

    async def _delayed_crossfeed_update(self):
        await asyncio.sleep(CROSSFEED_UPDATE_INTERVAL_S)
        # changes from here on schedule a new update
        self._crossfeed_task = None
        try:
            await self._cdsp.set_crossfeed(self._preset.crossfeed_selection, self._preset.crossfeed_feedback)
        except Exception as exp:
            # nobody awaits this task: log it here, not as "exception was never retrieved"
            logging.exception('crossfeed update: %s', exp)

    def schedule_peq_update(self):
        ''' apply the peq band values at most every PEQ_UPDATE_INTERVAL_S, with the latest values '''
        if self._peq_task is None:
            self._peq_task = asyncio.create_task(self._delayed_peq_update())

    async def _delayed_peq_update(self):
        await asyncio.sleep(PEQ_UPDATE_INTERVAL_S)
        # changes from here on schedule a new update
        self._peq_task = None
        try:
            await self._step_preamp()
            await self._cdsp.set_peq(self._preset.peq_bands, self._preset.peq_gain)
        except Exception as exp:
            logging.exception('peq update: %s', exp)

    async def _step_preamp(self):
        ''' graphic EQ: the preamp a step up to its automatic value, the next step at the next update '''
        if not self._preamp_ramp:
            return
        target = auto_preamp(self._preset.peq_bands)
        gain = min(target, round(self._preset.peq_gain + PREAMP_RAMP_DB, 1))
        self._preamp_ramp = gain < target
        await self._set_peq_gain(gain)
        if self._preamp_ramp:
            self.schedule_peq_update()

    @socketio_event
    async def connect(self, sid: str, _environ):
        # first: a ui that knew another backend reloads the page before it applies any state
        await self.sio.emit('backend_id', BACKEND_ID, sid)
        await self.send_state(sid)
        # read-only: the redraw limit of the level meters, 0: off. Before cdsp_location, which makes the ui connect
        await self.sio.emit('meter_fps', self._installation.meter_fps, sid)
        # read-only info: the ui connects to camilladsp itself for monitoring (vu levels)
        await self.sio.emit('cdsp_location', {'host': CDSP_HOST, 'port': CDSP_PORT}, sid)
        await self.sio.emit('cdsp_status', self._cdsp.status.value, sid)
        await self.sio.emit('preset_dirty', self._preset_dirty, sid)
        # read-only: the profile list and the profile of the current preset with its values
        await self.sio.emit('peq_profiles', self._profiles.info(), sid)
        await self.emit_peq_profile_ref(sid)
        # read-only: the labels of the crossfeed and room leds, one led per entry of the yml files
        await self.sio.emit('crossfeed_labels', [mode.label for mode in self._installation.crossfeed_modes], sid)
        await self.sio.emit('room_labels', [room.label for room in self._installation.rooms], sid)
        await self.sio.emit('room_missing', self._room_missing, sid)
        # read-only: id and label of the sources this installation supports, the source view shows only those
        await self.sio.emit('sources', self._sources.infos(), sid)
        # read-only: per source whether it can play now, its led is orange when not
        await self.sio.emit('source_status', self._sources.status, sid)
        # read-only: the headbox version, shown in the volume box
        await self.sio.emit('version', VERSION, sid)
        logging.info('client %s connected', sid)

    @socketio_event
    def disconnect(self, sid: str):
        logging.info('client %s disconnected', sid)

    @socketio_event
    async def source_selection(self, sid: str, data: str):
        ''' hand the DAC to the selected source, by its id in sources.yml (docs/USB_OTG_PLAN.md). A source that
            isn't available here is ignored: the source that plays is sent back
        '''
        source = self._sources.available(data) if isinstance(data, str) else None
        if source is None:
            logging.warning('sources: source_selection %r isn\'t available here, ignored', data)
            await self.sio.emit('source_selection', self._sources.source_id, sid)
            return
        if source is self._sources.source:
            # selected again: nothing to hand over, and no second mpd pause or play
            await self.sio.emit('source_selection', self._sources.source_id, sid)
            return
        self._config.source_selection = source.id
        await self.config_changed('source_selection')
        await self._sources.switch(source, user=True)

    @socketio_event
    async def preset_selection(self, sid: str, data: int):
        if isinstance(data, bool) or not isinstance(data, int) or not 0 <= data < MAX_PRESETS:
            return await self._invalid(sid, 'preset_selection', data)
        self._config.preset_selection = data
        if self._config.preset_store is True:
            self._config.preset_store = False
            # a list of its own: the stored preset never changes with the current settings
            self._state.presets[data] = replace(self._preset, peq_bands=list(self._preset.peq_bands))
            await self.sio.emit('preset_store', self._config.preset_store)
            await self.sio.emit('preset_selection', self._config.preset_selection)
            await self._store.store_now()
            await self.update_preset_dirty()
        else:
            self._preamp_ramp = False
            await self._cancel_mode_confirm()
            preset = self._state.presets[data]
            self._state.preset = replace(preset, peq_bands=list(preset.peq_bands))
            await self.send_state(None, preset_only=True)
            await self.emit_peq_profile_ref()
            self._store.schedule()
            await self.update_preset_dirty()
            await self._cdsp.apply_preset(self._preset)

    @socketio_event
    async def preset_store(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'preset_store', data)
        self._config.preset_store = value
        await self.sio.emit('preset_store', self._config.preset_store)

    @socketio_event
    async def mono(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'mono', data)
        self._preset.mono = value
        await self.preset_changed('mono')
        await self._cdsp.set_pipeline_status(CDSPPipeline.MONO, self._preset.mono)

    @socketio_event
    async def phase_invert(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'phase_invert', data)
        self._preset.phase_invert = value
        await self.preset_changed('phase_invert')
        await self._cdsp.set_pipeline_status(CDSPPipeline.INVERT_PHASE, self._preset.phase_invert)

    @socketio_event
    async def gain_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'gain_enabled', data)
        self._preset.gain_enabled = value
        await self.preset_changed('gain_enabled')
        await self._cdsp.set_pipeline_status(CDSPPipeline.GAIN, self._preset.gain_enabled)

    @socketio_event
    async def gain_level(self, sid: str, data: float):
        if (value := parse_level(data, *LEVEL_RANGES['gain_level'])) is None:
            return await self._invalid(sid, 'gain_level', data)
        # out of range: clamped, preset_changed sends the corrected value back
        self._preset.gain_level = value
        await self.preset_changed('gain_level')
        await self._cdsp.set_volume(CDSPSliders.GAIN, self._preset.gain_level)

    @socketio_event
    async def ms_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'ms_enabled', data)
        self._preset.ms_enabled = value
        await self.preset_changed('ms_enabled')
        await self._cdsp.set_pipeline_status(CDSPPipeline.MS, self._preset.ms_enabled)

    @socketio_event
    async def ms_width(self, sid: str, data: float):
        if (value := parse_level(data, *LEVEL_RANGES['ms_width'])) is None:
            return await self._invalid(sid, 'ms_width', data)
        self._preset.ms_width = value
        await self.preset_changed('ms_width')
        await self._cdsp.set_volume(CDSPSliders.MS, self._preset.ms_width)

    @socketio_event
    async def crossfeed_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'crossfeed_enabled', data)
        self._preset.crossfeed_enabled = value
        await self.preset_changed('crossfeed_enabled')
        if self._preset.crossfeed_enabled and self._preset.room_enabled:
            self._preset.room_enabled = False
            await self.preset_changed('room_enabled')
        await self._cdsp.set_pipeline_statuses([(CDSPPipeline.CROSSFEED, self._preset.crossfeed_enabled),
                                                (CDSPPipeline.ROOM, self._preset.room_enabled)])

    @socketio_event
    async def crossfeed_selection(self, _sid: str, data):
        # cycle through the modes of crossfeed.yml, without modes the selection doesn't change
        modes = self._installation.crossfeed_modes
        if not modes:
            await self.preset_changed('crossfeed_selection')
            return
        self._preset.crossfeed_selection = (self._preset.crossfeed_selection + 1) % len(modes)
        await self.preset_changed('crossfeed_selection')
        await self._cdsp.set_crossfeed(self._preset.crossfeed_selection, self._preset.crossfeed_feedback)

    @socketio_event
    async def crossfeed_feedback(self, sid: str, data: float):
        if (value := parse_level(data, *LEVEL_RANGES['crossfeed_feedback'])) is None:
            return await self._invalid(sid, 'crossfeed_feedback', data)
        self._preset.crossfeed_feedback = value
        await self.preset_changed('crossfeed_feedback')
        # the feedback changes the crossfeed filters, a config update: throttle it while the knob is turned
        self.schedule_crossfeed_update()

    @socketio_event
    async def room_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'room_enabled', data)
        self._preset.room_enabled = value
        await self.preset_changed('room_enabled')
        if self._preset.room_enabled and self._preset.crossfeed_enabled:
            self._preset.crossfeed_enabled = False
            await self.preset_changed('crossfeed_enabled')
        await self._cdsp.set_pipeline_statuses([(CDSPPipeline.CROSSFEED, self._preset.crossfeed_enabled),
                                                (CDSPPipeline.ROOM, self._preset.room_enabled)])

    @socketio_event
    async def room_selection(self, _sid: str, data):
        # cycle through the rooms of rooms.yml, without rooms the selection doesn't change
        rooms = self._installation.rooms
        if not rooms:
            await self.preset_changed('room_selection')
            return
        self._preset.room_selection = (self._preset.room_selection + 1) % len(rooms)
        await self.preset_changed('room_selection')
        await self._cdsp.set_room_selection(self._preset.room_selection)

    @socketio_event
    async def target_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'target_enabled', data)
        self._preset.target_enabled = value
        await self.preset_changed('target_enabled')

    @socketio_event
    async def target_selection(self, _sid: str, data: int):
        # cycle through the targets, the value sent is ignored
        self._preset.target_selection = (self._preset.target_selection + 1) % TARGET_COUNT
        await self.preset_changed('target_selection')

    @socketio_event
    async def peq_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'peq_enabled', data)
        self._preset.peq_enabled = value
        await self.preset_changed('peq_enabled')
        await self._cdsp.set_pipeline_status(CDSPPipeline.PEQ, self._preset.peq_enabled)

    @socketio_event
    async def peq_bands(self, sid: str, data):
        # the ui sends the whole list of bands
        bands = parse_bands(data)
        if bands is None:
            return await self._invalid(sid, 'peq_bands', data)
        await self._cancel_mode_confirm()
        geq = self._preset.peq_mode == MODE_GEQ
        self._preset.peq_bands = to_geq(bands) if geq else bands
        await self.preset_changed('peq_bands')
        if geq:
            # softer at once, in the same update as the bands; louder in steps (_step_preamp)
            target = auto_preamp(self._preset.peq_bands)
            await self._set_peq_gain(min(target, self._preset.peq_gain))
            self._preamp_ramp = self._preset.peq_gain < target
        # every change is a config update, throttle it while a knob is turned
        self.schedule_peq_update()

    @socketio_event
    async def peq_gain(self, sid: str, data: float):
        gain = parse_preamp(data)
        # the preamp of the graphic EQ is automatic
        if gain is None or self._preset.peq_mode == MODE_GEQ:
            return await self._invalid(sid, 'peq_gain', data)
        await self._cancel_mode_confirm()
        self._preset.peq_gain = gain
        await self.preset_changed('peq_gain')
        self.schedule_peq_update()

    @socketio_event
    async def peq_mode(self, sid: str, data: str):
        ''' switch between the parametric and the graphic EQ (PEQ_PLAN.md phase 5). To parametric: all values stay.
            To graphic: the gains stay when the frequencies and Q are still those of the graphic EQ, else it starts
            flat, only at the second press (peq_mode_confirm). 'peq' while parametric cancels that
        '''
        if data not in PEQ_MODES:
            return await self._invalid(sid, 'peq_mode', data)
        if data == self._preset.peq_mode:
            await self._cancel_mode_confirm()
            await self.sio.emit('peq_mode', data, sid)
            return
        if data == MODE_PEQ:
            self._preamp_ramp = False
            self._preset.peq_mode = MODE_PEQ
            await self.preset_changed('peq_mode')
            return
        direct = is_geq(self._preset.peq_bands)
        if not direct and not self._config.peq_mode_confirm:
            await self.set_peq_profile_mode(False, False)
            await self._set_mode_confirm(True)
            await self.sio.emit('peq_mode', self._preset.peq_mode, sid)
            return
        await self._cancel_mode_confirm()
        await self.set_peq_profile_mode(False, False)
        self._preset.peq_bands = to_geq(self._preset.peq_bands) if direct else geq_bands()
        self._preset.peq_mode = MODE_GEQ
        await self.preset_changed('peq_bands')
        await self.preset_changed('peq_mode')
        if not direct:
            self._preset.peq_profile = None
            await self.peq_profile_ref_changed()
        # not louder until a slider moves: from a correction to flat would be a jump of its whole preamp
        await self._set_peq_gain(min(self._preset.peq_gain, auto_preamp(self._preset.peq_bands)))
        await self._cdsp.set_peq(self._preset.peq_bands, self._preset.peq_gain)

    @socketio_event
    async def peq_profile(self, sid: str, data):
        # a profile id or 'new' (store): load it into the preset, or store into / delete it when armed
        if self._config.peq_profile_delete:
            await self.set_peq_profile_mode(False, False)
            await self._delete_peq_profile(data)
        elif self._config.peq_profile_store:
            await self.set_peq_profile_mode(False, False)
            await self._store_peq_profile(sid, data)
        else:
            await self._load_peq_profile(sid, data)

    async def _load_peq_profile(self, sid: str, profile_id):
        profile = self._profiles.find(profile_id)
        if profile is None:
            logging.warning('unknown peq profile %r from the ui, ignored', profile_id)
            await self.sio.emit('peq_profile', self._preset.peq_profile, sid)
            return
        self._preamp_ramp = False
        await self._cancel_mode_confirm()
        self._preset.peq_mode = profile.mode
        self._preset.peq_bands = list(profile.bands)
        self._preset.peq_gain = profile.gain
        await self.preset_changed('peq_mode')
        await self.preset_changed('peq_bands')
        await self.preset_changed('peq_gain')
        self._preset.peq_profile = profile.id
        await self.peq_profile_ref_changed()
        # one step, not a knob turn: apply directly
        await self._cdsp.set_peq(self._preset.peq_bands, self._preset.peq_gain)

    async def _store_peq_profile(self, sid: str, profile_id):
        created = profile_id == 'new'
        preset = self._preset
        # graphic EQ: its automatic preamp, also while the current one is still lower
        gain = auto_preamp(preset.peq_bands) if preset.peq_mode == MODE_GEQ else preset.peq_gain
        if created:
            profile = self._profiles.create(preset.peq_profile, gain, preset.peq_bands, preset.peq_mode)
        else:
            profile = self._profiles.store_into(profile_id, gain, preset.peq_bands, preset.peq_mode)
        if profile is None:
            return
        self._preset.peq_profile = profile.id
        await self.preset_changed('peq_profile')
        await self.peq_profiles_changed()
        if created:
            # only the client that stored it offers to name it
            await self.sio.emit('peq_profile_created', profile.id, sid)

    async def _delete_peq_profile(self, profile_id):
        profile = self._profiles.delete(profile_id)
        if profile is None:
            return
        # the presets keep their band values, without a profile to compare with
        for preset in self._state.presets:
            if preset.peq_profile == profile.id:
                preset.peq_profile = None
        if self._preset.peq_profile == profile.id:
            self._preset.peq_profile = None
            await self.preset_changed('peq_profile')
        else:
            self._store.schedule()
        await self.peq_profiles_changed()

    @socketio_event
    async def peq_profile_store(self, _sid: str, data: bool):
        await self.set_peq_profile_mode(data is True, False)

    @socketio_event
    async def peq_profile_delete(self, _sid: str, data: bool):
        await self.set_peq_profile_mode(False, data is True)

    @socketio_event
    async def peq_profile_rename(self, _sid: str, data):
        # {id, name}; the ui checks the name first
        if not isinstance(data, dict):
            logging.warning('peq profile rename without id and name, ignored: %r', data)
            return
        if self._profiles.rename(data.get('id'), data.get('name')):
            await self.peq_profiles_changed()

    async def _download_autoeq_list(self):
        ''' download the list of recommended autoeq results into the cache (data/autoeq/README.md) '''
        async with self._autoeq_lock:
            text = await autoeq.fetch(autoeq.LIST_NAME)
            try:
                await asyncio.to_thread(os.makedirs, autoeq.CACHE_DIR, exist_ok=True)
                await asyncio.to_thread(write_file_atomic, autoeq.LIST_FILE, text)
            except OSError as exp:
                raise autoeq.AutoEqError(f'list not stored: {exp.strerror}') from None
            logging.info('autoeq list downloaded from %s', AUTOEQ_URL)

    async def _send_autoeq_results(self, sid: str, query: str, download: bool):
        ''' search the cached list (downloaded first when there is none, or `download`), results to sid only '''
        try:
            if download or (not autoeq.list_cached() and len(autoeq.normalise(query)) >= autoeq.MIN_QUERY_LENGTH):
                await self._download_autoeq_list()
            results = []
            if autoeq.list_cached():
                results = await asyncio.to_thread(autoeq.search_file, autoeq.LIST_FILE, query)
        except autoeq.AutoEqError as exp:
            await self.sio.emit('peq_autoeq_message', str(exp), sid)
            return
        except OSError as exp:
            await self.sio.emit('peq_autoeq_message', f'list not readable: {exp.strerror}', sid)
            return
        await self.sio.emit('peq_autoeq_results', {
            'query': query,
            'list_date': autoeq.list_date(),
            'results': [{'path': entry.path, 'model': entry.model, 'source': entry.source, 'rig': entry.rig}
                        for entry in results],
        }, sid)

    @socketio_event
    async def peq_autoeq_search(self, sid: str, data):
        # the search text; the results (or an error) only go to the client that searches
        await self._send_autoeq_results(sid, data if isinstance(data, str) else '', download=False)

    @socketio_event
    async def peq_autoeq_refresh(self, sid: str, data):
        # download the list again, then the results of the search text sent along
        await self._send_autoeq_results(sid, data if isinstance(data, str) else '', download=True)

    @socketio_event
    async def peq_autoeq_import(self, sid: str, data):
        # the path of a result of the list: its ParametricEQ.txt becomes a new profile
        try:
            if self._profiles.is_full:
                raise autoeq.AutoEqError(f'already {MAX_PROFILES} profiles, delete one first')
            if not isinstance(data, str) or not autoeq.list_cached():
                raise autoeq.AutoEqError('not in the list, search again')
            entry = await asyncio.to_thread(autoeq.find_entry_in_file, autoeq.LIST_FILE, data)
            if entry is None:
                raise autoeq.AutoEqError('not in the list, search again')
            text = await autoeq.fetch(entry.parametric_eq_path)
            profile, warnings = autoeq.new_profile(entry.model, entry.source, text, self._profiles.next_id(),
                                                   self._profiles.profiles)
        except autoeq.AutoEqError as exp:
            logging.warning('autoeq import of %r failed: %s', data, exp)
            await self.sio.emit('peq_autoeq_message', str(exp), sid)
            return
        except OSError as exp:
            await self.sio.emit('peq_autoeq_message', f'list not readable: {exp.strerror}', sid)
            return
        await self._add_imported_profile(sid, profile, warnings, entry.path)

    @socketio_event
    async def peq_autoeq_upload(self, sid: str, data):
        # {file_name, text}: a ParametricEQ file (Equalizer APO format) uploaded from a pc
        try:
            if self._profiles.is_full:
                raise autoeq.AutoEqError(f'already {MAX_PROFILES} profiles, delete one first')
            if not isinstance(data, dict) or not isinstance(data.get('file_name'), str) \
                    or not isinstance(data.get('text'), str):
                raise autoeq.AutoEqError('no file')
            if len(data['text']) > autoeq.MAX_UPLOAD_LENGTH:
                raise autoeq.AutoEqError(f'file too large (at most {autoeq.MAX_UPLOAD_LENGTH // 1024} kB)')
            profile, warnings = autoeq.new_profile(autoeq.model_from_file_name(data['file_name']),
                                                   autoeq.UPLOAD_SOURCE, data['text'], self._profiles.next_id(),
                                                   self._profiles.profiles)
        except autoeq.AutoEqError as exp:
            what = data.get('file_name') if isinstance(data, dict) else None
            logging.warning('autoeq upload of %r failed: %s', what, exp)
            await self.sio.emit('peq_autoeq_message', str(exp), sid)
            return
        await self._add_imported_profile(sid, profile, warnings, data['file_name'])

    async def _add_imported_profile(self, sid: str, profile: PeqProfile, warnings: list[str], what: str):
        ''' an imported or uploaded profile: add it, the values changed to fit to the sender '''
        self._profiles.add(profile)
        logging.info('autoeq %s imported as peq profile %s', what, profile.id)
        if warnings:
            logging.warning('autoeq import of %s, values outside the headbox ranges: %s', what, ', '.join(warnings))
            await self.sio.emit('peq_autoeq_message', 'imported, changed to fit: ' + ', '.join(warnings), sid)
        await self.peq_profiles_changed()
        # only the client that imported it offers to name it
        await self.sio.emit('peq_profile_created', profile.id, sid)

    @socketio_event
    async def mute_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'mute_enabled', data)
        self._own_main_change()
        self._config.mute_enabled = value
        await self.config_changed('mute_enabled')
        await self._cdsp.set_mute(self._config.mute_enabled)

    @socketio_event
    async def volume_level(self, sid: str, data: float):
        if (value := parse_level(data, VOLUME_LEVEL_MIN, VOLUME_LEVEL_MAX)) is None:
            return await self._invalid(sid, 'volume_level', data)
        self._own_main_change()
        self._config.volume_level = value
        await self.config_changed('volume_level')
        await self._cdsp.set_volume(CDSPSliders.MAIN, self._config.volume_level)

    @socketio_event
    async def balance_level(self, sid: str, data: float):
        if (value := parse_level(data, *LEVEL_RANGES['balance_level'])) is None:
            return await self._invalid(sid, 'balance_level', data)
        self._config.balance_level = value
        await self.config_changed('balance_level')
        # the balance is a config update, throttle it while the knob is turned
        self.schedule_balance_update()

    @socketio_event
    async def balance_enabled(self, sid: str, data: bool):
        if (value := parse_bool(data)) is None:
            return await self._invalid(sid, 'balance_enabled', data)
        self._config.balance_enabled = value
        await self.config_changed('balance_enabled')
        await self._cdsp.set_balance(self._config.balance_level, self._config.balance_enabled)

    @socketio_event
    async def ui_layout(self, sid: str, data: str):
        ''' the layout of the ui's main page (docs/LAYOUT_TOGGLE_PLAN.md): all clients follow it. No audio '''
        if data not in UI_LAYOUTS:
            return await self._invalid(sid, 'ui_layout', data)
        self._config.ui_layout = data
        await self.config_changed('ui_layout')
