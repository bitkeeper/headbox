# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" sources.py: sources.yml, what this installation supports, the capture swap in headbox.yml and the handoff of
    the DAC (docs/USB_OTG_PLAN.md, phases 3, 8, 9 and 10). systemctl, mpc, the port and /sys are fakes: no test touches
    the device, and the tests also run on Windows.
"""

import asyncio
import dataclasses
import os
import stat

import pytest
from yaml import safe_load, safe_dump

import sources
from sources import SourceConfig, SourceError, Switcher, STDIN, ALSA

MOODE = SourceConfig('moode', 'moOde', STDIN, mpd='pause')
USB = SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget', capture={'format': 'S24_3_LE', 'stop_on_inactive': True},
                   rate_control='Capture Rate')
SPDIF = SourceConfig('spdif', 'TOSLINK', ALSA, device='hw:sndrpihifiberry,0', samplerate=48000)
CONFIGURED = [MOODE, USB, SPDIF]

# ---- sources.yml

def load(tmp_path, text: str | None) -> list[SourceConfig]:
    file = tmp_path / 'sources.yml'
    if text is not None:
        file.write_text(text, encoding='utf-8')
    return sources.load_sources(str(file))

VALID = '''
- id: moode
  label: moOde
  type: Stdin
  mpd: pause
- id: usb
  label: USB
  type: Alsa
  device: hw:UAC2Gadget
  capture: {format: S24_3_LE, stop_on_inactive: true}
  rate_control: Capture Rate
- id: spdif
  label: TOSLINK
  type: Alsa
  device: hw:sndrpihifiberry,0
  samplerate: 48000
'''

def test_load_valid(tmp_path):
    assert load(tmp_path, VALID) == CONFIGURED

@pytest.mark.parametrize('text', [None, '', 'just text', '{a: 1}', '- {id: x, type: Pipe}', ': : :'])
def test_load_default(tmp_path, text):
    """ no file, empty, not a list, no valid source, not readable: the default """
    assert load(tmp_path, text) == sources.DEFAULT_SOURCES

@pytest.mark.parametrize('entry', [
    'just text',
    '{label: X, type: Stdin}',                              # no id
    '{id: "a b", type: Stdin}',                             # id with a space
    '{id: moode, type: Stdin}',                             # the id of an earlier source
    '{id: x, type: Pipe}',                                  # unknown type
    '{id: x, type: Alsa}',                                  # Alsa without device
    '{id: x, type: Alsa, device: "hw:\\"X\\""}',            # a quote in the device
    '{id: x, type: Stdin}',                                 # a second Stdin
])
def test_invalid_entry_skipped(tmp_path, entry):
    loaded = load(tmp_path, f'- {{id: moode, type: Stdin}}\n- {entry}\n- {{id: last, type: Alsa, device: hw:1}}\n')
    assert [source.id for source in loaded] == ['moode', 'last']

def test_at_most_four(tmp_path):
    """ invalid entries don't count """
    entries = ['- {id: bad, type: Pipe}'] + [f'- {{id: s{n}, type: Alsa, device: hw:{n}}}' for n in range(6)]
    assert [source.id for source in load(tmp_path, '\n'.join(entries))] == ['s0', 's1', 's2', 's3']

def test_label_defaults_to_id(tmp_path):
    assert load(tmp_path, '- {id: moode, type: Stdin}')[0].label == 'moode'

@pytest.mark.parametrize('entry, attribute, expected', [
    ('{id: m, type: Stdin, mpd: play}', 'mpd', None),
    ('{id: a, type: Alsa, device: hw:1, samplerate: fast}', 'samplerate', 44100),
    ('{id: a, type: Alsa, device: hw:1, samplerate: true}', 'samplerate', 44100),
    ('{id: a, type: Alsa, device: hw:1, capture: S32_LE}', 'capture', {}),
    ('{id: a, type: Alsa, device: hw:1, capture: {type: File, device: x, channels: 8}}', 'capture', {'channels': 8}),
    ('{id: a, type: Alsa, device: hw:1, rate_control: "a\\"b"}', 'rate_control', None),
])
def test_invalid_option_uses_the_default(tmp_path, entry, attribute, expected):
    assert getattr(load(tmp_path, f'- {entry}')[0], attribute) == expected

def test_rate_adjust_is_ignored(tmp_path, caplog):
    """ before the detection of the pitch control: an old entry still loads, with a warning """
    loaded = load(tmp_path, '- {id: a, type: Alsa, device: hw:1, rate_adjust: true}')
    assert loaded[0].pitch is False
    assert 'rate_adjust is ignored' in caplog.text

@pytest.mark.parametrize('device, card', [
    ('hw:UAC2Gadget', 'UAC2Gadget'), ('hw:UAC2Gadget,0', 'UAC2Gadget'), ('plughw:1,0', '1'),
    ('hw:CARD=X,DEV=0', 'X'), ('default', None),
])
def test_card(device, card):
    assert SourceConfig('a', 'A', ALSA, device=device).card == card

def test_source_devices():
    # pitch as the switch detects it on the gadget
    usb = dataclasses.replace(USB, pitch=True).devices()
    assert usb['capture'] == {'type': 'Alsa', 'device': 'hw:UAC2Gadget', 'channels': 2, 'format': 'S24_3_LE',
                              'stop_on_inactive': True}
    assert usb['enable_rate_adjust'] is True and usb['resampler'] is None
    # without a pitch control the Slip resampler, with rate adjust
    spdif = SPDIF.devices()
    assert spdif['resampler'] == {'type': 'Slip'}
    assert spdif['enable_rate_adjust'] is True and 'capture_samplerate' in spdif and spdif['capture_samplerate'] is None
    assert spdif['samplerate'] == 48000
    assert spdif['capture']['format'] == 'S32_LE'

