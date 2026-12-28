# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The socket.io handlers with a fake socket.io server, a fake CamillaDSP and the state in a temporary folder:
    the checks of the values, the echo to the clients, presets, crossfeed and room, peq profiles and the main fader
    that follows CamillaDSP. No CamillaDSP, no network.
"""

import asyncio

import pytest

from cdsp import CDSPPipeline, CDSPSliders, CDSPStatus
from eventhandlers import SioEventHandler, BACKEND_ID, TARGET_COUNT
from installation import Installation
from peq import geq_bands, is_geq
from selections import load_crossfeed_modes, load_rooms
from sourcemanager import SourceManager
from sources import SourceConfig, STDIN
from state import State, StateStore

MOODE = SourceConfig('moode', 'moOde', STDIN, mpd='stop')

class FakeSio:
    def __init__(self):
        self.sent: list[tuple[str, object, str | None]] = []
        self.events: dict = {}

    def on(self, name):
        def register(func):
            self.events[name] = func
            return func
        return register

    async def emit(self, key, value, to=None):
        self.sent.append((key, value, to))

    def last(self, key):
        return next(((value, to) for sent_key, value, to in reversed(self.sent) if sent_key == key), None)

class FakeCdsp:
    """ records the calls; read_main_fader answers `fader` """
    def __init__(self):
        self.calls: list[tuple] = []
        self.status = CDSPStatus.OFFLINE
        self.fader: tuple[float, bool] | None = None

    async def read_main_fader(self):
        return self.fader

    def __getattr__(self, name):
        async def record(*args, **kwargs):
            self.calls.append((name, *args))
        return record

class FakeSwitcher:
    def forget_pitch(self, _source_id):
        pass

@pytest.fixture
def handler(tmp_path):
    state = State.load(str(tmp_path / 'state.yml'), str(tmp_path / 'peq.yml'))
    store = StateStore(state, str(tmp_path / 'state.yml'), delay_s=0.01)
    installation = Installation(load_rooms(), load_crossfeed_modes(), 'off', [44100], [MOODE])
    sio = FakeSio()
    manager = SourceManager([MOODE], FakeSwitcher(), '127.0.0.1', emit=sio.emit, on_back_home=lambda _id: None,
                            mpd_resume_file=str(tmp_path / 'mpd_resume'),
                            manages_local_units=lambda _host: False,
                            available_sources=lambda configured, _host: list(configured),
                            absent_reason=lambda _source: None,
                            source_status=lambda configured: {source.id: True for source in configured})
    return SioEventHandler(sio, state, store, installation, FakeCdsp(), manager)

def run(coro):
    """ runs the event and lets the delayed tasks (store, throttles) finish """
    async def main():
        result = await coro
        await asyncio.sleep(0.15)
        return result
    return asyncio.run(main())

def test_events_registered_by_name(handler):
    assert {'connect', 'mono', 'volume_level', 'preset_selection', 'peq_profile'} <= set(handler.sio.events)
    assert 'send_state' not in handler.sio.events

def test_connect_sends_the_backend_id_first_and_the_state(handler):
    run(handler.connect('SID', {}))
    assert handler.sio.sent[0] == ('backend_id', BACKEND_ID, 'SID')
    keys = [key for key, _value, to in handler.sio.sent if to == 'SID']
    assert {'mono', 'volume_level', 'source_selection', 'peq_profiles', 'room_labels', 'version'} <= set(keys)

def test_connect_sends_meter_fps_before_the_cdsp_location(handler):
    handler._installation.meter_fps = 0
    run(handler.connect('SID', {}))
    keys = [key for key, _value, _to in handler.sio.sent]
    assert handler.sio.last('meter_fps') == (0, 'SID')
    assert keys.index('meter_fps') < keys.index('cdsp_location')

def test_switch_echoed_to_all_and_applied(handler):
    run(handler.mono('SID', True))
    assert handler.sio.last('mono') == (True, None)
    assert ('set_pipeline_status', CDSPPipeline.MONO, True) in handler._cdsp.calls

@pytest.mark.parametrize('event, data', [('mono', 1), ('mute_enabled', 'on'), ('volume_level', 'x'),
                                         ('balance_level', [1]), ('preset_selection', 6),
                                         ('preset_selection', None), ('peq_bands', [1]), ('peq_gain', 'x'),
                                         ('ui_layout', 'wide'), ('ui_layout', 1),
                                         ('peq_mode', 'wide'), ('peq_mode', ['geq'])])
def test_invalid_value_ignored_and_sent_back_to_the_sender(handler, event, data):
    before = handler._state.value(event)
    run(getattr(handler, event)('SID', data))
    assert handler.sio.last(event) == (before, 'SID')
    assert handler._state.value(event) == before
    assert not handler._cdsp.calls

def test_levels_clamped(handler):
    run(handler.volume_level('SID', 30))
    assert handler.sio.last('volume_level') == (0.0, None)
    assert ('set_volume', CDSPSliders.MAIN, 0.0) in handler._cdsp.calls
    run(handler.ms_width('SID', -99))
    assert handler._state.preset.ms_width == -12.0

def test_ui_layout_echoed_stored_and_no_audio(handler, tmp_path):
    run(handler.ui_layout('SID', 'meters'))
    assert handler.sio.last('ui_layout') == ('meters', None)
    assert 'ui_layout: meters' in (tmp_path / 'state.yml').read_text(encoding='utf-8')
    assert not handler._cdsp.calls

def test_change_is_stored(handler, tmp_path):
    run(handler.ms_width('SID', 3.5))
    assert 'ms_width: 3.5' in (tmp_path / 'state.yml').read_text(encoding='utf-8')

def test_preset_store_and_load_keep_their_own_bands(handler):
    state = handler._state
    run(handler.preset_store('SID', True))
    run(handler.preset_selection('SID', 2))
    assert state.presets[2] == state.preset and state.presets[2].peq_bands is not state.preset.peq_bands
    assert handler.sio.last('preset_dirty') is None
    run(handler.mono('SID', True))
    assert handler.sio.last('preset_dirty') == (True, None)
    run(handler.preset_selection('SID', 2))
    assert state.preset.mono is False and state.preset.peq_bands is not state.presets[2].peq_bands
    assert handler.sio.last('preset_dirty') == (False, None)
    assert handler._cdsp.calls[-1][0] == 'apply_preset'

def test_crossfeed_and_room_exclusive(handler):
    run(handler.room_enabled('SID', True))
    run(handler.crossfeed_enabled('SID', True))
    assert handler._state.preset.crossfeed_enabled and not handler._state.preset.room_enabled
    assert handler.sio.last('room_enabled') == (False, None)
    assert handler._cdsp.calls[-1] == ('set_pipeline_statuses', [(CDSPPipeline.CROSSFEED, True),
                                                                 (CDSPPipeline.ROOM, False)])

def test_crossfeed_feedback_throttled(handler):
    """ the feedback is a config update: the knob's events give one update with the latest value """
    async def turn():
        for value in (1.0, 2.0, 3.0):
            await handler.crossfeed_feedback('SID', value)
    run(turn())
    assert [call for call in handler._cdsp.calls if call[0] == 'set_crossfeed'] == [('set_crossfeed', 0, 3.0)]

