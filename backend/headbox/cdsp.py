# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

from typing import Callable
import time
from enum import IntEnum, StrEnum
import logging
from threading import RLock
from camilladsp import CamillaClient, CamillaError

import yaml
from anyio import to_thread
from functools import lru_cache

from jsonpath_ng.ext import parse as parse_jsonpath
from bs2b import Bs2bConfig, calc_filters, feedback_level, headroom_db
from configuration import HeadBoxConfig, HeadBoxPreset
from selections import Room, CrossfeedMode
from peq import PeqBand

@lru_cache(maxsize=None)
def parse(path: str):
    """ a jsonpath expression, parsed once: parsing takes ~20 ms on the Pi and an apply uses 63 of them (1.3 s,
        docs/USB_OTG_PLAN.md phase 12); the paths are a fixed set. The expressions hold no data: find and update
        take the config as an argument """
    return parse_jsonpath(path)

class CDSPSliders(IntEnum):
    MAIN = 0
    GAIN = 1
    MS = 2
    # Aux3 is free: the crossfeed feedback is part of the crossfeed filters (feedback_level)
    CROSSFEED_HEADROOM = 4

def _set_values(config: dict, values: list[tuple[str, object]], what: str):
    """ set the values at the jsonpath expressions in the config; a path the config misses is logged """
    for path, value in values:
        query = parse(path)
        if not query.find(config):
            logging.warning('cdsp config misses "%s", %s not correct', path, what)
        query.update(config, value)

class CDSPPipeline(StrEnum):
    MONO = "mono"
    GAIN = "pregain"
    MS = "ms"
    INVERT_PHASE = "invert_phase"
    CROSSFEED = "crossfeed"
    # not used yet: the target view only keeps its state, there are no target filters in headbox.yml
    TARGET = "target"
    ROOM = "room"
    BALANCE = "balance"
    PEQ = "peq"

# the pipeline steps of the room, by description
ROOM_STEPS = ('brr_in', 'brr_room', 'brr_out')

class CDSPStatus(StrEnum):
    OFFLINE = "offline"
    """ no connection to cdsp """
    INACTIVE = "inactive"
    """ connected, but another config than the headbox one is active """
    ACTIVE = "active"
    """ connected and the headbox config is active """