def test_unit_environment():
    text = sources.unit_environment(USB, '/configs/headbox.yml')
    assert 'HEADBOX_SOURCE_CARD="UAC2Gadget"\n' in text
    assert 'HEADBOX_SOURCE_RATE_CONTROL="Capture Rate"\n' in text
    assert 'HEADBOX_SOURCE_CONFIG="/configs/headbox.yml"\n' in text
    assert 'HEADBOX_SOURCE_RATE_CONTROL=""\n' in sources.unit_environment(SPDIF, 'x')

# ---- the gadget's settings (phase 7)

@pytest.mark.parametrize('bits, capture_format', [('16', 'S16_LE'), ('24', 'S24_3_LE'), ('32', 'S32_LE'),
                                                  (' 32 ', 'S32_LE'), ('20', 'S24_3_LE'), ('', 'S24_3_LE')])
def test_usb_format(bits, capture_format):
    assert sources.usb_format(bits) == capture_format

@pytest.mark.parametrize('value, linked', [('yes', True), ('YES', True), ('on', True), ('1', True),
                                           ('no', False), ('off', False), ('0', False), ('maybe', True)])
def test_usb_volume(value, linked):
    assert sources.usb_volume(value) is linked

def test_gadget_volume_linked():
    """ phase 6: the gadget's volume and mute controls drive CamillaDSP's main fader """
    result = sources.with_gadget_capture(CONFIGURED, '24', 'yes')
    capture = result[1].devices()['capture']
    assert capture['link_volume_control'] == 'PCM Capture Volume'
    assert capture['link_mute_control'] == 'PCM Capture Switch'
    assert 'link_volume_control' not in result[2].capture

def test_gadget_volume_off_written_as_null(tmp_path):
    """ off: null, so a swap takes a link left in headbox.yml out (the swap only compares the source's keys) """
    swap = make_capture_swap(tmp_path)
    swap.ensure(sources.with_gadget_capture([USB], '24', 'yes')[0])
    assert read_yaml(tmp_path / 'headbox.yml')['devices']['capture']['link_volume_control'] == 'PCM Capture Volume'
    swap.ensure(sources.with_gadget_capture([USB], '24', 'no')[0])
    capture = read_yaml(tmp_path / 'headbox.yml')['devices']['capture']
    assert capture['link_volume_control'] is None and capture['link_mute_control'] is None

def test_gadget_volume_not_set_without_the_setting():
    assert 'link_volume_control' not in sources.with_gadget_capture(CONFIGURED, '24')[1].capture

def test_gadget_capture_from_bits():
    """ only the gadget's source gets the format, its other capture keys stay; the input isn't changed """
    result = sources.with_gadget_capture(CONFIGURED, '32')
    assert result[1].capture == {'format': 'S32_LE', 'stop_on_inactive': True}
    assert result[1].devices()['capture']['format'] == 'S32_LE'
    assert result[0] is MOODE and result[2] is SPDIF
    assert USB.capture['format'] == 'S24_3_LE'

def test_gadget_capture_without_format_in_sources_yml(tmp_path):
    """ the shipped sources.yml has no format for the gadget since phase 7 """
    file = tmp_path / 'sources.yml'
    file.write_text(VALID.replace('format: S24_3_LE, ', ''), encoding='utf-8')
    loaded = sources.load_sources(str(file), '16')
    assert loaded[1].capture == {'stop_on_inactive': True, 'format': 'S16_LE'}

def test_gadget_capture_replaces_another(tmp_path, caplog):
    file = tmp_path / 'sources.yml'
    file.write_text(VALID, encoding='utf-8')
    loaded = sources.load_sources(str(file), '32')
    assert loaded[1].capture['format'] == 'S32_LE'
    assert 'replaced by S32_LE' in caplog.text

def test_gadget_capture_volume_without_bits(tmp_path):
    """ HEADBOX_USB_VOLUME also applies without HEADBOX_USB_BITS: the configured format stays """
    file = tmp_path / 'sources.yml'
    file.write_text(VALID, encoding='utf-8')
    loaded = sources.load_sources(str(file), usb_volume_setting='yes')
    assert loaded[1].capture['format'] == 'S24_3_LE'
    assert loaded[1].capture['link_volume_control'] == sources.GADGET_VOLUME_CONTROL
    assert sources.load_sources(str(file))[1].capture == USB.capture

def test_shipped_sources_yml():
    """ config/sources.yml loads without warnings, the gadget's format from the bits """
    shipped = os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'sources.yml')
    loaded = sources.load_sources(shipped, '24')
    assert [source.id for source in loaded] == ['moode', 'usb']
    assert loaded[1].devices()['capture']['format'] == 'S24_3_LE'
    # phase 12: a pause or the next track at the same rate doesn't end CamillaDSP
    assert loaded[1].capture['stop_on_inactive'] is False
    assert sources.DEFAULT_SOURCES[1].capture['stop_on_inactive'] is False

def test_default_sources_get_the_format(tmp_path):
    loaded = sources.load_sources(str(tmp_path / 'missing.yml'), '32')
    assert loaded[1].capture['format'] == 'S32_LE'
    assert sources.DEFAULT_SOURCES[1].capture['format'] == 'S24_3_LE'

@pytest.mark.parametrize('value, rates', [
    ('44100,48000,88200,96000,176400,192000', [44100, 48000, 88200, 96000, 176400, 192000]),
    ('48000', [48000]),
    ('44100,,48000', []),
    ('44100, 48000', []),
    ('', []),
    ('0', []),
    (','.join(['48000'] * 11), []),
])
def test_usb_rates(value, rates):
    assert sources.usb_rates(value) == rates

def test_rates_without_rooms():
    assert sources.rates_without_rooms([44100, 48000, 176400, 192000], [44100, 48000, 88200, 96000]) == [176400,
                                                                                                         192000]

# ---- what this installation supports

def unavailable(source=USB, host='127.0.0.1', platform='linux', systemctl='/usr/bin/systemctl', loaded=True):
    return sources.unavailable_reason(source, host, platform=platform, which=lambda _name: systemctl,
                                      unit_loaded=lambda _systemctl, _service: loaded)

