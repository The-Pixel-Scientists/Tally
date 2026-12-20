// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart from a result, drawn with Observable Plot. Marks are thin and quiet:
// one series is ink, several take the series colours in order with a legend in
// words, the grid recedes, and every chart has a tip on hover. The numbers are
// always in the table beside it, so no colour carries meaning alone.

import * as Plot from '@observablehq/plot';
import { useEffect, useRef, useState } from 'react';

import type { BarChart, BoxChart, Chart, ForestChart, HeatChart, HistChart, LineChart, ScatterChart, SegmentsChart } from '../engine/types.ts';
import { fixed } from './format.ts';
import { usePalette } from './palette.ts';
import type { ChartPalette } from './palette.ts';

type Built = { plot: (Element & { legend?: unknown }) | null; legend: { name: string; colour: string; line?: 'solid' | 'dashed' }[] };

const MAX_SERIES = 8;

function axisLabel(text: string) {
  return text || null;
}

function bar(c: BarChart, p: ChartPalette, width: number): Built {
  const many = c.series.length > 1;
  const series = c.series.slice(0, MAX_SERIES);
  const rows = series.flatMap((s, si) =>
    c.categories.map((cat, ci) => {
      const value = s.values[ci] ?? 0;
      const lo = c.errors?.[si]?.[ci]?.[0];
      const hi = c.errors?.[si]?.[ci]?.[1];
      return { category: cat, series: s.name, value, lo, hi, top: Math.max(value, hi ?? value) };
    }),
  );
  const names = series.map((s) => s.name);
  // Few bars stay slim rather than fill the width.
  const slim = c.categories.length * series.length <= 4;
  const colour = Object.fromEntries(series.map((s, i) => [s.name, many ? p.series[i]! : p.mark]));
  const fmt = (v: number) => `${fixed(v, c.decimals)}${c.suffix}`;
  const horizontal = c.horizontal;
  const common = { fill: (d: (typeof rows)[number]) => colour[d.series], rx: 3, tip: { format: { fill: false, y: horizontal ? true : (v: number) => fmt(v), x: horizontal ? (v: number) => fmt(v) : true } } } as const;
  const marks: Plot.Markish[] = [];
  if (horizontal) {
    marks.push(Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }), Plot.barX(rows, { ...common, y: many ? 'series' : 'category', fy: many ? 'category' : undefined, x: 'value', insetTop: 2, insetBottom: 2 }), Plot.ruleX([0], { stroke: p.muted }));
  } else {
    marks.push(Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }), Plot.barY(rows, { ...common, x: many ? 'series' : 'category', fx: many ? 'category' : undefined, y: 'value', insetLeft: 1, insetRight: 1 }), Plot.ruleY([0], { stroke: p.muted }));
    if (c.errors) marks.push(Plot.ruleX(rows.filter((r) => r.lo !== undefined), { x: many ? 'series' : 'category', fx: many ? 'category' : undefined, y1: 'lo', y2: 'hi', stroke: p.ink, strokeWidth: 1.5 }));
    if (!many && c.categories.length <= 12) marks.push(Plot.text(rows, { x: 'category', y: 'top', text: (d: (typeof rows)[number]) => fmt(d.value), dy: -8, fill: p.ink, fontSize: 11 }));
  }
  const plot = Plot.plot({
    width: horizontal ? width : Math.min(width, 140 + rows.length * (many ? 56 : 110)),
    height: horizontal ? Math.max(180, rows.length * 26 + 60) : 300,
    marginLeft: horizontal ? 120 : 52,
    marginBottom: many ? 36 : 40,
    style: { color: p.muted, background: 'transparent' },
    // The engine's order, never sorted: categories often run low to high.
    x: horizontal ? { label: axisLabel(c.y_label), tickFormat: (v: number) => `${v}${c.suffix}` } : many ? { axis: null, domain: names, padding: 0.08 } : { label: axisLabel(c.x_label), domain: c.categories, padding: slim ? 0.5 : 0.3 },
    y: horizontal ? (many ? { axis: null, domain: names, padding: 0.1 } : { label: null, domain: c.categories, padding: 0.3 }) : { label: axisLabel(c.y_label), tickFormat: (v: number) => `${v}${c.suffix}`, nice: true, grid: false },
    fx: many && !horizontal ? { label: axisLabel(c.x_label), domain: c.categories, padding: 0.18 } : undefined,
    fy: many && horizontal ? { label: null, domain: c.categories, padding: 0.15 } : undefined,
    marks,
  });
  return { plot, legend: many ? series.map((s) => ({ name: s.name, colour: colour[s.name]! })) : [] };
}

