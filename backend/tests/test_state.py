# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The state: loading data/state.yml (defaults, the checks, the old source ids) and data/peq.yml, and the delayed
    store """

import asyncio

import yaml

from peq import DEFAULT_PROFILE_ID
from state import State, StateStore, load_state, MAX_PRESETS

def write(tmp_path, content: str) -> str:
    state_file = tmp_path / 'state.yml'
    state_file.write_text(content, encoding='utf-8')
    return str(state_file)

def test_missing_file_gives_the_defaults(tmp_path):
    config, preset, presets = load_state(str(tmp_path / 'state.yml'))
    assert config.volume_level == -60.0 and preset.mono is False and len(presets) == MAX_PRESETS

def test_values_checked(tmp_path):
    state_file = write(tmp_path, '''
main: {volume_level: "x", mute_enabled: 1, preset_selection: true, balance_level: -80, preset_store: true}
current: {mono: "yes", ms_width: 50, gain_level: -3, room_selection: 1.5}
presets: [{volume_level: -90}, {crossfeed_feedback: "a"}]
''')
    config, preset, presets = load_state(state_file)
    assert (config.volume_level, config.mute_enabled, config.preset_selection) == (-60.0, False, None)
    assert config.balance_level == -12.0 and config.preset_store is False
    assert (preset.mono, preset.ms_width, preset.gain_level, preset.room_selection) == (False, 12.0, -3.0, 0)
    assert presets[1].crossfeed_feedback == 0

def test_ui_layout(tmp_path):
    """ an old state file has none, an unknown layout gets the default """
    assert load_state(write(tmp_path, 'main: {volume_level: -20}'))[0].ui_layout == 'classic'
    assert load_state(write(tmp_path, 'main: {ui_layout: meters}'))[0].ui_layout == 'meters'
    assert load_state(write(tmp_path, 'main: {ui_layout: wide}'))[0].ui_layout == 'classic'
    assert load_state(write(tmp_path, 'main: {ui_layout: 3}'))[0].ui_layout == 'classic'

def test_old_source_ids(tmp_path):
    """ before phase 9 the source was the index of the fixed list moOde, USB """
    assert load_state(write(tmp_path, 'main: {source_selection: 1}'))[0].source_selection == 'usb'
    assert load_state(write(tmp_path, 'main: {source_selection: 0}'))[0].source_selection == 'moode'
    assert load_state(write(tmp_path, 'main: {source_selection: 7}'))[0].source_selection == ''

def test_load_makes_crossfeed_and_room_exclusive_and_writes_the_profiles(tmp_path):
    state_file = write(tmp_path, 'current: {crossfeed_enabled: true, room_enabled: true, peq_profile: gone}')
    state = State.load(state_file, str(tmp_path / 'peq.yml'))
    assert state.preset.room_enabled and not state.preset.crossfeed_enabled
    # an unknown profile: no reference; a missing peq.yml is written with the default profile
    assert state.preset.peq_profile is None
    assert (tmp_path / 'peq.yml').exists() and state.profiles.find(DEFAULT_PROFILE_ID) is not None

def test_preset_dirty_and_values(tmp_path):
    state = State.load(str(tmp_path / 'state.yml'), str(tmp_path / 'peq.yml'))
    assert not state.is_preset_dirty()
    state.config.preset_selection = 0
    assert not state.is_preset_dirty()
    state.preset.mono = True
    assert state.is_preset_dirty()
    assert state.value('mono') is True and state.value('volume_level') == -60.0
    assert isinstance(state.value('peq_bands')[0], dict)
    keys = [key for key, _value in state.value_items()]
    assert keys[0] == 'mono' and 'volume_level' in keys
    assert 'volume_level' not in [key for key, _value in state.value_items(preset_only=True)]

def test_store_after_the_last_change(tmp_path):
    state_file = tmp_path / 'state.yml'
    state = State.load(str(state_file), str(tmp_path / 'peq.yml'))
    store = StateStore(state, str(state_file), delay_s=0.05)

    async def run():
        state.preset.ms_width = 3.0
        store.schedule()
        await asyncio.sleep(0.02)
        state.preset.ms_width = 4.0
        store.schedule()
        await asyncio.sleep(0.02)
        assert not state_file.exists()
        await asyncio.sleep(0.1)

    asyncio.run(run())
    assert yaml.safe_load(state_file.read_text(encoding='utf-8'))['current']['ms_width'] == 4.0

def test_store_pending_at_shutdown(tmp_path):
    state_file = tmp_path / 'state.yml'
    state = State.load(str(state_file), str(tmp_path / 'peq.yml'))
    store = StateStore(state, str(state_file), delay_s=10)

    async def run():
        await store.store_pending()
        assert not state_file.exists()
        state.config.balance_level = 2.0
        store.schedule()
        await store.store_pending()

    asyncio.run(run())
    assert yaml.safe_load(state_file.read_text(encoding='utf-8'))['main']['balance_level'] == 2.0
