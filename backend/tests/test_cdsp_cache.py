# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The parsed jsonpath expressions are cached (docs/USB_OTG_PLAN.md phase 12): parsing takes ~20 ms on the Pi and
    an apply uses 63 of them. An apply with the cache gives the same config as the first one. A fake client, the
    real config/headbox.yml, no CamillaDSP.
"""

import copy
import os

import yaml

import cdsp as cdsp_module
from cdsp import CamillaDSPController, parse
from configuration import HeadBoxConfig, HeadBoxPreset
from selections import load_crossfeed_modes, load_rooms

CONFIG_FILE = os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'headbox.yml')

class FakeVolume:
    def set_volume(self, _fader, _value):
        pass

    def set_main_mute(self, _mute):
        pass

class FakeConfig:
    def __init__(self, config: dict):
        self.config = config
        self.sent: list[dict] = []

    def active(self) -> dict:
        return copy.deepcopy(self.config)

    def set_active(self, config: dict):
        self.sent.append(copy.deepcopy(config))

class FakeClient:
    def __init__(self, config: dict):
        self.volume = FakeVolume()
        self.config = FakeConfig(config)

    def is_connected(self) -> bool:
        return True

def test_same_expression_object():
    path = 'pipeline[? description == peq ].bypassed'
    assert parse(path) is parse(path)
    assert parse(path) is not parse('pipeline[? description == mono ].bypassed')

def test_an_apply_with_the_cache_gives_the_same_config():
    with open(CONFIG_FILE, encoding='utf-8') as handle:
        config = yaml.safe_load(handle)
    client = FakeClient(config)
    updater = CamillaDSPController.with_client(client, rooms=load_rooms(), crossfeed_modes=load_crossfeed_modes())
    preset = HeadBoxPreset()
    preset.room_enabled = True
    preset.peq_enabled = True
    preset.crossfeed_enabled = False
    cdsp_module.parse.cache_clear()
    updater._apply_state(HeadBoxConfig(), preset)
    filled = cdsp_module.parse.cache_info().currsize
    # the second apply starts again from CamillaDSP's config and only uses cached expressions
    updater._current_config = None
    updater._apply_state(HeadBoxConfig(), preset)
    assert cdsp_module.parse.cache_info().currsize == filled
    assert len(client.config.sent) == 2 and client.config.sent[0] == client.config.sent[1]
    # the apply changed the config: the room and the peq are on
    steps = {step['description']: step.get('bypassed') for step in client.config.sent[0]['pipeline']}
    assert steps['brr_room'] is False and steps['peq'] is False

def test_warm_parse_cache_fills_what_an_apply_uses():
    """ the warm-up at the start parses the expressions an apply uses: the apply after it parses nothing new """
    cdsp_module.parse.cache_clear()
    count = cdsp_module.warm_parse_cache(CONFIG_FILE, load_rooms(), load_crossfeed_modes())
    assert count > 50
    with open(CONFIG_FILE, encoding='utf-8') as handle:
        config = yaml.safe_load(handle)
    updater = CamillaDSPController.with_client(FakeClient(config), rooms=load_rooms(),
                                               crossfeed_modes=load_crossfeed_modes())
    preset = HeadBoxPreset()
    preset.room_enabled = True
    preset.peq_enabled = True
    misses = cdsp_module.parse.cache_info().misses
    updater._apply_state(HeadBoxConfig(), preset)
    assert cdsp_module.parse.cache_info().misses == misses
    assert len(updater._cdsp.config.sent) == 1
