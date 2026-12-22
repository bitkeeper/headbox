# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The bs2b filter settings of a crossfeed level and the feedback knob """

import pytest

from bs2b import LEVEL_MAX, LEVEL_MIN, calc_filters, feedback_level, headroom_db

def test_level_is_direct_over_cross():
    """ the level is the difference between the direct path (lowshelf) and the cross path in the bass """
    for level in (LEVEL_MIN, 3, 6, 9.5, 13.5, LEVEL_MAX):
        cfg = calc_filters(700, level)
        assert cfg.gain_high - cfg.gain_low == pytest.approx(level)

def test_feedback_level():
    assert feedback_level(6, 0) == 6
    # positive feedback: a stronger crossfeed, a lower level
    assert feedback_level(6, 3) == 3
    assert feedback_level(6, -4.5) == 10.5
    assert feedback_level(3, 12) == LEVEL_MIN
    assert feedback_level(13.5, -12) == LEVEL_MAX

def test_feedback_level_always_calculates():
    """ every mode and knob position gives valid filters (calc_filters fails from level 18 on) """
    for level in (3, 4.5, 6, 9.5, 13.5):
        for feedback in range(-12, 13):
            cfg = calc_filters(650, feedback_level(level, feedback))
            assert cfg.fc_high > 0 and headroom_db(cfg) <= 0