def test_alsa_available():
    assert unavailable() is None

@pytest.mark.parametrize('host', ['127.0.0.1', '::1', 'localhost'])
def test_local_hosts(host):
    assert unavailable(host=host) is None

@pytest.mark.parametrize('kwargs, reason', [
    ({'host': '192.168.178.33'}, 'another computer'),
    ({'platform': 'win32'}, 'not Linux'),
    ({'systemctl': None}, 'no systemd'),
    ({'loaded': False}, 'not installed'),
])
def test_alsa_unavailable(kwargs, reason):
    assert reason in unavailable(**kwargs)

# ---- whether the device is there now (phase 10)

@pytest.mark.parametrize('source, reason', [
    (USB, 'dtoverlay'),
    (SPDIF, 'no ALSA card sndrpihifiberry'),
])
def test_absent(source, reason):
    assert reason in sources.absent_reason(source, card_exists=lambda _card: False)
    assert sources.absent_reason(source, card_exists=lambda _card: True) is None

def test_absent_never_for_stdin_or_a_pcm():
    pcm = SourceConfig('pcm', 'Pcm', ALSA, device='dsnoop_in')
    assert sources.absent_reason(MOODE, card_exists=lambda _card: False) is None
    assert sources.absent_reason(pcm, card_exists=lambda _card: False) is None

@pytest.mark.parametrize('cards, pc, expected', [
    ({'UAC2Gadget', 'sndrpihifiberry'}, True, {'moode': True, 'usb': True, 'spdif': True}),
    ({'UAC2Gadget', 'sndrpihifiberry'}, False, {'moode': True, 'usb': False, 'spdif': True}),
    ({'UAC2Gadget'}, True, {'moode': True, 'usb': True, 'spdif': False}),
    (set(), True, {'moode': True, 'usb': False, 'spdif': False}),
])
def test_source_status(cards, pc, expected):
    assert sources.source_status(CONFIGURED, card_exists=lambda card: card in cards, connected=lambda: pc) == expected

def test_stdin_always_available():
    assert unavailable(source=MOODE, host='192.168.178.33', platform='win32', systemctl=None) is None

def test_available_sources_keeps_the_order():
    assert sources.available_sources(CONFIGURED, '127.0.0.1', platform='linux', which=lambda _name: 'systemctl',
                         unit_loaded=lambda _s, _u: True, card_exists=lambda _card: True) == CONFIGURED
    assert sources.available_sources(CONFIGURED, '192.168.178.33') == [MOODE]

def test_available_sources_keeps_a_source_without_its_card():
    """ phase 10: a device switched off at boot stays a source, it waits """
    assert sources.available_sources(CONFIGURED, '127.0.0.1', platform='linux', which=lambda _name: 'systemctl',
                         unit_loaded=lambda _s, _u: True, card_exists=lambda card: card != 'UAC2Gadget') == CONFIGURED

def test_available_sources_drops_an_uninstalled_unit():
    assert sources.available_sources(CONFIGURED, '127.0.0.1', platform='linux', which=lambda _name: 'systemctl',
                         unit_loaded=lambda _s, _u: False, card_exists=lambda _card: True) == [MOODE]

def test_card_exists(tmp_path):
    (tmp_path / 'UAC2Gadget').mkdir()
    (tmp_path / 'card1').mkdir()
    assert sources._card_exists('UAC2Gadget', str(tmp_path))
    assert sources._card_exists('1', str(tmp_path))
    assert not sources._card_exists('2', str(tmp_path))

@pytest.mark.parametrize('host, platform, systemctl, expected', [
    ('127.0.0.1', 'linux', '/usr/bin/systemctl', True),
    ('192.168.178.33', 'linux', '/usr/bin/systemctl', False),
    ('127.0.0.1', 'win32', None, False),
    ('localhost', 'linux', None, False),
])
def test_manages_local_units(host, platform, systemctl, expected):
    assert sources.manages_local_units(host, platform=platform, which=lambda _name: systemctl) is expected

# ---- whether a pc is there (phase 5)

def make_udc(tmp_path, suspended: str | None, gadget='gadget.0'):
    """ /sys/class/udc/<controller>/device/<gadget>/suspended in a temporary folder """
    device_dir = tmp_path / 'udc' / '1000480000.usb' / 'device'
    device_dir.mkdir(parents=True)
    if gadget:
        (device_dir / gadget).mkdir()
        if suspended is not None:
            (device_dir / gadget / 'suspended').write_text(suspended + '\n', encoding='ascii')
    return str(tmp_path / 'udc')

def test_usb_connected_pc_there(tmp_path):
    assert sources.usb_connected(make_udc(tmp_path, '0')) is True

def test_usb_connected_suspended(tmp_path):
    """ cable pulled or pc asleep: no start of frames, the gadget is suspended """
    assert sources.usb_connected(make_udc(tmp_path, '1')) is False

@pytest.mark.parametrize('suspended, gadget', [(None, 'gadget.0'), ('0', None)])
def test_usb_connected_not_readable(tmp_path, suspended, gadget):
    """ no attribute or no gadget: no warning on a guess """
    assert sources.usb_connected(make_udc(tmp_path, suspended, gadget)) is True

def test_usb_connected_no_controller(tmp_path):
    (tmp_path / 'udc').mkdir()
    assert sources.usb_connected(str(tmp_path / 'udc')) is True
    assert sources.usb_connected(str(tmp_path / 'missing')) is True

# ---- the capture swap in headbox.yml (phases 8, 9)

MOODE_CONFIG = {
    'title': 'Headbox',
    'devices': {
        'samplerate': 96000,
        'chunksize': 1024,
        'enable_rate_adjust': False,
        'capture': {'type': 'Stdin', 'channels': 2, 'format': 'S32_LE'},
        'playback': {'type': 'Alsa', 'channels': 2, 'device': 'plughw:0,0', 'format': 'S32_LE'},
    },
    'filters': {'BAL': {'type': 'Gain'}},
}

