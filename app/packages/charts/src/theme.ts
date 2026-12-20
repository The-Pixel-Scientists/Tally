// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The colours a chart is drawn with. Fairfold's tokens supply them in the
// app (tally.css); a theme file can supply them anywhere else. Series take
// their colours in a fixed order and never cycle.

export interface ChartTheme {
  /** Up to eight categorical colours, in order. */
  series: string[];
  /** A single series, drawn in ink rather than colour. */
  mark: string;
  ink: string;
  muted: string;
  grid: string;
  surface: string;
  diverge: [string, string, string];
}

/** The theme from CSS custom properties (--color-series-1 and so on) on an element. */
export function themeFromCss(element: Element): ChartTheme {
  const css = getComputedStyle(element);
  const v = (name: string) => css.getPropertyValue(`--color-${name}`).trim() || '#888888';
  return {
    series: Array.from({ length: 8 }, (_, i) => v(`series-${i + 1}`)),
    mark: v('mark'),
    ink: v('ink'),
    muted: v('muted'),
    grid: v('grid'),
    surface: v('surface'),
    diverge: [v('diverge-low'), v('diverge-mid'), v('diverge-high')],
  };
}