function box(c: BoxChart, p: ChartPalette, width: number): Built {
  const g = c.groups;
  const outliers = g.flatMap((d) => d.outliers.map((v) => ({ name: d.name, v })));
  const plot = Plot.plot({
    width: Math.min(width, 160 + g.length * 140),
    height: 300,
    marginLeft: 64,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_label), domain: g.map((d) => d.name), padding: 0.55 },
    y: { label: axisLabel(c.y_label), nice: true },
    marks: [
      Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
      Plot.ruleX(g, { x: 'name', y1: 'lo', y2: 'hi', stroke: p.ink, strokeWidth: 1.25 }),
      Plot.barY(g, { x: 'name', y1: 'q1', y2: 'q3', fill: p.surface, stroke: p.ink, strokeWidth: 1.5, rx: 3, tip: { channels: { Median: 'median', Mean: 'mean', N: 'n', Q1: 'q1', Q3: 'q3' }, format: { y1: false, y2: false, x: true } } }),
      Plot.tickY(g, { x: 'name', y: 'median', stroke: p.ink, strokeWidth: 2.5 }),
      Plot.dot(g, { x: 'name', y: 'mean', symbol: 'diamond2', r: 3.5, fill: p.ink }),
      Plot.dot(outliers, { x: 'name', y: 'v', r: 2.5, stroke: p.muted, fill: 'none', tip: true }),
    ],
  });
  return { plot, legend: [] };
}

function hist(c: HistChart, p: ChartPalette, width: number): Built {
  const marks: Plot.Markish[] = [
    Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
    Plot.rectY(c.bins, { x1: 'x0', x2: 'x1', y: 'count', fill: p.mark, fillOpacity: 0.85, insetLeft: 1, insetRight: 1, rx: 2, tip: true }),
    Plot.ruleY([0], { stroke: p.muted }),
  ];
  if (c.curve) marks.push(Plot.line(c.curve, { x: '0', y: '1', stroke: p.series[0], strokeWidth: 2, curve: 'basis' }));
  const plot = Plot.plot({ width, height: 240, marginLeft: 48, style: { color: p.muted, background: 'transparent' }, x: { label: axisLabel(c.x_label) }, y: { label: axisLabel(c.y_label), nice: true }, marks });
  return { plot, legend: c.curve ? [{ name: 'Normal curve', colour: p.series[0]! }] : [] };
}

function heat(c: HeatChart, p: ChartPalette, width: number): Built {
  const cells = c.rows.flatMap((r, i) => c.cols.map((col, j) => ({ r, col, v: c.values[i]?.[j] ?? null })));
  const size = Math.min(64, Math.max(36, (width - 120) / c.cols.length));
  const plot = Plot.plot({
    width: Math.min(width, 120 + size * c.cols.length),
    height: 40 + size * c.rows.length,
    marginLeft: 110,
    marginTop: 36,
    style: { color: p.muted, background: 'transparent' },
    x: { axis: 'top', label: null, domain: c.cols, tickRotate: c.cols.some((x) => x.length > 6) ? -30 : 0 },
    y: { label: null, domain: c.rows },
    color: { type: 'diverging', domain: [c.min, c.max], range: [p.diverge[0], p.diverge[1], p.diverge[2]], interpolate: 'rgb' },
    marks: [
      Plot.cell(cells, { x: 'col', y: 'r', fill: 'v', inset: 1, rx: 3, tip: { format: { fill: (v: number) => fixed(v, c.decimals) } } }),
      Plot.text(cells, { x: 'col', y: 'r', text: (d: { v: number | null }) => (d.v === null ? '' : fixed(d.v, c.decimals)), fill: p.ink, fontSize: 11 }),
    ],
  });
  return { plot, legend: [] };
}

