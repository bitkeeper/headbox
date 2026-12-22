# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" AutoEq import (PEQ_PLAN.md phase 4), with the test data in tests/autoeq: no clone, no internet """

import asyncio
from os import path

import pytest

import autoeq
from autoeq import (AutoEqError, parse_line, parse_parametric_eq, search, search_file, find_entry_in_file,
                    profile_name, model_from_file_name)
from peq import PeqBand, default_profile, DEFAULT_PREAMP, DEFAULT_BANDS

DATA = path.join(path.dirname(__file__), 'autoeq')
RESULTS = path.join(DATA, 'results')
LIST = path.join(RESULTS, 'README.md')

def read(*parts: str) -> str:
    with open(path.join(DATA, *parts), encoding='utf-8') as handle:
        return handle.read()

def models(entries) -> list[str]:
    return [entry.model for entry in entries]

# parse_parametric_eq

def test_rtings_hd800s_gives_the_phase_1_profile():
    bands, gain, warnings = parse_parametric_eq(read('files', 'rtings HD 800 S ParametricEQ.txt'))
    assert bands == list(DEFAULT_BANDS)
    assert gain == DEFAULT_PREAMP
    assert warnings == []

def test_bands_in_headbox_order():
    text = read('results', 'oratory1990', 'over-ear', 'Sennheiser HD 800 S', 'Sennheiser HD 800 S ParametricEQ.txt')
    bands, gain, _ = parse_parametric_eq(text)
    assert gain == -6.2
    # LSC first, HSC last, the peaking filters sorted by frequency in between
    assert bands[0] == PeqBand(105, 0.7, 6.6)
    assert bands[-1] == PeqBand(10000, 0.7, -4.3)
    peaking = [band.freq for band in bands[1:-1]]
    assert peaking == sorted(peaking) and len(peaking) == 8

def test_wrong_shape_is_refused():
    hint = 'use Equalizer APO parametric EQ'
    with pytest.raises(AutoEqError, match=f'1 low shelf, 9 peaking, 0 high shelf: {hint}'):
        parse_parametric_eq(read('files', 'broken ParametricEQ.txt'))
    with pytest.raises(AutoEqError, match=f'2 low shelf, 1 peaking, 1 high shelf: {hint}'):
        parse_parametric_eq(read('files', '2 LSC ParametricEQ.txt'))
    with pytest.raises(AutoEqError, match=f'filter type LP not supported: {hint}'):
        parse_parametric_eq(read('files', 'LP ParametricEQ.txt'))
    with pytest.raises(AutoEqError, match='no preamp'):
        parse_parametric_eq('Filter 1: ON LSC Fc 105 Hz Gain 6.4 dB Q 0.70')
    with pytest.raises(AutoEqError, match='no filters'):
        parse_parametric_eq('Preamp: -1 dB')
    # a graphic eq (another Equalizer APO format) has no filter lines
    with pytest.raises(AutoEqError, match='no preamp'):
        parse_parametric_eq('GraphicEQ: 20 -1.2; 21 -1.3; 22 -1.4')

def test_missing_filters_are_disabled_bands():
    bands, gain, warnings = parse_parametric_eq(read('files', 'no HSC ParametricEQ.txt'))
    assert gain == -6.3 and warnings == []
    assert bands[:9] == list(DEFAULT_BANDS[:9])
    assert bands[9] == PeqBand(10000, 0.7, 0.0, enabled=False)

    bands, gain, _ = parse_parametric_eq(read('files', '5 filters ParametricEQ.txt'))
    assert gain == -6.4
    assert bands[0] == PeqBand(105, 0.7, 6.4)
    assert [band.freq for band in bands[1:5]] == [158, 2021, 6326, 9212]
    assert all(band.enabled for band in bands[:5])
    # the bands without a filter: their default frequency and Q, 0 dB, off
    assert bands[5:] == [PeqBand(b.freq, b.q, 0.0, enabled=False) for b in DEFAULT_BANDS[5:]]

def test_model_from_file_name():
    assert model_from_file_name('Sennheiser HD 800 S ParametricEQ.txt') == 'Sennheiser HD 800 S'
    assert model_from_file_name('C:\\Users\\me\\Downloads\\HD 650 ParametricEQ.TXT') == 'HD 650'
    assert model_from_file_name('my eq.txt') == 'my eq'
    assert model_from_file_name('ParametricEQ.txt') == 'EQ'

def test_values_outside_the_ranges_are_clamped_with_a_warning():
    text = read('results', 'oratory1990', 'over-ear', 'Meze 99 Classics', 'Meze 99 Classics ParametricEQ.txt')
    bands, gain, warnings = parse_parametric_eq(text)
    assert gain == -5.6
    gains = {band.freq: band.gain for band in bands}
    assert gains[232] == -12.0 and gains[320] == 12.0
    assert warnings == ['band 2 gain -20dB -> -12dB', 'band 3 gain 15.7dB -> 12dB']

# parse_line

