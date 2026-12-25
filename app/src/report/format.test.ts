// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import { fixed, formatValue, tableCells } from './format.ts';

describe('formatValue', () => {
  it.each([
    [0.0004, 'p', '<.001'],
    [0.0123, 'p', '.012'],
    [1, 'p', '1.000'],
    [28.8333, 'pct', '28.8%'],
    [0.0368, 'pct', '0.04%'],
    [0.00461, 'pct', '0.005%'],
    [99.963, 'pct', '99.96%'],
    [1e-13, 'pct', '0.0%'],
    [173, 'n', '173'],
    [12.5, 'n', '12.5'],
    [1234567, 'int', '1,234,567'],
    [-4.0567, 'num', '-4.057'],
    [151362.4, 'num', '151,362.40'],
    [585.53, 'num1', '585.5'],
    [600, 'auto', '600'],
    [0.00000234, 'num', '2.34e-06'],
    [0.00001234, 'num', '0.0000123'],
    [0.003124, 'num', '0.00312'],
    [-0.0003484, 'auto', '-0.000348'],
    [0.0003484, 'bf', '3.48e-04'],
    [0.0123, 'num', '0.012'],
    [0.0002864, 'num6', '0.000286'],
    [-0.00194, 'num5', '-0.00194'],
    [1983.624, 'year', '1983.62'],
    [2019, 'year', '2019'],
    [-0.000754, 'num3', '-0.001'],
    [-0.0000754, 'num3', '0.000'],
    [0.0034, 'num3', '0.003'],
    [2, 'text', '2'],
    [265.8453, 'bf', '265.85'],
    [1.0665e22, 'bf', '1.07e+22'],
    [2.3958e247, 'bf', '2.40e+247'],
    [9.376e-23, 'bf', '9.38e-23'],
  ] as const)('shows %s as %s → %s', (value, format, text) => {
    expect(formatValue(value, format)).toBe(text);
  });

  it('rounds an exact half to the even neighbour, as Python does', () => {
    expect(fixed(0.125, 2)).toBe('0.12');
    expect(fixed(0.375, 2)).toBe('0.38');
    expect(fixed(-2.5, 0)).toBe('-2');
    // Not quite halves, which go to the nearer.
    expect(fixed(1.005, 2)).toBe('1.00');
    expect(fixed(0.12500000000000003, 2)).toBe('0.13');
    // So large that doubling it loses the last digit.
    expect(fixed(713412467145.28125, 4)).toBe('713412467145.2812');
  });

  it('leaves empty cells empty', () => {
    expect(formatValue(null)).toBe('');
    expect(formatValue(Number.NaN)).toBe('');
  });

  it('blanks repeats in a merged column and lets a row set its own format', () => {
    const cells = tableCells({
      type: 'table',
      title: '',
      columns: [
        { key: 'row', label: '', format: 'text', merge: true },
        { key: 'c0', label: '', format: 'auto' },
      ],
      rows: [
        { row: 'North', _format: 'n', c0: 115 },
        { row: 'North', _format: 'pct', c0: 40.07 },
      ],
    });
    expect(cells).toEqual([
      ['North', '115'],
      ['', '40.1%'],
    ]);
  });
});