class CamillaDSPController:
    """ Controls the headbox config in CamillaDSP: the connection and status, the apply of the complete state, the
        faders and the pipeline steps and filters of the features. Only changes CamillaDSP while the headbox
        config is active
    """

    def __init__(self, host: str = '127.0.0.1', port: int = 1234,
                 config_title: str = 'Headbox', rooms: list[Room] | None = None,
                 crossfeed_modes: list[CrossfeedMode] | None = None,
                 repair_room_files: Callable[[], bool] | None = None):
        self._cdsp: CamillaClient = CamillaClient(host, port)
        # title of the cdsp config the headbox controls, other configs are left alone
        self._config_title = config_title
        # binaural room responses selectable with the room view (rooms.yml)
        self._rooms: list[Room] = rooms or []
        # crossfeed modes selectable with the crossfeed view (crossfeed.yml)
        self._crossfeed_modes: list[CrossfeedMode] = crossfeed_modes or []
        self._status = CDSPStatus.OFFLINE
        self._current_config: dict | None = None
        # the room as the user switched it: a rejected update bypasses the room in the config, the next room
        # selection switches it back to this
        self._room_enabled = False
        # repairs the access to the room files (roomfiles.repair_rooms_dir), True when it changed something;
        # None when the room files aren't on this computer
        self._repair_room_files = repair_room_files
        # cdsp calls run in worker threads, prevent parallel changes of the config
        self._lock = RLock()
        self._connect_failed_logged = False
        # the time of the config updates since the last apply_state started (the timing in its log line)
        self._update_s = 0.0

    @classmethod
    def with_client(cls, client, active: bool = True, **kwargs) -> 'CamillaDSPController':
        """ a controller on another client than CamillaDSP's websocket (an offline one, a fake in the tests), the
            headbox config active or not """
        controller = cls(**kwargs)
        controller._cdsp = client
        controller._status = CDSPStatus.ACTIVE if active else CDSPStatus.INACTIVE
        return controller

    @property
    def status(self) -> CDSPStatus:
        return self._status

    def _is_active(self) -> bool:
        """ only change cdsp when the headbox config is active """
        return self._status == CDSPStatus.ACTIVE and self._cdsp.is_connected()

    def _read_config_title(self) -> tuple[str | None, bool]:
        """ (re)connect to cdsp when needed and read the title of the active config
            Only this one connects, the setters skip when not active
            :return: title of the active config (None when offline or none) and True when a new connection is made
        """
        if self._cdsp.is_connected():
            try:
                # also detects a lost connection, which is only noticed on a call
                return self._active_config_title(), False
            except (IOError, CamillaError) as exp:
                logging.warning('lost connection to cdsp: %s', exp)

        try:
            self._cdsp.connect()
            title = self._active_config_title()
        except Exception as exp:
            if not self._connect_failed_logged:
                logging.warning('couldn\'t connect to cdsp, keep retrying: %s', exp)
                self._connect_failed_logged = True
            return None, False

        logging.info('connected to cdsp version %s', '.'.join(self._cdsp.cdsp_version or ()))
        self._connect_failed_logged = False
        return title, True

    def _active_config_title(self) -> str | None:
        # the title, not the file path: moOde always runs cdsp from working_config.yml
        return self._cdsp.config.title()

    def _check_status(self) -> tuple[CDSPStatus, bool]:
        """ check the connection and if the headbox config is active
            :return: status and True when the headbox config just became active, so the complete state must be applied
        """
        with self._lock:
            previous = self._status
            title, reconnected = self._read_config_title()
            if not self._cdsp.is_connected():
                status = CDSPStatus.OFFLINE
            elif title == self._config_title:
                status = CDSPStatus.ACTIVE
            else:
                status = CDSPStatus.INACTIVE

            became_active = status == CDSPStatus.ACTIVE and (previous != CDSPStatus.ACTIVE or reconnected)
            if status != previous:
                logging.info('cdsp status %s, active config title "%s"', status, title)
            if became_active or status != CDSPStatus.ACTIVE:
                # cdsp may have restarted or switched config, read the active one again when needed
                self._current_config = None
            self._status = status
            return status, became_active

    async def check_status(self) -> tuple[CDSPStatus, bool]:
        return await to_thread.run_sync(self._check_status)

    def _apply_preset(self, preset: HeadBoxPreset) -> bool:
        """ apply all preset settings, the config is updated once
            :return: False when not applied, because the headbox config isn't active
        """
        with self._lock:
            if not self._is_active() or self.get_config() is None:
                logging.info('headbox config not active in cdsp: preset not applied')
                return False
            self._set_pipeline_status(CDSPPipeline.MONO, preset.mono, activate=False)
            self._set_pipeline_status(CDSPPipeline.GAIN, preset.gain_enabled, activate=False)
            self._set_pipeline_status(CDSPPipeline.INVERT_PHASE, preset.phase_invert, activate=False)
            self._set_pipeline_status(CDSPPipeline.MS, preset.ms_enabled, activate=False)
            self._set_pipeline_status(CDSPPipeline.CROSSFEED, preset.crossfeed_enabled, activate=False)
            self._set_crossfeed_filters(preset.crossfeed_selection, preset.crossfeed_feedback, activate=False)
            self._set_room_selection(preset.room_selection, activate=False)
            self._set_pipeline_status(CDSPPipeline.ROOM, preset.room_enabled, activate=False)
            self._set_pipeline_status(CDSPPipeline.PEQ, preset.peq_enabled, activate=False)
            self._set_peq(preset.peq_bands, preset.peq_gain, activate=False)
            self.update_config()

            self._set_volume(CDSPSliders.GAIN, preset.gain_level)
            self._set_volume(CDSPSliders.MS, preset.ms_width)
            self._set_crossfeed_headroom(preset.crossfeed_selection, preset.crossfeed_feedback)
            return True

    async def apply_preset(self, preset: HeadBoxPreset):
        await to_thread.run_sync(self._apply_preset, preset)

    def _apply_state(self, config: HeadBoxConfig, preset: HeadBoxPreset, main_fader: bool = True):
        """ apply the complete headbox state: the preset, the main volume, mute and balance. Logs how long it took
            and its parts: reading the active config (GetConfig) and sending it (SetConfig, with a retry without
            the room at a rate without room files). main_fader False: the main volume and mute stay as CamillaDSP
            has them (the moOde source: from moOde's statefile, docs/USB_OTG_PLAN.md phase 13) """
        with self._lock:
            start = time.monotonic()
            self._update_s = 0.0
            # only changes the config, applied together with the preset; reads the active config first
            self._set_balance(config.balance_level, config.balance_enabled, activate=False)
            read_s = time.monotonic() - start
            if self._apply_preset(preset):
                if main_fader:
                    self._set_volume(CDSPSliders.MAIN, config.volume_level)
                    self._set_mute(config.mute_enabled)
                logging.info('headbox state applied to cdsp in %.2f s (GetConfig %.2f s, SetConfig %.2f s)',
                             time.monotonic() - start, read_s, self._update_s)

    async def apply_state(self, config: HeadBoxConfig, preset: HeadBoxPreset, main_fader: bool = True):
        await to_thread.run_sync(self._apply_state, config, preset, main_fader)

    def _read_main_fader(self) -> tuple[float, bool] | None:
        """ the main fader's volume (its target, not the value during a ramp) and mute as CamillaDSP has them now,
            None when the headbox config isn't active or they can't be read (phase 13) """
        with self._lock:
            if not self._is_active():
                return None
            try:
                return float(self._cdsp.volume.volume(CDSPSliders.MAIN)), bool(self._cdsp.volume.mute(CDSPSliders.MAIN))
            except (IOError, CamillaError, TypeError, ValueError) as exp:
                logging.info('cdsp main fader not read: %s', exp)
                return None

    async def read_main_fader(self) -> tuple[float, bool] | None:
        return await to_thread.run_sync(self._read_main_fader)

    def get_config(self):
        if self._current_config is None and self._is_active():
            try:
                self._current_config = self._cdsp.config.active()
            except (IOError, CamillaError) as exp:
                logging.info('error no cdsp: no config: %s', exp)

        return self._current_config

    def update_config(self):
        with self._lock:
            started = time.monotonic()
            try:
                self._update_config()
            finally:
                self._update_s += time.monotonic() - started

    def _update_config(self):
        with self._lock:
            if not self._is_active():
                logging.info('headbox config not active in cdsp: no config update')
                return
            config = self.get_config()
            if config is not None:
                try:
                    self._cdsp.config.set_active(config)
                except CamillaError as exp:
                    if not self._room_active(config):
                        logging.info('error cdsp config update: %s', exp)
                        return
                    if self._room_files_repaired(exp):
                        try:
                            self._cdsp.config.set_active(config)
                            logging.info('room files repaired, room loaded')
                            return
                        except CamillaError as retry_exp:
                            exp = retry_exp
                        except IOError as retry_exp:
                            logging.info('error cdsp config update: %s', retry_exp)
                            return
                    # a room file is missing, mostly at a rate without files: CamillaDSP rejects the whole update,
                    # without the room the rest of the state still applies (BRIR_PLAN.md phase 4)
                    logging.warning('room off: CamillaDSP rejected the room files (%s): %s',
                                    'no read access' if 'permission denied' in str(exp).lower()
                                    else 'a rate without files? HEADBOX_ROOM_RATES', exp)
                    for step in ROOM_STEPS:
                        self._set_pipeline_status_locked(step, False, activate=False)
                    try:
                        self._cdsp.config.set_active(config)
                    except (IOError, CamillaError) as retry_exp:
                        logging.info('error cdsp config update without the room: %s', retry_exp)
                except IOError as exp:
                    logging.info('error cdsp config update: %s', exp)
            else:
                logging.info('error no cdsp: no config update')

    def _room_files_repaired(self, exp: CamillaError) -> bool:
        """ CamillaDSP can't read a room file: repair the access (moOde's chmod 666 on coeffs/*),
            :return: True when something was repaired, so the update is worth sending again
        """
        if self._repair_room_files is None or 'permission denied' not in str(exp).lower():
            return False
        return self._repair_room_files()

    @staticmethod
    def _room_active(config: dict) -> bool:
        """ True when a room step of the config is not bypassed """
        return any(step.get('description') in ROOM_STEPS and not step.get('bypassed', False)
                   for step in config.get('pipeline') or [])

    def _set_volume(self, slider: int, value: float):
        with self._lock:
            if not self._is_active():
                logging.info('headbox config not active in cdsp: volume not set')
                return
            try:
                self._cdsp.volume.set_volume(slider, value)
            except (IOError, CamillaError) as exp:
                logging.info('error cdsp volume: %s', exp)

    async def set_volume(self, slider: int, value: float):
        await to_thread.run_sync(self._set_volume, slider, value)

    def _set_mute(self, mute: bool):
        with self._lock:
            if not self._is_active():
                logging.info('headbox config not active in cdsp: mute not set')
                return
            try:
                self._cdsp.volume.set_main_mute(mute)
            except (IOError, CamillaError) as exp:
                logging.info('error cdsp mute: %s', exp)

    async def set_mute(self, mute: bool):
        await to_thread.run_sync(self._set_mute, mute)

    def _set_pipeline_status(self, name: str, enabled: bool, activate: bool = True):
        with self._lock:
            self._set_pipeline_status_locked(name, enabled, activate)

    def _set_pipeline_status_locked(self, name: str, enabled: bool, activate: bool = True):
        """ _locked: the caller holds self._lock """
        if name == CDSPPipeline.MS:
            self._set_pipeline_status_locked('ms_in', enabled, activate=False)
            self._set_pipeline_status_locked('ms_depth', enabled, activate=False)
            self._set_pipeline_status_locked('ms_out', enabled, activate)
        elif name == CDSPPipeline.CROSSFEED:
            self._set_pipeline_status_locked('xf_in', enabled, activate=False)
            self._set_pipeline_status_locked('xf_cross', enabled, activate=False)
            self._set_pipeline_status_locked('xf_cross_gain', enabled, activate=False)
            self._set_pipeline_status_locked('xf_direct', enabled, activate=False)
            self._set_pipeline_status_locked('xf_out', enabled, activate=False)
            self._set_pipeline_status_locked('xf_headroom', enabled, activate)
        elif name == CDSPPipeline.ROOM:
            # binaural room response (BRIR_PLAN.md), the room gain is in the BRR_IN mixer
            self._room_enabled = enabled
            self._set_pipeline_status_locked('brr_in', enabled, activate=False)
            self._set_pipeline_status_locked('brr_room', enabled, activate=False)
            self._set_pipeline_status_locked('brr_out', enabled, activate)
        else:
            query = parse(f"pipeline[? description == {name} ].bypassed")
            config = self.get_config()
            if config is not None:
                if not query.find(config):
                    logging.warning('cdsp config has no pipeline step "%s", not switched', name)
                query.update(config, not enabled)
                if activate:
                    self.update_config()
            else:
                logging.info('error no cdsp')

    async def set_pipeline_status(self, name: str, enabled: bool):
        await to_thread.run_sync(self._set_pipeline_status, name, enabled)

    def _set_pipeline_statuses(self, statuses: list[tuple[str, bool]]):
        """ switch several sections with one config update """
        with self._lock:
            for name, enabled in statuses:
                self._set_pipeline_status(name, enabled, activate=False)
            self.update_config()

    async def set_pipeline_statuses(self, statuses: list[tuple[str, bool]]):
        await to_thread.run_sync(self._set_pipeline_statuses, statuses)

    def _crossfeed_filters(self, selection: int, feedback: float) -> Bs2bConfig | None:
        """ bs2b filter settings of the selected mode (crossfeed.yml) with the feedback knob, which changes the
            level of the mode: the cross gain and the lowshelf of the direct path change together, as in bs2b
            A selection beyond the modes falls back to the first mode
        """
        if not self._crossfeed_modes:
            return None
        modes = self._crossfeed_modes
        mode = modes[selection] if 0 <= selection < len(modes) else modes[0]
        return calc_filters(mode.freq, feedback_level(mode.level, feedback))

    def _set_crossfeed_filters(self, selection: int, feedback: float, activate: bool = True):
        with self._lock:
            bs2b_cfg = self._crossfeed_filters(selection, feedback)
            if bs2b_cfg is None:
                logging.warning('no crossfeed modes (crossfeed.yml), crossfeed not set')
                return
            config = self.get_config()
            if config is not None:
                _set_values(config, [('filters.XF_Cross.parameters.freq', bs2b_cfg.fc_low),
                                     ('filters.XF_Cross_gain.parameters.gain', bs2b_cfg.gain_low),
                                     ('filters.XF_Direct.parameters.freq', bs2b_cfg.fc_high),
                                     ('filters.XF_Direct.parameters.gain', bs2b_cfg.gain_high)], 'crossfeed')
                if activate:
                    self.update_config()

    def _set_crossfeed_headroom(self, selection: int, feedback: float):
        """ the headroom fader prevents clipping of the crossfeed output """
        with self._lock:
            bs2b_cfg = self._crossfeed_filters(selection, feedback)
            if bs2b_cfg is not None:
                self._set_volume(CDSPSliders.CROSSFEED_HEADROOM, headroom_db(bs2b_cfg))

    def _set_crossfeed(self, selection: int, feedback: float):
        """ the filters of the mode and the feedback, then the headroom they need """
        with self._lock:
            self._set_crossfeed_filters(selection, feedback)
            self._set_crossfeed_headroom(selection, feedback)

    async def set_crossfeed(self, selection: int, feedback: float):
        await to_thread.run_sync(self._set_crossfeed, selection, feedback)

    def _set_balance(self, level: float, enabled: bool, activate: bool = True):
        """ symmetric balance: negative levels make left louder, e.g. -6 dB is left +3 dB, right -3 dB """
        with self._lock:
            config = self.get_config()
            if config is None:
                logging.info('headbox config not active in cdsp: balance not set')
                return
            _set_values(config, [('filters.BAL_L.parameters.gain', -level / 2),
                                 ('filters.BAL_R.parameters.gain', level / 2)], 'balance')
            self._set_pipeline_status(CDSPPipeline.BALANCE, enabled, activate=False)
            if activate:
                self.update_config()

    def _set_room_selection(self, selection: int, activate: bool = True):
        """ set the files and the gain of the selected room (rooms.yml), also when the room is off:
            bypassed convolutions aren't loaded and a bypassed mixer doesn't change the signal
            A selection beyond the rooms falls back to the first room.
            The room is switched as the user set it: on again after an update without the room was rejected
        """
        if not self._rooms:
            logging.warning('no rooms (rooms.yml), room not set')
            return
        room = self._rooms[selection] if 0 <= selection < len(self._rooms) else self._rooms[0]
        with self._lock:
            config = self.get_config()
            if config is None:
                logging.info('headbox config not active in cdsp: room not set')
                return
            _set_values(config, [('filters.BRR_L_in_L_ear.parameters.filename', room.left_file),
                                 ('filters.BRR_L_in_R_ear.parameters.filename', room.left_file),
                                 ('filters.BRR_R_in_L_ear.parameters.filename', room.right_file),
                                 ('filters.BRR_R_in_R_ear.parameters.filename', room.right_file),
                                 ('mixers.BRR_IN.mapping[*].sources[*].gain', room.gain)], 'room')
            self._set_pipeline_status_locked(CDSPPipeline.ROOM, self._room_enabled, activate=False)
            if activate:
                self.update_config()

    async def set_room_selection(self, selection: int):
        await to_thread.run_sync(self._set_room_selection, selection)

    def _set_peq(self, bands: list[PeqBand], gain: float, activate: bool = True):
        """ set the band values (PEQ_1 .. PEQ_10) and the preamp (PEQ_Gain) of the parametric EQ
            A disabled band gets 0 dB gain (flat), so the pipeline stays the same
        """
        with self._lock:
            config = self.get_config()
            if config is None:
                logging.info('headbox config not active in cdsp: peq not set')
                return
            values: list[tuple[str, float]] = [('filters.PEQ_Gain.parameters.gain', gain)]
            for idx, band in enumerate(bands):
                name = f'filters.PEQ_{idx + 1}.parameters'
                values += [(f'{name}.freq', band.freq), (f'{name}.q', band.q),
                           (f'{name}.gain', band.gain if band.enabled else 0.0)]
            _set_values(config, values, 'peq')
            if activate:
                self.update_config()

    async def set_peq(self, bands: list[PeqBand], gain: float):
        await to_thread.run_sync(self._set_peq, bands, gain)

    async def set_balance(self, level: float, enabled: bool):
        await to_thread.run_sync(self._set_balance, level, enabled)


