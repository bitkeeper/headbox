# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The backend modules import each other script style (`from peq import ...`), so the tests put
    headbox/ on the path the same way main.py runs.
"""

import sys
from os import path

sys.path.insert(0, path.join(path.dirname(__file__), '..', 'headbox'))
