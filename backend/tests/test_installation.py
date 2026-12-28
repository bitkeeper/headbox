# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

import pytest

from installation import meter_fps

@pytest.mark.parametrize('value, fps, warned', [
    ('0', 0, False), ('1', 1, False), ('30', 30, False), ('60', 60, False), (' 20 ', 20, False),
    ('61', 60, True), ('1000', 60, True),
    ('-1', 30, True), ('', 30, True), ('fast', 30, True), ('29.97', 30, True)])
def test_meter_fps(value, fps, warned, caplog):
    assert meter_fps(value) == fps
    assert ('HEADBOX_METER_FPS' in caplog.text) == warned
