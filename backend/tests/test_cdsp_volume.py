# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The main volume from CamillaDSP (docs/USB_OTG_PLAN.md phase 13): reading the main fader, and the apply without
    the main fader (the moOde source keeps the volume from moOde's statefile). A fake client, no CamillaDSP.
"""

import copy
import os

import yaml
from camilladsp import CamillaError

from bs2b import LEVEL_MIN, calc_filters, headroom_db
from cdsp import CamillaDSPController, CDSPSliders
from configuration import HeadBoxConfig, HeadBoxPreset
from selections import load_crossfeed_modes, load_rooms

CONFIG_FILE = os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'headbox.yml')

class FakeVolume:
    def __init__(self):
        self.volumes = {fader: 0.0 for fader in range(5)}
        self.mutes = {fader: False for fader in range(5)}
        self.calls: list[tuple] = []
        self.fail = False

    def volume(self, fader):
        if self.fail:
            raise CamillaError(message='no')
        return self.volumes[fader]

    def mute(self, fader):
        return self.mutes[fader]

    def set_volume(self, fader, value):
        self.calls.append(('volume', fader, value))
        self.volumes[fader] = value

    def set_main_mute(self, mute):
        self.calls.append(('mute', 0, mute))
        self.mutes[0] = mute

class FakeConfig:
    def __init__(self, config):
        self.config = config

    def active(self):
        return copy.deepcopy(self.config)

    def set_active(self, config):
        self.config = copy.deepcopy(config)

class FakeClient:
    def __init__(self):
        with open(CONFIG_FILE, encoding='utf-8') as handle:
            self.config = FakeConfig(yaml.safe_load(handle))
        self.volume = FakeVolume()

    def is_connected(self):
        return True

def updater(active=True):
    client = FakeClient()
    cdsp = CamillaDSPController.with_client(client, active=active, rooms=load_rooms(),
                                            crossfeed_modes=load_crossfeed_modes())
    return cdsp, client

def test_read_main_fader():
    cdsp, client = updater()
    client.volume.volumes[0] = -23.5
    client.volume.mutes[0] = True
    assert cdsp._read_main_fader() == (-23.5, True)

def test_read_main_fader_not_active_or_failing():
    cdsp, _client = updater(active=False)
    assert cdsp._read_main_fader() is None
    cdsp, client = updater()
    client.volume.fail = True
    assert cdsp._read_main_fader() is None

def test_apply_with_the_main_fader():
    cdsp, client = updater()
    config = HeadBoxConfig()
    config.volume_level = -30.0
    config.mute_enabled = True
    cdsp._apply_state(config, HeadBoxPreset())
    assert ('volume', CDSPSliders.MAIN, -30.0) in client.volume.calls
    assert ('mute', 0, True) in client.volume.calls

def test_apply_without_the_main_fader():
    """ the moOde source: CamillaDSP's main volume and mute stay, the other faders are applied """
    cdsp, client = updater()
    client.volume.volumes[0] = -12.0
    config = HeadBoxConfig()
    config.volume_level = -30.0
    cdsp._apply_state(config, HeadBoxPreset(), main_fader=False)
    assert not any(call[1] == CDSPSliders.MAIN for call in client.volume.calls)
    assert any(call[1] == CDSPSliders.GAIN for call in client.volume.calls)
    assert client.volume.volumes[0] == -12.0

def test_faders_wait_for_the_lock():
    """ a fader change waits while another thread changes the config (the lock of the _x methods) """
    import threading
    cdsp, client = updater()
    for change in (lambda: cdsp._set_volume(CDSPSliders.GAIN, -3.0), lambda: cdsp._set_mute(True),
                   lambda: cdsp._set_crossfeed_headroom(0, 2.0)):
        client.volume.calls.clear()
        with cdsp._lock:
            thread = threading.Thread(target=change)
            thread.start()
            thread.join(0.2)
            assert thread.is_alive() and not client.volume.calls
        thread.join(2)
        assert not thread.is_alive() and client.volume.calls

def test_crossfeed_feedback_changes_the_filters():
    """ the feedback changes the level of the mode: Chu Moy (level 6) with +3 dB is the Strong mode (level 3),
        cross gain and direct lowshelf together; Aux3 isn't used """
    cdsp, client = updater()
    cdsp._set_crossfeed(2, 3.0)
    filters = client.config.config['filters']
    strong = calc_filters(700, 3)
    assert filters['XF_Cross']['parameters']['freq'] == 700
    assert filters['XF_Cross_gain']['parameters']['gain'] == strong.gain_low
    assert filters['XF_Direct']['parameters']['freq'] == strong.fc_high
    assert filters['XF_Direct']['parameters']['gain'] == strong.gain_high
    assert client.volume.calls == [('volume', CDSPSliders.CROSSFEED_HEADROOM, headroom_db(strong))]
    assert 'XF_Feedback' not in filters

def test_crossfeed_feedback_limited():
    """ beyond the levels of bs2b the knob doesn't change the filters """
    cdsp, client = updater()
    cdsp._set_crossfeed(4, 12.0)
    gain = client.config.config['filters']['XF_Cross_gain']['parameters']['gain']
    assert gain == calc_filters(700, LEVEL_MIN).gain_low
