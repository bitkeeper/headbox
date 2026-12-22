# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" The room files of rooms.yml in COEFFS_DIR/rooms (BRIR_PLAN.md phases 4 to 6): which rooms miss a file, the
    download of the missing originals from the url of their room, and the files for the other sample rates,
    made with sox from the originals. All in the background at startup.

    One file per room file name and sample rate: <stem>_<rate>.wav. The originals are 44100 Hz, the other
    rates are HEADBOX_ROOM_RATES. CamillaDSP picks the file of the rate it runs at ($samplerate$).

    Without network the download is retried with a growing delay until RETRY_LIMIT_S after the start,
    then it gives up until the next restart. A file that is not found, not a valid room file or can't be
    written is not retried, nor is a file sox can't make.

    CamillaDSP may run on another computer, COEFFS_DIR is then a folder there: without COEFFS_DIR on this
    computer nothing is checked, downloaded or made (HEADBOX_ROOM_DOWNLOAD auto, the default).
"""

from os import path
from typing import Awaitable, Callable
from urllib.parse import quote
import asyncio
import logging
import os
import shutil
import stat
import time
import wave

import aiohttp

from settings import COEFFS_DIR, ROOM_DOWNLOAD, ROOM_RATES
from selections import Room, load_rooms, rate_name, ROOMS_FILE, ROOMS_SUBDIR

# timeout of one file download (the files are about 130 kB)
DOWNLOAD_TIMEOUT_S = 30.0
# no retries after this time from the start of the download
RETRY_LIMIT_S = 300.0
# delay before the first retry, doubled after every retry
RETRY_FIRST_DELAY_S = 15.0
# timeout of one sox run (a 0.5 s file takes a fraction of a second)
SOX_TIMEOUT_S = 30.0

# format of the room files: 2 channels (left and right ear), the originals at 44.1 kHz
ROOM_CHANNELS = 2
ORIGINAL_RATE = 44100
# the other rates CamillaDSP may run at (the rates of alsa_cdsp in moOde)
ALLOWED_RATES = (48000, 88200, 96000, 176400, 192000, 352800, 384000)

# a download or a made file is written to .<name>.part and renamed when complete
PART_SUFFIX = '.part'

# the user of the service: the files --download-rooms writes as root are handed to it
SERVICE_USER = 'headbox'

# CamillaDSP runs as another user (mpd on moOde): it needs to open the folder and read the files
ROOMS_DIR_MODE = 0o755
ROOM_FILE_MODE = 0o644

class RoomFileError(Exception):
    """ the file can't be downloaded or made: not found, not a valid room file or not writable, retrying doesn't help """

class NetworkError(Exception):
    """ no connection, timeout or a server error: retried until RETRY_LIMIT_S """

DOWNLOAD_MODES = ('auto', 'on', 'off')

def download_mode(mode: str = ROOM_DOWNLOAD) -> str:
    """ HEADBOX_ROOM_DOWNLOAD checked: auto, on or off; another value is auto """
    if mode.strip().lower() in DOWNLOAD_MODES:
        return mode.strip().lower()
    logging.warning('HEADBOX_ROOM_DOWNLOAD "%s" is not auto, on or off: using auto', mode)
    return 'auto'

def room_rates(value: str = ROOM_RATES) -> list[int]:
    """ HEADBOX_ROOM_RATES checked: all rates of the room files, the original 44100 first, then the listed
        rates in ALLOWED_RATES, sorted and each once; another value is skipped with a warning
    """
    rates = {ORIGINAL_RATE}
    for item in value.replace(',', ' ').split():
        try:
            rate = int(item)
        except ValueError:
            rate = None
        if rate == ORIGINAL_RATE:
            continue
        if rate not in ALLOWED_RATES:
            logging.warning('HEADBOX_ROOM_RATES: "%s" is not one of %s, skipped', item,
                            ', '.join(str(rate) for rate in ALLOWED_RATES))
            continue
        rates.add(rate)
    return sorted(rates)

def files_here(coeffs_dir: str = COEFFS_DIR) -> bool:
    """ the room files are on this computer when COEFFS_DIR exists here, else CamillaDSP runs on another one
        (not detected from the CamillaDSP host: CamillaDSP is often not running)
    """
    return path.isdir(coeffs_dir)

def check_enabled(mode: str, coeffs_dir: str = COEFFS_DIR) -> bool:
    """ check the room files: always with on, else when COEFFS_DIR is on this computer """
    return mode == 'on' or files_here(coeffs_dir)

def download_enabled(mode: str, coeffs_dir: str = COEFFS_DIR) -> bool:
    """ download and make the missing room files: always with on, never with off, auto when COEFFS_DIR is here """
    return mode == 'on' or (mode == 'auto' and files_here(coeffs_dir))

def rooms_dir(coeffs_dir: str = COEFFS_DIR) -> str:
    """ the folder of the room files """
    return path.join(coeffs_dir, ROOMS_SUBDIR)

def is_missing(name: str, rate: int, coeffs_dir: str = COEFFS_DIR) -> bool:
    """ a room file is missing when it doesn't exist or is empty """
    try:
        return path.getsize(path.join(rooms_dir(coeffs_dir), rate_name(name, rate))) == 0
    except OSError:
        return True

