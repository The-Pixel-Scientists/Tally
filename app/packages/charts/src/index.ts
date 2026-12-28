// SPDX-License-Identifier: AGPL-3.0-or-later
//
// @tally/charts: a chart description from Tally's engine in, an SVG out.
// It knows nothing about the app's store or the engine client, so anything
// that wants Tally's charts can use it unchanged (docs/STUDIO.md).

export { build, drawChart, logTicks } from './draw.ts';
export type { DrawOptions, Drawn, LegendEntry } from './draw.ts';
export { chartFooter, chartTable, describeChart, TABLE_ROWS } from './describe.ts';
export type { ChartTable } from './describe.ts';
export { applyEdits, canHighlight, canNote, canOrder, categoriesOf, hasAxes, SIZES } from './edits.ts';
export type { ChartEdits, ChartSize } from './edits.ts';
export { commas, fixed } from './number.ts';
export { keepTipsIn } from './tips.ts';
export { themeFromCss } from './theme.ts';
export type { ChartTheme } from './theme.ts';
export type * from './types.ts';