class _OfflineVolume:
    def set_volume(self, _fader, _value):
        pass

    def set_main_mute(self, _mute):
        pass

class _OfflineConfig:
    def __init__(self, config: dict):
        self._config = config

    def active(self) -> dict:
        return self._config

    def set_active(self, _config: dict):
        pass

class _OfflineClient:
    """ a CamillaDSP that isn't there: the config from a file, nothing sent """
    def __init__(self, config: dict):
        self.volume = _OfflineVolume()
        self.config = _OfflineConfig(config)

    def is_connected(self) -> bool:
        return True

def warm_parse_cache(config_file: str, rooms: list[Room], crossfeed_modes: list[CrossfeedMode]) -> int:
    """ parse the jsonpath expressions of an apply once, in the background after the start, so the first apply
        isn't slow (~1.2 s on the Pi, docs/USB_OTG_PLAN.md phase 12): the same config changes as an apply, on the
        config file, without CamillaDSP. The cache (parse) is shared, the real apply finds them parsed
        :return: the number of cached expressions
    """
    with open(config_file, encoding='utf-8') as handle:
        config = yaml.safe_load(handle)
    updater = CamillaDSPController.with_client(_OfflineClient(config), rooms=rooms, crossfeed_modes=crossfeed_modes)
    updater._set_balance(0.0, False, activate=False)
    updater._apply_preset(HeadBoxPreset())
    return parse.cache_info().currsize