SHIPPED_CONFIG = {
    'title': 'Headbox',
    'devices': {
        'samplerate': 44100,
        'capture': {'type': 'Stdin', 'channels': 2, 'format': 'S16_LE'},
        'playback': {'type': 'Alsa', 'channels': 2, 'device': 'plughw:2,0', 'format': 'S32_LE'},
    },
}

def write_yaml(file, data):
    file.write_text(safe_dump(data, sort_keys=False), encoding='utf-8')

def read_yaml(file):
    return safe_load(file.read_text(encoding='utf-8'))

def make_capture_swap(tmp_path, config=MOODE_CONFIG, shipped=True) -> sources.CaptureSwap:
    if config is not None:
        write_yaml(tmp_path / 'headbox.yml', config)
    shipped_file = None
    if shipped:
        shipped_file = tmp_path / 'shipped.yml'
        write_yaml(shipped_file, SHIPPED_CONFIG)
    return sources.make_capture_swap(str(tmp_path / 'headbox.yml'), str(tmp_path), str(shipped_file) if shipped_file else None,
                             CONFIGURED)

def test_swap_to_alsa_changes_only_the_device_keys(tmp_path):
    make_capture_swap(tmp_path).ensure(USB)
    config = read_yaml(tmp_path / 'headbox.yml')
    devices = config['devices']
    assert devices['capture'] == USB.devices()['capture']
    assert devices['enable_rate_adjust'] is True
    assert devices['samplerate'] == 44100
    # the playback device and the rest stay
    assert devices['playback'] == MOODE_CONFIG['devices']['playback']
    assert devices['chunksize'] == 1024
    assert config['title'] == 'Headbox'
    assert config['filters'] == MOODE_CONFIG['filters']
    # the base keys saved, a copy of the file before the write
    assert read_yaml(tmp_path / 'base_devices.yml')['devices']['capture']['type'] == 'Stdin'
    assert read_yaml(tmp_path / 'headbox.yml.bak') == MOODE_CONFIG

@pytest.mark.parametrize('base', [MOODE, None])
def test_swap_back_restores_the_base(tmp_path, base):
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    swap.ensure(base)
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG
    assert not (tmp_path / 'base_devices.yml').exists()

def test_swap_between_alsa_sources_keeps_the_base(tmp_path):
    """ usb → spdif: the saved base stays the Stdin capture, not the gadget's """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    swap.ensure(SPDIF)
    devices = read_yaml(tmp_path / 'headbox.yml')['devices']
    assert devices['capture']['device'] == 'hw:sndrpihifiberry,0'
    assert devices['resampler'] == sources.SLIP_RESAMPLER
    swap.ensure(MOODE)
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG

def test_missing_key_removed_on_restore(tmp_path):
    """ the base file has no capture_samplerate / resampler: the swap adds them, the restore removes them again """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    assert 'resampler' in read_yaml(tmp_path / 'headbox.yml')['devices']
    swap.ensure(MOODE)
    devices = read_yaml(tmp_path / 'headbox.yml')['devices']
    assert 'resampler' not in devices and 'capture_samplerate' not in devices

def test_edits_during_alsa_stay(tmp_path):
    """ the GUI saves a filter change and moOde a new playback device while USB plays: both stay """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    config = read_yaml(tmp_path / 'headbox.yml')
    config['filters']['NEW'] = {'type': 'Gain'}
    config['devices']['playback']['device'] = 'plughw:1,0'
    config['devices']['samplerate'] = 96000        # the running rate, saved by the GUI
    write_yaml(tmp_path / 'headbox.yml', config)
    swap.ensure(MOODE)
    restored = read_yaml(tmp_path / 'headbox.yml')
    assert 'NEW' in restored['filters']
    assert restored['devices']['playback']['device'] == 'plughw:1,0'
    assert restored['devices']['capture'] == MOODE_CONFIG['devices']['capture']
    assert restored['devices']['enable_rate_adjust'] is False

def test_ensure_writes_nothing_when_right(tmp_path):
    swap = make_capture_swap(tmp_path)
    swap.ensure(MOODE)
    assert not (tmp_path / 'headbox.yml.bak').exists()
    swap.ensure(USB)
    (tmp_path / 'headbox.yml.bak').unlink()
    # a GUI save adds CamillaDSP's defaults and the running rate: still right
    config = read_yaml(tmp_path / 'headbox.yml')
    config['devices']['capture']['labels'] = None
    config['devices']['samplerate'] = 48000
    write_yaml(tmp_path / 'headbox.yml', config)
    swap.ensure(USB)
    assert not (tmp_path / 'headbox.yml.bak').exists()

def test_changed_source_is_written_again(tmp_path):
    """ the format of the source changed in sources.yml: the file follows at the next ensure """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    changed = SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget', capture={'format': 'S32_LE'}, pitch=True)
    swap.ensure(changed)
    assert read_yaml(tmp_path / 'headbox.yml')['devices']['capture']['format'] == 'S32_LE'
    # the base stays the saved Stdin capture
    assert read_yaml(tmp_path / 'base_devices.yml')['devices']['capture']['type'] == 'Stdin'

def test_no_new_original_over_an_alsa_capture(tmp_path):
    """ after a crash during USB the file still has the gadget's capture: the earlier saved keys stay """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    saved = (tmp_path / 'base_devices.yml').read_text(encoding='utf-8')
    swap.ensure(USB)
    assert (tmp_path / 'base_devices.yml').read_text(encoding='utf-8') == saved

def test_gadget_capture_restored_when_not_configured(tmp_path):
    """ the usb source removed from sources.yml while its capture is in the file: still recognised """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    other = sources.make_capture_swap(str(tmp_path / 'headbox.yml'), str(tmp_path), None, [MOODE])
    other.ensure(MOODE)
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG

def test_restore_without_saved_keys_uses_the_shipped_capture(tmp_path):
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    (tmp_path / 'base_devices.yml').unlink()
    swap.ensure(MOODE)
    devices = read_yaml(tmp_path / 'headbox.yml')['devices']
    assert devices['capture'] == SHIPPED_CONFIG['devices']['capture']
    # the playback device stays moOde's, not the shipped one
    assert devices['playback']['device'] == 'plughw:0,0'

def test_restore_without_any_original(tmp_path):
    swap = make_capture_swap(tmp_path, shipped=False)
    swap.ensure(USB)
    (tmp_path / 'base_devices.yml').unlink()
    with pytest.raises(SourceError, match='no base capture'):
        swap.ensure(MOODE)

def test_invalid_saved_keys_use_the_shipped_capture(tmp_path):
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    (tmp_path / 'base_devices.yml').write_text('just text', encoding='utf-8')
    swap.ensure(MOODE)
    assert read_yaml(tmp_path / 'headbox.yml')['devices']['capture']['format'] == 'S16_LE'

def test_base_without_config_file(tmp_path):
    """ no moOde here: nothing to restore, no error """
    make_capture_swap(tmp_path, config=None).ensure(MOODE)

def test_alsa_without_config_file(tmp_path):
    with pytest.raises(SourceError, match='not readable'):
        make_capture_swap(tmp_path, config=None).ensure(USB)

@pytest.mark.parametrize('text', ['just text', 'title: Headbox\n', ': : :'])
def test_alsa_invalid_config_file(tmp_path, text):
    (tmp_path / 'headbox.yml').write_text(text, encoding='utf-8')
    with pytest.raises(SourceError):
        make_capture_swap(tmp_path, config=None).ensure(USB)

def test_write_in_place_keeps_the_file(tmp_path):
    """ same file (inode) and mode: moOde's owner www-data and 0666 stay """
    swap = make_capture_swap(tmp_path)
    file = tmp_path / 'headbox.yml'
    file.chmod(0o666)
    before = os.stat(file)
    swap.ensure(USB)
    after = os.stat(file)
    assert after.st_ino == before.st_ino
    assert stat.S_IMODE(after.st_mode) == stat.S_IMODE(before.st_mode)

def test_restore_base_cli(tmp_path, monkeypatch):
    """ the prerm: the base capture back without the server """
    import settings
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    monkeypatch.setattr(settings, 'CDSP_CONFIG', str(tmp_path / 'headbox.yml'))
    monkeypatch.setattr(settings, 'STATE_DIR', str(tmp_path))
    monkeypatch.setattr(settings, 'CONFIG_DIR', str(tmp_path))
    monkeypatch.setattr(settings, 'SHIPPED_CDSP_CONFIG', str(tmp_path / 'shipped.yml'))
    assert sources.restore_base_cli() == 0
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG

# ---- the handoff

class Fakes:
    """ systemctl, mpc and the port, recording the calls in order """

    def __init__(self, active=(), active_after_start=True, start_rc=0, stop_rc=0, mpc=True, mpd_state='playing',
                 port_open_polls=0, restarts_after_start=0):
        self.calls: list[str] = []
        self.active = set(active)
        self.active_after_start = active_after_start
        self.start_rc = start_rc
        self.stop_rc = stop_rc
        self.mpc = mpc
        self.mpd_state = mpd_state
        # how many polls the port stays open (the base CamillaDSP stopping), -1: never free
        self.port_open_polls = port_open_polls
        # NRestarts: 9 before (earlier runs), restarts_after_start more at the check (CamillaDSP failing at once)
        self.restarts = 9
        self.restarts_after_start = restarts_after_start
        self.shows = 0
        # the controls per card: the gadget has a pitch control, the TOSLINK receiver none
        self.controls = {'UAC2Gadget': ['Capture Pitch 1000000', 'Capture Rate'],
                         'sndrpihifiberry': ['Internal Clock Validity']}
        self.amixer: list[str] = []

    async def run(self, args: list[str], _timeout: float) -> tuple[int, str]:
        if args[0] == 'amixer':
            # amixer -c <card> controls: not in calls, the handoff order tests stay about systemctl and mpc
            self.amixer.append(args[2])
            if args[2] not in self.controls:
                return 1, f"Invalid card number '{args[2]}'."
            return 0, '\n'.join(f"numid={number},iface=PCM,name='{name}'"
                                 for number, name in enumerate(self.controls[args[2]], start=1))
        if args[0] == 'mpc':
            self.calls.append(f'mpc {args[1]}')
            if not self.mpc:
                raise FileNotFoundError('mpc')
            if args[1] == 'status':
                return 0, f'Artist - Title\n[{self.mpd_state}] #3/24   0:59/9:05 (10%)\nvolume: 81%'
            return 0, ''
        if args[1] == 'show':
            self.calls.append('show')
            self.shows += 1
            # the first show is right after the start, the second at the check
            restarts = self.restarts + (self.restarts_after_start if self.shows > 1 else 0)
            state = 'active' if args[-1] in self.active else 'activating'
            return 0, f'NRestarts={restarts}\nActiveState={state}'
        if args[1] == 'is-active':
            self.calls.append(f'is-active {args[2]}')
            return (0, 'active') if args[2] in self.active else (3, 'inactive')
        verb, units = args[2], args[3:]
        self.calls.append(f'{verb} {" ".join(units)}')
        if verb == 'start':
            if self.active_after_start:
                self.active.update(units)
            return self.start_rc, '' if self.start_rc == 0 else 'Access denied'
        if verb == 'stop':
            if self.stop_rc == 0:
                self.active.difference_update(units)
            return self.stop_rc, '' if self.stop_rc == 0 else 'Access denied'
        raise AssertionError(args)

    async def port_open(self, _host: str, _port: int) -> bool:
        self.calls.append('port?')
        if self.port_open_polls == 0:
            return False
        if self.port_open_polls > 0:
            self.port_open_polls -= 1
        return True

    async def sleep(self, _seconds: float):
        # the real time still passes for the port deadline: keep the loop short
        await asyncio.sleep(0)

