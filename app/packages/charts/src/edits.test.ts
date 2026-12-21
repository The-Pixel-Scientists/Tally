// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import { build } from './draw.ts';
import { applyEdits, categoriesOf } from './edits.ts';
import type { BarChart, Chart, ForestChart } from './types.ts';

const palette = { series: ['#1', '#2', '#3', '#4', '#5', '#6', '#7', '#8'], mark: '#333333', ink: '#111111', muted: '#777777', grid: '#eeeeee', surface: '#ffffff', diverge: ['#a00', '#eee', '#00a'] as [string, string, string] };

const bar: BarChart = {
  kind: 'bar',
  title: 'Mean by region',
  x_label: 'Region',
  y_label: 'Mean',
  categories: ['North', 'South', 'East'],
  series: [{ name: 'Mean', values: [1, 2, 3] }],
  errors: [[[0, 2], [1, 3], [2, 4]]],
  letters: ['a', 'ab', 'b'],
  stacked: false,
  horizontal: false,
  suffix: '',
  decimals: 1,
};

describe('chart edits', () => {
  it('changes the words, reorders every per-category figure together, and keeps the rest', () => {
    const { chart, missed } = applyEdits(bar, { headline: 'East led', title: 'Means', y_label: 'Score', order: ['East', 'North'] });
    const b = chart as BarChart & { headline?: string };
    expect(missed).toEqual([]);
    expect([b.headline, b.title, b.y_label, b.x_label]).toEqual(['East led', 'Means', 'Score', 'Region']);
    expect(b.categories).toEqual(['East', 'North', 'South']);
    expect(b.series[0]!.values).toEqual([3, 1, 2]);
    expect(b.errors![0]).toEqual([[2, 4], [0, 2], [1, 3]]);
    expect(b.letters).toEqual(['b', 'a', 'ab']);
    expect(bar.categories).toEqual(['North', 'South', 'East']);
  });

  it('names what no longer fits after a new run instead of dropping it', () => {
    const { chart, missed } = applyEdits(bar, { order: ['West', 'South'], highlight: ['West', 'East'], notes: [{ at: 'Gone', text: 'Was here' }, { at: 'East', text: 'New clinic' }] });
    expect((chart as BarChart).categories).toEqual(['South', 'North', 'East']);
    expect((chart as BarChart).highlight).toEqual(['East']);
    expect((chart as BarChart).notes).toEqual([{ at: 'East', text: 'New clinic' }]);
    expect(missed).toEqual(['the place of “West”, which this chart no longer has', 'the highlight on “West”, which this chart no longer has', 'the note “Was here” on “Gone”, which this chart no longer has']);
  });

  it('says when a kind of chart does not take a change', () => {
    const heat: Chart = { kind: 'heat', title: 'r', rows: ['a'], cols: ['a'], values: [[1]], min: -1, max: 1, decimals: 2 };
    expect(applyEdits(heat, { highlight: ['a'], order: ['a'], y_label: 'x' }).missed).toEqual([
      'the up axis name, which this chart does not have',
      'the order, which this chart does not take',
      'the highlight, which this chart does not take',
    ]);
  });

  it('keeps pooled forest rows at the foot', () => {
    const forest: ForestChart = { kind: 'forest', title: 'f', x_label: '', ref: 0, log: false, rows: [{ label: 'A', est: 1, lo: 0, hi: 2 }, { label: 'B', est: 1, lo: 0, hi: 2 }, { label: 'Pooled', est: 1, lo: 0, hi: 2, summary: true }] };
    expect(categoriesOf(forest)).toEqual(['A', 'B']);
    expect((applyEdits(forest, { order: ['B'] }).chart as ForestChart).rows.map((r) => r.label)).toEqual(['B', 'A', 'Pooled']);
  });

  it('mutes the bars outside a highlight and writes a note over its bar', () => {
    const svg = build(applyEdits(bar, { highlight: ['South'], notes: [{ at: 'South', text: 'Pilot area' }] }).chart, palette, 500).plot!;
    const fills = [...svg.querySelectorAll('rect')].map((r) => r.getAttribute('fill')).filter((f) => f === palette.mark || f === palette.grid);
    expect(fills.filter((f) => f === palette.mark)).toHaveLength(1);
    expect(fills.filter((f) => f === palette.grid).length).toBeGreaterThanOrEqual(2);
    expect([...svg.querySelectorAll('text')].some((t) => t.textContent === 'Pilot area')).toBe(true);
  });
});
