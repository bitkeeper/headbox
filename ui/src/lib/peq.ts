// SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
// SPDX-License-Identifier: GPL-3.0-only

/**
 * Parametric EQ (headbox PEQ_PLAN.md): frequency response of the bands for the eq graph.
 *
 * Same biquad formulas as CamillaDSP (Audio EQ Cookbook, R. Bristow-Johnson), calculated at
 * the sample rate of headbox.yml, so the graph shows what is heard.
 */

/** one band, same shape as the backend (event 'peq_bands') */
export type PeqBand = {
  freq: number;
  q: number;
  gain: number;
  enabled: boolean;
};

/** CamillaDSP biquad type, fixed per band */
export type PeqType = 'Lowshelf' | 'Peaking' | 'Highshelf';

/** how the bands are edited: parametric, or as a graphic EQ with only the gains to set (phase 5) */
export type PeqMode = 'peq' | 'geq';

/** the sliders of the graphic EQ; the frequencies of the bands are the same (GEQ_BANDS of the backend),
    except the shelves at the ends: those are placed so they reach most of their gain here */
export const GEQ_LABELS = ['31', '63', '125', '250', '500', '1k', '2k', '4k', '8k', '16k'];
export const GEQ_FREQS = [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000];

/** a profile in the list (event 'peq_profiles'), without its values */
export type PeqProfileInfo = {
  id: string;
  name: string;
  source: string;
  mode: PeqMode;
};

/** read-only info from the backend (event 'peq_profiles'): the band types and the profiles */
export type PeqProfiles = {
  types: PeqType[];
  profiles: PeqProfileInfo[];
};

/** the profile the preset is based on, with its values (event 'peq_profile_ref') */
export type PeqProfile = PeqProfileInfo & {
  bands: PeqBand[];
  gain: number;
};

/** longest profile name, same as the backend */
export const NAME_MAX_LENGTH = 20;

/** a recommended AutoEq result (event 'peq_autoeq_results'): results/<source>/<rig>/<model> */
export type AutoEqResult = {
  path: string;
  model: string;
  source: string;
  rig: string;
};

/** the search results of this ui (event 'peq_autoeq_results', only to the client that searched) */
export type AutoEqResults = {
  query: string;
  /** date of the cached list (yyyy-mm-dd), null when there is none */
  list_date: string | null;
  results: AutoEqResult[];
};

/** shortest search text the backend searches with (letters and digits) */
export const AUTOEQ_MIN_QUERY = 2;

/** largest ParametricEQ file to upload (a 10 filter file is less than 1 kB), same as the backend */
export const AUTOEQ_MAX_UPLOAD = 16 * 1024;

/** source and measurement rig of a result, without the headphone type that ends the rig:
    'crinacle · GRAS 43AG-7' (rig 'GRAS 43AG-7 over-ear'), 'oratory1990' (rig 'over-ear') */
export function autoEqSource(result: AutoEqResult): string {
  const rig = result.rig.replace(/\s*\b(over-ear|on-ear|in-ear|earbud)$/i, '').trim();
  return rig ? `${result.source} · ${rig}` : result.source;
}

export const SAMPLE_RATE = 44100;

export const FREQ_MIN = 20;
export const FREQ_MAX = 20000;
export const Q_MIN = 0.1;
export const Q_MAX = 10;
export const GAIN_MIN = -12;
export const GAIN_MAX = 12;
export const PREAMP_MIN = -12;
export const PREAMP_MAX = 0;

/** short type name for the band buttons */
export const typeShort: Record<PeqType, string> = { Lowshelf: 'LS', Peaking: 'PK', Highshelf: 'HS' };

type Coeffs = [b0: number, b1: number, b2: number, a0: number, a1: number, a2: number];