USB_UNIT = 'headbox-source@usb.service'
SPDIF_UNIT = 'headbox-source@spdif.service'
ALL_UNITS = f'{USB_UNIT} {SPDIF_UNIT}'

def switcher(fakes: Fakes, tmp_path, source_config=True, configured=CONFIGURED) -> Switcher:
    swap = make_capture_swap(tmp_path, config=MOODE_CONFIG if source_config else None)
    return Switcher(configured, swap, 'mpc', '/configs/headbox.yml', str(tmp_path), '127.0.0.1', 1234,
                    run=fakes.run, is_port_open=fakes.port_open, sleep=fakes.sleep, systemctl='systemctl')

def capture_device(tmp_path):
    return read_yaml(tmp_path / 'headbox.yml')['devices']['capture'].get('device')

def test_alsa_handoff_order(tmp_path):
    fakes = Fakes(port_open_polls=2)
    was_playing = asyncio.run(switcher(fakes, tmp_path).select(USB, leaving=MOODE))
    assert fakes.calls == [f'is-active {USB_UNIT}', 'mpc status', 'mpc pause', f'stop {SPDIF_UNIT}', 'port?', 'port?',
                           'port?', f'start {USB_UNIT}', 'show', 'show']
    assert was_playing is True
    assert capture_device(tmp_path) == 'hw:UAC2Gadget'
    assert 'HEADBOX_SOURCE_DEVICE="hw:UAC2Gadget"' in (tmp_path / 'source-usb.env').read_text(encoding='utf-8')

@pytest.mark.parametrize('state', ['paused', 'stopped'])
def test_mpd_not_playing_is_left_alone(tmp_path, state):
    fakes = Fakes(mpd_state=state)
    was_playing = asyncio.run(switcher(fakes, tmp_path).select(USB, leaving=MOODE))
    assert 'mpc pause' not in fakes.calls and was_playing is False

def test_mpd_stop_option(tmp_path):
    fakes = Fakes()
    moode = SourceConfig('moode', 'moOde', STDIN, mpd='stop')
    asyncio.run(switcher(fakes, tmp_path, configured=[moode, USB]).select(USB, leaving=moode))
    assert 'mpc stop' in fakes.calls

def test_base_without_mpd_option(tmp_path):
    """ no mpd in sources.yml: MPD is left alone, the switch only waits for the port """
    fakes = Fakes()
    moode = SourceConfig('moode', 'moOde', STDIN)
    was_playing = asyncio.run(switcher(fakes, tmp_path, configured=[moode, USB]).select(USB, leaving=moode))
    assert not any(call.startswith('mpc') for call in fakes.calls) and was_playing is None

def test_startup_stops_mpd_without_resume(tmp_path):
    """ at startup with an Alsa source stored: MPD is paused, but there is nothing to resume later """
    fakes = Fakes()
    assert asyncio.run(switcher(fakes, tmp_path).select(USB, leaving=None)) is None
    assert 'mpc pause' in fakes.calls

def test_alsa_to_alsa(tmp_path):
    """ usb → spdif: MPD isn't touched, the usb unit is stopped """
    fakes = Fakes(active={USB_UNIT})
    asyncio.run(switcher(fakes, tmp_path).select(SPDIF, leaving=USB))
    assert fakes.calls[:3] == [f'is-active {SPDIF_UNIT}', f'stop {USB_UNIT}', 'port?']
    assert capture_device(tmp_path) == 'hw:sndrpihifiberry,0'

def test_alsa_already_running(tmp_path):
    """ after a backend restart: no handoff, but the source's capture in headbox.yml again (a package upgrade
        installed the shipped one) """
    fakes = Fakes(active={USB_UNIT})
    asyncio.run(switcher(fakes, tmp_path).select(USB))
    assert fakes.calls == [f'is-active {USB_UNIT}']
    assert capture_device(tmp_path) == 'hw:UAC2Gadget'

def test_alsa_without_mpc(tmp_path):
    """ no local MPD: the stop is skipped, the handoff goes on """
    fakes = Fakes(mpc=False)
    assert asyncio.run(switcher(fakes, tmp_path).select(USB, leaving=MOODE)) is None
    assert fakes.calls[:3] == [f'is-active {USB_UNIT}', 'mpc status', f'stop {SPDIF_UNIT}']

def test_alsa_port_never_free(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'PORT_FREE_TIMEOUT_S', 0.05)
    fakes = Fakes(port_open_polls=-1)
    with pytest.raises(SourceError, match='still in use'):
        asyncio.run(switcher(fakes, tmp_path).select(USB, leaving=MOODE))
    assert f'start {USB_UNIT}' not in fakes.calls
    # the base CamillaDSP may still be reading the file: not touched
    assert capture_device(tmp_path) is None

def test_alsa_start_refused(tmp_path):
    """ polkit refuses: systemctl fails """
    fakes = Fakes(start_rc=4)
    with pytest.raises(SourceError, match='Access denied'):
        asyncio.run(switcher(fakes, tmp_path).select(USB))

def test_alsa_restarted_since_start(tmp_path):
    """ RestartSec=1: active again at the check, but restarted: CamillaDSP fails at once (DAC busy) """
    fakes = Fakes(restarts_after_start=1)
    with pytest.raises(SourceError, match='keep running'):
        asyncio.run(switcher(fakes, tmp_path).select(USB))
    assert fakes.calls[-1] == f'stop {USB_UNIT}'

def test_alsa_doesnt_keep_running(tmp_path):
    """ DAC busy: the unit is restarting, it's stopped again """
    fakes = Fakes(active_after_start=False)
    with pytest.raises(SourceError, match='keep running'):
        asyncio.run(switcher(fakes, tmp_path).select(USB))
    assert fakes.calls[-1] == f'stop {USB_UNIT}'

