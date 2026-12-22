# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" the checks of the values from the ui and the state file """

import pytest

from configuration import (HeadBoxConfig, HeadBoxPreset, sanitize_values, parse_bool, parse_level, LEVEL_RANGES,
                           GAIN_LEVEL_MIN, GAIN_LEVEL_MAX)
from peq import default_bands

@pytest.mark.parametrize('data, expected', [
    (0, 0.0),
    (-3.5, -3.5),
    (GAIN_LEVEL_MIN, GAIN_LEVEL_MIN),
    (GAIN_LEVEL_MAX, GAIN_LEVEL_MAX),
    (-30.0, GAIN_LEVEL_MIN),
    (20, GAIN_LEVEL_MAX),
])
def test_parse_level_clamps(data, expected):
    result = parse_level(data, GAIN_LEVEL_MIN, GAIN_LEVEL_MAX)
    assert result == expected and isinstance(result, float)

@pytest.mark.parametrize('data', [None, '0', True, [0], {}])
def test_parse_level_invalid(data):
    assert parse_level(data, GAIN_LEVEL_MIN, GAIN_LEVEL_MAX) is None

@pytest.mark.parametrize('data, expected', [(True, True), (False, False), (1, None), (0, None), ('true', None),
                                            (None, None)])
def test_parse_bool(data, expected):
    assert parse_bool(data) is expected

def test_level_ranges_cover_the_level_fields():
    assert set(LEVEL_RANGES) == {'gain_level', 'ms_width', 'crossfeed_feedback', 'balance_level'}

def test_sanitize_values_out_of_range_clamped():
    preset = HeadBoxPreset(gain_level=-30.0, ms_width=20, crossfeed_feedback=-13)
    sanitize_values(preset, 'test')
    assert (preset.gain_level, preset.ms_width, preset.crossfeed_feedback) == (GAIN_LEVEL_MIN, 12.0, -12.0)

def test_sanitize_values_invalid_uses_default():
    preset = HeadBoxPreset(gain_level='loud', mono='yes', room_selection=True, crossfeed_feedback=None)
    sanitize_values(preset, 'test')
    assert preset.gain_level == HeadBoxPreset.gain_level
    assert preset.mono is False
    assert preset.room_selection == 0
    assert preset.crossfeed_feedback == 0

def test_sanitize_values_valid_unchanged():
    preset = HeadBoxPreset(mono=True, gain_level=-4.2, ms_width=3, room_selection=2)
    sanitize_values(preset, 'test')
    assert preset == HeadBoxPreset(mono=True, gain_level=-4.2, ms_width=3.0, room_selection=2)
    assert isinstance(preset.ms_width, float)

def test_sanitize_values_leaves_the_other_fields():
    # the bands and the selections that may be None are checked by their own functions
    preset = HeadBoxPreset(peq_bands='x', peq_profile=None)
    sanitize_values(preset, 'test')
    assert preset.peq_bands == 'x' and preset.peq_profile is None
    assert HeadBoxPreset().peq_bands == default_bands()

def test_sanitize_values_main_settings():
    config = HeadBoxConfig(volume_level='x', mute_enabled=1, source_selection=3, balance_level=-40,
                           preset_selection=2)
    sanitize_values(config, 'test')
    assert config.volume_level == HeadBoxConfig.volume_level
    assert config.mute_enabled is False
    assert config.source_selection == HeadBoxConfig.source_selection
    assert config.balance_level == -12.0
    assert config.preset_selection == 2

def test_sanitize_values_keeps_a_volume_outside_the_knob():
    # a volume followed from CamillaDSP may be outside the knob's -60 .. 0 dB
    config = HeadBoxConfig(volume_level=-80)
    sanitize_values(config, 'test')
    assert config.volume_level == -80.0
