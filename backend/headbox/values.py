# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" Small checks of values from the yml files, the state file and the ui, shared by the modules """

from typing import Any

def is_number(value: Any) -> bool:
    """ an int or float, not a bool (a bool is an int in Python) """
    return isinstance(value, (int, float)) and not isinstance(value, bool)

def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)

def is_url(value: Any) -> bool:
    """ an http or https url with something after the scheme """
    return isinstance(value, str) and value.startswith(('http://', 'https://')) and len(value) > len('https://')
