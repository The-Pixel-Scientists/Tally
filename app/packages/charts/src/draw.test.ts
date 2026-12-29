// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every chart kind the engine sends is drawn. A kind that falls through to
// "no plot" shows the person a title over an empty space, so it fails here.

import { describe, expect, it } from 'vitest';

import { flowLayout } from './flow.ts';
import type { Chart, DotChart } from './types.ts';
import { chartFooter, chartTable, describeChart, TABLE_ROWS } from './describe.ts';
import { build, branch, middleOut, divergingSegments, drawChart, estimationLayout, heatHalf, pathLayout, treeLayout, arrowLabels, residualPanels, logTicks, mosaicTiles, pointsAxis, reachOf, slopeWay, calledBy, factorLayout, twoLines, onLines, under, beside, clearerOn, asDays } from './draw.ts';
import type { ChartTheme } from './theme.ts';

const palette: ChartTheme = {
  series: ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'],
  mark: '#33363b',
  ink: '#111111',
  muted: '#666666',
  grid: '#eeeeee',
  surface: '#ffffff',
  diverge: ['#257de0', '#eeeeee', '#ec4647'],
};

const charts: Chart[] = [
  { kind: 'bar', title: 'Bar', x_label: '', y_label: '', categories: ['a', 'b'], series: [{ name: 'n', values: [1, 2] }], stacked: false, horizontal: false, suffix: '', decimals: 0 },
  { kind: 'box', title: 'Box', x_label: '', y_label: '', groups: [{ name: 'a', q1: 1, median: 2, q3: 3, lo: 0, hi: 4, mean: 2, n: 9, outliers: [] }] },
  { kind: 'hist', title: 'Hist', x_label: '', y_label: '', bins: [{ x0: 0, x1: 1, count: 3 }] },
  { kind: 'heat', title: 'Heat', rows: ['a'], cols: ['a'], values: [[1]], min: -1, max: 1, decimals: 2 },
  { kind: 'line', title: 'Line', x_label: '', y_label: '', x: [0, 1], series: [{ name: 'Model', values: [0, 1] }, { name: 'Chance', values: [0, 1], dashed: true }], suffix: '', decimals: 2 },
  { kind: 'line', title: 'Means', x_label: '', y_label: '', x: ['a', 'b'], x_type: 'category', series: [{ name: 'm', values: [1, 2], lo: [0, 1], hi: [2, 3] }], suffix: '', decimals: 2 },
  { kind: 'scatter', title: 'Scatter', x_label: 'x', y_label: 'y', points: [[1, 2], [2, 3]], lines: [{ name: 'Line of best fit', points: [[1, 2], [2, 3]] }] },
  { kind: 'scatter', title: 'Groups', x_label: '', y_label: '', points: [[1, 2, 0], [2, 3, 1]], groups: ['a', 'b'], flip_y: true },
  { kind: 'segments', title: 'Dendrogram', y_label: 'Distance', segments: [[[5, 0], [5, 1], [15, 1], [15, 0]]], leaves: ['1', '2'], leaf_step: 10, leaf_start: 5, cut: 0.5 },
  { kind: 'forest', title: 'Forest', x_label: 'Odds ratio', rows: [{ label: 'age', est: 1.2, lo: 0.9, hi: 1.6 }, { label: 'Pooled', est: 1.1, lo: 1, hi: 1.3, summary: true }], ref: 1, log: true },
  { kind: 'rain', title: 'Rain', x_label: 'income', y_label: 'region', groups: [{ name: 'North', n: 3, q1: 1, median: 2, q3: 3, lo: 1, hi: 3, mean: 2, density: [[0, 0.1], [2, 0.3], [4, 0.1]], points: [1, 2, 3] }, { name: 'South', n: 2, q1: 2, median: 3, q3: 4, lo: 2, hi: 4, mean: 3, density: [[1, 0.2], [3, 0.4], [5, 0.2]], points: [2, 4] }] },
  { kind: 'dots', title: 'Means', x_label: 'Mean', rows: [{ label: 'q1', est: 3.1, lo: 3.0, hi: 3.2, n: 600 }, { label: 'q2', est: 2.9, lo: 2.8, hi: 3.0 }], decimals: 2 },
  { kind: 'dots', title: 'Mean against 3', x_label: 'Mean', rows: [{ label: 'q1', est: 3.6, lo: 3.5, hi: 3.7 }], decimals: 2, ref: { value: 3, label: '3, the value tested against' } },
  { kind: 'dots', title: 'Against the margin', x_label: 'Difference', rows: [{ label: 'Women minus Men', est: -2.78, lo: -3.91, hi: -1.65, n: 600 }], decimals: 2, ref: { value: 0, label: 'No difference' }, band: { lo: -3, hi: 3, label: 'Margin: −3.00 to 3.00' }, level: 90 },
  { kind: 'estimation', title: 'Estimation', y_label: 'score', groups: [{ name: 'Men', n: 3, mean: 6, lo: 4, hi: 8, points: [5, 6, 7] }, { name: 'Women', n: 3, mean: 4, lo: 3, hi: 5, points: [3, 4, 5] }], difference: { label: 'Men minus Women', est: 2, lo: 0.5, hi: 3.5 }, decimals: 2 },
  { kind: 'slope', title: 'Slope', y_label: 'Value', labels: ['before', 'after'], pairs: [[1, 2], [3, 2], [2, 2]], means: [{ mean: 2, lo: 1, hi: 3 }, { mean: 2, lo: 1.5, hi: 2.5 }], counts: { up: 1, down: 1, same: 1 }, decimals: 2 },
  { kind: 'residuals', title: 'Checks of the model', points: [[1, 0.5, 0.6, 0.1, 0.01, -1], [2, -0.4, -0.5, 0.2, 0.02, 0], [3, 0.1, 0.2, 0.3, 0.05, 1]], smooth: { fitted: [[1, 0], [3, 0]], scale: [[1, 0.6], [3, 0.6]] }, contours: [{ cook: 0.5, points: [[0.1, 3], [0.3, 1.5]] }, { cook: 1, points: [[0.1, 4], [0.3, 2]] }], n: 3, summary: { beyond3: 0, max_cook: 0.05, max_leverage: 0.3 } },
  { kind: 'factors', title: 'The model', items: ['q1', 'q2', 'q3', 'q4', 'q5', 'q6'], factors: [{ name: 'Trust in others', loads: [{ item: 0, std: 0.78, p: 0.001 }, { item: 1, std: 0.69, p: 0.001 }, { item: 2, std: 0.65, p: 0.001 }] }, { name: 'Worry', loads: [{ item: 3, std: 0.85, p: 0.001 }, { item: 4, std: -0.71, p: 0.001 }, { item: 5, std: 0.61, p: 0.001 }, { item: 2, std: 0.2, p: 0.03 }] }], links: [{ a: 0, b: 1, r: 0.19, p: 0.001 }], decimals: 2 },
  { kind: 'paths', title: 'age → score1 → score2', nodes: { x: 'age', m: 'score1', y: 'score2' }, paths: [{ name: 'a', from: 'x', to: 'm', b: 0.1, lo: 0.05, hi: 0.15, p: 0.0001 }, { name: 'b', from: 'm', to: 'y', b: 0.8, lo: 0.7, hi: 0.9, p: 0.0001 }, { name: 'c′', from: 'x', to: 'y', b: 0.01, lo: -0.02, hi: 0.04, p: 0.4 }], total: { b: 0.09, lo: 0.04, hi: 0.14, p: 0.001 }, indirect: { b: 0.08, lo: 0.04, hi: 0.12 }, decimals: 3 },
  { kind: 'missingness', title: 'Gaps', variables: ['a', 'b'], patterns: [{ n: 8, pct: 80, missing: [false, false] }, { n: 2, pct: 20, missing: [false, true] }], pct: [0, 20], total: 2, n: 10 },
  { kind: 'panels', title: 'Parts', x: ['a', 'b', 'c'], panels: [{ name: 'Observed', y_label: 'y', series: [{ name: 'Observed', values: [1, 2, 3] }, { name: 'Trend', values: [null, 2, null], dashed: true }] }, { name: 'Season', y_label: 'Effect', series: [{ name: 'Season', values: [0.5, -0.5, 0] }], ref: 0 }] },
  { kind: 'survival', title: 'Survival', x_label: 'Months', y_label: 'Surviving', times: [0, 5, 10], groups: [{ name: 'A', steps: [[0, 100, 100, 100], [3, 80, 60, 92], [12, 80, 60, 92]], censored: [[6, 80]], at_risk: [10, 6, 1] }, { name: 'B', steps: [[0, 100, 100, 100], [8, 50, 30, 70], [9, 50, 30, 70]], censored: [], at_risk: [8, 7, 0] }] },
  { kind: 'tree', title: 'Tree', what: 'x', classify: true, root: { rule: '', n: 100, pct: 100, label: 'Yes', share: 60, children: [{ rule: 'age ≤ 40', n: 70, pct: 70, label: 'Yes', share: 75, children: [] }, { rule: 'age > 40', n: 30, pct: 30, label: 'No', share: 75, children: [] }] } },
  { kind: 'splom', title: 'Scatterplot matrix', variables: ['a', 'b', 'c'], rows: [[1, 2, 3], [2, 3, 1], [3, 1, 2]], r: [[1, 0.5, -0.5], [0.5, 1, -0.5], [-0.5, -0.5, 1]], symbol: 'r' },
  { kind: 'flow', title: 'Path model', things: [{ name: 'Trust in others', factor: true, r2: null }, { name: 'age', factor: false, r2: null }, { name: 'Worry', factor: true, r2: 0.12 }, { name: 'vote', factor: false, r2: 0.3 }], paths: [{ from: 0, to: 2, std: -0.31, p: 0.001 }, { from: 1, to: 2, std: 0.04, p: 0.4 }, { from: 2, to: 3, std: 0.5, p: 0.001 }, { from: 1, to: 3, std: 0.2, p: 0.01 }], links: [{ a: 0, b: 1, r: 0.1, p: 0.02 }], decimals: 2 },
  { kind: 'mosaic', title: 'Mosaic', x_label: 'gender', y_label: '% within gender', rows: ['North', 'South'], cols: ['Men', 'Women'], widths: [40, 60], heights: [[25, 75], [50, 50]], decimals: 1 },
  { kind: 'diverging', title: 'Scale', x_label: '% of cases with an answer', categories: ['Disagree', 'Neither', 'Agree'], items: [{ name: 'q1', values: [20, 30, 50] }, { name: 'q2', values: [40, 40, 20] }], neutral: 1, decimals: 1 },
];

