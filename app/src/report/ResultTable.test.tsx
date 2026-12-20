// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sorting a result table by its column headings (#154).

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import type { TableBlock } from '../engine/types.ts';
import { canSort, ResultTable, sortedRows } from './ResultTable.tsx';

const block: TableBlock = {
  type: 'table',
  title: 'Region',
  columns: [
    { key: 'v', label: 'Region', format: 'text' },
    { key: 'n', label: 'N', format: 'int' },
  ],
  rows: [{ v: 'North', n: 30 }, { v: 'south', n: null }, { v: 'East', n: 12 }, { v: 'West', n: 30 }, { v: 'Total', n: 72, _total: true }],
};

const firstColumn = () => screen.getAllByRole('rowheader').map((c) => c.textContent);

describe('sorting a result table', () => {
  it('sorts on a click, then the other way, then back, with totals at the foot', async () => {
    const user = userEvent.setup();
    render(<ResultTable block={block} />);
    const n = screen.getByRole('button', { name: /^N: sort ascending/ });
    await user.click(n);
    expect(firstColumn()).toEqual(['East', 'North', 'West', 'south', 'Total']);
    expect(screen.getByRole('columnheader', { name: /^N/ }).getAttribute('aria-sort')).toBe('ascending');
    await user.click(n);
    expect(firstColumn()).toEqual(['North', 'West', 'East', 'south', 'Total']);
    await user.click(n);
    expect(firstColumn()).toEqual(['North', 'south', 'East', 'West', 'Total']);
    expect(screen.getByRole('columnheader', { name: /^N/ }).getAttribute('aria-sort')).toBeNull();
  });

  it('sorts words ignoring case, from the keyboard too', async () => {
    const user = userEvent.setup();
    render(<ResultTable block={block} />);
    within(screen.getAllByRole('columnheader')[0]!).getByRole('button').focus();
    await user.keyboard('{Enter}');
    expect(firstColumn()).toEqual(['East', 'North', 'south', 'West', 'Total']);
  });

  it('leaves alone tables with merged cells or too few rows', () => {
    expect(canSort({ ...block, columns: [{ ...block.columns[0]!, merge: true }, block.columns[1]!] })).toBe(false);
    expect(canSort({ ...block, rows: block.rows.slice(0, 2) })).toBe(false);
    expect(sortedRows(block, { key: 'n', dir: 'desc' })).toEqual([0, 3, 2, 1, 4]);
  });
});
