#
# Calculate crossfeed BSB2 settings
#
# calc_filters is a port of the parameter_computation.pl script from
# https://github.com/Wang-Yue/camilladsp-crossfeed, Copyright (c) 2021, Yue Wang, BSD 3-Clause License
# (the full text is in debian/copyright). The rest of this file is headbox's own, GPL-3.0-only.
# SPDX-FileCopyrightText: 2021 Yue Wang
# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only AND BSD-3-Clause

from dataclasses import dataclass
from math import log, log10, sqrt
import sys

# the crossfeed levels bs2b allows (BS2B_MINFEED .. BS2B_MAXFEED). calc_filters fails from 18 dB on
# (1 - a_h <= 0) and at 0 dB or less the cross path is as loud as the direct path
LEVEL_MIN = 1.0
LEVEL_MAX = 15.0

@dataclass
class Bs2bConfig:
    fc_low: float
    """ cut frequency of the lowpass filter of the cross path (Hz) """
    gain_low: float
    """ gain of the cross path (dB) """
    fc_high: float
    """ frequency of the lowshelf filter of the direct path (Hz) """
    gain_high: float
    """ gain of the lowshelf filter of the direct path (dB), the highs pass at 0 dB """

def calc_filters(cut_freq: float, level_db: float) -> Bs2bConfig:
    """ :param level_db: crossfeed level as positive value, like bs2b (e.g. 6 for Chu Moy) """
    fc   = cut_freq # Lowpass filter cut frequency ( Hz )
    db   = level_db # Level db
    gd   = -5 * db / 6 - 3 # Lowpass filter gain ( db )
    ad_h = db / 6 - 3 # Highboost filter gain ( db ) ( 0db is highs )
    a_h  = 10 ** ( ad_h / 20 )
    g_h  = 1 - a_h
    gd_h = 20 * log( g_h ) / log( 10 )
    fc_h = fc * 2 ** ( ( gd - gd_h ) / 12 ) / 10 ** ( - ad_h / 80 / 0.5 )
    return Bs2bConfig(cut_freq, gd, fc_h, ad_h)


def feedback_level(level_db: float, feedback_db: float) -> float:
    """ crossfeed level of a mode with the feedback knob: positive feedback is a stronger crossfeed, so a lower
        level. Limited to LEVEL_MIN .. LEVEL_MAX, beyond that the knob doesn't change the crossfeed """
    return min(LEVEL_MAX, max(LEVEL_MIN, level_db - feedback_db))


def peak_gain_db(cfg: Bs2bConfig) -> float:
    """ worst case output level of the crossfeed in dB (direct + cross path, any input), 0 dB is no gain
        Uses the analog prototypes of the LowpassFO and the Lowshelf (q 0.5) filters
    """
    a = 10 ** (cfg.gain_high / 40)
    q = 0.5
    cross_gain = 10 ** (cfg.gain_low / 20)
    peak = 0.0
    # 10 Hz .. 20 kHz, logarithmic
    for idx in range(600):
        freq = 10 * 2000 ** (idx / 599)
        s = 1j * freq / cfg.fc_high
        direct = a * (s * s + sqrt(a) / q * s + a) / (a * s * s + sqrt(a) / q * s + 1)
        cross = cross_gain / (1 + 1j * freq / cfg.fc_low)
        peak = max(peak, abs(direct) + abs(cross))
    return 20 * log10(peak)


def headroom_db(cfg: Bs2bConfig) -> float:
    """ attenuation (<= 0 dB) needed to prevent clipping by the crossfeed """
    return -max(0.0, peak_gain_db(cfg))


if __name__ == '__main__':
    # same usage as parameter_computation.pl, e.g. Chu Moy: python bs2b.py 700 6
    cfg = calc_filters(float(sys.argv[1]), float(sys.argv[2]))
    print(cfg, f'headroom {headroom_db(cfg):.2f} dB')
