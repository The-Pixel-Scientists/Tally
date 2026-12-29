// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import type { Variable } from '../engine/types.ts';
import { waveOf } from './waveOf.ts';

const v = (name: string, values: Record<string, string>, few: number[], more: Partial<Variable> = {}) => ({ name, label: '', type: 'number', values, missing: [], stats: { few }, ...more }) as unknown as Variable;

test('the waves of a survey are found by what the variable is called', () => {
  const months = { 1: 'June', 2: 'July', 3: 'August' };
  expect(waveOf([v('sex', { 1: 'Women', 2: 'Men' }, [1, 2]), v('wave', months, [2, 1])])).toEqual({ by: 'wave', first: 'June', last: 'July', count: 2 });
  expect(waveOf([v('q0', months, [1, 2, 3], { label: 'Survey round' })])).toMatchObject({ by: 'q0', last: 'August', count: 3 });
});

test('an earlier month added last is still the first', () => {
  expect(waveOf([v('wave', { 1: 'November 2026', 2: 'December 2026', 3: 'October 2026' }, [1, 2, 3])])).toMatchObject({ first: 'October 2026', last: 'December 2026' });
  expect(waveOf([v('wave', { 1: 'Dec', 2: 'Jan' }, [1, 2])])).toMatchObject({ first: 'Dec', last: 'Jan' });
});

test('one wave, waves with no names, and other things are not', () => {
  expect(waveOf([v('wave', { 1: 'June', 2: 'July' }, [1]), v('wave_2', {}, [1, 2]), v('microwave', { 1: 'Yes', 2: 'No' }, [1, 2])])).toBeNull();
  expect(waveOf([v('wave', { 1: 'June', 9: 'Not known' }, [1, 9], { missing: [9] })])).toBeNull();
});