def test_crossfeed_selection_sends_feedback(handler):
    handler._state.preset.crossfeed_feedback = -2.0
    run(handler.crossfeed_selection('SID', None))
    assert handler._cdsp.calls[-1] == ('set_crossfeed', 1, -2.0)

def test_selections_cycle(handler):
    rooms = len(handler._installation.rooms)
    for _ in range(rooms):
        run(handler.room_selection('SID', None))
    assert handler._state.preset.room_selection == 0
    for _ in range(TARGET_COUNT + 1):
        run(handler.target_selection('SID', None))
    assert handler._state.preset.target_selection == 1

def test_peq_profile_store_new_rename_delete(handler, tmp_path):
    profiles = handler._state.profiles
    run(handler.peq_profile_store('SID', True))
    run(handler.peq_profile('SID', 'new'))
    created, to = handler.sio.last('peq_profile_created')
    assert to == 'SID' and handler._state.preset.peq_profile == created
    run(handler.peq_profile_rename('SID', {'id': created, 'name': '  Mine  '}))
    assert profiles.find(created).name == 'Mine'
    assert 'Mine' in (tmp_path / 'peq.yml').read_text(encoding='utf-8')
    run(handler.peq_profile_delete('SID', True))
    run(handler.peq_profile('SID', created))
    assert profiles.find(created) is None and handler._state.preset.peq_profile is None
    assert handler.sio.last('peq_profile_delete') == (False, None)

def test_peq_profile_load(handler):
    run(handler.peq_bands('SID', [{'freq': 1000, 'q': 1, 'gain': 3}] * 10))
    profile = handler._state.profiles.profiles[0]
    run(handler.peq_profile('SID', profile.id))
    assert handler._state.preset.peq_bands == profile.bands
    assert handler._cdsp.calls[-1][0] == 'set_peq'

def test_main_fader_follows_cdsp(handler):
    handler._cdsp.fader = (-23.456, True)

    async def follow():
        await handler.follow_main_fader()
    run(follow())
    assert handler._state.config.volume_level == -23.46 and handler._state.config.mute_enabled is True
    assert handler.sio.last('volume_level') == (-23.46, None)

def test_main_fader_not_read_back_after_an_own_change(handler):
    handler._cdsp.fader = (-40.0, False)

    async def change_and_follow():
        await handler.volume_level('SID', -10)
        await handler.follow_main_fader()
    run(change_and_follow())
    assert handler._state.config.volume_level == -10.0

def _bands(*gains, freq=None):
    return [{'freq': freq or band.freq, 'q': band.q, 'gain': gain} for band, gain in zip(geq_bands(), gains, strict=True)]

