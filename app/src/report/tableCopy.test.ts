// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A copied table pastes into Word as a ruled table, and into a spreadsheet as cells (#25).

import { describe, expect, it, vi } from 'vitest';

import type { TableBlock } from '../engine/types.ts';
import { copyTable, tableHtml, tableText } from './tableCopy.ts';

const block: TableBlock = {
  type: 'table',
  title: 'Region by gender',
  spanner: 'Gender',
  columns: [
    { key: 'region', label: 'Region', format: 'text' },
    { key: 'women', label: 'Women', format: 'pct' },
    { key: 'men', label: 'Men', format: 'pct' },
  ],
  rows: [
    { region: 'North <A&B>', women: 55, men: 45 },
    { region: 'Total', women: 100, men: 100, _total: true },
  ],
  footnotes: ['Percentages within gender.'],
};

describe('A table on the clipboard', () => {
  it('is HTML with its rules and alignment written in, and its text made safe', () => {
    const html = new DOMParser().parseFromString(tableHtml(block), 'text/html');
    const table = html.querySelector('table')!;
    expect(html.querySelector('p')!.textContent).toBe('Region by gender');
    expect(table.querySelector('thead th[colspan="2"]')!.textContent).toBe('Gender');
    const head = [...table.querySelectorAll('thead tr:last-child th')];
    expect(head.map((h) => h.textContent)).toEqual(['Region', 'Women', 'Men']);
    expect(head[1]!.getAttribute('style')).toContain('text-align:right');
    const rows = [...table.querySelectorAll('tbody tr')];
    expect(rows[0]!.querySelector('td')!.textContent).toBe('North <A&B>');
    expect(rows[1]!.querySelector('td')!.getAttribute('style')).toContain('font-weight:bold');
    expect(rows[1]!.querySelector('td')!.getAttribute('style')).toContain('border-top');
    expect([...html.querySelectorAll('p')].at(-1)!.textContent).toBe('Percentages within gender.');
  });

  it('is tab-separated text for a spreadsheet', () => {
    const lines = tableText(block).split('\n');
    expect(lines[0]).toBe('Region by gender');
    expect(lines[1]).toBe('Region\tWomen\tMen');
    expect(lines[2]!.split('\t')).toHaveLength(3);
    expect(lines.at(-1)).toBe('Percentages within gender.');
  });

  it('falls back to text where the page may not write HTML', async () => {
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    await copyTable(block);
    expect(writeText).toHaveBeenCalledWith(tableText(block));
  });
});