def missing_rooms(rooms: list[Room], rates: list[int], coeffs_dir: str = COEFFS_DIR) -> list[bool]:
    """ per room: True when its left or right file is missing at one of the rates """
    return [any(is_missing(name, rate, coeffs_dir) for name in (room.left, room.right) for rate in rates)
            for room in rooms]

def check_rooms(rooms: list[Room], mode: str, rates: list[int], coeffs_dir: str = COEFFS_DIR) -> list[bool]:
    """ the missing state of the room view: missing_rooms, or all False when the files aren't checked """
    if not check_enabled(mode, coeffs_dir):
        return [False] * len(rooms)
    return missing_rooms(rooms, rates, coeffs_dir)

def room_file_names(rooms: list[Room]) -> list[str]:
    """ the left and right files of all rooms, each once """
    return list(dict.fromkeys(name for room in rooms for name in (room.left, room.right)))

def missing_downloads(rooms: list[Room], coeffs_dir: str = COEFFS_DIR) -> dict[str, str]:
    """ the missing originals of the rooms with a url: file name → download url, each file once
        (a file of two rooms is downloaded from the url of the first)
    """
    downloads: dict[str, str] = {}
    for room in rooms:
        if room.url is None:
            continue
        for name in (room.left, room.right):
            if name not in downloads and is_missing(name, ORIGINAL_RATE, coeffs_dir):
                downloads[name] = f'{room.url.rstrip("/")}/{quote(name)}'
    return downloads

def missing_rate_files(rooms: list[Room], rates: list[int], coeffs_dir: str = COEFFS_DIR) -> list[tuple[str, int]]:
    """ the missing files of the other rates whose original is there: (file name, rate), each once """
    return [(name, rate) for name in room_file_names(rooms) if not is_missing(name, ORIGINAL_RATE, coeffs_dir)
            for rate in rates if rate != ORIGINAL_RATE and is_missing(name, rate, coeffs_dir)]

def make_rooms_dir(coeffs_dir: str = COEFFS_DIR):
    """ create the rooms folder when it is missing, RoomFileError when that's not possible """
    try:
        os.makedirs(rooms_dir(coeffs_dir), exist_ok=True)
    except OSError as exp:
        raise RoomFileError(f'folder "{rooms_dir(coeffs_dir)}" can\'t be created (permissions, ReadWritePaths= of '
                            f'the service): {exp.strerror}') from None

def add_mode(file_name: str, needed: int) -> bool:
    """ add the missing bits of needed to the mode of file_name, :return: True when the mode was changed """
    try:
        mode = stat.S_IMODE(os.stat(file_name).st_mode)
        if mode & needed == needed:
            return False
        os.chmod(file_name, mode | needed)
    except OSError as exp:
        logging.warning('room files: couldn\'t repair the mode of "%s": %s', file_name, exp)
        return False
    logging.warning('room files: "%s" had mode %o, set to %o so CamillaDSP can read it', file_name, mode,
                    mode | needed)
    return True