function line(c: LineChart, p: ChartPalette, width: number): Built {
  const series = c.series.slice(0, MAX_SERIES);
  // A dashed series is a reference (chance, a fitted curve): it stays muted
  // and out of the colour order, so it never repaints the real ones.
  const solid = series.filter((s) => !s.dashed);
  const many = solid.length > 1;
  const category = c.x_type === 'category';
  const rows = series.flatMap((s) =>
    c.x.map((x, i) => ({ x, y: s.values[i] ?? null, lo: s.lo?.[i] ?? null, hi: s.hi?.[i] ?? null, series: s.name })),
  );
  const colour = Object.fromEntries(series.map((s) => [s.name, s.dashed ? p.muted : many ? p.series[solid.indexOf(s)]! : p.mark]));
  const marks: Plot.Markish[] = [Plot.gridY({ stroke: p.grid, strokeOpacity: 1 })];
  for (const s of series) {
    const mine = rows.filter((r) => r.series === s.name);
    if (s.lo && s.hi) marks.push(Plot.areaY(mine.filter((r) => r.lo !== null && r.hi !== null), { x: 'x', y1: 'lo', y2: 'hi', fill: colour[s.name], fillOpacity: 0.14, curve: s.step ? 'step-after' : 'linear' }));
    marks.push(Plot.line(mine, { x: 'x', y: 'y', stroke: colour[s.name], strokeWidth: s.dashed ? 1.5 : 2, strokeDasharray: s.dashed ? '4 4' : undefined, curve: s.step ? 'step-after' : 'linear' }));
    if (category && !s.dashed) marks.push(Plot.dot(mine, { x: 'x', y: 'y', r: 4, fill: colour[s.name], stroke: p.surface, strokeWidth: 2 }));
  }
  marks.push(
    Plot.ruleX(rows, Plot.pointerX({ x: 'x', stroke: p.muted, strokeOpacity: 0.5 })),
    Plot.tip(rows, Plot.pointer({ x: 'x', y: 'y', channels: { Group: 'series' }, format: { y: (v: number) => `${fixed(v, Math.max(1, c.decimals))}${c.suffix}`, x: true } })),
  );
  const plot = Plot.plot({
    width,
    height: 300,
    marginLeft: 52,
    style: { color: p.muted, background: 'transparent' },
    x: category ? { type: 'point', label: axisLabel(c.x_label), domain: c.x.map(String), padding: 0.3 } : { label: axisLabel(c.x_label) },
    y: { label: axisLabel(c.y_label), domain: c.y_min !== undefined && c.y_max !== undefined ? [c.y_min, c.y_max] : undefined, tickFormat: (v: number) => `${v}${c.suffix}` },
    marks,
  });
  const legend = series.length > 1 ? series.map((s) => ({ name: s.name, colour: colour[s.name]!, line: s.dashed ? ('dashed' as const) : ('solid' as const) })) : [];
  return { plot, legend };
}

function scatter(c: ScatterChart, p: ChartPalette, width: number): Built {
  const groups = (c.groups ?? []).slice(0, MAX_SERIES);
  const grouped = groups.length > 0;
  const pts = c.points.map(([x, y, g], i) => ({ x, y, group: grouped ? (groups[g ?? 0] ?? 'Other') : '', label: c.labels?.[i] }));
  const dense = pts.length > 400;
  const colour = (name: string) => (grouped ? (p.series[groups.indexOf(name)] ?? p.muted) : p.mark);
  const lines = (c.lines ?? []).flatMap((l) => l.points.map(([x, y]) => ({ x, y, name: l.name })));
  const channels: Record<string, string> = {};
  if (grouped) channels.Group = 'group';
  if (c.labels) channels.Case = 'label';
  const plot = Plot.plot({
    width: Math.min(width, 640),
    height: Math.min(420, Math.max(280, Math.min(width, 640) * 0.66)),
    marginLeft: 56,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_label), nice: true },
    y: { label: axisLabel(c.y_label), nice: true, reverse: c.flip_y ?? false },
    marks: [
      Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }),
      Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
      Plot.dot(pts, {
        x: 'x',
        y: 'y',
        r: dense ? 2.5 : 4,
        fill: (d: (typeof pts)[number]) => colour(d.group),
        fillOpacity: dense ? 0.55 : 0.85,
        stroke: dense ? 'none' : p.surface,
        strokeWidth: 1,
        channels,
        tip: true,
      }),
      // The first line is the estimate and is solid; any others are limits.
      Plot.line(lines.filter((l) => l.name === c.lines?.[0]?.name), { x: 'x', y: 'y', stroke: p.ink, strokeWidth: 1.5 }),
      Plot.line(lines.filter((l) => l.name !== c.lines?.[0]?.name), { x: 'x', y: 'y', z: 'name', stroke: p.ink, strokeWidth: 1.25, strokeDasharray: '4 4' }),
    ],
  });
  const legend = [
    ...groups.map((g) => ({ name: g, colour: colour(g) })),
    ...(c.lines ?? []).map((l, i) => ({ name: l.name, colour: p.ink, line: i === 0 ? ('solid' as const) : ('dashed' as const) })),
  ];
  return { plot, legend };
}

