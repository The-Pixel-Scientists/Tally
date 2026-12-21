// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A person's changes to a chart (#87), kept apart from the chart the engine
// described, so a new run can be checked against them (#88). Each change says
// what it wants, not how it was drawn: a new run whose categories differ
// keeps the changes that still fit and names the ones that no longer do.

import type { BarChart, BoxChart, Chart, DotChart, ForestChart, LineChart } from './types.ts';

/** Sizes a chart can be made for: the report column, a 16:9 slide, or a square social post. */
export type ChartSize = 'report' | 'slide' | 'social';

export interface ChartEdits {
  headline?: string;
  title?: string;
  x_label?: string;
  y_label?: string;
  /** Categories in the order wanted, for bars, boxes, dots and forest rows. */
  order?: string[];
  /** Categories drawn in colour, the rest muted. Bars only. */
  highlight?: string[];
  /** Short notes on a category or a point along the axis. Bars and lines. */
  notes?: { at: string; text: string }[];
  size?: ChartSize;
}

/** Each size's drawing width and the frame a picture is made at. Report: the chart's own height. */
export const SIZES: Record<ChartSize, { label: string; width: number; frame?: { width: number; height: number } }> = {
  report: { label: 'Report', width: 720 },
  slide: { label: 'Slide, 16:9', width: 1100, frame: { width: 1920, height: 1080 } },
  social: { label: 'Social post, square', width: 760, frame: { width: 1080, height: 1080 } },
};

/** The categories a chart lets a person reorder, highlight or note, in its own order. Empty when it has none. */
export function categoriesOf(chart: Chart): string[] {
  switch (chart.kind) {
    case 'bar':
      return [...chart.categories];
    case 'box':
      return chart.groups.map((g) => g.name);
    case 'dots':
    case 'forest':
      return chart.rows.filter((r) => !('summary' in r && r.summary)).map((r) => r.label);
    case 'line':
      return chart.x.map(String);
    default:
      return [];
  }
}

export const canOrder = (chart: Chart) => ['bar', 'box', 'dots', 'forest'].includes(chart.kind);
export const canHighlight = (chart: Chart) => chart.kind === 'bar';
export const canNote = (chart: Chart) => chart.kind === 'bar' || chart.kind === 'line';
export const hasAxes = (chart: Chart) => 'x_label' in chart || 'y_label' in chart;

/** The order wanted, as positions in the chart's own order: every category once, those named first. */
function arrange(names: string[], wanted: string[]): number[] {
  const first = wanted.map((w) => names.indexOf(w)).filter((i, k, all) => i >= 0 && all.indexOf(i) === k);
  return [...first, ...names.map((_, i) => i).filter((i) => !first.includes(i))];
}

function reorder(chart: Chart, wanted: string[]): Chart {
  switch (chart.kind) {
    case 'bar': {
      const at = arrange(chart.categories, wanted);
      const bar: BarChart = {
        ...chart,
        categories: at.map((i) => chart.categories[i]!),
        series: chart.series.map((s) => ({ ...s, values: at.map((i) => s.values[i]!) })),
      };
      if (chart.errors) bar.errors = chart.errors.map((e) => at.map((i) => e[i]!));
      if (chart.letters) bar.letters = at.map((i) => chart.letters![i]!);
      return bar;
    }
    case 'box': {
      const at = arrange(chart.groups.map((g) => g.name), wanted);
      return { ...chart, groups: at.map((i) => chart.groups[i]!) } satisfies BoxChart;
    }
    case 'dots': {
      const at = arrange(chart.rows.map((r) => r.label), wanted);
      return { ...chart, rows: at.map((i) => chart.rows[i]!) } satisfies DotChart;
    }
    case 'forest': {
      // The pooled rows stay at the foot, where a forest plot puts them.
      const plain = chart.rows.filter((r) => !r.summary);
      const at = arrange(plain.map((r) => r.label), wanted);
      return { ...chart, rows: [...at.map((i) => plain[i]!), ...chart.rows.filter((r) => r.summary)] } satisfies ForestChart;
    }
    default:
      return chart;
  }
}

/**
 * The chart with a person's changes made, and the changes that no longer fit
 * it, in words, to show rather than drop: a category that is gone, or a
 * change this kind of chart does not take.
 */
export function applyEdits(chart: Chart, edits: ChartEdits | null | undefined): { chart: Chart; missed: string[] } {
  if (!edits) return { chart, missed: [] };
  const missed: string[] = [];
  const names = categoriesOf(chart);
  const gone = (list: string[] | undefined, what: string) => {
    for (const name of list ?? []) if (!names.includes(name)) missed.push(`${what} “${name}”, which this chart no longer has`);
  };
  let out: Chart = { ...chart } as Chart;
  if (edits.headline !== undefined) out.headline = edits.headline;
  if (edits.title !== undefined) out.title = edits.title;
  for (const key of ['x_label', 'y_label'] as const) {
    if (edits[key] === undefined) continue;
    if (key in out) (out as unknown as Record<string, string>)[key] = edits[key]!;
    else missed.push(`the ${key === 'x_label' ? 'across' : 'up'} axis name, which this chart does not have`);
  }
  if (edits.order?.length) {
    if (canOrder(chart)) {
      gone(edits.order, 'the place of');
      out = reorder(out, edits.order);
    } else missed.push('the order, which this chart does not take');
  }
  if (edits.highlight?.length) {
    if (canHighlight(chart)) {
      gone(edits.highlight, 'the highlight on');
      const keep = edits.highlight.filter((h) => names.includes(h));
      if (keep.length) (out as BarChart).highlight = keep;
    } else missed.push('the highlight, which this chart does not take');
  }
  if (edits.notes?.length) {
    if (canNote(chart)) {
      const fit = edits.notes.filter((n) => names.includes(n.at));
      for (const n of edits.notes) if (!names.includes(n.at)) missed.push(`the note “${n.text}” on “${n.at}”, which this chart no longer has`);
      if (fit.length) (out as BarChart | LineChart).notes = fit;
    } else missed.push('the notes, which this chart does not take');
  }
  return { chart: out, missed };
}