def test_alsa_without_config(tmp_path):
    fakes = Fakes()
    with pytest.raises(SourceError, match='not readable'):
        asyncio.run(switcher(fakes, tmp_path, source_config=False).select(USB))
    assert f'start {USB_UNIT}' not in fakes.calls

def test_base_stops_units_and_restores(tmp_path):
    fakes = Fakes()
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(USB, leaving=MOODE))
    fakes.calls.clear()
    asyncio.run(switch.select(MOODE, leaving=USB))
    assert fakes.calls == [f'stop {ALL_UNITS}']
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG

def test_base_resumes_mpd(tmp_path):
    fakes = Fakes()
    asyncio.run(switcher(fakes, tmp_path).select(MOODE, leaving=USB, resume_mpd=True))
    assert fakes.calls == [f'stop {ALL_UNITS}', 'mpc play']

def test_base_stop_refused_still_restores(tmp_path):
    """ the file follows the source that is said to play; no play then """
    fakes = Fakes()
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(USB))
    fakes.stop_rc = 4
    with pytest.raises(SourceError):
        asyncio.run(switch.select(MOODE, resume_mpd=True))
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG
    assert 'mpc play' not in fakes.calls

def test_failed_start_then_base_restores(tmp_path):
    """ the handler goes back to the home source after a failed switch: the base capture back """
    fakes = Fakes(active_after_start=False)
    switch = switcher(fakes, tmp_path)
    with pytest.raises(SourceError):
        asyncio.run(switch.select(USB))
    asyncio.run(switch.select(MOODE))
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG

def test_startup_base_stops_a_leftover_unit(tmp_path):
    """ power loss during USB, usb removed from sources.yml since: the base capture back at startup """
    swap = make_capture_swap(tmp_path)
    swap.ensure(USB)
    fakes = Fakes(active={USB_UNIT})
    switch = Switcher([MOODE, USB], swap, 'mpc', 'x', str(tmp_path), '127.0.0.1', 1234, run=fakes.run,
                      systemctl='systemctl')
    asyncio.run(switch.select(MOODE))
    assert fakes.calls == [f'stop {USB_UNIT}']
    assert read_yaml(tmp_path / 'headbox.yml') == MOODE_CONFIG

# ---- a source waiting for its device (phase 10)

def test_select_without_start(tmp_path):
    """ the device isn't there: MPD paused, all units stopped (also its own, left from before), the capture
        swapped, no wait for the port and no start """
    fakes = Fakes(active={USB_UNIT}, port_open_polls=-1)
    was_playing = asyncio.run(switcher(fakes, tmp_path).select(USB, leaving=MOODE, start=False))
    assert fakes.calls == ['mpc status', 'mpc pause', f'stop {ALL_UNITS}']
    assert was_playing is True
    assert capture_device(tmp_path) == 'hw:UAC2Gadget'

def test_start_when_the_device_comes(tmp_path):
    fakes = Fakes(port_open_polls=1)
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(USB, leaving=MOODE, start=False))
    fakes.calls.clear()
    asyncio.run(switch.start(USB))
    assert fakes.calls == [f'is-active {USB_UNIT}', 'port?', 'port?', f'start {USB_UNIT}', 'show', 'show']
    assert 'HEADBOX_SOURCE_DEVICE="hw:UAC2Gadget"' in (tmp_path / 'source-usb.env').read_text(encoding='utf-8')

def test_start_already_running(tmp_path):
    fakes = Fakes(active={USB_UNIT})
    asyncio.run(switcher(fakes, tmp_path).start(USB))
    assert fakes.calls == [f'is-active {USB_UNIT}']

def test_start_fails(tmp_path):
    """ the card is there, the DAC busy: an error, the handler goes back to the home source """
    fakes = Fakes(active_after_start=False)
    with pytest.raises(SourceError, match='keep running'):
        asyncio.run(switcher(fakes, tmp_path).start(USB))
    assert fakes.calls[-1] == f'stop {USB_UNIT}'

def test_stop_when_the_device_goes(tmp_path):
    fakes = Fakes(active={USB_UNIT})
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(USB))
    asyncio.run(switch.stop(USB))
    assert fakes.calls[-1] == f'stop {USB_UNIT}' and USB_UNIT not in fakes.active
    # the capture stays: the source is still selected
    assert capture_device(tmp_path) == 'hw:UAC2Gadget'

# ---- the pitch control, detected at the switch

def resampler(tmp_path):
    return read_yaml(tmp_path / 'headbox.yml')['devices']['resampler']

def test_gadget_pitch_control_no_resampler(tmp_path):
    """ the configured source has no pitch set: it comes from the device's controls """
    fakes = Fakes()
    gadget = SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget')
    asyncio.run(switcher(fakes, tmp_path, configured=[MOODE, gadget]).select(gadget, leaving=MOODE))
    assert fakes.amixer == ['UAC2Gadget']
    assert resampler(tmp_path) is None
    assert gadget.pitch is False

def test_no_pitch_control_slip(tmp_path):
    fakes = Fakes()
    asyncio.run(switcher(fakes, tmp_path).select(SPDIF, leaving=MOODE))
    assert fakes.amixer == ['sndrpihifiberry']
    assert resampler(tmp_path) == {'type': 'Slip'}

@pytest.mark.parametrize('controls', [{}, {'UAC2Gadget': ['PCM Rate Shift 100000']}])
def test_unreadable_controls_or_loopback(tmp_path, controls):
    """ no card or no access: Slip, which works everywhere; the Loopback's rate shift counts as a pitch control """
    fakes = Fakes()
    fakes.controls = controls
    gadget = SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget')
    asyncio.run(switcher(fakes, tmp_path, configured=[MOODE, gadget]).select(gadget, leaving=MOODE))
    assert resampler(tmp_path) == (None if controls else {'type': 'Slip'})