def repair_rooms_dir(coeffs_dir: str = COEFFS_DIR) -> bool:
    """ give the rooms folder and its files back the access CamillaDSP (another user) needs. moOde runs
        chmod 666 coeffs/* (fixFileRights in cdsp.php), which removes the execute bit of the folder, and then
        CamillaDSP can't open any room file ("Permission denied"). Only adds the missing bits.
        :return: True when a mode was changed
    """
    folder = rooms_dir(coeffs_dir)
    if not path.isdir(folder):
        return False
    # first the folder: without its execute bit its files can't be checked
    repaired = add_mode(folder, ROOMS_DIR_MODE)
    try:
        names = os.listdir(folder)
    except OSError:
        return repaired
    for name in names:
        file_name = path.join(folder, name)
        if path.isfile(file_name) and add_mode(file_name, ROOM_FILE_MODE):
            repaired = True
    return repaired

def remove_part_files(coeffs_dir: str = COEFFS_DIR):
    """ remove downloads and made files that were interrupted (a restart or power loss) """
    folder = rooms_dir(coeffs_dir)
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        if name.startswith('.') and name.endswith(PART_SUFFIX):
            try:
                os.remove(path.join(folder, name))
            except OSError as exp:
                logging.warning('room files: couldn\'t remove the interrupted file "%s": %s', name, exp)

def part_file(name: str, rate: int, coeffs_dir: str = COEFFS_DIR) -> str:
    return path.join(rooms_dir(coeffs_dir), f'.{rate_name(name, rate)}{PART_SUFFIX}')

def check_room_file(file_name: str, rate: int = ORIGINAL_RATE):
    """ a valid WAV file with ROOM_CHANNELS channels at rate, else RoomFileError """
    try:
        with wave.open(file_name, 'rb') as handle:
            channels, file_rate, frames = handle.getnchannels(), handle.getframerate(), handle.getnframes()
    except (wave.Error, EOFError) as exp:
        raise RoomFileError(f'not a valid WAV file: {exp}') from None
    if channels != ROOM_CHANNELS or file_rate != rate or frames == 0:
        raise RoomFileError(f'{channels} channels at {file_rate} Hz with {frames} samples, '
                            f'expected {ROOM_CHANNELS} channels at {rate} Hz')

def finish_part_file(part: str, target: str, rate: int):
    """ check the part file and rename it, so CamillaDSP never reads a half or invalid file; the part file is
        always removed
    """
    try:
        try:
            check_room_file(part, rate)
        except OSError as exp:
            raise RoomFileError(f'"{part}" not readable: {exp.strerror or exp}') from None
        try:
            os.replace(part, target)
        except OSError as exp:
            raise RoomFileError(f'not writable in "{path.dirname(target)}" (permissions, ReadWritePaths= of the '
                                f'service): {exp.strerror}') from None
    finally:
        if path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass

def store_room_file(content: bytes, name: str, coeffs_dir: str = COEFFS_DIR):
    """ store a downloaded original: write to .<name>.part, check it and rename it """
    part = part_file(name, ORIGINAL_RATE, coeffs_dir)
    try:
        with open(part, 'wb') as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exp:
        remove_part_file(part)
        raise RoomFileError(f'not writable in "{rooms_dir(coeffs_dir)}" (permissions, ReadWritePaths= of the '
                            f'service): {exp.strerror}') from None
    finish_part_file(part, path.join(rooms_dir(coeffs_dir), rate_name(name, ORIGINAL_RATE)), ORIGINAL_RATE)

async def download(session: aiohttp.ClientSession, url: str) -> bytes:
    """ the content of url; RoomFileError when the server says it doesn't exist, NetworkError otherwise """
    try:
        async with session.get(url) as response:
            if response.status >= 500:
                raise NetworkError(f'http {response.status}')
            if response.status != 200:
                raise RoomFileError(f'http {response.status}')
            return await response.read()
    except aiohttp.ClientConnectorCertificateError:
        # the clock of the Pi may be set later (no rtc), so retry
        raise NetworkError('certificate not accepted, check the date and time of the Pi') from None
    except (aiohttp.ClientError, asyncio.TimeoutError) as exp:
        raise NetworkError(str(exp) or type(exp).__name__) from None

