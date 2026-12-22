# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" Parametric EQ (PEQ_PLAN.md): band model, the profiles and the validation of band values
    The band values are part of the preset, the filters PEQ_1 .. PEQ_10 and PEQ_Gain are in headbox.yml.
    The profiles (data/peq.yml) are a library: loaded into the preset's bands and stored from them.
    The graphic EQ (mode 'geq', phase 5) uses the same bands with a fixed frequency and Q and an automatic preamp.
"""

from dataclasses import dataclass, asdict, replace
from os import path
from typing import Any, TYPE_CHECKING
import logging
import math
import re

from yaml import dump, safe_load, YAMLError

from files import write_file_atomic
from settings import STATE_DIR
from values import is_number, clamp

if TYPE_CHECKING:
    # configuration imports this module
    from configuration import HeadBoxPreset

BAND_COUNT = 10

FREQ_MIN, FREQ_MAX = 20.0, 20000.0
Q_MIN, Q_MAX = 0.1, 10.0
BAND_GAIN_MIN, BAND_GAIN_MAX = -12.0, 12.0
PREAMP_MIN, PREAMP_MAX = -12.0, 0.0

# the band type is fixed per band: band 1 lowshelf, band 10 highshelf (CamillaDSP Biquad types)
BAND_TYPES = ['Lowshelf'] + ['Peaking'] * (BAND_COUNT - 2) + ['Highshelf']

@dataclass(frozen=True)
class PeqBand:
    """ one band, frozen: a copy of a preset only needs a copy of its band list """
    freq: float
    q: float
    gain: float
    enabled: bool = True

# AutoEq rtings HD 800 S (config/ae_rtings_hd800s.yml), ordered by frequency, shelves at the ends:
# the defaults of a preset and the first profile of a new data/peq.yml
DEFAULT_PROFILE_ID = 'hd800s-rtings'
DEFAULT_PROFILE_NAME = 'HD 800 S'
DEFAULT_PROFILE_SOURCE = 'rtings'
DEFAULT_PREAMP = -6.3
DEFAULT_BANDS: tuple[PeqBand, ...] = (
    PeqBand(105, 0.7, 6.4),
    PeqBand(54, 3.82, 0.7),
    PeqBand(71, 3.1, -0.4),
    PeqBand(158, 0.6, -1.9),
    PeqBand(2021, 0.76, 1.9),
    PeqBand(3899, 6.0, -1.5),
    PeqBand(4692, 5.99, 1.7),
    PeqBand(6326, 5.14, -4.2),
    PeqBand(9212, 2.87, -2.8),
    PeqBand(10000, 0.7, 1.9),
)

def default_bands() -> list[PeqBand]:
    return list(DEFAULT_BANDS)

# how the bands are edited: parametric, or as a graphic EQ with only the gains to set
MODE_PEQ, MODE_GEQ = 'peq', 'geq'
PEQ_MODES = (MODE_PEQ, MODE_GEQ)

# the bands of the graphic EQ: one octave apart, the shelves between the two outer sliders (31 and 16k), because a
# shelf has only half its gain at its frequency. The same as GEQ_LABELS in ui/src/lib/peq.ts
GEQ_BANDS: tuple[PeqBand, ...] = (
    PeqBand(45, 0.7, 0.0),
    *(PeqBand(freq, 1.41, 0.0) for freq in (63, 125, 250, 500, 1000, 2000, 4000, 8000)),
    PeqBand(11300, 0.7, 0.0),
)

def geq_bands() -> list[PeqBand]:
    """ the graphic EQ flat """
    return list(GEQ_BANDS)

def is_geq(bands: list[PeqBand]) -> bool:
    """ whether the frequencies and Q are those of the graphic EQ, whatever the gains """
    return all((band.freq, band.q) == (geq.freq, geq.q) for band, geq in zip(bands, GEQ_BANDS, strict=True))

def to_geq(bands: list[PeqBand]) -> list[PeqBand]:
    """ the gains on the bands of the graphic EQ; it has no band on / off: a band that is off gets gain 0 """
    return [replace(geq, gain=band.gain if band.enabled else 0.0)
            for band, geq in zip(bands, GEQ_BANDS, strict=True)]

# the response for the automatic preamp, the same formulas and sample rate as ui/src/lib/peq.ts
RESPONSE_SAMPLE_RATE = 44100
_RESPONSE_COS = [(math.cos(w), math.cos(2 * w)) for w in
                 (2 * math.pi * FREQ_MIN * (FREQ_MAX / FREQ_MIN) ** (i / 239) / RESPONSE_SAMPLE_RATE
                  for i in range(240))]

def _coefficients(kind: str, band: PeqBand) -> tuple[float, float, float, float, float, float]:
    """ b0, b1, b2, a0, a1, a2 of the CamillaDSP biquad (Audio EQ Cookbook) """
    a = 10 ** (band.gain / 40)
    w0 = 2 * math.pi * band.freq / RESPONSE_SAMPLE_RATE
    cos, alpha = math.cos(w0), math.sin(w0) / (2 * band.q)
    if kind == 'Peaking':
        return 1 + alpha * a, -2 * cos, 1 - alpha * a, 1 + alpha / a, -2 * cos, 1 - alpha / a
    sq = 2 * math.sqrt(a) * alpha
    # the high shelf is the low shelf with the sign of the cosine turned
    sign = 1 if kind == 'Lowshelf' else -1
    cos *= sign
    return (a * (a + 1 - (a - 1) * cos + sq), sign * 2 * a * (a - 1 - (a + 1) * cos), a * (a + 1 - (a - 1) * cos - sq),
            a + 1 + (a - 1) * cos + sq, sign * -2 * (a - 1 + (a + 1) * cos), a + 1 + (a - 1) * cos - sq)

def peak_gain(bands: list[PeqBand]) -> float:
    """ the highest point of the total response in dB, 0 when nothing is boosted """
    total = [0.0] * len(_RESPONSE_COS)
    for kind, band in zip(BAND_TYPES, bands, strict=True):
        if not band.enabled or band.gain == 0:
            continue
        b0, b1, b2, a0, a1, a2 = _coefficients(kind, band)
        n0, n1, n2 = b0 * b0 + b1 * b1 + b2 * b2, 2 * (b0 * b1 + b1 * b2), 2 * b0 * b2
        d0, d1, d2 = a0 * a0 + a1 * a1 + a2 * a2, 2 * (a0 * a1 + a1 * a2), 2 * a0 * a2
        for i, (cos1, cos2) in enumerate(_RESPONSE_COS):
            total[i] += 10 * math.log10((n0 + n1 * cos1 + n2 * cos2) / (d0 + d1 * cos1 + d2 * cos2))
    return max(0.0, max(total))

def auto_preamp(bands: list[PeqBand]) -> float:
    """ the preamp that keeps the total response at or below 0 dB, rounded down to 0.1 dB, at least PREAMP_MIN """
    # 0.01 dB of tolerance: a rounding error doesn't cost a step
    steps = math.ceil((peak_gain(bands) - 0.01) * 10)
    return max(PREAMP_MIN, -steps / 10) if steps > 0 else 0.0

def parse_band(data: Any) -> PeqBand | None:
    """ band from a dict (state file or ui), values clamped and rounded; None when not valid """
    if isinstance(data, PeqBand):
        return data
    if not isinstance(data, dict) or not all(is_number(data.get(key)) for key in ('freq', 'q', 'gain')):
        return None
    enabled = data.get('enabled', True)
    if not isinstance(enabled, bool):
        return None
    return PeqBand(freq=round(clamp(float(data['freq']), FREQ_MIN, FREQ_MAX)),
                   q=round(clamp(float(data['q']), Q_MIN, Q_MAX), 2),
                   gain=round(clamp(float(data['gain']), BAND_GAIN_MIN, BAND_GAIN_MAX), 1),
                   enabled=enabled)

def parse_bands(data: Any) -> list[PeqBand] | None:
    """ the list of BAND_COUNT bands, None when not valid """
    if not isinstance(data, (list, tuple)) or len(data) != BAND_COUNT:
        return None
    bands = [parse_band(entry) for entry in data]
    if any(band is None for band in bands):
        return None
    return bands

def parse_preamp(data: Any) -> float | None:
    """ preamp in dB, clamped and rounded; None when not valid """
    if not is_number(data):
        return None
    return round(clamp(float(data), PREAMP_MIN, PREAMP_MAX), 1)

def sanitize_preset_peq(preset: 'HeadBoxPreset', what: str):
    """ validate the band values of a preset loaded from the state file:
        missing (stored before the editor) or invalid → defaults, invalid with a warning
    """
    bands = parse_bands(preset.peq_bands)
    if bands is None:
        if preset.peq_bands != default_bands():
            logging.warning('invalid peq bands in %s, using the defaults', what)
        bands = default_bands()
    preset.peq_bands = bands

    gain = parse_preamp(preset.peq_gain)
    if gain is None:
        logging.warning('invalid peq gain in %s, using the default', what)
        gain = DEFAULT_PREAMP
    preset.peq_gain = gain

    if preset.peq_mode not in PEQ_MODES:
        logging.warning('invalid peq mode %r in %s, using %r', preset.peq_mode, what, MODE_PEQ)
        preset.peq_mode = MODE_PEQ
    if preset.peq_mode == MODE_GEQ:
        preset.peq_bands = _checked_geq(bands, what)
        # it may be lower: the preamp of before the switch stays until a slider moves
        preset.peq_gain = min(gain, auto_preamp(preset.peq_bands))

def _checked_geq(bands: list[PeqBand], what: str) -> list[PeqBand]:
    """ the bands of a file with mode geq: with a warning when they aren't those of the graphic EQ """
    checked = to_geq(bands)
    if checked != bands:
        logging.warning('%s is a graphic eq with other frequencies, Q or a band off: set to the graphic eq', what)
    return checked

