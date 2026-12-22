# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

import logging
from dataclasses import dataclass, field, fields, MISSING
from typing import Any

from peq import PeqBand, default_bands, DEFAULT_PREAMP, DEFAULT_PROFILE_ID, MODE_PEQ
from values import is_number, clamp

# ranges of the levels in dB, the same as the knobs in ui/src/views: values from the ui and the state file are
# clamped to them. gain_level is the aux1 fader of cdsp
GAIN_LEVEL_MIN, GAIN_LEVEL_MAX = -12.0, 6.0
LEVEL_RANGES: dict[str, tuple[float, float]] = {
    'gain_level': (GAIN_LEVEL_MIN, GAIN_LEVEL_MAX),
    'ms_width': (-12.0, 12.0),
    'crossfeed_feedback': (-12.0, 12.0),
    'balance_level': (-12.0, 12.0),
}
# the volume knob: only a volume from the ui is clamped to it. A volume followed from CamillaDSP (moOde's knob, the
# CamillaDSP GUI, -150 .. 50 dB) may be outside it and is kept (docs/USB_OTG_PLAN.md phase 13)
VOLUME_LEVEL_MIN, VOLUME_LEVEL_MAX = -60.0, 0.0
# the layouts of the ui's main page (docs/LAYOUT_TOGGLE_PLAN.md), the first is the default
UI_LAYOUTS = ('classic', 'meters')

@dataclass
class HeadBoxPreset:
    mono: bool = False
    phase_invert: bool = False
    gain_enabled: bool = False
    gain_level: float = 0.0
    ms_enabled: bool = False
    ms_width: float = 0.0
    crossfeed_enabled: bool = False
    crossfeed_selection: int = 0
    crossfeed_feedback: float = 0.0
    target_enabled: bool = False
    target_selection: int = 0
    room_enabled: bool = False
    room_selection: int = 0
    peq_enabled: bool = False
    # 'peq' or 'geq': how the bands are edited (docs/design/PEQ_PLAN.md phase 5)
    peq_mode: str = MODE_PEQ
    peq_bands: list[PeqBand] = field(default_factory=default_bands)
    peq_gain: float = DEFAULT_PREAMP
    # the profile the band values are based on (to compare with), None: no profile
    peq_profile: str | None = DEFAULT_PROFILE_ID

@dataclass
class HeadBoxConfig:
    volume_level: float = -60.0
    mute_enabled: bool = False
    # the id of the selected source in sources.yml (docs/USB_OTG_PLAN.md phase 9)
    source_selection: str = 'moode'
    preset_selection: int | None = None
    preset_store: bool = False
    # armed: the next peq_profile event stores into / deletes that profile
    peq_profile_store: bool = False
    peq_profile_delete: bool = False
    # armed: the next peq_mode 'geq' starts the graphic EQ flat, the current bands are lost
    peq_mode_confirm: bool = False
    balance_level: float = 0.0
    balance_enabled: bool = False
    # the layout of the ui's main page, one of UI_LAYOUTS; no audio
    ui_layout: str = UI_LAYOUTS[0]

def parse_bool(data: Any) -> bool | None:
    """ a switch from the ui: True or False; None when not a bool """
    return data if isinstance(data, bool) else None

def parse_level(data: Any, low: float, high: float) -> float | None:
    """ a level in dB, clamped to low .. high; None when not a number """
    if not is_number(data):
        return None
    return clamp(float(data), low, high)

def _is_valid(kind: Any, value: Any) -> bool | None:
    """ whether value is of the type of a field, None for the types checked elsewhere (lists, optional values) """
    if kind is bool:
        return isinstance(value, bool)
    if kind is float:
        return is_number(value)
    if kind is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if kind is str:
        return isinstance(value, str)
    return None

def sanitize_values(settings: HeadBoxPreset | HeadBoxConfig, what: str):
    """ the values of a preset or the main settings loaded from the state file: a value of the wrong type gets the
        default, a level out of range is clamped, both with a warning. The other fields (the peq bands, the
        selections that may be None) are checked by their own functions
    """
    for item in fields(settings):
        value = getattr(settings, item.name)
        valid = _is_valid(item.type, value)
        if valid is None:
            continue
        if not valid:
            default = item.default_factory() if item.default is MISSING else item.default
            logging.warning('invalid %s %r in %s, using the default %r', item.name, value, what, default)
            setattr(settings, item.name, default)
            continue
        if item.type is float:
            level = float(value)
            if item.name in LEVEL_RANGES:
                level = parse_level(level, *LEVEL_RANGES[item.name])
                if level != value:
                    logging.warning('%s %s dB of %s out of range, now %s dB', item.name, value, what, level)
            setattr(settings, item.name, level)
