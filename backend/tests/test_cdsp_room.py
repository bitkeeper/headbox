# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The room in the CamillaDSP config (BRIR_PLAN.md phase 4): a rejected update with the room on is sent again
    without the room, and the next room selection switches the room on again. A fake client, no CamillaDSP.
"""

import copy

from camilladsp import CamillaError

from cdsp import CamillaDSPController, CDSPPipeline
from selections import Room

def make_config() -> dict:
    steps = [{'type': 'Filter', 'description': 'peq', 'bypassed': True, 'names': ['PEQ_1']},
             {'type': 'Mixer', 'description': 'brr_in', 'bypassed': True, 'name': 'BRR_IN'}]
    steps += [{'type': 'Filter', 'description': 'brr_room', 'bypassed': True, 'channels': [channel], 'names': [name]}
              for channel, name in enumerate(('BRR_L_in_R_ear', 'BRR_L_in_L_ear', 'BRR_R_in_R_ear', 'BRR_R_in_L_ear'))]
    steps += [{'type': 'Mixer', 'description': 'brr_out', 'bypassed': True, 'name': 'BRR_OUT'}]
    filters = {name: {'type': 'Conv', 'parameters': {'type': 'Wav', 'channel': 0, 'filename': 'old.wav'}}
               for name in ('BRR_L_in_L_ear', 'BRR_L_in_R_ear', 'BRR_R_in_L_ear', 'BRR_R_in_R_ear')}
    mixers = {'BRR_IN': {'mapping': [{'dest': 0, 'sources': [{'channel': 0, 'gain': -6}]}]}}
    return {'title': 'Headbox', 'pipeline': steps, 'filters': filters, 'mixers': mixers}

def room_on(config: dict) -> bool:
    return all(not step['bypassed'] for step in config['pipeline'] if step['description'].startswith('brr'))

def peq_on(config: dict) -> bool:
    return not config['pipeline'][0]['bypassed']

class FakeConfig:
    def __init__(self, missing: set[str]):
        self.active_config = make_config()
        # file names CamillaDSP can't read at the rate it runs at
        self.missing = missing
        # the room files can't be read (moOde's chmod 666 on the rooms folder)
        self.no_access = False
        self.sent: list[dict] = []

    def active(self) -> dict:
        return copy.deepcopy(self.active_config)

    def set_active(self, config: dict):
        self.sent.append(copy.deepcopy(config))
        if room_on(config) and self.no_access:
            raise CamillaError(message="Invalid filter 'BRR_L_in_R_ear'. Reason: Can't read wav file 'x'. "
                                       "Reason: I/O error: Permission denied (os error 13)")
        if room_on(config) and any(config['filters'][name]['parameters']['filename'] in self.missing
                                   for name in config['filters']):
            raise CamillaError(message="Invalid filter 'BRR_L_in_L_ear'. Reason: Can't read wav file")
        self.active_config = copy.deepcopy(config)

class FakeClient:
    def __init__(self, missing: set[str]):
        self.config = FakeConfig(missing)

    def is_connected(self) -> bool:
        return True

def updater(missing: set[str], repair=None) -> tuple[CamillaDSPController, FakeConfig]:
    rooms = [Room('1', 'A.wav', 'B.wav'), Room('2', 'C.wav', 'D.wav')]
    client = FakeClient({room.left_file for room in rooms[:1] if room.left in missing})
    cdsp = CamillaDSPController.with_client(client, rooms=rooms, repair_room_files=repair)
    return cdsp, client.config

def test_room_files_in_rooms_folder_with_token():
    cdsp, config = updater(set())
    cdsp._set_room_selection(1)
    filename = config.active_config['filters']['BRR_L_in_L_ear']['parameters']['filename']
    assert filename.endswith('/rooms/C_$samplerate$.wav')

def test_rejected_room_is_sent_again_without_the_room():
    cdsp, config = updater({'A.wav'})
    cdsp._set_room_selection(0, activate=False)
    cdsp._set_pipeline_status(CDSPPipeline.PEQ, True, activate=False)
    cdsp._set_pipeline_status(CDSPPipeline.ROOM, True)
    # first with the room (rejected), then without: the peq is applied
    assert [room_on(sent) for sent in config.sent] == [True, False]
    assert peq_on(config.active_config) and not room_on(config.active_config)

def test_room_selection_switches_the_room_on_again():
    cdsp, config = updater({'A.wav'})
    cdsp._set_room_selection(0, activate=False)
    cdsp._set_pipeline_status(CDSPPipeline.ROOM, True)
    assert not room_on(config.active_config)
    # room 2 has its files at this rate: the room is on again, as the user switched it
    cdsp._set_room_selection(1)
    assert room_on(config.active_config)

def test_room_off_stays_off_with_a_selection():
    cdsp, config = updater(set())
    cdsp._set_pipeline_status(CDSPPipeline.ROOM, False)
    cdsp._set_room_selection(1)
    assert not room_on(config.active_config)

def test_rejected_update_without_room_is_not_sent_again():
    cdsp, config = updater(set())
    config.missing = {'old.wav'}  # rejected only with the room on: not the case here
    cdsp._set_pipeline_status(CDSPPipeline.PEQ, True)
    assert len(config.sent) == 1

def test_no_access_is_repaired_and_the_room_loaded():
    repairs = []

    def repair() -> bool:
        repairs.append(1)
        config.no_access = False
        return True

    cdsp, config = updater(set(), repair)
    config.no_access = True
    cdsp._set_pipeline_status(CDSPPipeline.ROOM, True)
    assert len(repairs) == 1
    assert [room_on(sent) for sent in config.sent] == [True, True]
    assert room_on(config.active_config)

def test_no_access_not_repaired_room_off():
    cdsp, config = updater(set(), lambda: False)
    config.no_access = True
    cdsp._set_pipeline_status(CDSPPipeline.ROOM, True)
    assert [room_on(sent) for sent in config.sent] == [True, False]

def test_missing_file_is_not_repaired():
    repairs = []
    cdsp, config = updater({'A.wav'}, lambda: repairs.append(1) or True)
    cdsp._set_room_selection(0, activate=False)
    cdsp._set_pipeline_status(CDSPPipeline.ROOM, True)
    # not a permission error: no repair, room off
    assert repairs == []
    assert not room_on(config.active_config)
