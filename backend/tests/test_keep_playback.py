# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" system/headbox-keep-playback.py: the package's postinst keeps the output device of headbox.yml on an upgrade
    (docs/DEBIAN_PACKAGE_PLAN.md, 10). Files in tmp_path, no moOde.
"""

import importlib.util
import os

import pytest
import yaml

SCRIPT = os.path.join(os.path.dirname(__file__), '..', '..', 'system', 'headbox-keep-playback.py')
_spec = importlib.util.spec_from_file_location('keep_playback', SCRIPT)
keep_playback = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(keep_playback)

SHIPPED = '''# the shipped headbox.yml, with a comment
title: Headbox
devices:
  samplerate: 44100
  capture: {type: Stdin, channels: 2, format: S32_LE}
  playback:
    channels: 2
    device: plughw:2,0
    format: S32_LE
    type: Alsa
pipeline: [{type: Mixer, name: BAL}]
'''

def write(path, text):
    path.write_text(text, encoding='utf-8')
    return str(path)

def current_with(device='hw:CARD=DAC,DEV=0', fmt='S24_3_LE', **changes) -> str:
    """ the shipped file as moOde writes it after Apply: the DAC's device and format, written through YAML """
    config = yaml.safe_load(SHIPPED)
    config['devices']['playback'].update({'device': device, 'format': fmt})
    config.update(changes)
    return yaml.safe_dump(config, sort_keys=False)

def run(tmp_path, current: str | None):
    shipped = write(tmp_path / 'shipped.yml', SHIPPED)
    current_path = tmp_path / 'headbox.yml'
    if current is not None:
        write(current_path, current)
    output = tmp_path / 'new.yml'
    status = keep_playback.keep_playback(shipped, str(current_path), str(output))
    return status, output.read_text(encoding='utf-8')

def test_the_output_device_is_kept(tmp_path):
    status, text = run(tmp_path, current_with())
    new = yaml.safe_load(text)
    assert new['devices']['playback'] == {'channels': 2, 'device': 'hw:CARD=DAC,DEV=0', 'format': 'S24_3_LE',
                                          'type': 'Alsa'}
    # the rest from the shipped file; only the device differed: no .dpkg-old
    assert new['pipeline'] == [{'type': 'Mixer', 'name': 'BAL'}]
    assert status == keep_playback.EXIT_OK

def test_channels_and_type_come_from_the_shipped_file(tmp_path):
    config = yaml.safe_load(current_with())
    config['devices']['playback'].update({'channels': 8, 'type': 'File'})
    status, text = run(tmp_path, yaml.safe_dump(config, sort_keys=False))
    playback = yaml.safe_load(text)['devices']['playback']
    assert playback['channels'] == 2 and playback['type'] == 'Alsa' and playback['device'] == 'hw:CARD=DAC,DEV=0'
    # channels and type differed: a local change, kept as .dpkg-old
    assert status == keep_playback.EXIT_LOCAL_CHANGES

def test_other_local_changes_are_kept_as_dpkg_old(tmp_path):
    status, text = run(tmp_path, current_with(pipeline=[{'type': 'Mixer', 'name': 'EDITED'}]))
    assert status == keep_playback.EXIT_LOCAL_CHANGES
    new = yaml.safe_load(text)
    assert new['pipeline'] == [{'type': 'Mixer', 'name': 'BAL'}]
    assert new['devices']['playback']['device'] == 'hw:CARD=DAC,DEV=0'

def test_first_install_the_shipped_file_as_it_is(tmp_path):
    status, text = run(tmp_path, None)
    assert text == SHIPPED and status == keep_playback.EXIT_OK

def test_same_device_the_shipped_file_as_it_is(tmp_path):
    """ nothing to carry over: the shipped file byte for byte, its comments stay """
    status, text = run(tmp_path, SHIPPED)
    assert text == SHIPPED and status == keep_playback.EXIT_OK