def test_geq_from_a_correction_confirmed_flat_and_not_louder(handler):
    preset = handler._state.preset
    run(handler.peq_mode('SID', 'geq'))
    assert preset.peq_mode == 'peq' and handler.sio.last('peq_mode_confirm') == (True, None)
    assert not handler._cdsp.calls
    run(handler.peq_mode('SID', 'geq'))
    assert preset.peq_mode == 'geq' and preset.peq_bands == geq_bands() and preset.peq_profile is None
    assert handler.sio.last('peq_mode_confirm') == (False, None)
    assert handler.sio.last('peq_profile_ref') == (None, None)
    assert handler._cdsp.calls == [('set_peq', geq_bands(), -6.3)]

@pytest.mark.parametrize('event, data', [('peq_mode', 'peq'), ('peq_profile', 'hd800s-rtings'), ('peq_gain', -5),
                                         ('peq_profile_store', True), ('preset_selection', 1),
                                         ('peq_bands', [{'freq': 900, 'q': 1, 'gain': 1}] * 10)])
def test_geq_confirm_cancelled_by_another_action(handler, event, data):
    run(handler.peq_mode('SID', 'geq'))
    run(getattr(handler, event)('SID', data))
    assert handler._state.config.peq_mode_confirm is False
    run(handler.peq_mode('SID', 'geq'))
    assert handler._state.preset.peq_mode == 'peq'

def test_geq_confirm_disarms_store(handler):
    run(handler.peq_profile_store('SID', True))
    run(handler.peq_mode('SID', 'geq'))
    assert handler._state.config.peq_profile_store is False and handler._state.config.peq_mode_confirm is True

def test_geq_to_peq_and_back_keeps_the_values(handler):
    preset = handler._state.preset
    preset.peq_mode, preset.peq_bands, preset.peq_gain = 'geq', geq_bands(), 0.0
    run(handler.peq_bands('SID', _bands(0, 0, 0, 0, 0, 6, 0, 0, 0, 0)))
    bands, calls = list(preset.peq_bands), len(handler._cdsp.calls)
    run(handler.peq_mode('SID', 'peq'))
    assert preset.peq_mode == 'peq' and len(handler._cdsp.calls) == calls
    run(handler.peq_mode('SID', 'geq'))
    assert preset.peq_mode == 'geq' and preset.peq_bands == bands and preset.peq_gain == -6.0

def test_geq_direct_lowers_a_preamp_that_would_clip_and_an_off_band_is_flat(handler):
    data = _bands(0, 0, 0, 0, 0, 6, 0, 0, 0, 9)
    data[9]['enabled'] = False
    run(handler.peq_bands('SID', data))
    run(handler.peq_gain('SID', 0))
    run(handler.peq_mode('SID', 'geq'))
    preset = handler._state.preset
    assert preset.peq_gain == -6.0 and preset.peq_bands[9].gain == 0.0 and preset.peq_bands[9].enabled

def test_geq_bands_fixed_and_preamp_not_from_the_ui(handler):
    preset = handler._state.preset
    preset.peq_mode, preset.peq_bands, preset.peq_gain = 'geq', geq_bands(), 0.0
    run(handler.peq_bands('SID', _bands(0, 0, 0, 0, 0, 6, 0, 0, 0, 0, freq=1234)))
    assert is_geq(preset.peq_bands) and preset.peq_bands[5].gain == 6.0
    assert handler._cdsp.calls[-1] == ('set_peq', preset.peq_bands, -6.0)
    run(handler.peq_gain('SID', -1))
    assert preset.peq_gain == -6.0 and handler.sio.last('peq_gain') == (-6.0, 'SID')

def test_geq_preamp_goes_up_in_steps_after_a_slider_moves(handler, monkeypatch):
    monkeypatch.setattr('eventhandlers.PEQ_UPDATE_INTERVAL_S', 0.005)
    preset = handler._state.preset
    preset.peq_mode, preset.peq_bands, preset.peq_gain = 'geq', geq_bands(), -2.3
    run(handler.peq_bands('SID', _bands(0, 0, 0, 0, 0, -1, 0, 0, 0, 0)))
    gains = [call[2] for call in handler._cdsp.calls if call[0] == 'set_peq']
    assert gains == [-1.8, -1.3, -0.8, -0.3, 0.0] and preset.peq_gain == 0.0

def test_geq_profile_stored_and_loaded_with_its_mode(handler):
    state = handler._state
    state.preset.peq_mode, state.preset.peq_bands, state.preset.peq_profile = 'geq', geq_bands(), None
    run(handler.peq_profile_store('SID', True))
    run(handler.peq_profile('SID', 'new'))
    created = state.preset.peq_profile
    profile = state.profiles.find(created)
    # its automatic preamp, not the lower one still set
    assert profile.mode == 'geq' and profile.gain == 0.0 and profile.name == 'Graphic (2)'
    run(handler.peq_profile('SID', 'hd800s-rtings'))
    assert state.preset.peq_mode == 'peq' and handler.sio.last('peq_mode') == ('peq', None)
    run(handler.peq_profile('SID', created))
    assert state.preset.peq_mode == 'geq' and state.preset.peq_gain == 0.0
