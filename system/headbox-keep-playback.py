#!/usr/bin/python3

# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

"""Keep the output device of headbox.yml on a package upgrade (docs/DEBIAN_PACKAGE_PLAN.md, 10).

    headbox-keep-playback.py <shipped> <current> <output>

Writes the shipped headbox.yml to <output>, with devices.playback.device and .format of the
current one (moOde's Apply sets them for the selected DAC); channels, type and the rest come from
the shipped file. Also devices.capture.format when both captures are Stdin: moOde writes it too
(alsa_cdsp overrides it with -f, so it only matters for the comparison below). Without anything to
carry over (no current file, the same device) the shipped file is copied as it is, comments
included; otherwise it is written through YAML, as moOde and the CamillaDSP GUI write it when they
save. A local change is what the current file has and the new one hasn't: a key with another value
or an extra key. Keys only in the shipped file aren't: moOde and the GUI leave out the ones with a
null or default value when they save.

Exit status, for the package's postinst:
  0  done, the current file had no other local changes (or there was none)
  3  done, the current file has other local changes (or can't be read): keep it as .dpkg-old
  2  usage error
Never fails the upgrade on the current file: when it can't be used, <output> is the shipped file.
"""

import copy
import sys

import yaml

# what moOde's Apply writes for the selected DAC
KEPT_KEYS = ('device', 'format')
STDIN = 'Stdin'

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_LOCAL_CHANGES = 3


def log(message: str):
    print(f'headbox: {message}', file=sys.stderr)


def playback_of(config) -> dict | None:
    devices = config.get('devices') if isinstance(config, dict) else None
    playback = devices.get('playback') if isinstance(devices, dict) else None
    return playback if isinstance(playback, dict) else None


def capture_of(config) -> dict | None:
    devices = config.get('devices') if isinstance(config, dict) else None
    capture = devices.get('capture') if isinstance(devices, dict) else None
    return capture if isinstance(capture, dict) else None


def local_changes(current, expected) -> bool:
    """ whether the current config has something the expected one hasn't: a key with another value, or a key
        expected doesn't have (except with null). Keys only in expected don't count: moOde and the CamillaDSP GUI
        leave out the ones with a null or default value when they save """
    if isinstance(current, dict) and isinstance(expected, dict):
        for key, value in current.items():
            if key not in expected:
                if value is not None:
                    return True
            elif local_changes(value, expected[key]):
                return True
        return False
    if isinstance(current, list) and isinstance(expected, list):
        return len(current) != len(expected) or any(local_changes(a, b) for a, b in zip(current, expected))
    return current != expected


def merge(shipped: dict, current) -> dict | None:
    """ the shipped config with the current output device (and the Stdin capture's format), None when there is
        nothing to carry over """
    current_playback = playback_of(current)
    shipped_playback = playback_of(shipped)
    if current_playback is None or shipped_playback is None:
        return None
    kept = {key: current_playback[key] for key in KEPT_KEYS if key in current_playback}
    current_capture, shipped_capture = capture_of(current), capture_of(shipped)
    kept_capture = {}
    if (current_capture and shipped_capture and current_capture.get('type') == STDIN
            and shipped_capture.get('type') == STDIN and 'format' in current_capture):
        kept_capture = {'format': current_capture['format']}
    if (all(shipped_playback.get(key) == value for key, value in kept.items())
            and all(shipped_capture.get(key) == value for key, value in kept_capture.items())):
        return None
    merged = copy.deepcopy(shipped)
    playback_of(merged).update(kept)
    if kept_capture:
        capture_of(merged).update(kept_capture)
    return merged


def keep_playback(shipped_path: str, current_path: str, output_path: str) -> int:
    with open(shipped_path, encoding='utf-8') as handle:
        shipped_text = handle.read()
    shipped = yaml.safe_load(shipped_text)

    try:
        with open(current_path, encoding='utf-8') as handle:
            current = yaml.safe_load(handle)
    except FileNotFoundError:
        # the first install: the shipped device, set it once in moOde (README)
        current = None
        status = EXIT_OK
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exp:
        log(f'"{current_path}" not readable, its output device isn\'t kept: {exp}')
        current = None
        status = EXIT_LOCAL_CHANGES
    else:
        status = None

    merged = merge(shipped, current) if current is not None else None
    with open(output_path, 'w', encoding='utf-8') as handle:
        if merged is None:
            handle.write(shipped_text)
        else:
            yaml.safe_dump(merged, handle, sort_keys=False, default_flow_style=False, allow_unicode=True)

    if merged is not None:
        playback = playback_of(merged)
        log(f'kept the output device {playback.get("device")} (format {playback.get("format")})')
    elif current is not None and playback_of(current) is None:
        log(f'"{current_path}" has no devices.playback: the shipped output device')
    if status is not None:
        return status
    # other local changes: anything that differs from the shipped file with the kept device
    expected = merged if merged is not None else shipped
    return EXIT_LOCAL_CHANGES if local_changes(current, expected) else EXIT_OK


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    return keep_playback(argv[1], argv[2], argv[3])


if __name__ == '__main__':
    sys.exit(main(sys.argv))