export function coefficients(type: PeqType, freq: number, q: number, gain: number, fs = SAMPLE_RATE): Coeffs {
  const a = Math.pow(10, gain / 40);
  const w0 = (2 * Math.PI * freq) / fs;
  const cos = Math.cos(w0);
  const alpha = Math.sin(w0) / (2 * q);
  const sq = 2 * Math.sqrt(a) * alpha;
  switch (type) {
    case 'Peaking':
      return [1 + alpha * a, -2 * cos, 1 - alpha * a, 1 + alpha / a, -2 * cos, 1 - alpha / a];
    case 'Lowshelf':
      return [
        a * (a + 1 - (a - 1) * cos + sq),
        2 * a * (a - 1 - (a + 1) * cos),
        a * (a + 1 - (a - 1) * cos - sq),
        a + 1 + (a - 1) * cos + sq,
        -2 * (a - 1 + (a + 1) * cos),
        a + 1 + (a - 1) * cos - sq,
      ];
    case 'Highshelf':
      return [
        a * (a + 1 + (a - 1) * cos + sq),
        -2 * a * (a - 1 + (a + 1) * cos),
        a * (a + 1 + (a - 1) * cos - sq),
        a + 1 - (a - 1) * cos + sq,
        2 * (a - 1 - (a + 1) * cos),
        a + 1 - (a - 1) * cos - sq,
      ];
  }
}

/** magnitude response in dB of a biquad at `freq` */
export function magnitudeDb(c: Coeffs, freq: number, fs = SAMPLE_RATE): number {
  const w = (2 * Math.PI * freq) / fs;
  const c1 = Math.cos(w),
    c2 = Math.cos(2 * w);
  const num = c[0] * c[0] + c[1] * c[1] + c[2] * c[2] + 2 * (c[0] * c[1] + c[1] * c[2]) * c1 + 2 * c[0] * c[2] * c2;
  const den = c[3] * c[3] + c[4] * c[4] + c[5] * c[5] + 2 * (c[3] * c[4] + c[4] * c[5]) * c1 + 2 * c[3] * c[5] * c2;
  return 10 * Math.log10(num / den);
}

/** `count` frequencies, logarithmically spaced from FREQ_MIN to FREQ_MAX */
export function logFrequencies(count: number): number[] {
  return Array.from({ length: count }, (_, i) => FREQ_MIN * Math.pow(FREQ_MAX / FREQ_MIN, i / (count - 1)));
}

/** response of one band in dB at each frequency */
export function bandResponse(type: PeqType, band: PeqBand, freqs: number[]): number[] {
  const c = coefficients(type, band.freq, band.q, band.gain);
  return freqs.map((f) => magnitudeDb(c, f));
}

/** total response of the enabled bands in dB at each frequency (without the preamp) */
export function totalResponse(types: PeqType[], bands: PeqBand[], freqs: number[]): number[] {
  const total = freqs.map(() => 0);
  bands.forEach((band, idx) => {
    if (!band.enabled || types[idx] === undefined) return;
    bandResponse(types[idx], band, freqs).forEach((db, i) => (total[i] += db));
  });
  return total;
}

/** the preamp that keeps the total response at or below 0 dB, rounded down to 0.1 dB, without the limit
    of PREAMP_MIN; the backend sets it for the graphic EQ (auto_preamp), here to show what it will be */
export function neededPreamp(types: PeqType[], bands: PeqBand[]): number {
  const peak = Math.max(0, ...totalResponse(types, bands, logFrequencies(240)));
  const steps = Math.ceil((peak - 0.01) * 10);
  return steps > 0 ? -steps / 10 : 0;
}

/** starting points of the graphic EQ, a button each: the gains of the 10 sliders */
export const GEQ_STARTERS: { name: string; gains: number[] }[] = [
  { name: 'bass', gains: [5, 4, 2.5, 1, 0, 0, 0, 0, 0, 0] },
  { name: 'warm', gains: [2, 2, 2, 1.5, 0.5, 0, -0.5, -1.5, -2, -2] },
  { name: 'clear', gains: [-1, -1, -1.5, -1, 0, 1, 2, 2.5, 2, 1] },
  // the ear hears less bass and treble at a low volume
  { name: 'low vol', gains: [5, 3.5, 1.5, 0, -0.5, 0, 0, 0.5, 2, 3.5] },
];

