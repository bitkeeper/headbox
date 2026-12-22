# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The room files (BRIR_PLAN.md phases 4 to 6): the url and file names in rooms.yml, the missing check,
    the download, from a local aiohttp test server (no internet), and the files of the other sample rates
"""

import asyncio
import io
import os
import stat
import wave
from os import path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import roomfiles
from selections import Room, load_rooms

ORIGINAL = [44100]

def wav_bytes(channels: int = 2, rate: int = 44100, frames: int = 100) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(3)
        handle.setframerate(rate)
        handle.writeframes(b'\0' * 3 * channels * frames)
    return buffer.getvalue()

def write(folder, name: str, content: bytes = b'x'):
    with open(path.join(folder, name), 'wb') as handle:
        handle.write(content)

def write_room(coeffs, name: str, rate: int = 44100, content: bytes = b'x'):
    """ a room file of rooms.yml at a rate in the rooms folder of coeffs """
    folder = path.join(coeffs, 'rooms')
    os.makedirs(folder, exist_ok=True)
    write(folder, roomfiles.rate_name(name, rate), content)

def room_files(coeffs) -> list[str]:
    return sorted(os.listdir(path.join(coeffs, 'rooms')))

def test_load_rooms_url_and_file_names(tmp_path):
    rooms_file = tmp_path / 'rooms.yml'
    rooms_file.write_text('''
- label: with url
  left: L1.wav
  right: R1.wav
  url: https://example.com/BRIRs/R01/
- label: invalid url
  left: L2.wav
  right: R2.wav
  url: ftp://example.com
- label: folder in the name
  left: ../L3.wav
  right: R3.wav
- label: not a wav, hidden
  left: L4.txt
  right: .R4.wav
- label: no url
  left: L6.WAV
  right: R6.wav
''', encoding='utf-8')
    rooms = load_rooms(str(rooms_file))
    assert [room.label for room in rooms] == ['with url', 'invalid url', 'no url']
    assert [room.url for room in rooms] == ['https://example.com/BRIRs/R01/', None, None]

def test_missing_rooms(tmp_path):
    write_room(tmp_path, 'L1.wav')
    write_room(tmp_path, 'R1.wav')
    write_room(tmp_path, 'L2.wav')
    write_room(tmp_path, 'R2.wav', content=b'')  # empty: missing
    write_room(tmp_path, 'L3.wav')
    write(tmp_path, 'L4.wav')                     # 0.2 name in coeffs: not used
    write(tmp_path, 'R4.wav')
    rooms = [Room('1', 'L1.wav', 'R1.wav'), Room('2', 'L2.wav', 'R2.wav'), Room('3', 'L3.wav', 'R3.wav'),
             Room('4', 'L4.wav', 'R4.wav')]
    assert roomfiles.missing_rooms(rooms, ORIGINAL, str(tmp_path)) == [False, True, True, True]
    # a missing file at another rate
    write_room(tmp_path, 'L1.wav', 48000)
    assert roomfiles.missing_rooms(rooms[:1], [44100, 48000], str(tmp_path)) == [True]
    write_room(tmp_path, 'R1.wav', 48000)
    assert roomfiles.missing_rooms(rooms[:1], [44100, 48000], str(tmp_path)) == [False]

def test_file_names():
    assert roomfiles.rate_name('BRIR_R01_P1_E0_A-30.wav', 48000) == 'BRIR_R01_P1_E0_A-30_48000.wav'
    assert roomfiles.rate_name('L6.WAV', 44100) == 'L6_44100.WAV'
    room = Room('1', 'BRIR_A-30.wav', 'BRIR_A30.wav')
    assert room.left_file.endswith('/rooms/BRIR_A-30_$samplerate$.wav')
    assert room.right_file.endswith('/rooms/BRIR_A30_$samplerate$.wav')

def test_room_rates():
    assert roomfiles.room_rates('48000,88200,96000') == [44100, 48000, 88200, 96000]
    assert roomfiles.room_rates(' 96000, 48000 96000,44100 ') == [44100, 48000, 96000]
    assert roomfiles.room_rates('48000,22050,abc,,192000') == [44100, 48000, 192000]
    assert roomfiles.room_rates('') == [44100]

def test_missing_downloads(tmp_path):
    write_room(tmp_path, 'L1.wav')
    rooms = [Room('1', 'L1.wav', 'R 1.wav', url='https://example.com/R01/'),
             Room('2', 'L2.wav', 'R2.wav'),                                     # no url
             Room('3', 'R 1.wav', 'R3.wav', url='https://example.com/R03')]      # shares R 1.wav
    assert roomfiles.missing_downloads(rooms, str(tmp_path)) == {
        'R 1.wav': 'https://example.com/R01/R%201.wav',
        'R3.wav': 'https://example.com/R03/R3.wav',
    }

async def serve(handler) -> TestServer:
    app = web.Application()
    app.router.add_get('/{room}/{name}', handler)
    server = TestServer(app)
    await server.start_server()
    return server

def test_download_missing(tmp_path):
    files = {'good.wav': wav_bytes(), 'mono.wav': wav_bytes(channels=1), 'rate.wav': wav_bytes(rate=48000),
             'junk.wav': b'not a wav file'}
    requested = []

    async def handler(request: web.Request):
        name = request.match_info['name']
        requested.append(name)
        if name not in files:
            raise web.HTTPNotFound()
        return web.Response(body=files[name])

    write_room(tmp_path, 'existing.wav', content=b'kept')
    write(tmp_path / 'rooms', '.good_44100.wav.part', b'interrupted')
    calls = []

    async def on_downloaded():
        calls.append(1)

    async def run():
        server = await serve(handler)
        try:
            url = str(server.make_url('/R01'))
            rooms = [Room('1', 'good.wav', 'existing.wav', url=url), Room('2', 'mono.wav', 'rate.wav', url=url),
                     Room('3', 'junk.wav', 'unknown.wav', url=url)]
            return await roomfiles.download_missing(rooms, on_downloaded, str(tmp_path), retry_limit_s=5,
                                                    first_delay_s=0.1)
        finally:
            await server.close()

    assert asyncio.run(run()) == (1, 4, 0)
    assert 'existing.wav' not in requested
    assert len(calls) == 1
    assert (tmp_path / 'rooms' / 'good_44100.wav').read_bytes() == files['good.wav']
    assert (tmp_path / 'rooms' / 'existing_44100.wav').read_bytes() == b'kept'
    assert room_files(tmp_path) == ['existing_44100.wav', 'good_44100.wav']  # no invalid file, no .part

def test_download_retries_until_the_limit(tmp_path):
    attempts = []

    async def handler(_request: web.Request):
        attempts.append(1)
        raise web.HTTPServiceUnavailable()

    async def run():
        server = await serve(handler)
        try:
            rooms = [Room('1', 'L.wav', 'R.wav', url=str(server.make_url('/R01')))]
            return await roomfiles.download_missing(rooms, None, str(tmp_path), retry_limit_s=0.5, first_delay_s=0.1)
        finally:
            await server.close()

    # attempts at 0, 0.1 and 0.3 s, the next at 0.7 s is after the limit; one request per round
    assert asyncio.run(run()) == (0, 0, 2)
    assert len(attempts) == 3
    assert room_files(tmp_path) == []

def test_download_without_connection(tmp_path):
    rooms = [Room('1', 'L.wav', 'R.wav', url='http://127.0.0.1:9/R01')]  # discard port, nothing listens
    result = asyncio.run(roomfiles.download_missing(rooms, None, str(tmp_path), retry_limit_s=0, first_delay_s=0.1))
    assert result == (0, 0, 2)

def test_download_without_folder(tmp_path):
    requested = []

    async def handler(request: web.Request):
        requested.append(request.match_info['name'])
        return web.Response(body=wav_bytes())

    async def run():
        server = await serve(handler)
        try:
            rooms = [Room('1', 'L.wav', 'R.wav', url=str(server.make_url('/R01')))]
            return await roomfiles.download_missing(rooms, None, str(tmp_path / 'no such folder'), retry_limit_s=5)
        finally:
            await server.close()

    # no folder: not downloaded, and not retried
    assert asyncio.run(run()) == (0, 2, 0)
    assert requested == []

def test_download_rooms_cli(tmp_path):
    async def handler(request: web.Request):
        if request.match_info['name'] == 'unknown.wav':
            raise web.HTTPNotFound()
        return web.Response(body=wav_bytes())

    coeffs = tmp_path / 'coeffs'
    coeffs.mkdir()
    rooms_file = tmp_path / 'rooms.yml'

    async def run(rooms: str, rates: str = '') -> int:
        server = await serve(handler)
        try:
            rooms_file.write_text(rooms.replace('URL', str(server.make_url('/R01'))), encoding='utf-8')
            # the cli runs its own event loop
            return await asyncio.to_thread(roomfiles.download_rooms_cli, str(rooms_file), str(coeffs), rates)
        finally:
            await server.close()

    assert asyncio.run(run('- {left: L.wav, right: R.wav, url: URL}')) == 0
    assert room_files(coeffs) == ['L_44100.wav', 'R_44100.wav']
    # a 404, and a room without url whose file is missing
    assert asyncio.run(run('- {left: L.wav, right: unknown.wav, url: URL}')) == 1
    assert asyncio.run(run('- {left: L.wav, right: R.wav}\n- {left: L.wav, right: N.wav}')) == 1

def test_download_mode():
    assert [roomfiles.download_mode(mode) for mode in ('auto', 'on', 'off', ' OFF ', 'yes', '')] == \
        ['auto', 'on', 'off', 'off', 'auto', 'auto']

def test_coeffs_dir_on_another_computer(tmp_path):
    """ without COEFFS_DIR on this computer: auto and off neither check nor download, on does both """
    here, elsewhere = str(tmp_path), str(tmp_path / 'not here')
    rooms = [Room('1', 'L.wav', 'R.wav', url='https://example.com/R01')]
    assert roomfiles.files_here(here) and not roomfiles.files_here(elsewhere)

    assert roomfiles.check_rooms(rooms, 'auto', ORIGINAL, here) == [True]
    assert roomfiles.check_rooms(rooms, 'off', ORIGINAL, here) == [True]
    assert roomfiles.check_rooms(rooms, 'on', ORIGINAL, here) == [True]
    assert roomfiles.check_rooms(rooms, 'auto', ORIGINAL, elsewhere) == [False]
    assert roomfiles.check_rooms(rooms, 'off', ORIGINAL, elsewhere) == [False]
    assert roomfiles.check_rooms(rooms, 'on', ORIGINAL, elsewhere) == [True]

    assert [roomfiles.download_enabled(mode, here) for mode in ('auto', 'on', 'off')] == [True, True, False]
    assert [roomfiles.download_enabled(mode, elsewhere) for mode in ('auto', 'on', 'off')] == [False, True, False]

def test_download_rooms_cli_without_coeffs_dir(tmp_path):
    rooms_file = tmp_path / 'rooms.yml'
    rooms_file.write_text('- {left: L.wav, right: R.wav, url: http://127.0.0.1:9/R01}', encoding='utf-8')
    assert roomfiles.download_rooms_cli(str(rooms_file), str(tmp_path / 'not here')) == 1
    assert not (tmp_path / 'not here').exists()

@pytest.mark.skipif(os.name != 'posix' or os.geteuid() == 0, reason='root can write in a read-only folder')
def test_download_not_writable(tmp_path):
    async def handler(_request: web.Request):
        return web.Response(body=wav_bytes())

    async def run():
        server = await serve(handler)
        try:
            rooms = [Room('1', 'L.wav', 'R.wav', url=str(server.make_url('/R01')))]
            return await roomfiles.download_missing(rooms, None, str(tmp_path), retry_limit_s=5)
        finally:
            await server.close()

    tmp_path.chmod(0o555)
    try:
        # a write error is not retried
        assert asyncio.run(run()) == (0, 2, 0)
    finally:
        tmp_path.chmod(0o755)

def test_missing_rate_files(tmp_path):
    write_room(tmp_path, 'L.wav')
    write_room(tmp_path, 'R.wav')
    write_room(tmp_path, 'R.wav', 48000)
    rooms = [Room('1', 'L.wav', 'R.wav'), Room('2', 'R.wav', 'N.wav')]  # shares R.wav, N.wav has no original
    assert roomfiles.missing_rate_files(rooms, [44100, 48000, 96000], str(tmp_path)) == [
        ('L.wav', 48000), ('L.wav', 96000), ('R.wav', 96000)]

needs_sox = pytest.mark.skipif(roomfiles.sox_command() is None, reason='sox is not installed')

def wav_info(file_name) -> tuple[int, int, int]:
    with wave.open(str(file_name), 'rb') as handle:
        return handle.getnchannels(), handle.getframerate(), handle.getsampwidth()

@needs_sox
def test_make_missing_rates(tmp_path):
    write_room(tmp_path, 'L.wav', content=wav_bytes(frames=2205))
    write_room(tmp_path, 'R.wav', content=wav_bytes(frames=2205))
    write_room(tmp_path, 'R.wav', 48000, b'kept')
    calls = []

    async def on_made():
        calls.append(1)

    rooms = [Room('1', 'L.wav', 'R.wav')]
    result = asyncio.run(roomfiles.make_missing_rates(rooms, [44100, 48000, 96000], on_made, str(tmp_path)))
    assert result == (3, 0)
    assert len(calls) == 3
    assert room_files(tmp_path) == ['L_44100.wav', 'L_48000.wav', 'L_96000.wav',
                                    'R_44100.wav', 'R_48000.wav', 'R_96000.wav']
    assert wav_info(tmp_path / 'rooms' / 'L_48000.wav') == (2, 48000, 3)
    assert wav_info(tmp_path / 'rooms' / 'R_96000.wav') == (2, 96000, 3)
    assert (tmp_path / 'rooms' / 'R_48000.wav').read_bytes() == b'kept'
    assert roomfiles.missing_rooms(rooms, [44100, 48000, 96000], str(tmp_path)) == [False]

@needs_sox
def test_make_missing_rates_sox_fails(tmp_path):
    write_room(tmp_path, 'L.wav', content=b'not a wav file')
    rooms = [Room('1', 'L.wav', 'R.wav')]
    assert asyncio.run(roomfiles.make_missing_rates(rooms, [44100, 48000], None, str(tmp_path))) == (0, 1)
    assert room_files(tmp_path) == ['L_44100.wav']  # no .part left

def test_make_missing_rates_without_sox(tmp_path, monkeypatch):
    monkeypatch.setattr(roomfiles, 'sox_command', lambda: None)
    write_room(tmp_path, 'L.wav', content=wav_bytes())
    rooms = [Room('1', 'L.wav', 'R.wav')]
    assert asyncio.run(roomfiles.make_missing_rates(rooms, [44100, 48000, 96000], None, str(tmp_path))) == (0, 2)
    assert room_files(tmp_path) == ['L_44100.wav']

@needs_sox
def test_download_rooms_cli_makes_the_rates(tmp_path):
    """ the originals already there (copied by hand, no url): only the other rates are made """
    coeffs = tmp_path / 'coeffs'
    write_room(coeffs, 'L.wav', content=wav_bytes(frames=2205))
    write_room(coeffs, 'R.wav', content=wav_bytes(frames=2205))
    rooms_file = tmp_path / 'rooms.yml'
    rooms_file.write_text('- {left: L.wav, right: R.wav}', encoding='utf-8')
    assert roomfiles.download_rooms_cli(str(rooms_file), str(coeffs), '48000') == 0
    assert room_files(coeffs) == ['L_44100.wav', 'L_48000.wav', 'R_44100.wav', 'R_48000.wav']
    # a missing original can't be made: exit code 1
    rooms_file.write_text('- {left: L.wav, right: N.wav}', encoding='utf-8')
    assert roomfiles.download_rooms_cli(str(rooms_file), str(coeffs), '48000') == 1

@pytest.mark.skipif(os.name != 'posix', reason='file modes')
def test_repair_rooms_dir(tmp_path):
    """ moOde's chmod 666 coeffs/* removes the execute bit of the rooms folder """
    write_room(tmp_path, 'L.wav')
    write_room(tmp_path, 'R.wav')
    rooms = tmp_path / 'rooms'
    (rooms / 'R_44100.wav').chmod(0o600)
    rooms.chmod(0o666)
    assert roomfiles.repair_rooms_dir(str(tmp_path))
    assert stat.S_IMODE(rooms.stat().st_mode) == 0o777  # only bits added
    assert stat.S_IMODE((rooms / 'R_44100.wav').stat().st_mode) == 0o644
    # nothing to repair any more, and no folder
    assert not roomfiles.repair_rooms_dir(str(tmp_path))
    assert not roomfiles.repair_rooms_dir(str(tmp_path / 'not here'))

def test_finish_part_file_not_readable(tmp_path):
    """ a part file that is gone is reported as not readable, not as a folder without write access """
    with pytest.raises(roomfiles.RoomFileError, match='not readable'):
        roomfiles.finish_part_file(str(tmp_path / '.L_44100.wav.part'), str(tmp_path / 'L_44100.wav'), 44100)

def test_finish_part_file_renames(tmp_path):
    part = tmp_path / '.L_44100.wav.part'
    part.write_bytes(wav_bytes())
    roomfiles.finish_part_file(str(part), str(tmp_path / 'L_44100.wav'), 44100)
    assert (tmp_path / 'L_44100.wav').exists() and not part.exists()

def test_finish_part_file_invalid_removed(tmp_path):
    part = tmp_path / '.L_48000.wav.part'
    part.write_bytes(wav_bytes())
    with pytest.raises(roomfiles.RoomFileError, match='44100 Hz'):
        roomfiles.finish_part_file(str(part), str(tmp_path / 'L_48000.wav'), 48000)
    assert not part.exists() and not (tmp_path / 'L_48000.wav').exists()