describe('charts', () => {
  it.each(charts.map((c) => [c.title, c] as const))('draws %s', (_, chart) => {
    const built = build(chart, palette, 600);
    expect(built.plot).not.toBeNull();
    expect(built.plot?.querySelector('g')).not.toBeNull();
  });

  it('cuts short an interval many times as wide as the rest, and says how far it goes', () => {
    const errors: [number, number][] = [[-327.4, 407.4], [5, 40], [14, 26], [16, 28], [12, 30]];
    const chart: Chart = { kind: 'bar', title: 'Gifts by month', x_label: '', y_label: 'Mean', categories: ['Sep', 'Oct', 'Nov', 'Dec', 'Jan'], series: [{ name: 'Mean', values: [40, 22, 20, 22, 21] }], stacked: false, horizontal: true, suffix: '', decimals: 1, errors: [errors] };
    const drawn = build(chart, palette, 600);
    expect(drawn.plot!.textContent).toContain('← -327.4');
    expect(drawn.plot!.textContent).toContain('407.4 →');
    expect(drawn.plot!.textContent).not.toContain('200');
    expect(drawn.legend![0]!.name).toBe('Confidence interval, cut short where an arrow says how far it goes');
    expect(JSON.stringify(chartTable(chart)!.rows[0])).toContain('-327.4 to 407.4');
    const upright = build({ ...chart, horizontal: false }, palette, 600);
    expect(upright.plot!.textContent).toContain('↑ 407.4');
    const asDots = build({ kind: 'dots', title: '', x_label: '', decimals: 1, rows: errors.map(([lo, hi], i) => ({ label: `g${i}`, est: (lo + hi) / 2, lo, hi })) }, palette, 600);
    expect(asDots.plot!.textContent).toContain('407.4 →');
  });

  it('draws every interval whole where that crushes nothing, or where most are wide', () => {
    expect(reachOf([0, 5, 6], [[4, 6], [2, 10]])).toBeUndefined();
    expect(reachOf([0, 5, 6], [[-300, 300], [-250, 260], [4, 6]])).toBeUndefined();
    expect(reachOf([0, 5, 5.2], [[-30, 40], [-28, 38]])).toBeUndefined();
    expect(reachOf([0, 5, 6], [[5, 7], [4, 6], [-300, 5]])).toEqual([-1.75, 7]);
    expect(reachOf([], [])).toBeUndefined();
  });

  it('names the answers of a rating on its axis, and draws one line for everybody who went the same way', () => {
    const words = { 1: 'Not at all', 2: 'Slightly', 3: 'Very' };
    const pairs: [number, number][] = [...Array.from({ length: 9 }, (): [number, number] => [1, 3]), [1, 2], [3, 2], [2, 2]];
    const slope: Chart = { kind: 'slope', title: '', y_label: 'Value', labels: ['Before', 'How confident do you feel after it?'], pairs, means: [{ mean: 1, lo: 1, hi: 2 }, { mean: 3, lo: 2, hi: 3 }], centre: 'median', counts: { up: 10, down: 1, same: 1 }, decimals: 2, words };
    const { plot, legend } = build(slope, palette, 600);
    for (const w of Object.values(words)) expect(plot!.textContent).toContain(w);
    expect(plot!.textContent).not.toContain('1.5');
    const widths = [...plot!.querySelectorAll('g[aria-label=line] path')].map((l) => Number(l.getAttribute('stroke-width'))).filter(Boolean);
    expect(widths).toEqual([9, 1, 1, 1]);
    expect(legend!.map((l) => l.name)).toEqual(['Higher on the second (10)', 'Lower on the second (1)', 'The same (1)', 'A wider line is more cases', 'Median, with its 95% confidence interval']);
    // Measurements keep their figures, and a line each.
    const measured = build({ ...slope, pairs: pairs.map(([a, b]) => [a + 0.5, b]) }, palette, 600);
    expect(measured.plot!.textContent).not.toContain('Slightly');
    expect(measured.legend!.some((l) => l.name.includes('wider'))).toBe(false);

    const box = build({ kind: 'box', title: '', x_label: '', y_label: '', words, groups: [{ name: 'a', q1: 1, median: 2, q3: 2.5, lo: 1, hi: 3, mean: 2, n: 9, outliers: [] }] }, palette, 600);
    for (const w of Object.values(words)) expect(box.plot!.textContent).toContain(w);
    expect(pointsAxis([0, 4]).y.ticks).toEqual([0, 1, 2, 3, 4]);
    expect(pointsAxis([0, 40]).y).toEqual({});
    expect(pointsAxis([]).y).toEqual({});
  });

  it('draws no bar for a group with nothing to show, rather than one at nought', () => {
    const chart: Chart = { kind: 'bar', title: 'Mean income', x_label: '', y_label: '', categories: ['a', 'b', 'c'], series: [{ name: 'Mean', values: [1, null, 2] }], stacked: false, horizontal: false, suffix: '', decimals: 1, letters: ['x', 'y', 'z'] };
    const words = [...build(chart, palette, 600).plot!.querySelectorAll('text')].map((t) => t.textContent);
    expect(words).toContain('1.0');
    expect(words).not.toContain('0.0');
    expect(words.filter((w) => ['x', 'y', 'z'].includes(w!))).toEqual(['x', 'z']);
    expect(chartTable(chart)!.rows.map((r) => r[1])).toEqual(['1.0', '', '2.0']);
  });

  it('gives every label under an axis room of its own (#326)', () => {
    const names = ['confidence before the course', 'confidence after the course'];
    const { tickFormat, tickRotate, room } = under(names, 115);
    expect([tickRotate, tickFormat(names[0]!)]).toEqual([0, 'confidence\nbefore the\ncourse']);
    expect(room).toBeGreaterThan(20);
    expect(under(['a', 'b'], 115)).toMatchObject({ tickRotate: 0, room: 0 });
    // Too many for words to be read level: leant over, and cut in the middle, since names that begin alike differ at the end.
    const many = under(Array.from({ length: 20 }, (_, i) => `How satisfied were you with day ${i + 1}`), 28);
    expect(many.tickRotate).toBe(-65);
    expect(many.tickFormat('How satisfied were you with day 7')).toBe('How satisf…day 7');
    // More than can be named even so: every other one, not all of them on top of each other.
    const crowd = Array.from({ length: 60 }, (_, i) => `Item ${i}`);
    expect(crowd.map(under(crowd, 9).tickFormat).filter(Boolean)).toHaveLength(30);
    expect(onLines('Supercalifragilistic', 8, 3)).toBe('Superca-\nlifragi-\nlistic');
    // One word each, a little too long for its bar: leant over, not broken.
    const words = ['Energy', 'Insurance', 'Childcare'];
    expect(words.map(under(words, 58).tickFormat)).toEqual(words);
    expect(under(words, 58).tickRotate).toBe(-65);
    expect(onLines('one two three four five six seven', 7, 2).split('\n')).toHaveLength(2);

    // Alike at both ends: the part that differs is what stays, leant, wrapped or beside a row.
    const subjects = ['teaching', 'catering', 'counselling', 'computing'].map((x) => `Satisfaction with ${x} at school`);
    expect(subjects.map(under(subjects, 30).tickFormat)).toEqual(['Satis…teaching at s…', 'Satis…catering at s…', 'Satis…counselling a…', 'Satis…computing at…']);
    const wordy = ['before', 'after', 'during'].map((x) => `Thinking about the last twelve months at your place of work, how safe did you feel ${x} the change to the new shift pattern in the yard`);
    expect(new Set(wordy.map(under(wordy, 60).tickFormat)).size).toBe(3);
    expect(wordy.map(beside(wordy).label).map((x) => /before|after|during/.exec(x)?.[0])).toEqual(['before', 'after', 'during']);
    // Alike in two places, as the days are here for each of three things rated.
    const twice = Array.from({ length: 24 }, (_, i) => `How satisfied were you with the ${['room', 'speaker', 'food'][i % 3]} on day ${i + 1} overall?`);
    expect(new Set(twice.map(under(twice, 26).tickFormat)).size).toBe(24);
    const codes = ['A', 'B', 'C'].map((x) => `${'0'.repeat(30)}${x}${'0'.repeat(30)}`);
    expect(new Set(codes.map(under(codes, 30).tickFormat)).size).toBe(3);

    const drawn = build({ kind: 'bar', title: '', x_label: '', y_label: '', categories: names, series: [{ name: 'Mean', values: [1, 2] }], stacked: false, horizontal: false, suffix: '', decimals: 1 }, palette, 680).plot!;
    const said = [...drawn.querySelectorAll('text')].map((x) => [...x.querySelectorAll('tspan')].map((l) => l.textContent));
    expect(said).toContainEqual(['confidence before', 'the course']);
  });

  it('names every wide column of a mosaic, and leaves out only what has no room (#326)', () => {
    const cols = ['North', 'East', 'Rare one', 'Rare two', 'South'];
    const chart = { kind: 'mosaic', title: '', x_label: '', y_label: '', cols, rows: ['No', 'Yes'], widths: [30, 38, 1.2, 0.8, 30], heights: cols.map(() => [40, 60]), decimals: 1 } as never;
    const said = [...build(chart, palette, 680).plot!.querySelectorAll('text')].map((x) => x.textContent);
    expect(cols.filter((c) => said.includes(c))).toEqual(['North', 'East', 'Rare one', 'South']);
  });

  it('centres a rating scale on its middle answer, and names every answer in the legend', () => {
    const scale = charts.find((c) => c.kind === 'diverging')!;
    if (scale.kind !== 'diverging') throw new Error('no scale');
    const q1 = divergingSegments(scale).filter((s) => s.row === 0);
    // Disagree 20 sits left of the middle answer's 30, split 15 and 15 across the centre.
    expect(q1.map((s) => [s.x1, s.x2])).toEqual([[-35, -15], [-15, 15], [15, 65]]);
    const even = divergingSegments({ ...scale, categories: ['No', 'Yes'], items: [{ name: 'q', values: [30, 70] }], neutral: null });
    expect(even.map((s) => [s.x1, s.x2])).toEqual([[-30, 0], [0, 70]]);
    const legend = build(scale, palette, 600).legend;
    expect(legend.map((l) => l.name)).toEqual(['Disagree', 'Neither', 'Agree']);
    expect(legend[0]!.colour).not.toBe(legend[2]!.colour);
    expect(chartTable(scale)?.rows).toEqual([['q1', '20.0%', '30.0%', '50.0%'], ['q2', '40.0%', '40.0%', '20.0%']]);
    expect(describeChart({ ...scale, description: undefined })).toMatch(/centred on the middle answer, Neither/);
  });

  it("sizes a mosaic's columns by their share of the cases and its tiles by the share within", () => {
    const m = charts.find((c) => c.kind === 'mosaic')!;
    if (m.kind !== 'mosaic') throw new Error('no mosaic');
    const tiles = mosaicTiles(m, 1);
    expect(tiles.map((t) => [t.x1, t.x2, t.y1, t.y2])).toEqual([[0, 40, 75, 100], [0, 40, 0, 75], [41, 101, 50, 100], [41, 101, 0, 50]]);
    expect(build(m, palette, 600).legend.map((l) => l.name)).toEqual(['North', 'South']);
    expect(chartTable(m)?.rows).toEqual([['Men', '40.0%', '25.0%', '75.0%'], ['Women', '60.0%', '50.0%', '50.0%']]);
  });

  it("tabulates a dot plot's estimates and intervals", () => {
    const d = charts.find((c) => c.kind === 'dots')!;
    expect(chartTable(d)?.rows).toEqual([['q1', '3.10', '3.00', '3.20', '600'], ['q2', '2.90', '2.80', '3.00', '']]);
    expect(describeChart({ ...d, description: undefined })).toBe('Dot plot of 2 estimates of the mean, each with a line for its 95% confidence interval: q1, 3.10 and q2, 2.90.');
  });

  it("puts an estimation plot's zero difference level with the second group's mean", () => {
    const e = charts.find((c) => c.kind === 'estimation')!;
    if (e.kind !== 'estimation') throw new Error('no estimation plot');
    const L = estimationLayout(e);
    // The difference's axis is the measure's scale moved: zero at Women's mean (4), the difference (2) level with Men's (6).
    expect(L.base).toBe(4);
    expect(L.base + e.difference.est).toBe(L.first);
    expect(L.ticks).toContain(0);
    expect(L.span[0]).toBeLessThanOrEqual(3);
    expect(L.span[1]).toBeGreaterThanOrEqual(8);
    expect(chartTable(e)?.rows).toEqual([['Men', '3', '6.00', '4.00', '8.00'], ['Women', '3', '4.00', '3.00', '5.00'], ['Difference, Men minus Women', '', '2.00', '0.50', '3.50']]);
    expect(describeChart({ ...e, description: undefined })).toMatch(/difference, Men minus Women, of 2.00 on an axis of its own, with a 95% interval from 0.50 to 3.50 that does not include zero/);
  });

  it('colours a slope chart by which way each case moved, and counts them in the legend', () => {
    const sl = charts.find((c) => c.kind === 'slope')!;
    if (sl.kind !== 'slope') throw new Error('no slope chart');
    expect(sl.pairs.map(slopeWay)).toEqual(['up', 'down', 'same']);
    expect(build(sl, palette, 600).legend.map((l) => l.name)).toEqual(['Higher on after (1)', 'Lower on after (1)', 'The same (1)', 'Mean, with its 95% confidence interval']);
    expect(chartTable(sl)?.rows[1]).toEqual(['2', '3', '2', '-1']);
    expect(build({ ...sl, centre: 'median' }, palette, 600).legend.at(-1)!.name).toBe('Median, with its 95% confidence interval');
    expect(describeChart({ ...sl, centre: 'median', description: undefined })).toMatch(/joins the medians/);
    expect(describeChart({ ...sl, description: undefined })).toMatch(/^Slope chart from before to after: each case as a line, 1 case higher on after, 1 case lower and 1 case the same/);
  });

  it('gives each point of a line across categories its own interval, not a band between them', () => {
    const means = charts.find((c) => c.title === 'Means' && c.kind === 'line')!;
    const plot = build(means, palette, 600).plot!;
    expect(plot.querySelector('g[aria-label="area"]')).toBeNull();
    expect(plot.querySelector('g[aria-label="rule"]')).not.toBeNull();
  });

  it("writes a means chart's letters over its bars and into its table", () => {
    const bar = { ...charts[0]!, categories: ['a', 'b', 'c'], series: [{ name: 'Mean', values: [3, 2, 1] }], letters: ['a', 'ab', 'b'], letters_note: 'Groups that share a letter did not differ in the Tukey HSD comparisons.' } as Chart;
    const plot = build(bar, palette, 600).plot!;
    expect([...plot.querySelectorAll('text')].map((t) => t.textContent)).toEqual(expect.arrayContaining(['a', 'ab', 'b']));
    const table = chartTable(bar)!;
    expect(table.columns.at(-1)).toBe('Letters');
    expect(table.rows.map((r) => r.at(-1))).toEqual(['a', 'ab', 'b']);
    expect(table.note).toMatch(/Tukey/);
    expect(describeChart(bar)).toMatch(/share a letter.* Letters by bar: a \(a\), b \(ab\) and c \(b\)\.$/);
  });

  it('shades a scatter plot\'s confidence band and names it in a translucent swatch', () => {
    const sc = { ...charts.find((c) => c.title === 'Scatter')!, band: { name: '95% confidence band for the line', points: [[1, 1.5, 2.5], [2, 2.5, 3.5]] } } as Chart;
    const built = build(sc, palette, 600);
    expect(built.plot!.querySelector('g[aria-label="area"]')).not.toBeNull();
    expect(built.legend.at(-1)).toEqual({ name: '95% confidence band for the line', colour: palette.series[0], opacity: 0.22 });
    expect(describeChart(sc)).toMatch(/line of best fit and a shaded 95% confidence band for the line drawn over them/);
  });

  it('draws a circles matrix as circles above the diagonal and figures below', () => {
    expect([heatHalf(0, 1), heatHalf(1, 0), heatHalf(1, 1)]).toEqual(['circle', 'figure', 'diagonal']);
    const m = { kind: 'heat', title: 'Pearson correlations', rows: ['a', 'b', 'c'], cols: ['a', 'b', 'c'], values: [[1, 0.5, -0.2], [0.5, 1, 0.1], [-0.2, 0.1, 1]], min: -1, max: 1, decimals: 2, marks: 'circles' } as Chart;
    const plot = build(m, palette, 600).plot!;
    expect(plot.querySelectorAll('g[aria-label="dot"] circle')).toHaveLength(3);
    expect([...plot.querySelectorAll('g[aria-label="text"] text')].map((t) => t.textContent)).toEqual(['0.50', '-0.20', '0.10']);
    expect(describeChart(m)).toMatch(/above the diagonal each pair is a circle/);
  });

  it('keeps to the size of the residuals, however small the outcome', () => {
    const r = charts.find((c) => c.kind === 'residuals')!;
    if (r.kind !== 'residuals') throw new Error('no residual check');
    const svg = drawChart({ ...r, points: r.points.map(([fitted, resid, ...rest]) => [fitted, resid / 1000, ...rest] as (typeof r.points)[number]) }, { theme: palette, width: 640 }).svg!;
    const heights = [...svg.querySelector(':scope > svg')!.querySelectorAll('circle')].map((d) => Number(d.getAttribute('cy')));
    expect(Math.max(...heights) - Math.min(...heights)).toBeGreaterThan(100);
  });

  it('draws the four checks of a model as four panels in one picture', () => {
    const r = charts.find((c) => c.kind === 'residuals')!;
    if (r.kind !== 'residuals') throw new Error('no residual check');
    expect(residualPanels(r).map((p) => p.title)).toEqual(['Residuals against fitted', 'Normal Q-Q', 'Scale-location', 'Residuals against leverage']);
    const svg = drawChart(r, { theme: palette, width: 640 }).svg!;
    expect(svg.tagName.toLowerCase()).toBe('svg');
    expect(svg.querySelectorAll(':scope > svg')).toHaveLength(4);
    expect(chartTable(r)?.rows[2]).toEqual(["Largest Cook's distance", '0.050']);
  });

  it('lays a mediation out as X, M above, then Y, with a dashed path where the interval includes zero', () => {
    const L = pathLayout(600, 250);
    expect(L.x.cx).toBeLessThan(L.m.cx);
    expect(L.m.cx).toBeLessThan(L.y.cx);
    expect(L.m.cy).toBeLessThan(L.x.cy);
    const m = charts.find((c) => c.kind === 'paths')!;
    const svg = build(m, palette, 600).plot!;
    const lines = [...svg.querySelectorAll('line')];
    expect(lines.map((l) => l.getAttribute('stroke-dasharray'))).toEqual(['', '', '5 4']);
    expect(chartTable(m)?.rows.at(-1)).toEqual(['Indirect effect, a × b (bootstrap)', '0.080', '0.040', '0.120']);
  });

  it('draws a line from each factor to its items, dashed where the item goes against it', () => {
    const f = charts.find((c) => c.kind === 'factors')!;
    if (f.kind !== 'factors') throw new Error('no factor diagram');
    const L = factorLayout(f, 600);
    expect(Math.abs(L.factors[1]!.cy - L.factors[0]!.cy)).toBeGreaterThanOrEqual(L.oval.h + 16);
    const built = build(f, palette, 600);
    const lines = [...built.plot!.querySelectorAll('line')];
    expect(lines).toHaveLength(7);
    expect(lines.filter((l) => l.getAttribute('stroke-dasharray')).length).toBe(1);
    expect(built.legend.map((l) => l.name)).toEqual(['Goes with', 'Goes against']);
    expect(built.plot!.querySelectorAll('path')).toHaveLength(1);
    expect(chartTable(f)?.rows.at(-1)).toEqual(['Trust in others', 'Worry (correlation)', '0.19']);
    expect(describeChart({ ...f, description: undefined })).toMatch(/Trust in others \(q1 0.78, q2 0.69 and q3 0.65\).*Trust in others with Worry 0.19\.$/);
  });

  it('keeps a crowd of factors apart and inside the picture', () => {
    const many = { kind: 'factors', title: 'x', items: Array.from({ length: 12 }, (_, i) => `q${i}`), factors: Array.from({ length: 7 }, (_, i) => ({ name: `F${i}`, loads: [{ item: 0, std: 0.5, p: null }, { item: i + 1, std: 0.5, p: null }] })), links: [{ a: 0, b: 1, r: 0.2, p: null }], decimals: 2 } as const;
    const L = factorLayout(many as unknown as Parameters<typeof factorLayout>[0], 700);
    const ys = L.factors.map((x) => x.cy).toSorted((a, b) => a - b);
    ys.forEach((y, i) => expect(y - (ys[i - 1] ?? -99)).toBeGreaterThanOrEqual(L.oval.h + 15.9));
    expect(ys[0]).toBeGreaterThanOrEqual(L.oval.h / 2);
    expect(ys.at(-1)).toBeLessThanOrEqual(L.h - L.oval.h / 2);
    expect(L.curves).toEqual([]);
    expect(twoLines('Confidence in the institutions of government', 17)).toEqual(['Confidence in the', 'institutions of…']);
  });

  it('lays a path model out from what leads to what, with no arrow through a box', () => {
    const c = charts.find((x) => x.kind === 'flow')!;
    if (c.kind !== 'flow') throw new Error('no path model');
    const L = flowLayout(c, 640);
    expect(L.things.map((x) => x.column)).toEqual([0, 0, 1, 2]);
    // The arrow from age to vote passes Worry's column clear of Worry.
    const past = L.lines[3]!.filter((x) => Math.abs(x.x - L.things[2]!.cx) <= L.box.w / 2 + 1);
    expect(past.length).toBe(2);
    for (const x of past) expect(Math.abs(x.y - L.things[2]!.cy)).toBeGreaterThan(L.box.h / 2);
    const built = build(c, palette, 640);
    expect([...built.plot!.querySelectorAll('path[marker-end]')].map((x) => x.getAttribute('stroke-dasharray'))).toEqual(['', '5 4', '', '']);
    expect(built.legend.map((l) => l.name)).toEqual(['Clear of nought', 'Not clear of nought']);
    expect(chartTable(c)?.rows).toContainEqual(['Trust in others', 'age (go together, with no arrow)', '0.10']);
    expect(describeChart({ ...c, description: undefined })).toMatch(/Trust in others to Worry -0.31.*Trust in others with age 0.10\.$/);
  });

  it('keeps every box of a crowded path model apart and inside the picture', () => {
    const things = Array.from({ length: 14 }, (_, i) => ({ name: `thing ${i}`, factor: i % 2 === 0, r2: null }));
    const paths = things.flatMap((_, to) => things.flatMap((__, from) => (from < to && (from * 7 + to * 3) % 4 === 0 && Math.floor(from / 4) < Math.floor(to / 4) ? [{ from, to, std: 0.2, p: 0.01 }] : [])));
    for (const width of [340, 640, 1200]) {
      const L = flowLayout({ kind: 'flow', title: '', things, paths, links: [], decimals: 2 }, width);
      for (const [i, a] of L.things.entries()) {
        expect(a.cx - L.box.w / 2).toBeGreaterThanOrEqual(0);
        expect(a.cx + L.box.w / 2).toBeLessThanOrEqual(L.w);
        expect(a.cy - L.box.h / 2).toBeGreaterThanOrEqual(0);
        expect(a.cy + L.box.h / 2).toBeLessThanOrEqual(L.h);
        for (const b of L.things.slice(i + 1)) expect(a.column !== b.column || Math.abs(a.cy - b.cy) >= L.box.h + 15).toBe(true);
      }
    }
  });

  it('draws a scatterplot matrix with scatters below the diagonal and coefficients above', () => {
    const m = charts.find((c) => c.kind === 'splom')!;
    const svg = build(m, palette, 600).plot!;
    expect(svg.querySelectorAll('svg')).toHaveLength(3);
    expect([...svg.querySelectorAll(':scope > g > text')].map((t) => t.textContent)).toEqual(['a', 'r = 0.50', 'r = -0.50', 'b', 'r = -0.50', 'c']);
    expect(chartTable(m)?.rows).toEqual([['a', 'b', '0.50'], ['a', 'c', '-0.50'], ['b', 'c', '-0.50']]);
  });

  it('draws survival curves over their numbers at risk, and tables them at those times', () => {
    const c = charts.find((x) => x.kind === 'survival')!;
    const svg = build(c, palette, 600).plot!;
    expect(svg.querySelectorAll(':scope > g > svg')).toHaveLength(2);
    expect([...svg.querySelectorAll('text')].some((t) => t.textContent === 'Number at risk')).toBe(true);
    expect(chartTable(c)?.rows).toEqual([
      ['0', 'A', '100.0%', '100.0% to 100.0%', '10'],
      ['0', 'B', '100.0%', '100.0% to 100.0%', '8'],
      ['5', 'A', '80.0%', '60.0% to 92.0%', '6'],
      ['5', 'B', '100.0%', '100.0% to 100.0%', '7'],
      ['10', 'A', '80.0%', '60.0% to 92.0%', '1'],
      ['10', 'B', '50.0%', '30.0% to 70.0%', '0'],
    ]);
  });

  it('draws a missing value dark and tables the patterns with the share missing', () => {
    const c = charts.find((x) => x.kind === 'missingness')!;
    const built = build(c, palette, 600);
    expect([...built.plot!.querySelectorAll('rect')].filter((r) => r.getAttribute('fill') === palette.ink)).toHaveLength(1);
    expect(chartTable(c)?.rows).toEqual([['8', '80.0%', '', ''], ['2', '20.0%', '', 'Missing'], ['% missing', '', '0.0%', '20.0%']]);
  });

  it('stacks panels on one axis and tables each series once', () => {
    const c = charts.find((x) => x.kind === 'panels')!;
    const svg = build(c, palette, 600).plot!;
    expect(svg.querySelectorAll(':scope > g > svg')).toHaveLength(2);
    expect(chartTable(c)?.rows).toEqual([['a', '1.00', '', '0.50'], ['b', '2.00', '2.00', '-0.50'], ['c', '3.00', '', '0.00']]);
  });

  it('puts points along a date', () => {
    const c: Chart = { kind: 'scatter', title: 'S', x_label: 'Date', y_label: 'Reading', x_days: true, points: [[19783, 1], [19783.5, 2], [19790, 3], [19850, 2.5]] };
    const { plot } = build(c, palette, 640);
    expect(plot!.querySelectorAll('circle')).toHaveLength(4);
    expect(plot!.textContent).toMatch(/Mar/);
    expect(plot!.textContent).toMatch(/Date, 2024/);
    expect(plot!.textContent).not.toMatch(/19,?783/);
    expect(chartTable(c)?.rows.map((r) => r[0])).toEqual(['2024-03-01', '2024-03-01 12:00', '2024-03-08', '2024-05-07']);
  });

  it('writes days as people do, with the year on the first of each', () => {
    expect([...asDays(['2024-09-02', '2024-12-30', '2025-01-06', '2025-01-13'])!.values()]).toEqual(['2 Sep 2024', '30 Dec', '6 Jan 2025', '13 Jan']);
    expect([...asDays(['2024-11', '2024-12', '2025-01', '2025-02'])!.values()]).toEqual(['Nov 2024', 'Dec', 'Jan 2025', 'Feb']);
    expect([asDays(['2009-10', '2010-11', '2011-12']), asDays(['2024-13', '2024-14']), asDays(['2024-11', '2024-12-01'])]).toEqual([null, null, null]);
    expect([...asDays(['2024-09-02 09:00', '2024-09-02 17:30'])!.values()]).toEqual(['2 Sep 2024 09:00', '2 Sep 17:30']);
    expect(asDays(['2024-09-02', 'Week 2'])).toBeNull();
    expect([...asDays(['2024-12-30', '2024-09-02'])!.values()]).toEqual(['30 Dec 2024', '2 Sep 2024']);
    expect(beside(['2024-12-30', '2025-01-06']).label('2025-01-06')).toBe('6 Jan 2025');
    expect(under(['2024-09-02', '2024-09-09'], 100).tickFormat('2024-09-09')).toBe('9 Sep');
    const below = under(['2 Sep 2024', '16 Sep'], 38, undefined, true);
    expect([below.tickRotate, below.tickFormat('16 Sep')]).toEqual([0, '16\nSep']);
  });

  it('writes days without their clock along a long series, and never one label over another', () => {
    const hours = Array.from({ length: 2000 }, (_, i) => new Date(Date.UTC(2020, 0, 1, i)).toISOString().slice(0, 16).replace('T', ' '));
    const drawn = (x: string[]) => {
      const values = x.map((_, i) => i);
      const one: Chart = { kind: 'panels', title: 'P', x, panels: [{ name: 'Observed', y_label: 'y', series: [{ name: 'Observed', values }] }] };
      const other: Chart = { kind: 'line', title: 'L', x_label: '', y_label: '', x, x_type: 'category', suffix: '', decimals: 0, series: [{ name: 'Observed', values }] };
      return [one, other].map((c) => [...build(c, palette, 640).plot!.querySelectorAll('text')].map((e) => e.textContent!).filter((s) => /^\d+ [A-Z][a-z]{2}\b/.test(s)));
    };
    for (const labels of drawn(hours)) {
      expect(labels.length).toBeGreaterThan(3);
      expect(labels.every((s) => /^\d+ [A-Z][a-z]{2}(\s2020)?$/.test(s))).toBe(true);
      expect(labels[0]).toMatch(/^1 Jan\s2020$/);
      expect(labels.filter((s) => s.includes('2020'))).toHaveLength(1);
    }
    // Two days: the clock is what tells them apart, and there is room for each.
    for (const labels of drawn(hours.slice(0, 48))) {
      expect(labels.every((s) => /^\d Jan( 2020)? \d\d:\d\d$/.test(s))).toBe(true);
      expect(labels.length).toBeLessThanOrEqual(5);
    }
  });

  it('shades a fan and names both bands in the table', () => {
    const c: Chart = { kind: 'line', title: 'F', x_label: '', y_label: '', x: [1, 2], x_type: 'number', suffix: '', decimals: 1, series: [{ name: 'Forecast', values: [1, 2], lo: [1, 0], hi: [1, 4], lo2: [1, 1], hi2: [1, 3], bands: ['95% interval', '80% interval'] }] };
    const built = build(c, palette, 500);
    expect(built.legend.map((l) => l.name)).toEqual(['95% interval', '80% interval']);
    expect(chartTable(c)?.rows[1]).toEqual(['2', '2.0 (0.0 to 4.0; 80% interval 1.0 to 3.0)']);
  });

  it('shades the limits around a reference however few the points, and opens the dots that stand out', () => {
    const c: Chart = { kind: 'line', title: 'C', x_label: '', y_label: '', x: ['a', 'b', 'c'], x_type: 'category', suffix: '', decimals: 0, points: [{ series: 'Falls', x: 'c', y: 9, label: 'c, 9', open: true }],
      series: [{ name: 'Falls', values: [4, 5, 9] }, { name: 'Average', values: [5, 5, 5], lo: [2, 2, 2], hi: [8, 8, 8], dashed: true, bands: ['Between the limits'] }] };
    const built = build(c, palette, 500);
    expect(built.legend.map((l) => l.name)).toEqual(['Falls', 'Average', 'Between the limits']);
    expect(built.plot!.querySelectorAll('[aria-label="area"] path')).toHaveLength(1);
    const named = [...built.plot!.querySelectorAll('text')].find((t) => t.textContent === 'c, 9')!;
    expect(named.closest('[text-anchor="end"]')).toBeTruthy();
  });

  it('lays a tree out with each box over its end groups and lists every rule', () => {
    const t = charts.find((c) => c.kind === 'tree')!;
    const { boxes, leaves, depth } = treeLayout(t.root, 100, 90);
    expect([leaves, depth]).toEqual([2, 1]);
    expect(boxes.map((b) => [b.x, b.y])).toEqual([[100, 0], [50, 90], [150, 90]]);
    expect(chartTable(t)?.rows).toEqual([['All cases', '', 'Yes', '60.0%', '100', '100.0%'], ['age ≤ 40', 'Yes', 'Yes', '75.0%', '70', '70.0%'], ['age > 40', 'Yes', 'No', '75.0%', '30', '30.0%']]);
    expect(describeChart(t)).toContain('2 end groups');
  });

  it('gives arrows pointing the same way one label at the longest tip', () => {
    expect(arrowLabels([{ name: 'a', x: 1, y: 0 }, { name: 'b', x: 2, y: 0.1 }, { name: 'c', x: 0, y: 1 }])).toEqual([{ name: 'a, b', x: 2, y: 0.1 }, { name: 'c', x: 0, y: 1 }]);
  });

  it('cuts a long name between words, once, and keeps the answer after a question', () => {
    expect(middleOut('Turnover of the organisation in the first year', 30)).toBe('Turnover of the…the first year');
    // One that was cut before is cut in the same place, not twice.
    expect(middleOut('Which part of the country do you live…', 26)).toBe('Which part of the country…');
    expect(middleOut('Overall, were you satisfied with the…: No, not at all', 40)).toBe('Overall, were you…: No, not at all');
    expect(middleOut('Turnover… first year of the… and Household income before tax…', 56)).toBe('Turnover… first year of the… and Household income…');
    for (let most = 8; most < 60; most += 1) expect(middleOut('Overall, were you satisfied with the…: No, not at all', most).length).toBeLessThanOrEqual(most);
  });

  it('tells the branches of a tree by their answers, under the question', () => {
    expect(branch('Age ≤ 46.5', 20)).toEqual(['Age ≤ 46.5']);
    expect(branch('Which part of the country do you… = East Midlands', 24)).toEqual(['Which part of the…', '= East Midlands']);
  });

  it('writes long names inside the boxes of a mediation, on lines of their own', () => {
    const m = charts.find((c) => c.kind === 'paths')!;
    if (m.kind !== 'paths') throw new Error('no path diagram');
    const long = { ...m, nodes: { ...m.nodes, x: 'Turnover of the organisation in the first year of the programme' } };
    const said = [...build(long, palette, 600).plot!.querySelectorAll('text')].map((t) => t.textContent!);
    expect(said).toContain('Turnover of the');
    expect(Math.max(...said.filter((t) => /Turnover|year/.test(t)).map((t) => t.length))).toBeLessThanOrEqual(24);
  });

  it('marks a point on a line and writes it into the words', () => {
    const c: Chart = { kind: 'line', title: 'ROC', x_label: 'FPR', y_label: 'TPR', x: [0, 0.5, 1], x_type: 'number', series: [{ name: 'Score', values: [0, 0.8, 1] }], suffix: '', decimals: 2, points: [{ series: 'Score', x: 0.5, y: 0.8, label: 'Cut-off 12' }] };
    const svg = build(c, palette, 500).plot!;
    expect([...svg.querySelectorAll('text')].some((t) => t.textContent === 'Cut-off 12')).toBe(true);
    expect(describeChart(c)).toContain('Marked: Score, Cut-off 12.');
  });

  it('colours a sequential heat map in one hue', () => {
    const c: Chart = { kind: 'heat', title: 'Confusion', rows: ['a', 'b'], cols: ['a', 'b'], values: [[90, 10], [20, 80]], min: 0, max: 100, decimals: 0, scale: 'sequential' };
    const fills = [...build(c, palette, 500).plot!.querySelectorAll('rect')].map((r) => r.getAttribute('fill'));
    expect(fills).not.toContain(palette.diverge[0]);
  });

  it('writes a figure on a coloured cell in whichever colour is easier to read there', () => {
    const light = { ink: '#1b1c1f', surface: '#ffffff' };
    expect(clearerOn('rgb(110, 155, 218)', light)).toBe(light.ink); // the middle blue, on which white was hard to read
    expect(clearerOn('#2a6fc9', light)).toBe(light.surface);
    expect(clearerOn('rgb(42, 43, 47)', { ink: '#f0f0ee', surface: '#17181b' })).toBe('#f0f0ee');
    const c: Chart = { kind: 'heat', title: 'Shifts', rows: ['Mon'], cols: ['Early', 'Late', 'Off'], values: [[1, 62, 100]], min: 0, max: 100, decimals: 0, scale: 'sequential' };
    const theme = { ...palette, ...light, diverge: ['#c8423f', '#efefec', '#2a6fc9'] as [string, string, string] };
    const written = [...build(c, theme, 500).plot!.querySelectorAll('text')].filter((t) => ['1', '62', '100'].includes(t.textContent ?? '')).map((t) => t.getAttribute('fill') ?? t.parentElement?.getAttribute('fill'));
    expect(written).toEqual([light.ink, light.ink, light.surface]);
  });

  it('keeps a dashed reference line out of the series colours', () => {
    const legend = build(charts[4]!, palette, 600).legend;
    expect(legend).toEqual([
      { name: 'Model', colour: palette.mark, line: 'solid' },
      { name: 'Chance', colour: palette.muted, line: 'dashed' },
    ]);
  });

  it('names the interval lines on a bar chart in its legend and its description', () => {
    const bar = { ...charts[0]!, series: [{ name: 'Men', values: [40, 60] }, { name: 'Women', values: [55, 45] }], errors: [[[30, 50], [50, 70]], [[45, 65], [35, 55]]] } as Chart;
    expect(build(bar, palette, 600).legend.at(-1)).toEqual({ name: 'Confidence interval', colour: palette.ink, line: 'solid' });
    expect(build({ ...bar, credible: true } as Chart, palette, 600).legend.at(-1)?.name).toBe('Credible interval');
    // Every bar has its line, lying down too, with a halo so that it shows inside a dark bar.
    for (const horizontal of [false, true]) {
      const { plot } = build({ ...bar, horizontal } as Chart, palette, 600);
      const lines = (colour: string) => plot!.querySelectorAll(`g[stroke="${colour}"] line`).length;
      expect([lines(palette.ink), lines(palette.surface)]).toEqual([4, 4]);
    }
    const dots = charts.find((c) => c.kind === 'dots')!;
    expect(build(dots, palette, 600).legend.at(-1)?.name).toBe('95% confidence interval');
    expect(build({ ...dots, credible: true } as Chart, palette, 600).legend.at(-1)?.name).toBe('95% credible interval');
    const margin = charts.find((c) => c.title === 'Against the margin') as DotChart;
    expect(build(margin, palette, 600).legend.map((l) => l.name)).toEqual(['90% confidence interval', 'Margin: −3.00 to 3.00', 'No difference']);
    expect(chartTable(margin)?.columns[2]).toBe('90% CI from');
    expect(describeChart({ ...margin, description: undefined })).toMatch(/its 90% confidence interval.*Shaded: Margin: −3\.00 to 3\.00\. A dashed line marks No difference\.$/);
    // Open at one end, the band runs past every figure to the edge of the chart.
    const open = build({ ...margin, band: { ...margin.band!, hi: null } }, palette, 600).plot;
    const edge = Math.max(...[...open!.querySelectorAll('rect')].map((r) => Number(r.getAttribute('x')) + Number(r.getAttribute('width'))));
    expect(edge).toBeGreaterThan(560);
    expect(describeChart(bar)).toMatch(/A line through each bar shows its confidence interval\.$/);
    expect(build(charts[0]!, palette, 600).legend).toEqual([]);
    expect(describeChart(charts[0]!)).not.toMatch(/interval/);
  });

  it('gives a long heat map flatter rows and room for its names', () => {
    const rows = Array.from({ length: 20 }, (_, i) => `How safe you feel at work: answer ${i + 1}`);
    const long = { kind: 'heat', title: 'Answers', rows, cols: ['Class 1', 'Class 2'], values: rows.map(() => [20, 80]), min: 0, max: 100, decimals: 0, scale: 'sequential' } as Chart;
    const plot = build(long, palette, 600).plot;
    expect(Number(plot!.getAttribute('height'))).toBeLessThan(700);
    const said = [...plot!.querySelectorAll('[aria-label="y-axis tick label"] text')].map((t) => t.textContent);
    expect(new Set(said).size).toBe(20);
    expect(Number(build({ ...long, rows: rows.slice(0, 5) } as Chart, palette, 600).plot!.getAttribute('height'))).toBeGreaterThan(320);
  });

  it('keeps the points of several lines at their own time, and parts them only for their intervals', () => {
    const x = ['2026-03-02 06:00', '2026-03-02 10:00', '2026-03-02 14:00'];
    const lines = (more: object) => ({ kind: 'line', title: 'Pulse', x_label: 'Time', y_label: 'Pulse', x, x_type: 'category', series: ['A', 'B', 'C'].map((name, i) => ({ name, values: [60 + i, 70 + i, 65 + i], ...more })) }) as Chart;
    const across = (c: Chart) => new Set([...build(c, palette, 600).plot!.querySelectorAll('g[aria-label="dot"]')].map((g) => g.getAttribute('transform') ?? '')).size;
    expect(across(lines({}))).toBe(1);
    expect(across(lines({ lo: [50, 60, 55], hi: [70, 80, 75] }))).toBe(3);
  });

  it('stands the dots of groups that share a place side by side, so that none is hidden', () => {
    // Three judges who gave the same mark at seven places, and one place where the second gave a mark of its own.
    const points = [1, 2, 3, 4, 5, 6, 7].flatMap((x) => [0, 1, 2].map((g) => [x, 0, g])).concat([[4, 1, 1], [4, 1, 1]]);
    const c = { kind: 'scatter', title: 'Marks', x_label: 'Average', y_label: 'Above it', groups: ['A', 'B', 'C'], points } as Chart;
    const { plot } = build(c, palette, 600);
    const dots = [...plot!.querySelectorAll('g[aria-label="dot"] circle')].map((d) => ['cx', 'cy', 'r'].map((k) => Number(d.getAttribute(k))));
    expect(dots).toHaveLength(22);
    for (const [i, a] of dots.entries()) for (const b of dots.slice(i + 1)) expect(Math.hypot(a[0]! - b[0]!, a[1]! - b[1]!)).toBeGreaterThan(4);
    expect([...plot!.querySelectorAll('g[aria-label="x-axis tick label"] text')].map((t) => t.textContent)).toEqual(['1', '2', '3', '4', '5', '6', '7']);
  });

  it('draws points that share a place as one dot, larger for more, with ticks at whole numbers', () => {
    // Two ratings from 1 to 5: 60 people at 6 places.
    const at = [[1, 1, 25], [2, 2, 15], [3, 3, 10], [4, 4, 5], [5, 5, 4], [5, 1, 1]] as const;
    const c = { kind: 'scatter', title: 'Two ratings', x_label: 'Calm', y_label: 'Content', points: at.flatMap(([x, y, n]) => Array.from({ length: n }, () => [x, y])) } as Chart;
    const { plot, legend } = build(c, palette, 600);
    const dots = [...plot!.querySelectorAll('g[aria-label="dot"] circle')].map((d) => Number(d.getAttribute('r')));
    expect(dots).toHaveLength(6);
    expect(dots[0]! / dots[3]!).toBeCloseTo(Math.sqrt(5), 1);
    expect(Math.max(...dots)).toBeLessThanOrEqual(16);
    expect(legend.map((l) => l.name)).toContain('A larger dot is more points');
    expect([...plot!.querySelectorAll('g[aria-label="x-axis tick label"] text')].map((t) => t.textContent)).toEqual(['1', '2', '3', '4', '5']);
    expect(chartTable(c)!.rows[0]).toEqual(['1', '1', '25']);
    expect(describeChart(c)).toMatch(/60 points.*the larger the dot, the more there are/);
    // Hardly any share a place, or each has a name: a dot each, as before.
    const apart = { ...c, points: Array.from({ length: 60 }, (_, i) => [i / 7, (i * i) % 41]) } as Chart;
    expect(build(apart, palette, 600).plot!.querySelectorAll('g[aria-label="dot"] circle')).toHaveLength(60);
    expect(build({ ...c, labels: Array.from({ length: 60 }, (_, i) => `Case ${i}`) } as Chart, palette, 600).plot!.querySelectorAll('g[aria-label="dot"] circle')).toHaveLength(60);
  });

  it('colours scatter groups in the fixed series order', () => {
    const legend = build(charts[7]!, palette, 600).legend;
    expect(legend.map((l) => l.colour)).toEqual([palette.series[0], palette.series[1]]);
  });

  it('labels every tick on a log axis', () => {
    expect(logTicks(0.45, 3.2)).toEqual([0.5, 1, 2]);
    expect(logTicks(0.02, 40)).toEqual([0.1, 1, 10]);
    expect(logTicks(0.9, 1.3).length).toBeGreaterThanOrEqual(3);
    expect(logTicks(0.9, 1.3).every((t) => t >= 0.9 && t <= 1.3)).toBe(true);
    const wide = { kind: 'forest', title: 'Trials', x_label: 'Risk ratio', rows: [{ label: 'Gamma', est: 0.2, lo: 0.04, hi: 3 }, { label: 'Alpha', est: 0.6, lo: 0.3, hi: 1.1 }], ref: 1, log: true } as Chart;
    const said = [...build(wide, palette, 600).plot!.querySelectorAll('[aria-label="x-axis tick label"] text')].map((t) => t.textContent);
    expect(said).toEqual(['0.05', '0.1', '0.2', '0.5', '1', '2']);
  });

  it('draws into a document it is given, and names the chart for screen readers', () => {
    // Another document with a window of its own, as a frame's is.
    const frame = document.body.appendChild(document.createElement('iframe'));
    const own = frame.contentDocument!;
    const drawn = drawChart(charts[0]!, { theme: palette, width: 500, document: own });
    expect(drawn.svg?.ownerDocument).toBe(own);
    expect(drawn.svg?.getAttribute('role')).toBe('img');
    expect(drawn.svg?.getAttribute('aria-label')).toMatch(/^Bar\./);
    frame.remove();
  });

  it('returns no drawing for a kind it does not know', () => {
    expect(drawChart({ kind: 'sankey', title: 'New' } as unknown as Chart, { theme: palette, width: 500 }).svg).toBeNull();
  });

  it.each(charts.map((c) => [c.title, c] as const))('describes %s in words and gives its figures as a table', (_, chart) => {
    expect(describeChart(chart).length).toBeGreaterThan(20);
    const table = chartTable(chart)!;
    expect(table.rows.length).toBeGreaterThan(0);
    expect(table.rows.every((r) => r.length === table.columns.length)).toBe(true);
  });

  it('names the highest and lowest bar, in the engine’s number format', () => {
    const bar = { ...charts[0]!, categories: ['North', 'South', 'East'], series: [{ name: '%', values: [28.75, 19.7, 25.25] }], decimals: 1, suffix: '%', x_label: 'Region', y_label: 'Valid percent' } as Chart;
    expect(describeChart(bar)).toBe('Bar chart of Valid percent by Region, 3 categories. Highest: North, 28.8%. Lowest: South, 19.7%.');
  });

  it('uses the engine’s own description when it sends one', () => {
    expect(describeChart({ ...charts[0]!, description: 'Written by the engine.' } as unknown as Chart)).toBe('Written by the engine.');
  });

  it('says when a table holds only part of a long chart', () => {
    const points = Array.from({ length: TABLE_ROWS + 5 }, (_, i) => [i, i]);
    const table = chartTable({ kind: 'scatter', title: 'Many', x_label: 'x', y_label: 'y', points } as Chart)!;
    expect(table.rows.length).toBe(TABLE_ROWS);
    expect(table.note).toBe(`The first ${TABLE_ROWS} of ${TABLE_ROWS + 5} points.`);
  });
});

