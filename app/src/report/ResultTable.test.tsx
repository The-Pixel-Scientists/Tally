// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sorting a result table by its column headings (#154).

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { TableBlock } from '../engine/types.ts';
import { canSort, ResultTable, sortedRows } from './ResultTable.tsx';

const say = vi.fn();
vi.mock('../app/store.tsx', () => ({ useStore: () => ({ say }) }));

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

describe('copying a result table', () => {
  it('says when the clipboard would not take it, and copies on the next try', async () => {
    const user = userEvent.setup();
    const write = vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValueOnce(new DOMException('busy', 'NotAllowedError'));
    vi.spyOn(navigator.clipboard, 'write').mockRejectedValue(new DOMException('busy', 'NotAllowedError'));
    render(<ResultTable block={block} />);
    const button = screen.getByRole('button', { name: /^Copy table/ });
    await user.click(button);
    await vi.waitFor(() => expect(say).toHaveBeenCalledWith(expect.stringMatching(/^It could not be copied/), 'danger'));
    expect(button.textContent).toBe('Copy table');
    await user.click(button);
    await vi.waitFor(() => expect(button.textContent).toBe('Copied'));
    expect(write).toHaveBeenCalledTimes(2);
  });
});

describe('one row of many figures', () => {
  const wide = (n: number): TableBlock => ({ type: 'table', title: 'Reliability', columns: Array.from({ length: n }, (_, i) => ({ key: `k${i}`, label: `Figure number ${i}`, format: 'int' as const })), rows: [Object.fromEntries(Array.from({ length: n }, (_, i) => [`k${i}`, i]))] });
  it('is read down the page, and not off to the right', () => {
    render(<ResultTable block={wide(10)} />);
    expect(screen.getAllByRole('row')).toHaveLength(10);
    expect(within(screen.getByRole('row', { name: /^Figure number 7/ })).getByRole('cell').textContent).toBe('7');
  });
  it('says what each end of an interval is the end of', () => {
    const ten = wide(10);
    ten.columns[1]!.label = '95% CI from';
    ten.columns[2]!.label = 'to';
    render(<ResultTable block={ten} />);
    expect(screen.getByRole('rowheader', { name: '95% CI to' })).toBeTruthy();
  });
  it('stays a row where it fits', () => {
    render(<ResultTable block={wide(5)} />);
    expect(screen.getAllByRole('columnheader')).toHaveLength(5);
  });
});