PROFILES_FILE = path.join(STATE_DIR, 'peq.yml')

MAX_PROFILES = 20
NAME_MAX_LENGTH = 20

PROFILES_HEADER = """\
# Parametric EQ profiles (PEQ_PLAN.md phase 3), written by the headbox backend.
# Bands ordered by frequency: band 1 lowshelf, bands 2..9 peaking, band 10 highshelf.
# Can be edited by hand while the backend is stopped; comments are not kept.
"""

@dataclass
class PeqProfile:
    """ a named set of band values and preamp, presets refer to it by id """
    id: str
    name: str
    source: str
    gain: float
    bands: list[PeqBand]
    mode: str = MODE_PEQ

def default_profile() -> PeqProfile:
    return PeqProfile(DEFAULT_PROFILE_ID, DEFAULT_PROFILE_NAME, DEFAULT_PROFILE_SOURCE, DEFAULT_PREAMP, default_bands())

def find_profile(profiles: list[PeqProfile], profile_id: Any) -> PeqProfile | None:
    return next((profile for profile in profiles if profile.id == profile_id), None)

def validate_name(name: Any, profiles: list[PeqProfile], own_id: str | None) -> tuple[str, str]:
    """ the trimmed name and an error ('' when valid): 1 .. NAME_MAX_LENGTH characters, unique (ignoring case) """
    if not isinstance(name, str):
        return '', 'not a text'
    name = name.strip()
    if not name:
        return name, 'empty'
    if len(name) > NAME_MAX_LENGTH:
        return name, 'too long'
    if any(profile.id != own_id and profile.name.lower() == name.lower() for profile in profiles):
        return name, 'name exists'
    return name, ''

