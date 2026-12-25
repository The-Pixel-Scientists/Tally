// SPDX-License-Identifier: AGPL-3.0-or-later
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { DataFile, Variable } from '../engine/types.ts';
import { counted, missingWords, parseMissing, rangeWords } from './missing.ts';
import { VariablesView } from './VariablesView.tsx';

const transform = vi.fn((_change: Record<string, unknown>) => Promise.resolve(true));
vi.mock('../app/store.tsx', () => ({ useStore: () => ({ transform, mode: 'expert', openBeside: vi.fn(), say: vi.fn() }), useMode: () => 'expert' }));

// As the engine describes satisfaction from an SPSS file with 98 THRU HI set as missing.
const satisfaction: Variable = {
  name: 'satisfaction',
  label: 'Satisfaction',
  type: 'number',
  measure: 'ordinal',
  values: {},
  missing: [-1],
  missing_range: [98, null],
  decimals: 0,
  stats: { valid: 360, distinct: 14, min: -1, max: 120, said: { valid: 336, distinct: 10, min: 1, max: 10 } },
};

afterEach(() => {
  cleanup();
  transform.mockClear();
});

describe('a range set as missing (#393)', () => {
  it('is said in words and read back the same', () => {
    expect(missingWords(satisfaction)).toBe('-1, 98 and above');
    for (const range of [[98, null], [null, 0], [90, 99], [-9, -1], [-9.5, 0], [9998, null], [1000, 9999], [null, -99999]] as [number | null, number | null][]) {
      const v = { ...satisfaction, missing: [8, 9.5], missing_range: range };
      expect(parseMissing(missingWords(v))).toEqual({ missing: [8, 9.5], ranges: [range] });
    }
    expect(missingWords({ ...satisfaction, missing: [], missing_range: null })).toBe('');
    expect(parseMissing('8, 9 -1')).toEqual({ missing: [8, 9, -1], ranges: [] });
    expect(parseMissing('8, 9 and 90 to 99')).toEqual({ missing: [8, 9], ranges: [[90, 99]] });
    expect(parseMissing('99 to 90, 0 or less').ranges).toEqual([[90, 99], [null, 0]]);
    expect(parseMissing('  ')).toEqual({ missing: [], ranges: [] });
  });

  it('leaves its cases out of the counts, and out of what the variable runs between', () => {
    expect(counted(satisfaction)).toEqual({ valid: 336, distinct: 10, min: 1, max: 10 });
    expect(rangeWords(satisfaction)).toBe('1 to 10');
    const between = (min: number, max: number) => rangeWords({ ...satisfaction, stats: { valid: 3, distinct: 3, min, max } });
    expect(between(2019, 2023)).toBe('2019 to 2023');       // years (#440)
    expect(between(1200, 58000)).toBe('1,200 to 58,000');
    expect(between(0.000348, 0.5)).toBe('0.000348 to 0.5');
    render(<VariablesView file={{ variables: [satisfaction], rows: 360 } as unknown as DataFile} />);
    expect(screen.getByRole('cell', { name: '336' })).toBeTruthy();
    expect(screen.getByRole('cell', { name: '1 to 10' })).toBeTruthy();
    expect(screen.queryByText('360')).toBeNull();
  });

  it('can be seen, changed and taken out in the box for missing codes', async () => {
    const user = userEvent.setup();
    render(<VariablesView file={{ variables: [satisfaction], rows: 360 } as unknown as DataFile} />);
    await user.click(screen.getByRole('button', { name: /satisfaction/ }));
    const box = screen.getByRole<HTMLInputElement>('textbox', { name: /Missing codes/ });
    expect(box.value).toBe('-1, 98 and above');
    await user.clear(box);
    await user.type(box, '-1, 98 and above, 0 to 1');
    expect(box.getAttribute('aria-invalid')).toBe('true');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(transform).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(box);
    await user.clear(box);
    await user.type(box, '97 to 99');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(transform.mock.calls[0]![0]).toMatchObject({ op: 'variable', missing: [], missing_range: [97, 99] });
  });

  it('is not asked for of a date, nor are value labels, which a date cannot keep', async () => {
    const user = userEvent.setup();
    const day = { ...satisfaction, name: 'visited', label: '', type: 'date', missing: [], missing_range: null, stats: { valid: 2, distinct: 2, min: '2026-01-01', max: '2026-01-02' } };
    render(<VariablesView file={{ variables: [day], rows: 2 } as unknown as DataFile} />);
    await user.click(screen.getByRole('button', { name: /visited/ }));
    expect(screen.getByRole('textbox', { name: 'Label' })).toBeTruthy();
    expect(screen.queryByRole('textbox', { name: /Missing codes/ })).toBeNull();
    expect(within(screen.getByRole('dialog')).queryByText(/Value labels/)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(transform.mock.lastCall![0]).not.toHaveProperty('values');
  });
});
