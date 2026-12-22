# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The graphic EQ (docs/design/PEQ_PLAN.md phase 5): its bands, the automatic preamp and the mode in peq.yml and in
    the presets. The switching is in test_eventhandlers.py.
"""

from dataclasses import replace

import pytest

from configuration import HeadBoxPreset
from peq import (PeqBand, auto_preamp, default_bands, geq_bands, is_geq, load_profiles, peak_gain, profiles_yaml,
                 sanitize_preset_peq, to_geq)

def geq(*gains):
    return [replace(band, gain=gain) for band, gain in zip(geq_bands(), gains, strict=True)]

def test_geq_bands_recognised_and_made():
    assert is_geq(geq(5, 4, 3, 2, 1, 0, -1, -2, -3, -4)) and not is_geq(default_bands())
    bands = to_geq([PeqBand(1000, 1, 3), PeqBand(2000, 2, 4, enabled=False)] + default_bands()[2:])
    assert is_geq(bands) and [band.gain for band in bands[:2]] == [3, 0.0]
    assert all(band.enabled for band in bands)

def test_auto_preamp():
    assert auto_preamp(geq_bands()) == 0.0
    assert auto_preamp(geq(0, -3, 0, -6, 0, 0, 0, 0, 0, -2)) == 0.0
    assert auto_preamp(geq(0, 0, 0, 0, 0, 6, 0, 0, 0, 0)) == -6.0
    # neighbours add up
    assert auto_preamp(geq(0, 0, 0, 0, 6, 6, 0, 0, 0, 0)) < -6.5
    assert auto_preamp(geq(*[12] * 10)) == -12.0

def test_response_as_in_the_ui():
    # the same values are in ui/src/lib/peq.test.ts
    assert peak_gain(geq(5, 4, 2.5, 0.5, -1, 0, 1, 2.5, 1.5, 1)) == pytest.approx(5.593024, abs=1e-5)
    assert auto_preamp(geq(5, 4, 2.5, 0.5, -1, 0, 1, 2.5, 1.5, 1)) == -5.6
    assert auto_preamp(geq(0, 0, 0, 0, 0, 0, 0, 0, 3, 8)) == -8.0
    assert auto_preamp(geq(0, 0, 0, 0, 6, 6, 0, 0, 0, 0)) == -7.2

def _profiles(tmp_path, text):
    file = tmp_path / 'peq.yml'
    file.write_text(text, encoding='utf-8')
    return load_profiles(str(file))[0]

def _entry(mode, freq=45):
    lines = [f'- {{freq: {freq if i == 0 else band.freq}, q: {band.q}, gain: {3 if i == 0 else 0}}}'
             for i, band in enumerate(geq_bands())]
    return '\n  '.join([f'- name: X\n  id: p1\n  gain: 0{mode}\n  bands:', *lines])

def test_profile_without_mode_is_a_peq_with_its_values(tmp_path):
    profile, = _profiles(tmp_path, _entry(''))
    assert profile.mode == 'peq' and profile.gain == 0 and profile.bands[0].gain == 3

def test_profile_unknown_mode(tmp_path):
    assert _profiles(tmp_path, _entry('\n  mode: wide'))[0].mode == 'peq'
    assert _profiles(tmp_path, _entry('\n  mode: [geq]'))[0].mode == 'peq'

def test_profile_geq_corrected_and_kept_by_the_yaml(tmp_path):
    profile, = _profiles(tmp_path, _entry('\n  mode: geq', freq=100))
    assert profile.mode == 'geq' and is_geq(profile.bands) and profile.gain < -2.5
    assert _profiles(tmp_path, profiles_yaml([profile])) == [profile]

def test_preset_mode_checked():
    preset = HeadBoxPreset(peq_mode='wide')
    sanitize_preset_peq(preset, 'x')
    assert preset.peq_mode == 'peq' and preset.peq_bands == default_bands()
    # a lower preamp is kept (no slider moved since the switch), a higher one would clip
    for gain, expected in ((-8.0, -8.0), (0.0, -6.0)):
        preset = HeadBoxPreset(peq_mode='geq', peq_bands=geq(0, 0, 0, 0, 0, 6, 0, 0, 0, 0), peq_gain=gain)
        sanitize_preset_peq(preset, 'x')
        assert preset.peq_gain == expected