function segments(c: SegmentsChart, p: ChartPalette, width: number): Built {
  const paths = c.segments.flatMap((seg, i) => seg.map(([x, y]) => ({ x, y, i })));
  const ticks = c.leaves.map((_, i) => c.leaf_start + i * c.leaf_step);
  const span = c.leaf_start * 2 + (c.leaves.length - 1) * c.leaf_step;
  const leafAt = new Map(ticks.map((t, i) => [t, c.leaves[i]!]));
  const marks: Plot.Markish[] = [
    Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
    Plot.line(paths, { x: 'x', y: 'y', z: 'i', stroke: p.mark, strokeWidth: 1.5 }),
  ];
  if (c.cut != null) marks.push(Plot.ruleY([c.cut], { stroke: p.series[1], strokeWidth: 1.5, strokeDasharray: '5 4' }));
  const plot = Plot.plot({
    width,
    height: 320,
    marginLeft: 56,
    marginBottom: c.leaves.some((l) => l.length > 3) ? 56 : 36,
    style: { color: p.muted, background: 'transparent' },
    x: { domain: [0, span], ticks, tickFormat: (v: number) => leafAt.get(v) ?? '', tickRotate: c.leaves.length > 24 || c.leaves.some((l) => l.length > 3) ? -60 : 0, label: null, tickSize: 0 },
    y: { label: axisLabel(c.y_label), nice: true },
    marks,
  });
  return { plot, legend: c.cut != null ? [{ name: 'Where the clusters are cut', colour: p.series[1]!, line: 'dashed' as const }] : [] };
}

/** Ticks for a log axis that can all be labelled: powers of ten, then 1-2-5 steps, then finer over a short span. */
export function logTicks(lo: number, hi: number): number[] {
  if (!(lo > 0) || !(hi > lo)) return [];
  const pick = (steps: number[]) => {
    const out: number[] = [];
    for (let k = Math.floor(Math.log10(lo)) - 1; k <= Math.ceil(Math.log10(hi)); k++) {
      for (const s of steps) {
        const v = Number((s * 10 ** k).toPrecision(6));
        if (v >= lo && v <= hi) out.push(v);
      }
    }
    return out;
  };
  // The coarsest set of steps that gives at least three ticks.
  for (const steps of [[1], [1, 2, 5], [1, 1.5, 2, 3, 5, 7], [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 9]]) {
    const ticks = pick(steps);
    if (ticks.length >= 3) return ticks;
  }
  return pick([1, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2, 2.5, 3, 4, 5, 6, 7, 8, 9]);
}