/** the name of the starting point the sliders are at, null: none */
export function activeStarter(bands: PeqBand[]): string | null {
  const same = (gains: number[]) => gains.length === bands.length && gains.every((gain, i) => Math.abs(gain - bands[i].gain) < 0.05);
  return GEQ_STARTERS.find((starter) => same(starter.gains))?.name ?? null;
}

/** extra travel in dB at 0 while a slider of the graphic EQ is dragged */
export const SLIDER_DETENT = 0.4;

/** gain of a slider that started at `start` and is dragged by `moved` dB, in steps of 0.1 dB. It hangs at
    0 for SLIDER_DETENT on both sides and goes on from 0 after it, so no value is skipped */
export function sliderGain(start: number, moved: number): number {
  const position = start + Math.sign(start) * SLIDER_DETENT + moved;
  if (Math.abs(position) <= SLIDER_DETENT) return 0;
  const gain = Math.round((position - Math.sign(position) * SLIDER_DETENT) * 10) / 10;
  // + 0: no -0
  return Math.max(GAIN_MIN, Math.min(GAIN_MAX, gain)) + 0;
}

/** plot area of the eq graph at full size; the sliders of the graphic EQ are lined up with it */
export const GRAPH_PAD = { left: 44, right: 16 };

/** horizontal position of a frequency in a plot of `width`, logarithmic */
export function freqToX(freq: number, left: number, width: number): number {
  return left + (Math.log(freq / FREQ_MIN) / Math.log(FREQ_MAX / FREQ_MIN)) * width;
}

// display formats, same resolution as the backend stores (freq 1 Hz, q 0.01, gain 0.1 dB)

/** whole Hz below 10 kHz (like AutoEq and the backend: 2021), from 10 kHz in kHz (12.3k) */
export function formatFreq(freq: number): string {
  if (Math.round(freq) >= 10000) return `${(freq / 1000).toFixed(1)}k`;
  return String(Math.round(freq));
}

export function formatQ(q: number): string {
  return q.toFixed(2);
}

/** what differs from the profile: per band, the preamp and any of them; nothing without a profile */
export type PeqDiff = { bands: boolean[]; gain: boolean; any: boolean };

const round = (value: number, decimals: number) => Math.round(value * Math.pow(10, decimals));

/** compared after the rounding of the backend (freq 1 Hz, q 0.01, gain 0.1 dB): turned back is equal.
    The preamp of the graphic EQ follows from the bands, so it isn't a difference of its own */
export function profileDiff(bands: PeqBand[], gain: number, profile: PeqProfile | null, mode: PeqMode = 'peq'): PeqDiff {
  if (!profile) return { bands: bands.map(() => false), gain: false, any: false };
  const diff = bands.map((band, idx) => {
    const ref = profile.bands[idx];
    return (
      !ref ||
      round(band.freq, 0) !== round(ref.freq, 0) ||
      round(band.q, 2) !== round(ref.q, 2) ||
      round(band.gain, 1) !== round(ref.gain, 1) ||
      band.enabled !== ref.enabled
    );
  });
  const gainDiff = mode === 'peq' && round(gain, 1) !== round(profile.gain, 1);
  return { bands: diff, gain: gainDiff, any: gainDiff || diff.some((d) => d) };
}

/** why a profile name can't be used ('' when it can): 1 .. NAME_MAX_LENGTH characters after
    trimming and unique ignoring case, the same check as the backend */
export function checkProfileName(name: string, profiles: PeqProfileInfo[], ownId: string | null): string {
  const trimmed = name.trim();
  if (!trimmed) return 'empty';
  if (trimmed.length > NAME_MAX_LENGTH) return 'too long';
  const lower = trimmed.toLowerCase();
  if (profiles.some((p) => p.id !== ownId && p.name.toLowerCase() === lower)) return 'name exists';
  return '';
}

export function formatGain(gain: number): string {
  const text = gain.toFixed(1);
  if (text === '0.0' || text === '-0.0') return '0.0';
  return gain > 0 ? `+${text}` : text;
}
