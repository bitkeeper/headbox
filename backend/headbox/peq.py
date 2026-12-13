""" Parametric EQ (PEQ_PLAN.md): band model, the profiles and the validation of band values
    The band values are part of the preset, the filters PEQ_1 .. PEQ_10 and PEQ_Gain are in headbox.yml.
    The profiles (data/peq.yml) are a library: loaded into the preset's bands and stored from them.
"""

from dataclasses import dataclass, asdict
from os import path
from typing import Any, TYPE_CHECKING
import logging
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
    return PeqProfile(profile_id or '', name, source, gain, bands)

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
    entries = [{'id': profile.id, 'name': profile.name, 'source': profile.source, 'gain': profile.gain,
                'bands': [asdict(band) for band in profile.bands]} for profile in profiles]
    return PROFILES_HEADER + dump(entries, sort_keys=False, default_flow_style=None, allow_unicode=True)

def sanitize_profile_ref(preset: 'HeadBoxPreset', profiles: list[PeqProfile], what: str):
    """ a preset refers to a profile that exists, else to none (its band values stay) """
    if preset.peq_profile is not None and find_profile(profiles, preset.peq_profile) is None:
        logging.warning('%s refers to an unknown peq profile %r, now none', what, preset.peq_profile)
        preset.peq_profile = None

def profiles_info(profiles: list[PeqProfile]) -> dict:
    """ for the ui (event 'peq_profiles'): the band types and per profile id, name and source (no values) """
    return {
        'types': BAND_TYPES,
        'profiles': [{'id': profile.id, 'name': profile.name, 'source': profile.source} for profile in profiles],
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

    def create(self, base_id: str | None, gain: float, bands: list[PeqBand]) -> PeqProfile | None:
        """ a new profile with these values, named after the profile they are based on; None when full """
        if self.is_full:
            logging.warning('already %d peq profiles, no new one stored', MAX_PROFILES)
            return None
        base = self.find(base_id)
        profile = PeqProfile(id=self.next_id(), name=auto_name(base.name if base else 'EQ', self.profiles),
                             source=base.source if base else '', gain=gain, bands=list(bands))
        self.profiles.append(profile)
        return profile

    def store_into(self, profile_id: Any, gain: float, bands: list[PeqBand]) -> PeqProfile | None:
        """ these values into the profile; None when it doesn't exist """
        profile = self.find(profile_id)
        if profile is None:
            logging.warning('unknown peq profile %r to store into, ignored', profile_id)
            return None
        profile.gain = gain
        profile.bands = list(bands)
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