def test_only_the_keys_the_current_file_has(tmp_path):
    config = yaml.safe_load(current_with())
    del config['devices']['playback']['format']
    status, text = run(tmp_path, yaml.safe_dump(config, sort_keys=False))
    playback = yaml.safe_load(text)['devices']['playback']
    assert playback['device'] == 'hw:CARD=DAC,DEV=0' and playback['format'] == 'S32_LE'

@pytest.mark.parametrize('current', ['devices: [', 'title: x\n', '', 'devices: {playback: plughw}\n'])
def test_unusable_current_file_gives_the_shipped_one(tmp_path, current):
    """ broken, without devices.playback or empty: the shipped file, the old one kept as .dpkg-old """
    status, text = run(tmp_path, current)
    assert text == SHIPPED
    assert status == keep_playback.EXIT_LOCAL_CHANGES

def test_stdin_capture_format_kept_nulls_ignored(tmp_path):
    """ as on the Pi: moOde wrote the Stdin capture's format and left out the null keys: no .dpkg-old """
    shipped = SHIPPED.replace('capture: {type: Stdin, channels: 2, format: S32_LE}',
                              'capture: {type: Stdin, channels: 2, format: S16_LE, labels: null}')
    current = yaml.safe_load(current_with())
    current['devices']['capture'] = {'type': 'Stdin', 'channels': 2, 'format': 'S32_LE'}
    write(tmp_path / 'shipped.yml', shipped)
    write(tmp_path / 'headbox.yml', yaml.safe_dump(current, sort_keys=False))
    status = keep_playback.keep_playback(str(tmp_path / 'shipped.yml'), str(tmp_path / 'headbox.yml'),
                                         str(tmp_path / 'new.yml'))
    new = yaml.safe_load((tmp_path / 'new.yml').read_text(encoding='utf-8'))
    assert new['devices']['capture'] == {'type': 'Stdin', 'channels': 2, 'format': 'S32_LE', 'labels': None}
    assert status == keep_playback.EXIT_OK

def test_keys_only_in_the_shipped_file_are_no_local_change(tmp_path):
    """ moOde and the GUI leave out the keys with a default value when they save (extra_samples: 0, ...) """
    shipped = SHIPPED.replace('capture: {type: Stdin, channels: 2, format: S32_LE}',
                              'capture: {type: Stdin, channels: 2, format: S32_LE, extra_samples: 0}')
    write(tmp_path / 'shipped.yml', shipped)
    write(tmp_path / 'headbox.yml', current_with())
    status = keep_playback.keep_playback(str(tmp_path / 'shipped.yml'), str(tmp_path / 'headbox.yml'),
                                         str(tmp_path / 'new.yml'))
    assert status == keep_playback.EXIT_OK

@pytest.mark.parametrize('current, expected, changed', [
    ({'a': 1}, {'a': 1, 'b': 0}, False),
    ({'a': 1, 'b': None}, {'a': 1}, False),
    ({'a': 1, 'b': 2}, {'a': 1}, True),
    ({'a': 2}, {'a': 1}, True),
    ({'a': [{'x': 1}]}, {'a': [{'x': 1, 'y': 0}]}, False),
    ({'a': [{'x': 1}]}, {'a': [{'x': 1}, {'x': 2}]}, True),
])
def test_local_changes(current, expected, changed):
    assert keep_playback.local_changes(current, expected) is changed

def test_alsa_capture_format_not_kept(tmp_path):
    """ a swapped Alsa capture (prerm couldn't restore it) isn't carried over """
    current = yaml.safe_load(current_with())
    current['devices']['capture'] = {'type': 'Alsa', 'device': 'hw:UAC2Gadget', 'format': 'S24_3_LE'}
    status, text = run(tmp_path, yaml.safe_dump(current, sort_keys=False))
    assert yaml.safe_load(text)['devices']['capture'] == {'type': 'Stdin', 'channels': 2, 'format': 'S32_LE'}
    assert status == keep_playback.EXIT_LOCAL_CHANGES

def test_usage(capsys):
    assert keep_playback.main(['x']) == keep_playback.EXIT_USAGE