describe('chart words, version 2 (#78)', () => {
  const bar = { kind: 'bar', title: 'worry by gender', x_label: 'worry', y_label: '%', categories: ['Yes', 'No'], series: [{ name: 'Women', values: [60, 40] }], stacked: false, horizontal: false, suffix: '%', decimals: 0 } as Chart;

  it('writes the source alone until the engine gives the cases behind the chart', () => {
    expect(chartFooter(bar)).toBeNull();
    expect(chartFooter({ ...bar, version: 2, footer: { source: 'Survey 2024' } })).toBe('Source: Survey 2024');
    expect(chartFooter({ ...bar, footer: { source: 'Survey 2024', n: 1234 } })).toBe('Source: Survey 2024 · N = 1,234');
    expect(chartFooter({ ...bar, footer: { source: 'Survey 2024', n: 1234, n_label: 'respondents' } })).toBe('Source: Survey 2024 · N = 1,234 respondents');
  });

  it("takes the engine's own description over its own wording", () => {
    expect(describeChart({ ...bar, description: 'Women said yes more often than no.' })).toBe('Women said yes more often than no.');
    expect(describeChart(bar)).toMatch(/^Bar chart of %/);
  });
});

describe('Table figures', () => {
  it('writes each column with the same places, so a whole number lines up with the rest (#272)', () => {
    const s: Chart = { kind: 'scatter', title: 'Points', x_label: 'Age', y_label: 'Score', points: [[30, 65.36], [41, 68], [52, 70.5]] };
    expect(chartTable(s)?.rows).toEqual([['30', '65.360'], ['41', '68.000'], ['52', '70.500']]);
    const box: Chart = {
      kind: 'box', title: 'Spread', x_label: 'Group', y_label: 'Score',
      groups: [{ name: 'a', n: 4, lo: 1, q1: 2, median: 3, q3: 4, hi: 5, mean: 3 }, { name: 'b', n: 4, lo: 1, q1: 2.5, median: 3, q3: 4, hi: 5, mean: 3.25 }],
    } as Chart;
    expect(chartTable(box)?.rows).toEqual([['a', '4', '1', '2.000', '3', '4', '5', '3.000'], ['b', '4', '1', '2.500', '3', '4', '5', '3.250']]);
  });

  it('leaves room beside the chart for figures in their millions', () => {
    const left = (most: number) => {
      const c: Chart = { kind: 'bar', title: '', x_label: '', y_label: 'Cost', categories: ['a', 'b'], series: [{ name: 'Cost', values: [most, most / 3] }], stacked: false, horizontal: false, suffix: '', decimals: 0 };
      return Number(/translate\((\d+)/.exec([...build(c, palette, 680).plot!.querySelectorAll('[aria-label="y-axis tick label"] text')][0]!.getAttribute('transform') ?? '')?.[1] ?? NaN);
    };
    expect(left(30_000_000)).toBeGreaterThan(left(800) + 15);
    expect(left(800)).toBe(left(90_000));
  });

  it('puts fewer figures under a chart where they would run into each other', () => {
    const under = (most: number) => {
      const points = Array.from({ length: 12 }, (_, i) => [(most * i) / 11, i] as [number, number]);
      const said = [...build({ kind: 'scatter', title: '', x_label: 'Cost', y_label: 'Score', points }, palette, 420).plot!.querySelectorAll('[aria-label="x-axis tick label"] text')];
      return said.map((t) => Number(/translate\(([\d.]+)/.exec(t.getAttribute('transform')!)![1]));
    };
    const at = under(190_000_000);
    expect(at.length).toBeGreaterThan(1);
    at.slice(1).forEach((x, i) => expect(x - at[i]!).toBeGreaterThan(66));
    expect(Math.max(...at)).toBeLessThan(420 - 30);
    expect(under(19).length).toBeGreaterThanOrEqual(at.length);
  });

  it('leaves room for the figure in the box that names a point, and over the tallest bar', () => {
    expect(calledBy('value', 'Mean income')).toEqual({ value: 'value', label: 'Mean income' });
    const { label } = calledBy('value', 'Hours from the start of the shift to the finish of it');
    expect(label.length).toBeLessThanOrEqual(28);
    expect(label).toMatch(/^Hours from.*….*finish of it$/);
    const tall = (bars: number) => {
      const names = Array.from({ length: bars }, (_, i) => `g${i}`);
      return Number(build({ kind: 'bar', title: '', x_label: '', y_label: 'Hours', categories: names, series: [{ name: 'Mean', values: names.map((_, i) => i + 1) }], stacked: false, horizontal: false, suffix: '', decimals: 1 }, palette, 680).plot!.getAttribute('height'));
    };
    expect(tall(3)).toBe(tall(20) + 14); // a figure over each bar, up to twelve of them
  });

  it('writes the thousands of a figure as the table beside it does', () => {
    const drawn = build({ kind: 'bar', title: '', x_label: '', y_label: 'Paid', categories: ['a', 'b'], series: [{ name: 'Adds up to', values: [12000, 950.5] }], stacked: false, horizontal: false, suffix: '', decimals: 2 }, palette, 680).plot!;
    expect(drawn.textContent).toContain('12,000.00');
    expect(drawn.textContent).toContain('950.50');
  });
});

it('writes years with no comma, and the count of cases with its own', () => {
  const chart = { kind: 'dots', title: 'Mean year opened', x_label: 'Mean of Year opened', decimals: 2, years: [1950, 2019], rows: [{ label: 'East', est: 1965.17, lo: 1960.2, hi: 1970.1 }, { label: 'North', est: 1984.56, lo: 1979.6, hi: 1989.5 }], description: 'Means of 1,965.17 and 1,984.56 over 1,960 cases, from 1,950 to 2,019.' } as unknown as Chart;
  const { svg } = drawChart(chart, { theme: palette, width: 640, document });
  const words = [...svg!.querySelectorAll('text')].map((e) => e.textContent!);
  expect(words).toContain('1980');
  expect(words.join(' ')).not.toMatch(/\d,\d/);
  expect(describeChart(chart)).toBe('Means of 1965.17 and 1984.56 over 1,960 cases, from 1950 to 2019.');
  expect(chartTable(chart)!.rows[0]).toContain('1965.17');
  // The other axis keeps its commas, 2,000 among them.
  const points = { kind: 'scatter', title: 'Visits by year', x_label: 'Year', y_label: 'Visits', years: [1990, 2020], points: [[1990, 0], [2005, 2000], [2020, 4000]] } as unknown as Chart;
  const ticks = [...drawChart(points, { theme: palette, width: 640, document }).svg!.querySelectorAll('text')].map((e) => e.textContent!);
  expect(ticks).toEqual(expect.arrayContaining(['2000', '2,000', '4,000']));
});

it('draws dots with no interval where none was worked out, and their letters', () => {
  const rows = [{ label: 'East', est: 1965, lo: null, hi: null, letters: 'b' }, { label: 'North', est: 1984, lo: null, hi: null, letters: 'a' }];
  const chart: Chart = { kind: 'dots', title: 'Mean year opened', x_label: 'Mean', decimals: 0, years: [1950, 2019], rows, letters_note: 'Groups that share a letter did not differ.' };
  const { svg, legend } = drawChart(chart, { theme: palette, width: 640, document });
  expect([...svg!.querySelectorAll('text')].map((e) => e.textContent)).toEqual(expect.arrayContaining(['a', 'b']));
  expect(legend).toEqual([]);
  expect(chartTable(chart)).toMatchObject({ columns: ['', 'Mean', 'Letters'], rows: [['East', '1965', 'b'], ['North', '1984', 'a']], note: 'Groups that share a letter did not differ.' });
  expect(describeChart(chart)).not.toContain('interval');
  // One group of a single case among others: its own line only is left out.
  const some: Chart = { ...chart, rows: [rows[0]!, { label: 'North', est: 1984, lo: 1980, hi: 1988 }] };
  expect(drawChart(some, { theme: palette, width: 640, document }).legend).toHaveLength(1);
  expect(chartTable(some)!.rows[0]!.slice(2, 4)).toEqual(['', '']);
});

it('keeps the figure and the letter of a bar below nought out of the dark of the bar', () => {
  const chart: Chart = { kind: 'bar', title: 'Days late', x_label: '', y_label: '', categories: ['Householder', 'Major'], series: [{ name: 'Mean', values: [-4.4, 2.2] }], stacked: false, horizontal: false, suffix: '', decimals: 1, errors: [[[-6, -2.7], [-3, 7.7]]], letters: ['b', 'a'] };
  const plot = build(chart, palette, 680).plot!;
  const heightOf = (e: Element | undefined) => Number(/translate\([^,]+,\s*(-?[\d.]+)/.exec(e?.getAttribute('transform') ?? '')?.[1]);
  const texts = [...plot.querySelectorAll('text')];
  const hanging = [...plot.querySelectorAll('g[aria-label="bar"] path, g[aria-label="bar"] rect')][0]!;
  const start = Number(hanging.getAttribute('y') ?? /M[^,]+,(-?[\d.]+)/.exec(hanging.getAttribute('d') ?? '')?.[1]);
  expect(start).toBeGreaterThan(0);
  for (const said of ['-4.4', 'b']) expect(heightOf(texts.find((e) => e.textContent!.replace('−', '-') === said))).toBeLessThan(start + 0.6);
});

it('sets the name of a point clear of the level it has just passed', () => {
  const chart = (wanted: number): Chart => ({
    kind: 'line', title: 'Power', x_label: 'Cases', y_label: 'Power', x: [50, 100, 150, 200, 250], x_type: 'number', suffix: '%', decimals: 0, y_min: 0, y_max: 100,
    series: [{ name: 'Power', values: [20, 50, 70, 82, 90] }, { name: 'Wanted', values: [wanted, wanted, wanted, wanted, wanted], dashed: true }],
    points: [{ series: 'Power', x: 200, y: 82, label: '200 cases: 82%' }],
  });
  const named = (wanted: number) => [...build(chart(wanted), palette, 680).plot!.querySelectorAll('text')].find((e) => e.textContent === '200 cases: 82%')!;
  expect(named(80).closest('[text-anchor="end"]')).toBeTruthy();
  expect(named(40).closest('[text-anchor="end"]')).toBeNull();
});

it('writes the name of each point over it where the chart asks for names', () => {
  const chart: Chart = { kind: 'scatter', title: 'Questions', x_label: 'Share right (%)', y_label: 'Correlation with the rest', points: [[20, 0.4], [50, 0.1], [80, 0.35]], labels: ['Q1', 'Q2', 'Q3'], named: true };
  const texts = (c: Chart) => [...build(c, palette, 680).plot!.querySelectorAll('text')].map((e) => e.textContent);
  expect(texts(chart)).toEqual(expect.arrayContaining(['Q1', 'Q2', 'Q3']));
  expect(texts({ ...chart, named: false })).not.toContain('Q1');
});

it('starts a line at its foot where only that is given, with the highest figure at the top', () => {
  const c: Chart = { kind: 'line', title: 'Sales', x_label: '', y_label: '', x: ['a', 'b'], x_type: 'category', suffix: '', decimals: 0, series: [{ name: 's', values: [1200, 5742] }] };
  const ticks = (chart: Chart) => [...build(chart, palette, 600).plot!.querySelectorAll('g[aria-label="y-axis tick label"] text')].map((t) => t.textContent);
  expect(ticks(c)[0]).not.toBe('0');
  expect(ticks({ ...c, y_min: 0 })[0]).toBe('0');
  expect(ticks({ ...c, y_min: 0 }).at(-1)).toMatch(/^[5-6],\d00$/);
});

describe('bars piled up', () => {
  const c: Chart = { kind: 'bar', title: 'Sales', x_label: '', y_label: 'Total', categories: ['Mugs', 'Cards'], series: [{ name: 'Shop', values: [10, 5] }, { name: 'Fair', values: [30, null] }], stacked: true, horizontal: false, suffix: '', decimals: 0 };
  const heights = (chart: Chart) => [...build(chart, palette, 600).plot!.querySelectorAll('g[aria-label=bar] rect')].map((r) => Math.round(Number(r.getAttribute('height'))));

  it('sets the parts of each whole on top of each other, with what it comes to', () => {
    const drawn = build(c, palette, 600);
    const bars = [...drawn.plot!.querySelectorAll('g[aria-label=bar] rect')];
    expect(bars).toHaveLength(3); // nothing from the fair for cards is no bar
    expect(new Set(bars.map((b) => b.getAttribute('x'))).size).toBe(2);
    expect([...drawn.plot!.querySelectorAll('text')].map((t) => t.textContent)).toEqual(expect.arrayContaining(['40', '5']));
    expect(drawn.legend!.map((l) => l.name)).toEqual(['Shop', 'Fair']);
  });

  it('keeps bars side by side for what goes below 0', () => {
    expect(heights({ ...c, series: [{ name: 'Shop', values: [10, -5] }, { name: 'Fair', values: [30, 2] }] })).toHaveLength(4);
  });
});
