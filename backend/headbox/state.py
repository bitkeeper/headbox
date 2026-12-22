# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The state of headbox: the main settings, the current preset, the stored presets and the peq profiles. Loaded
    from data/state.yml and data/peq.yml when the app starts (State.load), written by StateStore: STORE_DELAY_S after
    the last change, atomically, so a knob turn results in one write and a power loss never leaves half a file.
"""

from dataclasses import dataclass, fields, asdict
from os import path
from typing import Any
import asyncio
import logging

from yaml import dump, safe_load, YAMLError

from configuration import HeadBoxConfig, HeadBoxPreset, UI_LAYOUTS, sanitize_values
from files import write_file_atomic
from peq import PeqProfileStore, sanitize_preset_peq, sanitize_profile_ref, PROFILES_FILE
from settings import STATE_DIR

STATE_FILE = path.join(STATE_DIR, 'state.yml')

MAX_PRESETS = 6

# source_selection before phase 9 (docs/USB_OTG_PLAN.md): the index of the fixed list
OLD_SOURCE_IDS = {0: 'moode', 1: 'usb'}

# delay between the last change and storing the state
STORE_DELAY_S = 2.0

# the keys of the preset settings, the other state keys are main settings
PRESET_KEYS = frozenset(item.name for item in fields(HeadBoxPreset))

def _from_dict(cls, data):
    """ create dataclass from dict, unknown keys are ignored and missing ones get the default """
    if not isinstance(data, dict):
        return cls()
    names = {field.name for field in fields(cls)}
    try:
        return cls(**{key: value for key, value in data.items() if key in names})
    except TypeError as exp:
        logging.warning('invalid %s in state file, using defaults: %s', cls.__name__, exp)
        return cls()

def load_state(state_file: str) -> tuple[HeadBoxConfig, HeadBoxPreset, list[HeadBoxPreset]]:
    """ load stored headbox state, when missing or invalid the defaults are used """
    state = {}
    try:
        with open(state_file, encoding='utf-8') as handle:
            state = safe_load(handle) or {}
    except FileNotFoundError:
        logging.info('no state file "%s", using defaults', state_file)
    except (OSError, YAMLError) as exp:
        logging.warning('state file "%s" not readable, using defaults: %s', state_file, exp)

    if not isinstance(state, dict):
        logging.warning('state file "%s" content not valid, using defaults', state_file)
        state = {}

    config = _from_dict(HeadBoxConfig, state.get('main'))
    # store and delete mode are only a ui action, never restore them
    config.preset_store = False
    config.peq_profile_store = False
    config.peq_profile_delete = False
    config.peq_mode_confirm = False
    if (isinstance(config.preset_selection, bool) or not isinstance(config.preset_selection, int)
            or not 0 <= config.preset_selection < MAX_PRESETS):
        config.preset_selection = None
    # the source by id since phase 9; a number from before is the index of the fixed list moOde, USB
    if isinstance(config.source_selection, int) and not isinstance(config.source_selection, bool):
        config.source_selection = OLD_SOURCE_IDS.get(config.source_selection, '')
    elif not isinstance(config.source_selection, str):
        config.source_selection = ''
    # after the source_selection of before phase 9 is converted
    sanitize_values(config, 'the main settings')
    if config.ui_layout not in UI_LAYOUTS:
        logging.warning('invalid ui_layout %r in the main settings, using the default %r', config.ui_layout, UI_LAYOUTS[0])
        config.ui_layout = UI_LAYOUTS[0]

    current = _from_dict(HeadBoxPreset, state.get('current'))

    stored_presets = state.get('presets')
    if not isinstance(stored_presets, list):
        stored_presets = []
    presets = [_from_dict(HeadBoxPreset, stored_presets[idx] if idx < len(stored_presets) else None)
               for idx in range(0, MAX_PRESETS)]

    # the peq bands are stored as dicts, presets stored before the eq editor have none
    for preset, what in [(current, 'the current preset'),
                         *((preset, f'preset {idx + 1}') for idx, preset in enumerate(presets))]:
        sanitize_values(preset, what)
        sanitize_preset_peq(preset, what)

    return config, current, presets

def make_exclusive(preset: HeadBoxPreset):
    """ crossfeed and room are mutually exclusive: both simulate the sound reaching the other ear,
        together they double it. When both are on (stored before this rule), the room stays on
    """
    if preset.crossfeed_enabled and preset.room_enabled:
        preset.crossfeed_enabled = False

@dataclass
class State:
    """ everything headbox stores: the main settings (config), the current preset settings (preset), the stored
        presets and the peq profiles the presets refer to by id """
    config: HeadBoxConfig
    preset: HeadBoxPreset
    presets: list[HeadBoxPreset]
    profiles: PeqProfileStore

    @classmethod
    def load(cls, state_file: str = STATE_FILE, profiles_file: str = PROFILES_FILE) -> 'State':
        config, preset, presets = load_state(state_file)
        for item in [preset, *presets]:
            make_exclusive(item)
        profiles = PeqProfileStore.load(profiles_file)
        for idx, item in enumerate([preset, *presets]):
            sanitize_profile_ref(item, profiles.profiles, f'preset {idx}' if idx else 'the current preset')
        return cls(config, preset, presets, profiles)

    def is_preset_dirty(self) -> bool:
        """ True when the current settings differ from the selected preset """
        selection = self.config.preset_selection
        return selection is not None and self.preset != self.presets[selection]

    def value(self, key: str) -> Any:
        """ the value of a state key as it is sent to the ui (the peq bands as dicts) """
        if key in PRESET_KEYS:
            return asdict(self.preset)[key]
        return getattr(self.config, key)

    def value_items(self, preset_only: bool = False) -> list[tuple[str, Any]]:
        """ the state keys with their values as they are sent to the ui: the preset, then the main settings """
        items = list(asdict(self.preset).items())
        if not preset_only:
            items += list(asdict(self.config).items())
        return items

    def content(self) -> str:
        """ the content of data/state.yml """
        return dump({
            'main': asdict(self.config),
            'current': asdict(self.preset),
            'presets': [asdict(preset) for preset in self.presets],
        })

class StateStore:
    """ writes the state to data/state.yml: STORE_DELAY_S after the last change (schedule), or now """

    def __init__(self, state: State, state_file: str = STATE_FILE, delay_s: float = STORE_DELAY_S):
        self._state = state
        self._state_file = state_file
        self._delay_s = delay_s
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    def schedule(self):
        """ store the state delay_s after the last change, so a slider move results in one write """
        if self._task is not None:
            self._task.cancel()
        self._task = asyncio.create_task(self._delayed())

    async def _delayed(self):
        await asyncio.sleep(self._delay_s)
        # from here on the write can't be cancelled by a new change
        self._task = None
        try:
            await self.store()
        except Exception as exp:
            logging.exception('state not stored: %s', exp)

    async def store_pending(self):
        """ at shutdown: store the state now when a delayed store is still waiting """
        if self._task is not None:
            await self.store_now()

    async def store_now(self):
        """ store the state directly, a pending delayed store is no longer needed """
        if self._task is not None:
            self._task.cancel()
            self._task = None
        await self.store()

    async def store(self):
        async with self._lock:
            content = self._state.content()
            try:
                await asyncio.to_thread(write_file_atomic, self._state_file, content)
            except OSError as exp:
                logging.error('couldn\'t store state to "%s": %s', self._state_file, exp)
