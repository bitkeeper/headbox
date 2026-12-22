# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" AutoEq import (PEQ_PLAN.md phase 4): search the recommended results of AutoEq and convert the
    ParametricEQ.txt of a result into a profile.
    Nothing of AutoEq is bundled: the list of recommended results (results/README.md, ~6000 lines) is
    downloaded once and cached as is in autoeq/README.md in the state folder; a search reads it line by line, so
    nothing stays in memory. The ParametricEQ.txt of a result is downloaded when it is imported.
    The source is HEADBOX_AUTOEQ_URL: the AutoEq results on GitHub, or a local directory (a clone,
    for development without internet).
"""

from dataclasses import dataclass
from datetime import date
from os import path
from typing import Iterable
from urllib.parse import quote, unquote
import asyncio
import os
import re

import aiohttp

from settings import STATE_DIR, AUTOEQ_URL
from peq import (PeqBand, PeqProfile, parse_band, parse_preamp, validate_name, auto_name, BAND_COUNT, DEFAULT_BANDS,
                 NAME_MAX_LENGTH)
from values import is_url

CACHE_DIR = path.join(STATE_DIR, 'autoeq')
LIST_NAME = 'README.md'
LIST_FILE = path.join(CACHE_DIR, LIST_NAME)

MAX_RESULTS = 50
MIN_QUERY_LENGTH = 2
FETCH_TIMEOUT_S = 10.0

class AutoEqError(Exception):
    """ a search or import that failed, the message is shown in the ui """

@dataclass(frozen=True)
class AutoEqEntry:
    """ a result of the recommended list: results/<source>/<rig>/<model> """
    model: str
    path: str
    """ url decoded, relative to the results directory """
    source: str
    rig: str

    @property
    def parametric_eq_path(self) -> str:
        return f'{self.path}/{self.path.rsplit("/", 1)[-1]} ParametricEQ.txt'

def parse_line(line: str) -> AutoEqEntry | None:
    """ an entry from a line of the list, `- [model](./source/rig/model)`; None for the other lines """
    line = line.strip()
    if not line.startswith('- [') or not line.endswith(')') or '](./' not in line:
        return None
    split = line.index('](./')
    model = line[3:split]
    result_path = unquote(line[split + 4:-1])
    parts = result_path.split('/')
    if len(parts) != 3 or not all(parts) or '..' in parts:
        return None
    return AutoEqEntry(model, result_path, parts[0], parts[1])

_NOT_ALNUM = re.compile(r'[^a-z0-9]+')

def normalise(text: str) -> str:
    """ lower case letters and digits only: 'HD-800 S' → 'hd800s' """
    return _NOT_ALNUM.sub('', text.lower())

def _word_starts(text: str) -> list[int]:
    """ the positions in normalise(text) where a word of text starts """
    starts, pos = [], 0
    for word in _NOT_ALNUM.split(text.lower()):
        if word:
            starts.append(pos)
            pos += len(word)
    return starts

def _tier(model_norm: str, starts: list[int], whole: str) -> int:
    """ 0: the model is the query, with or without the brand (its first word); 1: the query is in it
        from the start to the end of words; 2: the query is in it in one piece; 3: only word by word
    """
    if model_norm == whole or (len(starts) > 1 and model_norm[starts[1]:] == whole):
        return 0
    ends = set(starts[1:]) | {len(model_norm)}
    if any(model_norm.startswith(whole, start) and start + len(whole) in ends for start in starts):
        return 1
    return 2 if whole in model_norm else 3

def search(lines: Iterable[str], query: str) -> list[AutoEqEntry]:
    """ the entries whose model contains every word of the query (compared normalised). Ordered by
        how well the whole query matches (`_tier`: 'Sennheiser HD 800 S' before 'HD 800 (sample 1)'
        for 'hd 800 s'), then the fewest words matching inside a word instead of at its start, then
        the shortest name, then alphabetical; at most MAX_RESULTS. Reads the lines once and keeps
        only the matches.
    """
    words = [word for word in (normalise(part) for part in query.split()) if word]
    whole = ''.join(words)
    if len(whole) < MIN_QUERY_LENGTH:
        return []
    matches: list[tuple[tuple[int, int, int], str, AutoEqEntry]] = []
    for line in lines:
        # the model is the link text: check it before taking the line apart
        if not line.startswith('- [') or '](./' not in line:
            continue
        model_norm = normalise(line[3:line.index('](./')])
        if not all(word in model_norm for word in words):
            continue
        entry = parse_line(line)
        if entry is None:
            continue
        starts = _word_starts(entry.model)
        # words that match somewhere else than at the start of a word
        inside = sum(1 for word in words
                     if not any(model_norm.startswith(word, start) for start in starts))
        matches.append(((_tier(model_norm, starts, whole), inside, len(model_norm)), entry.model.lower(), entry))
    matches.sort(key=lambda match: (match[0], match[1]))
    return [entry for _, _, entry in matches[:MAX_RESULTS]]

def search_file(list_file: str, query: str) -> list[AutoEqEntry]:
    with open(list_file, encoding='utf-8') as handle:
        return search(handle, query)

def find_entry(lines: Iterable[str], result_path: str) -> AutoEqEntry | None:
    """ the entry of a result path, only paths of the list are imported """
    for line in lines:
        if result_path in unquote(line) and (entry := parse_line(line)) is not None and entry.path == result_path:
            return entry
    return None

def find_entry_in_file(list_file: str, result_path: str) -> AutoEqEntry | None:
    with open(list_file, encoding='utf-8') as handle:
        return find_entry(handle, result_path)

def list_cached(list_file: str = LIST_FILE) -> bool:
    """ whether the list is downloaded """
    return path.isfile(list_file)

def list_date(list_file: str = LIST_FILE) -> str | None:
    """ date of the cached list (its file date), None when there is none """
    try:
        return date.fromtimestamp(os.stat(list_file).st_mtime).isoformat()
    except OSError:
        return None

async def fetch(relative_path: str, source: str = AUTOEQ_URL) -> str:
    """ a file of the AutoEq results, from the url or the local directory of `source` """
    if not is_url(source):
        file_name = path.join(source, *relative_path.split('/'))
        try:
            return await asyncio.to_thread(_read_text, file_name)
        except FileNotFoundError:
            raise AutoEqError('not found, refresh the list') from None
        except OSError as exp:
            raise AutoEqError(f'not readable: {exp.strerror}') from None

    url = f'{source.rstrip("/")}/{quote(relative_path)}'
    try:
        timeout = aiohttp.ClientTimeout(total=FETCH_TIMEOUT_S)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as response:
                if response.status == 404:
                    raise AutoEqError('not found, refresh the list')
                if response.status != 200:
                    raise AutoEqError(f'download failed: http {response.status}')
                return await response.text(encoding='utf-8')
    except aiohttp.ClientConnectorCertificateError:
        raise AutoEqError('certificate not accepted: check the date and time of the Pi') from None
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise AutoEqError('download failed: no connection to the AutoEq results') from None

def _read_text(file_name: str) -> str:
    with open(file_name, encoding='utf-8') as handle:
        return handle.read()

_PREAMP = re.compile(r'^Preamp:\s*(-?[\d.]+)\s*dB', re.IGNORECASE)
_FILTER = re.compile(r'^Filter\s+\d+:\s+(ON|OFF)\s+(\w+)\s+Fc\s+(-?[\d.]+)\s+Hz\s+Gain\s+(-?[\d.]+)\s+dB\s+Q\s+(-?[\d.]+)',
                     re.IGNORECASE)

FORMAT_HINT = 'use Equalizer APO parametric EQ with at most 1 low shelf, 8 peaking and 1 high shelf'

def parse_parametric_eq(text: str) -> tuple[list[PeqBand], float, list[str]]:
    """ bands in headbox order and the preamp of a ParametricEQ.txt (Equalizer APO format), with
        warnings for the values that were clamped to the headbox ranges.
        At most 1 LSC, 1 HSC and 8 PK: LSC → band 1, HSC → band 10, the PK sorted by frequency →
        bands 2, 3, …; a band without a filter is disabled (the default values, 0 dB: flat).
        Raises AutoEqError for other filter types, more filters, no preamp or no filter at all.
    """
    preamp = None
    filters: dict[str, list[dict]] = {'LSC': [], 'HSC': [], 'PK': []}
    for line in text.splitlines():
        if (match := _PREAMP.match(line.strip())) is not None:
            preamp = float(match[1])
        elif (match := _FILTER.match(line.strip())) is not None:
            kind = match[2].upper()
            if kind not in filters:
                raise AutoEqError(f'filter type {kind} not supported: {FORMAT_HINT}')
            filters[kind].append({'freq': float(match[3]), 'gain': float(match[4]), 'q': float(match[5]),
                                  'enabled': match[1].upper() == 'ON'})
    if preamp is None:
        raise AutoEqError(f'no preamp: {FORMAT_HINT}')
    counts = {kind: len(found) for kind, found in filters.items()}
    if not any(counts.values()):
        raise AutoEqError(f'no filters: {FORMAT_HINT}')
    if counts['LSC'] > 1 or counts['HSC'] > 1 or counts['PK'] > BAND_COUNT - 2:
        raise AutoEqError(f'{counts["LSC"]} low shelf, {counts["PK"]} peaking, {counts["HSC"]} high shelf: {FORMAT_HINT}')

    # per band the filter, None: no filter for it
    peaking = sorted(filters['PK'], key=lambda f: f['freq'])
    ordered = ([filters['LSC'][0] if filters['LSC'] else None]
               + peaking + [None] * (BAND_COUNT - 2 - len(peaking))
               + [filters['HSC'][0] if filters['HSC'] else None])
    bands, warnings = [], []
    for idx, data in enumerate(ordered):
        if data is None:
            # disabled and flat, at the default frequency of the band
            bands.append(PeqBand(DEFAULT_BANDS[idx].freq, DEFAULT_BANDS[idx].q, 0.0, enabled=False))
            continue
        band = parse_band(data)
        if band is None:
            raise AutoEqError(f'band {idx + 1} not valid')
        for key, unit in (('freq', 'Hz'), ('gain', 'dB'), ('q', '')):
            if abs(getattr(band, key) - data[key]) > 0.051 * (1 if key != 'freq' else 10):
                warnings.append(f'band {idx + 1} {key} {data[key]:g}{unit} -> {getattr(band, key):g}{unit}')
        bands.append(band)

    gain = parse_preamp(preamp)
    if abs(gain - preamp) > 0.051:
        warnings.append(f'preamp {preamp:g} dB -> {gain:g} dB')
    return bands, gain, warnings

def profile_name(model: str, profiles: list[PeqProfile]) -> str:
    """ proposed name: the model without the brand (the first word), at most NAME_MAX_LENGTH
        characters, numbered when the name exists ('Sennheiser HD 800 S' → 'HD 800 S')
    """
    words = model.split()
    name = ' '.join(words[1:]) if len(words) > 1 else model
    name = name[:NAME_MAX_LENGTH].rstrip() or 'EQ'
    return name if not validate_name(name, profiles, None)[1] else auto_name(name, profiles)

def new_profile(model: str, source: str, text: str, profile_id: str,
                profiles: list[PeqProfile]) -> tuple[PeqProfile, list[str]]:
    """ the profile of an imported ParametricEQ.txt: the name proposed from the model, its source the
        measurement source of a result or UPLOAD_SOURCE
    """
    bands, gain, warnings = parse_parametric_eq(text)
    return PeqProfile(profile_id, profile_name(model, profiles), source, gain, bands), warnings

# phase 4c: a ParametricEQ file uploaded from a pc (made in autoeq.app)
UPLOAD_SOURCE = 'autoeq.app'
MAX_UPLOAD_LENGTH = 16 * 1024

def model_from_file_name(file_name: str) -> str:
    """ the model of an uploaded file: 'Sennheiser HD 800 S ParametricEQ.txt' → 'Sennheiser HD 800 S' """
    name = re.split(r'[\\/]', file_name)[-1]
    name = re.sub(r'\.txt$', '', name, flags=re.IGNORECASE)
    name = re.sub(r'\s*ParametricEQ$', '', name, flags=re.IGNORECASE).strip()
    return name or 'EQ'
