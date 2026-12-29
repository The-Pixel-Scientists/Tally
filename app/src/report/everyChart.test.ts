// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart can be drawn and have nothing in it: the line of the BIC for 1 to 6
// classes had its axes and no line, because its places were numbers.

import { drawChart } from '@tally/charts';
import type { Chart } from '@tally/charts';
import { expect, it } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { lightTheme } from './exportImages.ts';

/** The shapes of a chart that are not its axes and grid: those are straight lines and ticks. */
const marks = (svg: Element) => [
  ...svg.querySelectorAll('rect, circle, ellipse, polygon, path:not([transform])'),
  ...[...svg.querySelectorAll('path[transform]')].filter((p) => (p.getAttribute('d') ?? '').length > 12),
];

function charts(within: unknown): Chart[] {
  if (Array.isArray(within)) return within.flatMap(charts);
  if (!within || typeof within !== 'object') return [];
  const it = within as { type?: string; chart?: Chart };
  return it.type === 'chart' && it.chart?.kind ? [it.chart] : Object.values(within).flatMap(charts);
}

const all = charts(recording);

it('draws what is in every chart, and not its axes alone', () => {
  const theme = lightTheme();
  expect(all.length).toBeGreaterThan(5);
  const empty = all.filter((c) => marks(drawChart(c, { theme, width: 720 }).svg!).length === 0);
  expect(empty.map((c) => c.title)).toEqual([]);
});

it('draws a line for each series of a line chart, whether its places are words, numbers or numbers that are names', () => {
  const line = { kind: 'line', title: 'BIC', x_label: 'Classes', y_label: 'BIC', suffix: '', decimals: 1, series: [{ name: 'BIC', values: [5, 4, 6] }], points: [{ series: 'BIC', x: 2, y: 4, label: 'Chosen', open: true }] };
  for (const c of [{ ...line, x: [1, 2, 3], x_type: 'category' }, { ...line, x: ['a', 'b', 'c'], x_type: 'category', points: [] }, { ...line, x: [1, 2, 3], x_type: 'number' }]) {
    const svg = drawChart(c as Chart, { theme: lightTheme(), width: 720 }).svg!;
    expect([...svg.querySelectorAll('path:not([transform])')].filter((p) => (p.getAttribute('d') ?? '').split('L').length === 3)).toHaveLength(1);
  }
});