def next_profile_id(profiles: list[PeqProfile]) -> str:
    """ p<n>, one higher than the highest p<n> in use """
    numbers = [int(match.group(1)) for profile in profiles if (match := re.fullmatch(r'p(\d+)', profile.id))]
    return f'p{max(numbers, default=0) + 1}'

def auto_name(base: str, profiles: list[PeqProfile]) -> str:
    """ name of a new profile: the name it is based on with the first free number, 'HD 800 S (2)' """
    stem = re.sub(r' \(\d+\)$', '', base)
    number = 2
    while True:
        suffix = f' ({number})'
        # a long stem is shortened so the number fits
        name = stem[:NAME_MAX_LENGTH - len(suffix)].rstrip() + suffix
        if not validate_name(name, profiles, None)[1]:
            return name
        number += 1

def _parse_profile(data: Any, profiles: list[PeqProfile], idx: int) -> PeqProfile | None:
    """ profile from an entry of peq.yml (the id may be missing), None with a warning when not valid """
    what = f'peq profile {idx + 1}'
    if not isinstance(data, dict):
        logging.warning('%s is not a mapping, skipped (dropped at the next write)', what)
        return None
    profile_id = data.get('id')
    if profile_id is not None and (not isinstance(profile_id, str) or not profile_id
                                   or find_profile(profiles, profile_id) is not None):
        logging.warning('%s has an invalid or double id %r, skipped (dropped at the next write)', what, profile_id)
        return None
    name, error = validate_name(data.get('name'), profiles, None)
    bands = parse_bands(data.get('bands'))
    gain = parse_preamp(data.get('gain'))
    source = data.get('source', '')
    if error or bands is None or gain is None or not isinstance(source, str):
        logging.warning('%s (%r) is not valid (%s), skipped (dropped at the next write)',
                        what, data.get('name'), error or 'bands, gain or source')
        return None
    # stored before phase 5: no mode, a parametric EQ
    mode = data.get('mode', MODE_PEQ)
    if mode not in PEQ_MODES:
        logging.warning('%s (%r) has an unknown mode %r, using %r', what, name, mode, MODE_PEQ)
        mode = MODE_PEQ
    if mode == MODE_GEQ:
        bands = _checked_geq(bands, f'{what} ({name!r})')
        gain = auto_preamp(bands)
    return PeqProfile(profile_id or '', name, source, gain, bands, mode)

