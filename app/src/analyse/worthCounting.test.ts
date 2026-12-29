// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import type { Variable } from '../engine/types.ts';
import { worthFollowing } from './worthCounting.ts';

const v = (name: string, type: string, valid: number, distinct: number, label = '') => ({ name, label, type, missing: [], values: {}, stats: { valid, distinct } }) as unknown as Variable;

test('what to follow from one wave to the next is its questions, and none of what only names a case', () => {
  const file = [v('Audit_No', 'number', 98, 50), v('Date_of_admission', 'date', 98, 25), v('Ward', 'text', 98, 3), v('Age', 'number', 98, 40), v('Weight_recorded', 'text', 98, 2), v('Comments', 'text', 15, 14), v('wave', 'number', 98, 2)];
  expect(worthFollowing(file, [], 'wave')).toEqual(['Ward', 'Age', 'Weight_recorded']);
  const many = Array.from({ length: 61 }, (_, i) => v(`q${i}`, 'number', 98, 5));
  expect(worthFollowing(many, [], 'wave')).toEqual([]);
});
