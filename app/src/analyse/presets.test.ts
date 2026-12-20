// SPDX-License-Identifier: AGPL-3.0-or-later

import { beforeEach, describe, expect, it } from 'vitest';

import { presetsFor, reloadPresets, removePreset, savePreset, startWith, startingOptions } from './presets.ts';

describe('presets', () => {
  beforeEach(() => {
    localStorage.clear();
    reloadPresets();
  });

  it('saves options by name, replacing one of the same name', () => {
    savePreset('crosstabs', 'Full', { expected: true });
    savePreset('crosstabs', ' full ', { expected: false });
    expect(presetsFor('crosstabs')).toEqual([{ name: 'full', options: { expected: false }, start: false }]);
  });

  it('keeps one starting point at most, and outlasts a restart', () => {
    savePreset('crosstabs', 'A', { chi: false }, true);
    savePreset('crosstabs', 'B', { chi: true }, true);
    reloadPresets();
    expect(startingOptions('crosstabs')).toEqual({ chi: true });
    startWith('crosstabs', 'A');
    expect(startingOptions('crosstabs')).toEqual({ chi: false });
    startWith('crosstabs', null);
    expect(startingOptions('crosstabs')).toBeUndefined();
  });

  it('removes a preset, and forgets an analysis with none left', () => {
    savePreset('ttest', 'X', {});
    removePreset('ttest', 'X');
    expect(presetsFor('ttest')).toEqual([]);
    expect(JSON.parse(localStorage.getItem('tally.presets')!)).toEqual({});
  });
});