def load_profiles(profiles_file: str = PROFILES_FILE) -> tuple[list[PeqProfile], bool]:
    """ the profiles of data/peq.yml and whether the file has to be written:
        missing → the default profile (written), entries without an id get one (written)
    """
    try:
        with open(profiles_file, encoding='utf-8') as handle:
            entries = safe_load(handle) or []
    except FileNotFoundError:
        logging.info('no peq profiles file "%s", created with the default profile', profiles_file)
        return [default_profile()], True
    except (OSError, YAMLError) as exp:
        logging.warning('peq profiles file "%s" not readable, using the default profile '
                        '(a profile change overwrites the file): %s', profiles_file, exp)
        return [default_profile()], False

    if not isinstance(entries, list):
        logging.warning('peq profiles file "%s" is not a list, using the default profile '
                        '(a profile change overwrites the file)', profiles_file)
        return [default_profile()], False
    if len(entries) > MAX_PROFILES:
        logging.warning('peq profiles file "%s" has %d profiles, only the first %d are used',
                        profiles_file, len(entries), MAX_PROFILES)
        entries = entries[:MAX_PROFILES]

    profiles: list[PeqProfile] = []
    for idx, entry in enumerate(entries):
        if (profile := _parse_profile(entry, profiles, idx)) is not None:
            profiles.append(profile)
    write = False
    for profile in profiles:
        if not profile.id:
            profile.id = next_profile_id(profiles)
            write = True
    return profiles, write

def profiles_yaml(profiles: list[PeqProfile]) -> str:
    """ content of data/peq.yml, a band per line """
    entries = [{'id': profile.id, 'name': profile.name, 'source': profile.source, 'mode': profile.mode,
                'gain': profile.gain, 'bands': [asdict(band) for band in profile.bands]} for profile in profiles]
    return PROFILES_HEADER + dump(entries, sort_keys=False, default_flow_style=None, allow_unicode=True)

def sanitize_profile_ref(preset: 'HeadBoxPreset', profiles: list[PeqProfile], what: str):
    """ a preset refers to a profile that exists, else to none (its band values stay) """
    if preset.peq_profile is not None and find_profile(profiles, preset.peq_profile) is None:
        logging.warning('%s refers to an unknown peq profile %r, now none', what, preset.peq_profile)
        preset.peq_profile = None

