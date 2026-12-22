# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The SourceManager with a fake Switcher: the switch, the fallback to the home source, a source waiting for its
    card (phase 10) and the MPD resume flag. No systemd, no mpc. """

import asyncio

from sourcemanager import SourceManager
from sources import SourceConfig, SourceError, STDIN, ALSA

MOODE = SourceConfig('moode', 'moOde', STDIN, mpd='stop')
USB = SourceConfig('usb', 'USB', ALSA, device='hw:UAC2Gadget')
SPDIF = SourceConfig('spdif', 'S/PDIF', ALSA, device='hw:CARD=Spdif,DEV=0')

class FakeSwitcher:
    def __init__(self):
        self.calls: list[tuple] = []
        self.fail: set[str] = set()
        self.was_playing: bool | None = True

    async def select(self, source, leaving=None, resume_mpd=False, start=True):
        self.calls.append(('select', source.id, resume_mpd, start))
        if source.id in self.fail:
            raise SourceError(f'{source.id} failed')
        return None if source.is_base else self.was_playing

    async def start(self, source):
        self.calls.append(('start', source.id))
        if source.id in self.fail:
            raise SourceError(f'{source.id} failed')

    async def stop(self, source):
        self.calls.append(('stop', source.id))

    def forget_pitch(self, source_id):
        self.calls.append(('forget_pitch', source_id))

def manager(tmp_path, cards: set[str] | None = None):
    """ cards: the ALSA cards that are there, None: all """
    switcher = FakeSwitcher()
    sent: list[tuple] = []
    homes: list[str] = []

    async def emit(key, value):
        sent.append((key, value))

    def absent(source):
        return None if cards is None or source.card is None or source.card in cards else f'no ALSA card {source.card}'

    sources = SourceManager([MOODE, USB, SPDIF], switcher, '127.0.0.1', emit, homes.append,
                            mpd_resume_file=str(tmp_path / 'mpd_resume'),
                            manages_local_units=lambda _host: True,
                            available_sources=lambda configured, _host: list(configured),
                            absent_reason=absent,
                            source_status=lambda configured: {source.id: absent(source) is None
                                                              for source in configured})
    return sources, switcher, sent, homes

def test_start_selects_the_stored_source(tmp_path):
    sources, switcher, sent, _homes = manager(tmp_path)
    asyncio.run(sources.start('usb'))
    assert sources.source is USB and ('select', 'usb', False, True) in switcher.calls
    assert ('sources', sources.infos()) in sent and ('source_selection', 'usb') in sent
    assert sources.alsa_source_playing() and not sources.cdsp_owns_main_fader()

def test_start_with_an_unknown_source_plays_home(tmp_path):
    sources, switcher, _sent, homes = manager(tmp_path)
    asyncio.run(sources.start('gone'))
    assert sources.source is MOODE and homes == [] and sources.cdsp_owns_main_fader()

def test_failed_switch_goes_back_home_and_stores_it(tmp_path):
    sources, switcher, sent, homes = manager(tmp_path)
    switcher.fail = {'spdif'}

    async def run():
        await sources.start('moode')
        await sources.switch(SPDIF, user=True)
    asyncio.run(run())
    assert sources.source is MOODE and homes == ['moode']
    assert switcher.calls[-1][:2] == ('select', 'moode')
    assert [value for key, value in sent if key == 'source_selection'][-1] == 'moode'

def test_mpd_resumes_only_on_a_switch_back_by_the_user(tmp_path):
    sources, switcher, _sent, _homes = manager(tmp_path)

    async def run():
        await sources.start('moode')
        await sources.switch(USB, user=True)
        assert (tmp_path / 'mpd_resume').exists()
        await sources.switch(MOODE, user=True)
    asyncio.run(run())
    assert ('select', 'moode', True, True) in switcher.calls
    assert not (tmp_path / 'mpd_resume').exists()

def test_waits_for_its_card_and_follows_it(tmp_path):
    cards: set[str] = set()
    sources, switcher, sent, _homes = manager(tmp_path, cards)

    async def run():
        await sources.start('moode')
        await sources.switch(USB, user=True)
        # selected without its card: the handoff without the start
        assert ('select', 'usb', False, False) in switcher.calls and not sources.alsa_source_playing()
        cards.add('UAC2Gadget')
        await sources.update()
        assert ('start', 'usb') in switcher.calls and sources.alsa_source_playing()
        cards.clear()
        await sources.update()
        assert ('stop', 'usb') in switcher.calls and ('forget_pitch', 'usb') in switcher.calls
    asyncio.run(run())
    assert sources.source is USB
    assert ('source_status', {'moode': True, 'usb': False, 'spdif': False}) in sent

def test_failed_start_of_a_waiting_source_goes_home(tmp_path):
    cards: set[str] = set()
    sources, switcher, _sent, homes = manager(tmp_path, cards)
    switcher.fail = {'usb'}

    async def run():
        await sources.start('usb')
        cards.add('UAC2Gadget')
        await sources.update()
    asyncio.run(run())
    assert sources.source is MOODE and homes == ['moode']
