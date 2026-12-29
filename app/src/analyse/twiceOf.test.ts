// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import type { Variable } from '../engine/types.ts';
import { twiceOf } from './twiceOf.ts';

const v = (name: string, label: string, more: Partial<Variable> = {}) => ({ name, label, type: 'number', values: {}, missing: [], stats: { distinct: 5 }, ...more }) as unknown as Variable;

test('the questions that the same people answered twice are found by their labels', () => {
  const file = [v('q', 'How sure are you? (before)'), v('h', 'Hours (before)'), v('d', 'Start time (before)', { type: 'date' }), v('g', 'Gender'), v('q_after', 'How sure are you? (after)'), v('h_after', 'Hours (after)'), v('d_after', 'Start time (after)', { type: 'date' })];
  expect(twiceOf(file)).toEqual({ first: 'before', last: 'after', names: ['q', 'h', 'q_after', 'h_after'] });
});

test('brackets that say something else are no two times', () => {
  expect(twiceOf([v('a', 'Hours (a week)'), v('b', 'Cost (£)')])).toBeNull();
  expect(twiceOf([v('a', 'Mood (before)'), v('b', 'Mood (after)'), v('c', 'Height (cm)'), v('d', 'Height (in)')])).toBeNull();
  expect(twiceOf([v('a', 'Satisfied with it (price)'), v('b', 'Satisfied with it (staff)')])).toBeNull();
  expect(twiceOf([v('a', 'Mood (1)'), v('b', 'Mood (2)'), v('c', 'Mood (3)')])).toBeNull();
});
