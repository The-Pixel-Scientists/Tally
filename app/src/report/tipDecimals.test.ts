// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, it } from 'vitest';
import { tipDecimals } from '../../packages/charts/src/number';

it('gives counts on a line with no decimals, and averages at least one', () => {
  expect(tipDecimals({ decimals: 0, series: [{ values: [3, null, 12] }] })).toBe(0);
  expect(tipDecimals({ decimals: 0, series: [{ values: [3, 12] }, { values: [3.4, 12] }] })).toBe(1);
  expect(tipDecimals({ decimals: 2, series: [{ values: [3] }] })).toBe(2);
});