def profiles_info(profiles: list[PeqProfile]) -> dict:
    """ for the ui (event 'peq_profiles'): the band types and per profile id, name, source and mode (no values) """
    return {
        'types': BAND_TYPES,
        'profiles': [{'id': profile.id, 'name': profile.name, 'source': profile.source, 'mode': profile.mode}
                     for profile in profiles],
    }

def profile_ref_info(profile: PeqProfile | None) -> dict | None:
    """ for the ui (event 'peq_profile_ref'): the profile of the preset with its values, to compare with """
    return None if profile is None else asdict(profile)

class PeqProfileStore:
    """ the profiles of data/peq.yml in memory; the changes are written with write() """

    def __init__(self, profiles: list[PeqProfile], profiles_file: str = PROFILES_FILE):
        self.profiles = profiles
        self._profiles_file = profiles_file

    @classmethod
    def load(cls, profiles_file: str = PROFILES_FILE) -> 'PeqProfileStore':
        """ the profiles of the file, written at once when it was missing or a profile got an id """
        profiles, write = load_profiles(profiles_file)
        store = cls(profiles, profiles_file)
        if write:
            store.write()
        return store

    def write(self):
        """ data/peq.yml, atomically; an error is logged """
        try:
            write_file_atomic(self._profiles_file, profiles_yaml(self.profiles))
        except OSError as exp:
            logging.error('couldn\'t write the peq profiles to "%s": %s', self._profiles_file, exp)

    @property
    def is_full(self) -> bool:
        return len(self.profiles) >= MAX_PROFILES

    def find(self, profile_id: Any) -> PeqProfile | None:
        return find_profile(self.profiles, profile_id)

    def next_id(self) -> str:
        return next_profile_id(self.profiles)

    def create(self, base_id: str | None, gain: float, bands: list[PeqBand],
               mode: str = MODE_PEQ) -> PeqProfile | None:
        """ a new profile with these values, named after the profile they are based on; None when full """
        if self.is_full:
            logging.warning('already %d peq profiles, no new one stored', MAX_PROFILES)
            return None
        base = self.find(base_id)
        fallback = 'Graphic' if mode == MODE_GEQ else 'EQ'
        profile = PeqProfile(id=self.next_id(), name=auto_name(base.name if base else fallback, self.profiles),
                             source=base.source if base else '', gain=gain, bands=list(bands), mode=mode)
        self.profiles.append(profile)
        return profile

    def store_into(self, profile_id: Any, gain: float, bands: list[PeqBand],
                   mode: str = MODE_PEQ) -> PeqProfile | None:
        """ these values and their mode into the profile; None when it doesn't exist """
        profile = self.find(profile_id)
        if profile is None:
            logging.warning('unknown peq profile %r to store into, ignored', profile_id)
            return None
        profile.gain = gain
        profile.bands = list(bands)
        profile.mode = mode
        return profile

    def add(self, profile: PeqProfile):
        """ an imported profile, its id from next_id() """
        self.profiles.append(profile)

    def delete(self, profile_id: Any) -> PeqProfile | None:
        """ remove the profile; None when it doesn't exist """
        profile = self.find(profile_id)
        if profile is None:
            logging.warning('unknown peq profile %r to delete, ignored', profile_id)
            return None
        self.profiles.remove(profile)
        return profile

    def rename(self, profile_id: Any, name: Any) -> bool:
        """ give the profile a valid, unique name; False (logged) when the profile or the name isn't valid """
        profile = self.find(profile_id)
        if profile is None:
            logging.warning('peq profile rename of an unknown profile %r, ignored', profile_id)
            return False
        valid_name, error = validate_name(name, self.profiles, profile.id)
        if error:
            logging.warning('peq profile name %r not valid (%s), ignored', name, error)
            return False
        profile.name = valid_name
        return True

    def info(self) -> dict:
        """ for the ui (event 'peq_profiles') """
        return profiles_info(self.profiles)

    def ref_info(self, profile_id: str | None) -> dict | None:
        """ for the ui (event 'peq_profile_ref'): the profile with its values, None without one """
        return profile_ref_info(self.find(profile_id))
