import { describe, expect, it } from 'vitest';
import {
  autoEqSource,
  bandResponse,
  checkProfileName,
  coefficients,
  formatFreq,
  formatGain,
  logFrequencies,
  magnitudeDb,
  profileDiff,
  totalResponse,
  type PeqBand,
  type PeqProfile,
  type PeqType,
} from './peq';

const band = (freq: number, q: number, gain: number, enabled = true): PeqBand => ({ freq, q, gain, enabled });

describe('peq response', () => {
  it('peaking band has exactly its gain at its frequency', () => {
    expect(magnitudeDb(coefficients('Peaking', 1000, 2, -4.2), 1000)).toBeCloseTo(-4.2, 6);
    expect(magnitudeDb(coefficients('Peaking', 6326, 5.14, 3), 6326)).toBeCloseTo(3, 6);
  });

  it('peaking band is flat far from its frequency', () => {
    expect(magnitudeDb(coefficients('Peaking', 1000, 2, 6), 20)).toBeCloseTo(0, 1);
  });

  it('shelves reach their gain on their side and are flat on the other side', () => {
    const low = coefficients('Lowshelf', 105, 0.7, 6.4);
    expect(magnitudeDb(low, 20)).toBeCloseTo(6.4, 0);
    expect(magnitudeDb(low, 10000)).toBeCloseTo(0, 1);
    const high = coefficients('Highshelf', 1000, 0.7, 1.9);
    expect(magnitudeDb(high, 20000)).toBeCloseTo(1.9, 1);
    expect(magnitudeDb(high, 20)).toBeCloseTo(0, 2);
  });

  it('shelves have half their gain at their frequency', () => {
    expect(magnitudeDb(coefficients('Lowshelf', 105, 0.7, 6), 105)).toBeCloseTo(3, 1);
    expect(magnitudeDb(coefficients('Highshelf', 2000, 0.7, -6), 2000)).toBeCloseTo(-3, 1);
  });

  it('0 dB gain is flat', () => {
    for (const type of ['Lowshelf', 'Peaking', 'Highshelf'] as PeqType[]) {
      bandResponse(type, band(500, 1, 0), logFrequencies(20)).forEach((db) => expect(db).toBeCloseTo(0, 9));
    }
  });

  it('total response sums the enabled bands only', () => {
    const freqs = [1000];
    const types: PeqType[] = ['Peaking', 'Peaking'];
    expect(totalResponse(types, [band(1000, 1, 2), band(1000, 1, 3)], freqs)[0]).toBeCloseTo(5, 6);
    expect(totalResponse(types, [band(1000, 1, 2), band(1000, 1, 3, false)], freqs)[0]).toBeCloseTo(2, 6);
  });

  it('log frequencies span 20 Hz to 20 kHz', () => {
    const freqs = logFrequencies(4);
    expect(freqs[0]).toBeCloseTo(20);
    expect(freqs[1]).toBeCloseTo(200);
    expect(freqs[3]).toBeCloseTo(20000);
  });
});

describe('peq profiles', () => {
  const profile: PeqProfile = {
    id: 'hd800s-rtings',
    name: 'HD 800 S',
    source: 'rtings',
    gain: -6.3,
    bands: [band(105, 0.7, 6.4), band(2021, 0.76, 1.9)],
  };

  it('equal values after rounding are not a difference', () => {
    const diff = profileDiff([band(105.2, 0.701, 6.43), band(2021, 0.76, 1.9)], -6.31, profile);
    expect(diff).toEqual({ bands: [false, false], gain: false, any: false });
  });

  it('marks the band that differs, enabled counts', () => {
    expect(profileDiff([band(105, 0.7, 6.4), band(2021, 0.76, 2.4)], -6.3, profile).bands).toEqual([false, true]);
    const off = profileDiff([band(105, 0.7, 6.4, false), band(2021, 0.76, 1.9)], -6.3, profile);
    expect(off.bands).toEqual([true, false]);
    expect(off.any).toBe(true);
  });

  it('the preamp separately', () => {
    expect(profileDiff(profile.bands, -7, profile)).toEqual({ bands: [false, false], gain: true, any: true });
  });

  it('no profile: nothing differs', () => {
    expect(profileDiff([band(1, 1, 1)], 0, null)).toEqual({ bands: [false], gain: false, any: false });
  });

  it('checks profile names like the backend', () => {
    const profiles = [profile, { id: 'p1', name: 'Warm', source: '' }];
    expect(checkProfileName('  New one ', profiles, null)).toBe('');
    expect(checkProfileName('   ', profiles, null)).toBe('empty');
    expect(checkProfileName('x'.repeat(21), profiles, null)).toBe('too long');
    expect(checkProfileName('warm', profiles, null)).toBe('name exists');
    expect(checkProfileName('WARM', profiles, 'p1')).toBe('');
  });
});

describe('autoeq', () => {
  const result = (source: string, rig: string) => ({ path: '', model: '', source, rig });

  it('shows the source and rig without the headphone type', () => {
    expect(autoEqSource(result('oratory1990', 'over-ear'))).toBe('oratory1990');
    expect(autoEqSource(result('crinacle', 'GRAS 43AG-7 over-ear'))).toBe('crinacle · GRAS 43AG-7');
    expect(autoEqSource(result('Rtings', 'Bruel & Kjaer 5128 earbud'))).toBe('Rtings · Bruel & Kjaer 5128');
    expect(autoEqSource(result('crinacle', '711 in-ear'))).toBe('crinacle · 711');
  });
});

describe('peq formats', () => {
  it('formats frequencies', () => {
    expect(formatFreq(54)).toBe('54');
    expect(formatFreq(2021)).toBe('2021');
    expect(formatFreq(9212.4)).toBe('9212');
    expect(formatFreq(9999.6)).toBe('10.0k');
    expect(formatFreq(10000)).toBe('10.0k');
    expect(formatFreq(15620)).toBe('15.6k');
  });

  it('formats gains with a sign', () => {
    expect(formatGain(6.4)).toBe('+6.4');
    expect(formatGain(-1.9)).toBe('-1.9');
    expect(formatGain(-0.04)).toBe('0.0');
  });
});