def test_parse_line():
    entry = parse_line('- [Alpha & Delta D6](./crinacle/Bruel%20&%20Kjaer%204620%20in-ear/Alpha%20&%20Delta%20D6)')
    assert entry is not None
    assert (entry.model, entry.source, entry.rig) == ('Alpha & Delta D6', 'crinacle', 'Bruel & Kjaer 4620 in-ear')
    assert entry.path == 'crinacle/Bruel & Kjaer 4620 in-ear/Alpha & Delta D6'
    assert entry.parametric_eq_path == 'crinacle/Bruel & Kjaer 4620 in-ear/Alpha & Delta D6/Alpha & Delta D6 ParametricEQ.txt'

    entry = parse_line('- [1MORE Aero (ANC Off)](./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off))\n')
    assert entry is not None and entry.model == '1MORE Aero (ANC Off)' and entry.rig == 'GRAS RA0045 in-ear'

def test_other_lines_are_skipped():
    for line in ['# Recommended Results', '', '[Headphone Ranking](./RANKING.md).',
                 '- [up](./../../etc/passwd)', '- [two parts](./a/b)']:
        assert parse_line(line) is None
    with open(LIST, encoding='utf-8') as handle:
        entries = [entry for line in handle if (entry := parse_line(line)) is not None]
    assert len(entries) == 13

# search

def test_search_ignores_case_spaces_and_punctuation():
    expected = ['Sennheiser HD 800 S', 'Sennheiser HD 800 S (Dekoni fenestrated sheepskin earpads)']
    for query in ['hd800s', 'HD 800 S', 'hd-800-s']:
        assert models(search_file(LIST, query))[:2] == expected
    # 'HD 800 S' as words also finds HD 800 (the 's' of Sennheiser), after the whole matches
    assert models(search_file(LIST, 'HD 800 S'))[2:] == ['Sennheiser HD 800']

def test_search_exact_model_first():
    lines = ['- [Brand HD 800 (sample 1)](./src/over-ear/Brand%20HD%20800%20(sample%201))',
             '- [Brand HD 800 S (pads)](./src/over-ear/Brand%20HD%20800%20S%20(pads))',
             '- [Brand HD 800 S](./src/over-ear/Brand%20HD%20800%20S)']
    # 'hd800s' is also in 'hd 800 (sample': in one piece, but not on word boundaries
    assert models(search(lines, 'hd800s')) == ['Brand HD 800 S', 'Brand HD 800 S (pads)', 'Brand HD 800 (sample 1)']
    assert models(search(lines, 'brand hd 800 s'))[0] == 'Brand HD 800 S'

def test_search_needs_every_word():
    # equal matches: the shortest name first
    assert models(search_file(LIST, 'meze 99')) == ['Meze 99 Neo', 'Meze 99 Classics']
    assert models(search_file(LIST, 'meze 600')) == []

def test_search_needs_2_characters():
    assert search_file(LIST, '6') == []
    assert search_file(LIST, ' - ') == []
    assert models(search_file(LIST, 'xx')) == ['Sennheiser HD 6XX']

def test_search_word_start_first():
    lines = ['- [Brand HD 6800](./src/over-ear/Brand%20HD%206800)',
             '- [Brand HD 800](./src/over-ear/Brand%20HD%20800)',
             '- [Brand Studio 1800](./src/over-ear/Brand%20Studio%201800)']
    # '800' starts a word only in HD 800; the others alphabetical
    assert models(search(lines, '800')) == ['Brand HD 800', 'Brand HD 6800', 'Brand Studio 1800']

def test_search_at_most_50():
    lines = [f'- [Model {n:03}](./src/over-ear/Model%20{n:03})' for n in range(80)]
    assert len(search(lines, 'model')) == autoeq.MAX_RESULTS

def test_find_entry_only_for_paths_of_the_list():
    assert find_entry_in_file(LIST, 'oratory1990/over-ear/Sennheiser HD 800 S').model == 'Sennheiser HD 800 S'
    assert find_entry_in_file(LIST, 'oratory1990/over-ear/Sennheiser HD 800').model == 'Sennheiser HD 800'
    assert find_entry_in_file(LIST, 'oratory1990/over-ear/Unknown') is None

# fetch from a local directory, profile name

def test_fetch_from_a_local_directory():
    text = asyncio.run(autoeq.fetch('README.md', RESULTS))
    assert text.startswith('# Recommended Results')
    with pytest.raises(AutoEqError, match='not found, refresh the list'):
        asyncio.run(autoeq.fetch('oratory1990/over-ear/Unknown/Unknown ParametricEQ.txt', RESULTS))

def test_profile_name():
    profiles = [default_profile()]
    assert profile_name('Sennheiser HD 800 S', profiles) == 'HD 800 S (2)'
    assert profile_name('Meze 99 Classics', profiles) == '99 Classics'
    assert profile_name('Sennheiser HD 800 S (Dekoni fenestrated sheepskin earpads)', profiles) == 'HD 800 S (Dekoni fen'
    assert profile_name('Koss', profiles) == 'Koss'

def test_list_cached(tmp_path):
    list_file = tmp_path / 'README.md'
    assert not autoeq.list_cached(str(list_file)) and autoeq.list_date(str(list_file)) is None
    list_file.write_text('- [HD 800 S](./oratory1990/over-ear/Sennheiser%20HD%20800%20S)\n', encoding='utf-8')
    assert autoeq.list_cached(str(list_file)) and autoeq.list_date(str(list_file)) is not None