function forest(c: ForestChart, p: ChartPalette, width: number): Built {
  const rows = c.rows.map((r, i) => ({ ...r, key: `${i}`, name: r.label }));
  const weights = rows.map((r) => r.weight ?? 0);
  const top = Math.max(...weights, 0);
  const plain = rows.filter((r) => !r.summary);
  const pooled = rows.filter((r) => r.summary);
  const fmt = (v: number) => fixed(v, 2);
  const tipChannels = { Estimate: 'est', From: 'lo', To: 'hi' };
  const ticks = c.log ? logTicks(Math.min(c.ref, ...rows.map((r) => r.lo)), Math.max(c.ref, ...rows.map((r) => r.hi))) : undefined;
  const marks: Plot.Markish[] = [
    ticks ? Plot.gridX(ticks, { stroke: p.grid, strokeOpacity: 1 }) : Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }),
    Plot.ruleX([c.ref], { stroke: p.muted, strokeDasharray: '4 4' }),
    Plot.ruleY(rows, { y: 'key', x1: 'lo', x2: 'hi', stroke: p.ink, strokeWidth: 1.5 }),
    Plot.dot(plain, {
      y: 'key',
      x: 'est',
      symbol: 'square',
      r: (d: (typeof rows)[number]) => (top > 0 ? 3 + 5 * Math.sqrt((d.weight ?? 0) / top) : 4.5),
      fill: p.mark,
      channels: { Row: 'name', ...tipChannels },
      tip: { format: { y: false, x: false, r: false, Estimate: fmt, From: fmt, To: fmt } },
    }),
    Plot.dot(pooled, { y: 'key', x: 'est', symbol: 'diamond2', r: 7, fill: p.series[0], channels: { Row: 'name', ...tipChannels }, tip: { format: { y: false, x: false, Estimate: fmt, From: fmt, To: fmt } } }),
  ];
  const label = new Map(rows.map((r) => [r.key, r.label]));
  const longest = Math.max(...rows.map((r) => r.label.length), 4);
  const plot = Plot.plot({
    width,
    height: Math.max(140, rows.length * (rows.length > 24 ? 16 : 26) + 56),
    marginLeft: Math.min(220, 16 + longest * 6.5),
    style: { color: p.muted, background: 'transparent' },
    x: { type: c.log ? 'log' : 'linear', label: axisLabel(c.x_label), nice: !c.log, tickFormat: c.log ? '~g' : undefined, ticks },
    y: { domain: rows.map((r) => r.key), tickFormat: (k: string) => label.get(k) ?? '', label: null, tickSize: 0, padding: 0.4 },
    marks,
  });
  return { plot, legend: pooled.length > 0 ? [{ name: pooled[0]!.label, colour: p.series[0]! }] : [] };
}

/** Draws a chart, or returns no plot for a kind Tally does not know. */
export function build(chart: Chart, palette: ChartPalette, width: number): Built {
  switch (chart.kind) {
    case 'bar':
      return bar(chart, palette, width);
    case 'box':
      return box(chart, palette, width);
    case 'hist':
      return hist(chart, palette, width);
    case 'heat':
      return heat(chart, palette, width);
    case 'line':
      return line(chart, palette, width);
    case 'scatter':
      return scatter(chart, palette, width);
    case 'segments':
      return segments(chart, palette, width);
    case 'forest':
      return forest(chart, palette, width);
    default:
      return { plot: null, legend: [] };
  }
}

export function ResultChart({ chart }: { chart: Chart }) {
  const holder = useRef<HTMLDivElement>(null);
  const palette = usePalette();
  const [width, setWidth] = useState(0);
  const [legend, setLegend] = useState<Built['legend']>([]);

  useEffect(() => {
    const el = holder.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry?.contentRect.width ?? 0)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const el = holder.current;
    if (!el || width < 80) return;
    const built = build(chart, palette, Math.min(width, 760));
    setLegend(built.legend);
    if (!built.plot) return;
    built.plot.setAttribute('role', 'img');
    built.plot.setAttribute('aria-label', `${chart.title}. The figures are in the table above.`);
    el.replaceChildren(built.plot);
    return () => built.plot?.remove();
  }, [chart, palette, width]);

  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="text-sm font-semibold">{chart.title}</span>
        {legend.length > 0 && (
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="Legend">
            {legend.map((l) => (
              <li key={l.name} className="inline-flex items-center gap-1.5">
                {l.line ? (
                  <span aria-hidden="true" className="w-4 border-t-2" style={{ borderColor: l.colour, borderTopStyle: l.line }} />
                ) : (
                  <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: l.colour }} />
                )}
                {l.name}
              </li>
            ))}
          </ul>
        )}
      </figcaption>
      <div ref={holder} className="tally-chart min-h-10 w-full text-muted" />
      {'note' in chart && chart.note ? <p className="text-xs text-muted">{chart.note}</p> : null}
    </figure>
  );
}