async def download_missing(rooms: list[Room], on_downloaded: Callable[[], Awaitable[None]] | None = None,
                           coeffs_dir: str = COEFFS_DIR, retry_limit_s: float = RETRY_LIMIT_S,
                           first_delay_s: float = RETRY_FIRST_DELAY_S) -> tuple[int, int, int]:
    """ download the missing originals of the rooms with a url, on_downloaded is awaited after every file.
        Without network all files are retried with a growing delay, until retry_limit_s after the start.
        :return: the number of files downloaded, failed and still missing (no network)
    """
    await asyncio.to_thread(remove_part_files, coeffs_dir)
    pending = await asyncio.to_thread(missing_downloads, rooms, coeffs_dir)
    if not pending:
        return 0, 0, 0
    if not path.isdir(coeffs_dir):
        # HEADBOX_ROOM_DOWNLOAD on without the folder: don't download what can't be stored
        logging.warning('room files: %d files missing, not downloaded: folder "%s" doesn\'t exist (HEADBOX_COEFFS_DIR)',
                        len(pending), coeffs_dir)
        return 0, len(pending), 0
    try:
        await asyncio.to_thread(make_rooms_dir, coeffs_dir)
    except RoomFileError as exp:
        logging.warning('room files: %d files missing, not downloaded: %s', len(pending), exp)
        return 0, len(pending), 0
    logging.info('room files: downloading %d missing files to "%s"', len(pending), rooms_dir(coeffs_dir))

    downloaded, failed = 0, 0
    deadline = time.monotonic() + retry_limit_s
    delay = first_delay_s
    timeout = aiohttp.ClientTimeout(total=DOWNLOAD_TIMEOUT_S)
    while True:
        network_error = ''
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for name, url in list(pending.items()):
                try:
                    content = await download(session, url)
                    await asyncio.to_thread(store_room_file, content, name, coeffs_dir)
                except NetworkError as exp:
                    # all files go to the same few servers: stop this round, retry them all later
                    network_error = str(exp)
                    break
                except RoomFileError as exp:
                    logging.warning('room files: "%s" from %s failed, not retried: %s', name, url, exp)
                    failed += 1
                else:
                    logging.info('room files: "%s" downloaded', rate_name(name, ORIGINAL_RATE))
                    downloaded += 1
                    if on_downloaded is not None:
                        await on_downloaded()
                del pending[name]

        if not pending or time.monotonic() + delay > deadline:
            break
        logging.info('room files: no download (%s), retry in %.0f s', network_error, delay)
        await asyncio.sleep(delay)
        delay *= 2

    if pending:
        logging.warning('room files: no download (%s), %d files still missing, not retried any more',
                        network_error, len(pending))
    logging.info('room files: %d downloaded, %d failed, %d still missing', downloaded, failed, len(pending))
    return downloaded, failed, len(pending)

def sox_command() -> str | None:
    """ the sox program, None when it isn't installed """
    return shutil.which('sox')

async def resample(sox: str, name: str, rate: int, coeffs_dir: str = COEFFS_DIR):
    """ make the file of name at rate from the original with sox: high quality, 24 bit, the 2 channels kept.
        Written to the part file, checked and renamed; RoomFileError when sox fails
    """
    source = path.join(rooms_dir(coeffs_dir), rate_name(name, ORIGINAL_RATE))
    part = part_file(name, rate, coeffs_dir)
    # -t wav: the part file has no .wav extension
    process = await asyncio.create_subprocess_exec(
        sox, source, '-t', 'wav', '-b', '24', part, 'rate', '-v', str(rate),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), SOX_TIMEOUT_S)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        await asyncio.to_thread(remove_part_file, part)
        raise RoomFileError(f'sox took longer than {SOX_TIMEOUT_S:.0f} s') from None
    message = stderr.decode(errors='replace').strip()
    if process.returncode != 0:
        await asyncio.to_thread(remove_part_file, part)
        raise RoomFileError(f'sox failed ({process.returncode}): {message}')
    if 'clip' in message.lower():
        logging.warning('room files: "%s" clipped by sox: %s', rate_name(name, rate), message)
    await asyncio.to_thread(finish_part_file, part, path.join(rooms_dir(coeffs_dir), rate_name(name, rate)), rate)

def remove_part_file(part: str):
    """ remove a part file sox didn't finish """
    try:
        os.remove(part)
    except OSError:
        pass

