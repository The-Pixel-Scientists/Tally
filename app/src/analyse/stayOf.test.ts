// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import type { Variable } from '../engine/types.ts';
import { stayOf } from './stayOf.ts';

const v = (label: string, valid: number, type = 'date') => ({ name: label.replaceAll(' ', '_'), label, type, missing: [], values: {}, stats: { valid, distinct: valid } }) as unknown as Variable;

test('the day each began and the day it ended are found by their headings', () => {
  expect(stayOf([v('Email', 260, 'text'), v('Date joined', 260), v('Renewal date', 140), v('Date left', 115)])).toMatchObject({ start: 'Date_joined', end: 'Date_left' });
  expect(stayOf([v('Case opened', 80), v('Case closed', 60)])).toMatchObject({ start: 'Case_opened', end: 'Case_closed' });
  expect(stayOf([v('Tenancy start date', 80), v('Tenancy end date', 60)])).toMatchObject({ end: 'Tenancy_end_date' });
});

test('dates that say no such thing are left alone', () => {
  expect(stayOf([v('First day off', 80), v('Last day off', 60)])).toBeNull(); // nobody asks how many were off at the end of each month
  expect(stayOf([v('Absence start', 80), v('Absence end', 60)])).toBeNull();
  expect(stayOf([v('Start date', 80), v('End date', 80)])).toBeNull(); // all of them over, as with the times somebody took to answer
  expect(stayOf([v('Date joined', 80)])).toBeNull();
  expect(stayOf([v('Case opened', 80), v('Case closed', 60), v('Appeal closed', 20)])).toBeNull();
});