def test_missing_linked_control_warns(tmp_path, caplog):
    """ HEADBOX_USB_VOLUME on, but the gadget wasn't made again with its volume control """
    fakes = Fakes()
    gadget = sources.with_gadget_capture([SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget')], '24', 'yes')[0]
    asyncio.run(switcher(fakes, tmp_path, configured=[MOODE, gadget]).select(gadget, leaving=MOODE))
    assert 'has no control "PCM Capture Volume"' in caplog.text
    caplog.clear()
    fakes.controls['UAC2Gadget'] += ['PCM Capture Volume', 'PCM Capture Switch']
    switch = switcher(fakes, tmp_path, configured=[MOODE, gadget])
    asyncio.run(switch.select(gadget, leaving=MOODE))
    assert 'has no control' not in caplog.text

def test_without_amixer(tmp_path):
    fakes = Fakes()
    switch = Switcher([MOODE, SPDIF], make_capture_swap(tmp_path), 'mpc', 'x', str(tmp_path), '127.0.0.1', 1234,
                      run=fakes.run, is_port_open=fakes.port_open, sleep=fakes.sleep, systemctl='systemctl',
                      amixer='/missing/amixer')
    original = fakes.run
    async def run(args, timeout):
        if args[0] == '/missing/amixer':
            raise FileNotFoundError(args[0])
        return await original(args, timeout)
    switch._run = run
    asyncio.run(switch.select(SPDIF, leaving=MOODE))
    assert resampler(tmp_path) == {'type': 'Slip'}

def test_pitch_detected_again_when_the_device_comes(tmp_path):
    """ selected without its card (Slip written), the start finds the pitch control: no resampler """
    fakes = Fakes()
    fakes.controls = {}
    gadget = SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget')
    switch = switcher(fakes, tmp_path, configured=[MOODE, gadget])
    asyncio.run(switch.select(gadget, leaving=MOODE, start=False))
    assert resampler(tmp_path) == {'type': 'Slip'}
    fakes.controls = {'UAC2Gadget': ['Capture Pitch 1000000']}
    asyncio.run(switch.start(gadget))
    assert resampler(tmp_path) is None

def test_pitch_read_once_per_session(tmp_path):
    """ a second switch to the same source reads nothing: the device's controls don't change """
    fakes = Fakes()
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(USB, leaving=MOODE))
    asyncio.run(switch.select(MOODE, leaving=USB))
    asyncio.run(switch.select(USB, leaving=MOODE))
    asyncio.run(switch.select(SPDIF, leaving=USB))
    asyncio.run(switch.select(USB, leaving=SPDIF))
    assert fakes.amixer == ['UAC2Gadget', 'sndrpihifiberry']
    assert resampler(tmp_path) is None

def test_failed_read_is_not_kept(tmp_path):
    """ the card wasn't there yet (the gadget at boot): Slip now, read again at the next switch """
    fakes = Fakes()
    fakes.controls = {}
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(USB, leaving=MOODE))
    assert resampler(tmp_path) == {'type': 'Slip'}
    fakes.controls = {'UAC2Gadget': ['Capture Pitch 1000000']}
    asyncio.run(switch.select(MOODE, leaving=USB))
    asyncio.run(switch.select(USB, leaving=MOODE))
    assert fakes.amixer == ['UAC2Gadget', 'UAC2Gadget']
    assert resampler(tmp_path) is None

def test_forget_pitch_when_the_card_went(tmp_path):
    """ another device on the same card number: read again after the card was gone """
    fakes = Fakes()
    switch = switcher(fakes, tmp_path)
    asyncio.run(switch.select(SPDIF, leaving=MOODE))
    assert resampler(tmp_path) == {'type': 'Slip'}
    switch.forget_pitch('spdif')
    fakes.controls['sndrpihifiberry'] = ['PCM Rate Shift 100000']
    asyncio.run(switch.select(MOODE, leaving=SPDIF))
    asyncio.run(switch.select(SPDIF, leaving=MOODE))
    assert fakes.amixer == ['sndrpihifiberry', 'sndrpihifiberry']
    assert resampler(tmp_path) is None

def test_pcm_device_never_read(tmp_path):
    fakes = Fakes()
    pcm = SourceConfig('pcm', 'Pcm', ALSA, device='dsnoop_in')
    asyncio.run(switcher(fakes, tmp_path, configured=[MOODE, pcm]).select(pcm, leaving=MOODE))
    assert fakes.amixer == []
    assert resampler(tmp_path) == {'type': 'Slip'}

def test_only_base_configured(tmp_path):
    """ no Alsa source: no systemctl call at all """
    fakes = Fakes()
    asyncio.run(switcher(fakes, tmp_path, configured=[MOODE]).select(MOODE))
    assert fakes.calls == []

def test_missing_command(tmp_path):
    """ no systemctl at all: a SourceError, not an OSError """
    async def run(_args, _timeout):
        raise FileNotFoundError('systemctl')
    switch = Switcher(CONFIGURED, make_capture_swap(tmp_path, config=None), 'mpc', 'x', str(tmp_path), '127.0.0.1', 1234,
                      run=run, systemctl='systemctl')
    with pytest.raises(SourceError):
        asyncio.run(switch.select(MOODE))

def test_real_port_check_closed_port():
    """ the real check against a port nothing listens on """
    async def free_port() -> int:
        server = await asyncio.start_server(lambda _r, _w: None, '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]
        server.close()
        await server.wait_closed()
        return port

    async def run():
        port = await free_port()
        return await sources.port_open('127.0.0.1', port)

    assert asyncio.run(run()) is False

def test_real_port_check_open_port():
    async def run():
        server = await asyncio.start_server(lambda _r, w: w.close(), '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]
        try:
            return await sources.port_open('127.0.0.1', port)
        finally:
            server.close()
            await server.wait_closed()

    assert asyncio.run(run()) is True