async def make_missing_rates(rooms: list[Room], rates: list[int], on_made: Callable[[], Awaitable[None]] | None = None,
                             coeffs_dir: str = COEFFS_DIR) -> tuple[int, int]:
    """ make the missing files of the other rates from the originals with sox, one at a time,
        on_made is awaited after every file
        :return: the number of files made and failed (also the files not made because sox is missing)
    """
    pending = await asyncio.to_thread(missing_rate_files, rooms, rates, coeffs_dir)
    if not pending:
        return 0, 0
    sox = sox_command()
    if sox is None:
        logging.warning('room files: sox not found, %d files of other sample rates not made: only 44100 Hz room '
                        'files (install sox, or empty HEADBOX_ROOM_RATES)', len(pending))
        return 0, len(pending)
    logging.info('room files: making %d files of other sample rates with sox', len(pending))
    made, failed = 0, 0
    for name, rate in pending:
        try:
            await resample(sox, name, rate, coeffs_dir)
        except (RoomFileError, OSError) as exp:
            logging.warning('room files: "%s" not made, not retried: %s', rate_name(name, rate), exp)
            failed += 1
        else:
            logging.info('room files: "%s" made', rate_name(name, rate))
            made += 1
            if on_made is not None:
                await on_made()
    logging.info('room files: %d made, %d failed', made, failed)
    return made, failed

async def update_room_files(rooms: list[Room], rates: list[int], on_change: Callable[[], Awaitable[None]] | None = None,
                            coeffs_dir: str = COEFFS_DIR, retry_limit_s: float = RETRY_LIMIT_S,
                            first_delay_s: float = RETRY_FIRST_DELAY_S):
    """ repair the modes moOde may have changed, download the missing originals, then make the missing files of
        the other rates (also of the originals that were already there), on_change is awaited after every new file
    """
    await asyncio.to_thread(repair_rooms_dir, coeffs_dir)
    await download_missing(rooms, on_change, coeffs_dir, retry_limit_s, first_delay_s)
    if path.isdir(rooms_dir(coeffs_dir)):
        await make_missing_rates(rooms, rates, on_change, coeffs_dir)

def hand_to_service_user(coeffs_dir: str = COEFFS_DIR):
    """ run as root (sudo --download-rooms): give the rooms folder and its files to the service user, so the
        service can add files later; nothing happens without root or without that user
    """
    if not hasattr(os, 'geteuid') or os.geteuid() != 0:
        return
    import pwd
    try:
        user = pwd.getpwnam(SERVICE_USER)
    except KeyError:
        return
    folder = rooms_dir(coeffs_dir)
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for file_name in [folder, *(path.join(folder, name) for name in names)]:
        try:
            os.chown(file_name, user.pw_uid, user.pw_gid)
        except OSError as exp:
            logging.warning('room files: couldn\'t give "%s" to the user %s: %s', file_name, SERVICE_USER, exp)

def download_rooms_cli(rooms_file: str = ROOMS_FILE, coeffs_dir: str = COEFFS_DIR, rates_value: str = ROOM_RATES) -> int:
    """ main.py --download-rooms: download the missing originals once, without retries, and make the files of
        the other rates
        :return: the exit code, 0 when no room file is missing afterwards (also of a room without url), else 1
    """
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    # an explicit request: HEADBOX_ROOM_DOWNLOAD is ignored, but without the folder there is nothing to do
    if not files_here(coeffs_dir):
        logging.error('room folder "%s" doesn\'t exist on this computer (HEADBOX_COEFFS_DIR): is CamillaDSP '
                      'installed, or does it run on another computer?', coeffs_dir)
        return 1
    rooms = load_rooms(rooms_file)
    rates = room_rates(rates_value)
    asyncio.run(update_room_files(rooms, rates, coeffs_dir=coeffs_dir, retry_limit_s=0))
    hand_to_service_user(coeffs_dir)
    missing = [room.label for room, room_missing in zip(rooms, missing_rooms(rooms, rates, coeffs_dir)) if room_missing]
    if missing:
        logging.error('rooms with missing files in "%s": %s', rooms_dir(coeffs_dir), ', '.join(missing))
        return 1
    return 0
