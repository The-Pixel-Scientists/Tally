// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart description in, an SVG out, drawn with Observable Plot. Marks are
// thin and quiet: one series is ink, several take the series colours in
// their fixed order with a legend in words, the grid recedes, and every
// chart has a tip on hover. The numbers are always in a table beside it, so
// no colour carries meaning alone.

import * as Plot from '@observablehq/plot';

import { describeChart } from './describe.ts';
import { figure, tipDecimals, withYears, isoDay } from './number.ts';
import { shared } from './places.ts';
import type { ChartTheme } from './theme.ts';
import { clearSpot, flowLayout, throughPoints } from './flow.ts';
import type { BarChart, BoxChart, Chart, DivergingChart, DotChart, EstimationChart, FactorsChart, FlowChart, ForestChart, MosaicChart, RainChart, HeatChart, PathsChart, ResidualsChart, SplomChart, SurvivalChart, PanelsChart, MissingnessChart, TreeChart, TreeNode, HistChart, LineChart, ScatterChart, SegmentsChart, SlopeChart, Words } from './types.ts';

export interface LegendEntry {
  name: string;
  colour: string;
  line?: 'solid' | 'dashed';
  /** How solid the swatch is, for a translucent band (1 when left out). */
  opacity?: number;
}

export interface DrawOptions {
  theme: ChartTheme;
  /** The width to fill, in CSS pixels. */
  width: number;
  /** The document to draw into, where there is no global one (a server, a worker with a DOM, a test). */
  document?: Document;
}

export interface Drawn {
  /** The chart as SVG (or a figure holding SVG), or null for a kind this package does not draw. */
  svg: Element | null;
  legend: LegendEntry[];
}

// The document of the drawing in progress. Drawing is synchronous, so one at a time.
let target: Document | undefined;
/** Below the drawing: a row for the ticks and one for the axis's name. Plot's own 30 pixels let the two touch. */
const BELOW = 40;
/** How long a line of the figures that pop up may be, in ems: at Plot's own 20, 3,428,386 to 9,471,614 was cut short. */
const TIP = 34;
const render = (options: Plot.PlotOptions) => {
  const named = options.marginBottom === undefined && options.x?.label && options.x.axis !== 'top';
  const o = named ? { ...options, marginBottom: BELOW, ...(options.height === undefined ? {} : { height: options.height + BELOW - 30 }) } : options;
  const drawn = (all: Plot.PlotOptions) => Plot.plot(target ? { ...all, document: target } : all);
  // The name of an axis runs along the top or the bottom, and no further than the chart is wide.
  const most = Math.floor((o.width ?? 640) / LETTER) - 2;
  const fits = <T extends Plot.ScaleOptions | undefined>(axis: T): T => (typeof axis?.label === 'string' && axis.label.length > most ? { ...axis, label: middleOut(axis.label, most) } : axis);
  let all = { ...o, ...(o.x ? { x: fits(o.x) } : {}), ...(o.y ? { y: fits(o.y) } : {}) };
  let plot = drawn(all);
  // Drawn again where figures in their millions need more than the usual room, a few times at the most.
  for (let turn = 0; turn < 4; turn += 1) {
    const more = roomForFigures(plot, all);
    if (!more) break;
    all = { ...all, ...more };
    plot = drawn(all);
  }
  return plot;
};

const A_FIGURE = /^[-−]?[\d.,]+\D{0,3}$/;
/** About how wide a figure under or beside an axis is, in pixels, in the widest of the fonts it is drawn in. */
const figureWidth = (said: string) => [...said].length * 6.8;

/**
 * What a drawing needs for the figures along its axes to be read whole: more
 * room at the side where they are longer than the margin, or fewer of them
 * where one would run into the next. Undefined when all is well. Names have
 * margins of their own, and figures that lean are left as they are.
 */
function roomForFigures(plot: Element, o: Plot.PlotOptions): Plot.PlotOptions | undefined {
  const more: Plot.PlotOptions = {};
  const figures = (axis: 'x' | 'y') =>
    [...plot.querySelectorAll(`[aria-label="${axis}-axis tick label"] text`)]
      .map((t) => ({ said: t.textContent ?? '', at: /translate\(([-\d.]+)/.exec(t.getAttribute('transform') ?? ''), leans: /rotate/.test(t.getAttribute('transform') ?? ''), of: t.parentElement }))
      .filter((t) => A_FIGURE.test(t.said) && t.at && !t.leans)
      .map((t) => ({ said: t.said, at: Number(t.at![1]), of: t.of }));
  const beside = Math.ceil(11 + Math.max(0, ...figures('y').map((t) => figureWidth(t.said))));
  if (o.marginLeft !== undefined && beside > o.marginLeft) more.marginLeft = beside;

  const under = figures('x');
  if (under.length > 0 && o.fx === undefined) {
    const last = under.reduce((a, b) => (b.at > a.at ? b : a));
    const over = Math.ceil(last.at + figureWidth(last.said) / 2 - (o.width ?? 640));
    if (over > 0) more.marginRight = (o.marginRight ?? 20) + over;
  }
  const given = o.x?.ticks;
  if (under.length > 2 && (given === undefined || typeof given === 'number')) {
    const row = under.filter((t) => t.of === under[0]!.of).sort((a, b) => a.at - b.at);
    const close = row.some((t, i) => i > 0 && t.at - row[i - 1]!.at < (figureWidth(t.said) + figureWidth(row[i - 1]!.said)) / 2 + 4);
    if (close) more.x = { ...o.x, ticks: Math.max(2, Math.ceil(Math.min(row.length, typeof given === 'number' ? given : row.length) / 2)) };
  }
  return Object.keys(more).length > 0 ? more : undefined;
}

type Built = { plot: (Element & { legend?: unknown }) | null; legend: LegendEntry[] };

const MAX_SERIES = 8;
const BAND_OPACITY = 0.22;
const LINE_BAND_OPACITY = 0.14;

function axisLabel(text: string) {
  return text || null;
}

/** A field of the rows with what a tip calls it, where its axis has no name of its own: never the field's name in the code. */
const called = (value: string, label: string) => ({ value, label });
/** The same for a name the person gave. A box that names a point is cut off at a set width, and with a long name the figure was what went. */
export const calledBy = (value: string, label: string) => called(value, middleOut(label, 28));

/** About how wide a letter of an axis label is, in pixels: on the generous side, since the font is the page's. */
const LETTER = 6.4;
/** Labels narrower than this many letters are leant over instead of wrapped. */
const NARROWEST = 7;
/** How far labels are leant, in degrees, and how long they may be: steep and short enough that the first stays in the picture. */
const LEAN = 65;
const LEANT = 20;

/** A word in pieces of at most this many letters, with a hyphen where it is broken, and never a last piece of one or two. */
function pieces(word: string, most: number): string[] {
  const letters = [...word];
  if (letters.length <= most) return [word];
  if (most < 5 || !/^\p{L}+$/u.test(word)) return Array.from({ length: Math.ceil(letters.length / most) }, (_, i) => letters.slice(i * most, (i + 1) * most).join(''));
  const at = Math.min(most - 1, letters.length - 3);
  return [`${letters.slice(0, at).join('')}-`, ...pieces(letters.slice(at).join(''), most)];
}

/** Words on lines of at most this many letters; a word too long for a line is broken. */
function wrap(name: string, most: number): string[] {
  const lines = [''];
  for (const word of name.split(' ').flatMap((w) => pieces(w, most))) {
    const last = lines.at(-1)!;
    if (last && last.length + 1 + word.length > most) lines.push(word);
    else lines[lines.length - 1] = last ? `${last} ${word}` : word;
  }
  return lines;
}

/**
 * A name without its middle, since names that begin alike tend to differ at
 * the end. Cut between words where that costs little, and one that comes cut
 * already is cut further in the same place: never with two dots in a row.
 */
export function middleOut(name: string, most: number): string {
  if (name.length <= most) return name;
  const room = most - 1;
  // One that ends where it was cut goes on losing its end: what is before it may be two names, the second worth keeping.
  const cut = name.endsWith('…') ? name.length - 1 : name.indexOf('…');
  const first = cut < 0 ? name : name.slice(0, cut);
  const last = cut < 0 ? name : name.slice(name.lastIndexOf('…') + 1);
  // An answer after a question that was cut is worth more than the question's own words.
  const kept = cut >= 0 && last.length <= (room * 2) / 3 ? last.length : Math.floor(room / 2);
  let tail = last.slice(last.length - kept);
  let head = first.slice(0, room - kept);
  const next = tail.indexOf(' ');
  if (kept < last.length && last[last.length - kept - 1] !== ' ' && next >= 0 && next <= kept * 0.4) tail = tail.slice(next);
  const end = head.lastIndexOf(' ');
  if (head.length < first.length && first[head.length] !== ' ' && end >= head.length * 0.6) head = head.slice(0, end);
  return `${head.trimEnd()}…${tail.trimStart()}`;
}

/** A name cut so that the letter at `at` stays, with its word where that fits, after a little of the beginning. */
function around(name: string, most: number, at: number): string {
  if (name.length <= most) return name;
  const head = Math.floor(most / 4);
  const rest = most - head - 2;
  const start = Math.max(name.lastIndexOf(' ', at - 1) + 1, at - Math.floor(rest / 2));
  if (start <= head + 1) return `${name.slice(0, most - 1).trimEnd()}…`;
  const tail = name.slice(start);
  if (tail.length <= rest + 1) return `${name.slice(0, most - 1 - tail.length).trimEnd()}…${tail}`;
  return `${name.slice(0, head).trimEnd()}…${tail.slice(0, rest).trimEnd()}…`;
}

/**
 * What each name is shortened to, no two alike: names that lose the part that
 * tells them apart are cut again around the place where they part. shorten is
 * given that place, or null at first.
 */
function apart(names: readonly string[], shorten: (name: string, at: number | null) => string): Map<string, string> {
  const parts = new Map<string, number | null>(names.map((n) => [n, null]));
  for (;;) {
    const said = new Map([...parts].map(([n, at]) => [n, shorten(n, at)]));
    const alike = new Map<string, string[]>();
    for (const [n, label] of said) alike.set(label, [...(alike.get(label) ?? []), n]);
    // Each turn moves a place further along its name, so this comes to an end.
    let moved = false;
    for (const same of alike.values()) {
      if (same.length < 2) continue;
      let part = 0;
      while (same.every((n) => n[part] === same[0]![part])) part += 1;
      for (const n of same)
        if (part > (parts.get(n) ?? -1)) {
          parts.set(n, part);
          moved = true;
        }
    }
    if (!moved) return said;
  }
}

/** A name on at most so many lines, losing its middle only if it needs more, or what is not around `at`. */
export function onLines(name: string, most: number, lines: number, at: number | null = null): string {
  for (let keep = name.length; ; keep -= 1) {
    const got = wrap(at === null ? middleOut(name, keep) : around(name, keep, at), most);
    if (got.length <= lines || keep <= most) return got.slice(0, lines).join('\n');
  }
}

/** A figure on an axis, its thousands parted as they are in the tables. */
const onAxis = (v: number, suffix: string) => `${Math.abs(v) >= 1000 ? v.toLocaleString('en-GB') : v}${suffix}`;

/**
 * Labels under an axis that never run into each other (#326): on several
 * lines within the room each has, or leant over where that room is too
 * narrow to read a word in. step: the pixels from one label to the next, the
 * least there is; places: where each is and how much it matters, for labels
 * that are not evenly spaced. Gives the axis options, and how far below the
 * chart they reach.
 */
export function under(names: readonly string[], step: number, places?: readonly { x: number; size: number }[], short = false): { tickFormat: (name: string) => string; tickRotate: number; room: number } {
  const days = short ? null : asDays(names);
  if (days) {
    const below = under([...days.values()], step, places, true);
    return { ...below, tickFormat: (n) => below.tickFormat(days.get(n) ?? n) };
  }
  const most = Math.floor((step - 8) / LETTER);
  const longest = Math.max(0, ...names.map((n) => n.length));
  if (longest <= most) return { tickFormat: (n) => n, tickRotate: 0, room: 0 };
  // A word is broken only where leaning the names over would lose some of them.
  const word = Math.max(0, ...names.flatMap((n) => n.split(' ').map((w) => w.length)));
  // short: the names are days, 16 over Sep, which read well however narrow.
  if ((short ? word <= most : most >= NARROWEST) && (word <= most || longest > LEANT)) {
    const said = apart(names, (n, at) => onLines(n, most, 5, at));
    return { tickFormat: (n) => said.get(n) ?? n, tickRotate: 0, room: (Math.max(...[...said.values()].map((x) => x.split('\n').length)) - 1) * 11 };
  }
  // Leant labels need about 13 pixels each; with less, only every so many are named.
  // Where they are not evenly spaced, only one too close to a bigger one goes without.
  const every = Math.ceil(13 / Math.max(step, 1));
  const taken: number[] = [];
  const order = places && names.map((_, i) => i).sort((a, b) => places[b]!.size - places[a]!.size);
  for (const i of order ?? []) if (taken.every((j) => Math.abs(places![j]!.x - places![i]!.x) >= 13)) taken.push(i);
  const shown = new Set(places ? taken.map((i) => names[i]!) : names.filter((_, i) => i % every === 0));
  const said = apart(names, (n, at) => (at === null ? middleOut(n, LEANT) : around(n, LEANT, at)));
  return { tickFormat: (n) => (shown.has(n) ? (said.get(n) ?? n) : ''), tickRotate: -LEAN, room: Math.min(longest, LEANT) * LETTER * Math.sin((LEAN * Math.PI) / 180) };
}

/** Labels beside the rows of a chart: the margin they need, and each on as many lines as a row has room for. */
export function beside(names: readonly string[], lines = 2): { margin: number; label: (name: string) => string } {
  const days = asDays(names);
  if (days) return { margin: 16 + Math.max(...[...days.values()].map((n) => n.length)) * 6.5, label: (n) => days.get(n) ?? n };
  const most = Math.min(Math.max(4, ...names.map((n) => n.length)), 31);
  const said = apart(names, (n, at) => onLines(n, most, lines, at));
  return { margin: 16 + most * 6.5, label: (n) => said.get(n) ?? n };
}

/**
 * The value axis of a rating or a small count: a mark at every whole number
 * and none between, named in words where the points of the rating have them.
 * Nothing for measurements, or for more points than there is room to name.
 */
export function pointsAxis(values: readonly number[], words: Words = {}): { margin: number; y: { ticks?: number[]; tickFormat?: (v: number) => string } } {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  if (values.length === 0 || hi === lo || hi - lo > 10 || values.some((v) => !Number.isInteger(v))) return { margin: 0, y: {} };
  const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i);
  const names = ticks.map((v) => words[String(v)] ?? String(v));
  // Two points of a rating may say the same, and are named apart by nothing here.
  const cut = new Map(names.map((n) => [n, onLines(n, Math.min(20, Math.max(4, ...names.map((x) => x.length))), 2)]));
  const longest = Math.max(...[...cut.values()].flatMap((n) => n.split('\n')).map((l) => l.length));
  return { margin: 16 + longest * 6.5, y: { ticks, tickFormat: (v) => cut.get(words[String(v)] ?? String(v)) ?? String(v) } };
}

/**
 * How far a chart of estimates runs. An interval from two or three cases can
 * be many times as wide as all the rest together, and the bars or dots people
 * came to compare would shrink to stubs. The intervals are taken in from the
 * nearest out, until one would make the chart more than four times as long;
 * those from there on are cut short, and say how far they go. Undefined when
 * all have room, or when so many are wide that they are what there is to see.
 */
export function reachOf(values: readonly number[], intervals: readonly (readonly [number, number])[]): [number, number] | undefined {
  if (values.length === 0) return undefined;
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  const out = ([a, b]: readonly [number, number]) => Math.max(b, hi) - Math.min(a, lo);
  const first = new Map(intervals.map((v) => [v, out(v)]));
  const order = [...intervals].sort((a, b) => first.get(a)! - first.get(b)!);
  let taken = 0;
  for (const v of order) {
    if (taken > 0 && out(v) > 4 * (hi - lo)) break;
    lo = Math.min(lo, v[0]);
    hi = Math.max(hi, v[1]);
    taken += 1;
  }
  if (taken === order.length || taken < order.length / 2) return undefined;
  const more = (hi - lo) * 0.25;
  const left = order.slice(taken);
  return [left.some((v) => v[0] < lo) ? lo - more : lo, left.some((v) => v[1] > hi) ? hi + more : hi];
}

const CUT_SHORT = 'cut short where an arrow says how far it goes';

/** An interval as much of it as is drawn, and what the arrow at each end cut short says. */
function drawnTo<T extends { lo: number; hi: number }>(rows: readonly T[], reach: [number, number] | undefined, fmt: (v: number) => string) {
  const shown = rows.map((r) => ({ ...r, from: Math.max(r.lo, reach?.[0] ?? r.lo), to: Math.min(r.hi, reach?.[1] ?? r.hi) }));
  return {
    shown,
    low: shown.filter((r) => r.from > r.lo).map((r) => ({ ...r, says: fmt(r.lo) })),
    high: shown.filter((r) => r.to < r.hi).map((r) => ({ ...r, says: fmt(r.hi) })),
  };
}

/** The parts of each whole, one on top of the other: what each month came to, and what it is made of. */
function pile(c: BarChart, p: ChartTheme, width: number): Built {
  const series = c.series.slice(0, MAX_SERIES);
  const rows = series.flatMap((s) => c.categories.map((category, i) => ({ category, series: s.name, value: s.values[i] ?? 0 }))).filter((r) => r.value > 0);
  const colour = Object.fromEntries(series.map((s, i) => [s.name, p.series[i]!]));
  const whole = c.categories.map((category, i) => ({ category, sum: series.reduce((n, s) => n + (s.values[i] ?? 0), 0) }));
  const fmt = (v: number) => `${figure(v, c.decimals)}${c.suffix}`;
  const lit = (category: string) => !c.highlight?.length || c.highlight.includes(category);
  const common = {
    fill: (d: (typeof rows)[number]) => (lit(d.category) ? colour[d.series] : p.grid),
    stroke: p.surface, // a line between two parts, for eyes that do not tell the colours apart
    strokeWidth: 1,
    channels: { Category: calledBy('category', c.x_label), Series: called('series', ''), Figure: calledBy('value', c.y_label || 'Value') },
    tip: { lineWidth: TIP, format: { fill: false, x: false, y: false, Category: true, Series: true, Figure: fmt } },
  } as const;
  const hundred = c.suffix === '%' && whole.every((r) => Math.abs(r.sum - 100) < 1.5); // no need to say 100% over each
  const over = !hundred && whole.length <= (c.horizontal ? 30 : 12) ? whole.filter((r) => r.sum > 0) : [];
  const noted = (c.notes ?? []).map((n) => ({ ...n, sum: whole.find((r) => r.category === n.at)?.sum ?? 0 }));
  const words = { fill: p.ink, fontSize: 11 } as const;
  const longest = Math.max(0, ...c.categories.map((n) => n.length));
  const wide = c.horizontal ? width : Math.min(width, 140 + whole.length * Math.min(180, Math.max(80, (longest / 2 + 4) * LETTER)));
  const below = under(c.categories, (wide - 72) / (c.categories.length + 0.3));
  const left = beside(c.categories);
  const marks: Plot.Markish[] = c.horizontal
    ? [
        Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }),
        Plot.barX(rows, Plot.stackX({ ...common, y: 'category', x: 'value' })),
        Plot.ruleX([0, ...(c.bounds ?? [])], { stroke: p.muted }),
        Plot.text(over, { ...words, y: 'category', x: 'sum', text: (d) => fmt(d.sum), dx: 6, textAnchor: 'start' }),
        Plot.text(noted, { ...words, y: 'at', x: 'sum', text: 'text', dx: 60, textAnchor: 'start', fontStyle: 'italic' }),
      ]
    : [
        Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
        Plot.barY(rows, Plot.stackY({ ...common, x: 'category', y: 'value' })),
        Plot.ruleY([0, ...(c.bounds ?? [])], { stroke: p.muted }),
        Plot.text(over, { ...words, x: 'category', y: 'sum', text: (d) => fmt(d.sum), dy: -9 }),
        Plot.text(noted, { ...words, x: 'at', y: 'sum', text: 'text', dy: -24, fontStyle: 'italic', lineWidth: 12 }),
      ];
  const plot = render({
    width: wide,
    height: c.horizontal ? Math.max(180, whole.length * 30 + 60) : 300 + below.room,
    marginLeft: c.horizontal ? Math.max(120, left.margin) : 52,
    marginTop: c.horizontal ? undefined : noted.length ? 50 : over.length ? 34 : undefined,
    marginRight: c.horizontal && (over.length || noted.length) ? (noted.length ? 190 : 64) : undefined,
    marginBottom: 40 + (c.horizontal ? 0 : below.room),
    style: { color: p.muted, background: 'transparent' },
    x: c.horizontal ? { label: axisLabel(c.y_label), tickFormat: (v: number) => onAxis(v, c.suffix) } : { label: axisLabel(c.x_label), domain: c.categories, padding: 0.3, tickFormat: below.tickFormat, tickRotate: below.tickRotate },
    y: c.horizontal ? { label: null, domain: c.categories, padding: 0.3, tickFormat: left.label } : { label: axisLabel(c.y_label), tickFormat: (v: number) => onAxis(v, c.suffix), nice: true, grid: false },
    marks,
  });
  return { plot, legend: series.map((s) => ({ name: s.name, colour: colour[s.name]! })) };
}

function bar(c: BarChart, p: ChartTheme, width: number): Built {
  const many = c.series.length > 1;
  // What goes below 0, or has an interval, has no place in a pile.
  if (c.stacked && many && !c.errors && c.series.every((s) => s.values.every((v) => v === null || v >= 0))) return pile(c, p, width);
  const series = c.series.slice(0, MAX_SERIES);
  const both = series.flatMap((_, si) => (c.errors?.[si] ?? []).filter((e) => e && typeof e[0] === 'number' && typeof e[1] === 'number'));
  const reach = reachOf([0, ...series.flatMap((s) => s.values.filter((v) => v !== null))], both);
  const rows = series.flatMap((s, si) =>
    c.categories.map((cat, ci) => {
      const value = s.values[ci] ?? null;
      const lo = c.errors?.[si]?.[ci]?.[0];
      const hi = c.errors?.[si]?.[ci]?.[1];
      return { at: ci, category: cat, series: s.name, value: value ?? 0, lo, hi, top: Math.max(0, value ?? 0, Math.min(hi ?? value ?? 0, reach?.[1] ?? Infinity)), empty: value === null };
    }),
  ).filter((r) => !r.empty); // a group with nothing to show has no bar, which is not a bar of nought
  const names = series.map((s) => s.name);
  // Few bars stay slim rather than fill the width.
  const slim = c.categories.length * series.length <= 4;
  const colour = Object.fromEntries(series.map((s, i) => [s.name, many ? p.series[i]! : p.mark]));
  const fmt = (v: number) => `${figure(v, c.decimals)}${c.suffix}`;
  const horizontal = c.horizontal;
  // A highlight keeps its categories in colour and mutes the rest, so the eye goes where the person wants it.
  const lit = (d: (typeof rows)[number]) => !c.highlight?.length || c.highlight.includes(d.category);
  const common = { fill: (d: (typeof rows)[number]) => (lit(d) ? colour[d.series] : p.grid), rx: 3, 
    channels: {
      Category: calledBy('category', c.x_label), // with no name for them, the group says enough by itself
      ...(many ? { Series: called('series', '') } : {}),
      Figure: calledBy('value', c.y_label || 'Value'),
      ...(both.length ? { Interval: { value: (d: (typeof rows)[number]) => (typeof d.lo === 'number' && typeof d.hi === 'number' ? `${fmt(d.lo)} to ${fmt(d.hi)}` : null), label: c.credible ? 'Credible interval' : 'Confidence interval' } } : {}),
    },
    tip: { lineWidth: TIP, format: { fill: false, x: false, y: false, fx: false, fy: false, Category: true, ...(many ? { Series: true } : {}), Figure: fmt } }, // which bar, then how much
  } as const;
  const marks: Plot.Markish[] = [];
  const figures: Plot.Markish[] = [];
  if (horizontal) {
    marks.push(Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }), Plot.barX(rows, { ...common, y: many ? 'series' : 'category', fy: many ? 'category' : undefined, x: 'value', insetTop: 2, insetBottom: 2 }), Plot.ruleX([0], { stroke: p.muted }));
  } else {
    marks.push(Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }), Plot.barY(rows, { ...common, x: many ? 'series' : 'category', fx: many ? 'category' : undefined, y: 'value', insetLeft: 1, insetRight: 1 }), Plot.ruleY([0], { stroke: p.muted }));
    if (!many && c.categories.length <= 12) figures.push(Plot.text(rows, { x: 'category', y: 'top', text: (d: (typeof rows)[number]) => fmt(d.value), dy: -11, fill: p.ink, fontSize: 11 }));
  }
  if (c.errors) {
    const drawn = drawnTo(rows.filter((r): r is (typeof rows)[number] & { lo: number; hi: number } => typeof r.lo === 'number' && typeof r.hi === 'number'), reach, fmt);
    // A halo in the surface colour keeps the half inside a dark bar in sight.
    for (const line of [{ stroke: p.surface, strokeWidth: 4.5 }, { stroke: p.ink, strokeWidth: 1.5 }])
      marks.push(
        horizontal
          ? Plot.ruleY(drawn.shown, { y: many ? 'series' : 'category', fy: many ? 'category' : undefined, x1: 'from', x2: 'to', ...line })
          : Plot.ruleX(drawn.shown, { x: many ? 'series' : 'category', fx: many ? 'category' : undefined, y1: 'from', y2: 'to', ...line }),
      );
    const said = { fill: p.ink, fontSize: 10, stroke: p.surface, strokeWidth: 3 } as const;
    if (horizontal) {
      const at = { y: many ? 'series' : 'category', fy: many ? 'category' : undefined, dy: -7, ...said } as const;
      figures.push(Plot.text(drawn.low, { ...at, x: 'from', text: (d) => `← ${d.says}`, textAnchor: 'start' }), Plot.text(drawn.high, { ...at, x: 'to', text: (d) => `${d.says} →`, textAnchor: 'end' }));
    } else {
      const at = { x: many ? 'series' : 'category', fx: many ? 'category' : undefined, dx: 5, textAnchor: 'start', ...said } as const;
      figures.push(Plot.text(drawn.low, { ...at, y: 'from', dy: -5, text: (d) => `↓ ${d.says}` }), Plot.text(drawn.high, { ...at, y: 'to', dy: 5, text: (d) => `↑ ${d.says}` }));
    }
  }
  marks.push(...figures);
  if (c.notes?.length) {
    // A person's note sits above its category (past the end of a horizontal bar), in italic so it reads as a remark, not a figure.
    const tops = new Map<string, number>();
    for (const r of rows) tops.set(r.category, Math.max(tops.get(r.category) ?? -Infinity, r.top));
    const noted = c.notes.filter((n) => tops.has(n.at)).map((n) => ({ ...n, top: tops.get(n.at)! }));
    const above = !many && c.letters?.length ? -40 : -26;
    marks.push(
      horizontal
        ? Plot.text(noted, { y: 'at', x: 'top', text: 'text', dx: c.letters?.length ? 34 : 10, textAnchor: 'start', fill: p.ink, fontSize: 11, fontStyle: 'italic', fy: many ? 'at' : undefined })
        : Plot.text(noted, { x: many ? undefined : 'at', fx: many ? 'at' : undefined, y: 'top', text: 'text', dy: many ? -12 : above, fill: p.ink, fontSize: 11, fontStyle: 'italic', lineWidth: 12 }),
    );
  }
  if (!many && c.letters?.length) {
    const lettered = rows.map((r) => ({ ...r, letters: c.letters![r.at] ?? '' }));
    // Above the figure over each bar, or past the end of a horizontal one; in the muted ink, as a note on the bar.
    marks.push(
      horizontal
        ? Plot.text(lettered, { y: 'category', x: 'top', text: 'letters', dx: 8, textAnchor: 'start', fill: p.muted, fontSize: 11, fontWeight: 600 })
        : Plot.text(lettered, { x: 'category', y: 'top', text: 'letters', dy: c.categories.length <= 12 ? -26 : -11, fill: p.muted, fontSize: 11, fontWeight: 600 }),
    );
  }
  if (c.bounds?.length) marks.push(horizontal ? Plot.ruleX(c.bounds, { stroke: p.muted, strokeDasharray: '4 4', strokeWidth: 1.25 }) : Plot.ruleY(c.bounds, { stroke: p.muted, strokeDasharray: '4 4', strokeWidth: 1.25 }));
  // Bars keep a slim width, and make room for the names of a few when those are long.
  const longest = Math.max(0, ...c.categories.map((n) => n.length));
  const each = many ? 56 : Math.min(180, Math.max(110, (longest / 2 + 4) * LETTER));
  const wide = horizontal ? width : Math.min(width, 140 + rows.length * each);
  const below = under(c.categories, (wide - 72) / (c.categories.length + (many ? 0.18 : slim ? 0.5 : 0.3)));
  const left = beside(c.categories);
  const named = { tickFormat: below.tickFormat, tickRotate: below.tickRotate };
  const plot = render({
    width: wide,
    height: horizontal ? Math.max(180, rows.length * 26 + 60) : 300 + (figures.length ? 14 : 0) + below.room,
    marginLeft: horizontal ? Math.max(120, left.margin) : 52,
    marginTop: !horizontal && c.notes?.length ? (c.letters?.length ? 64 : 50) : !horizontal && !many && c.letters?.length ? 40 : figures.length ? 34 : undefined, // the figure over the tallest bar ran into the name of the axis
    marginRight: horizontal && c.notes?.length ? 140 : undefined,
    marginBottom: horizontal ? 40 : (many ? 36 : 40) + below.room,
    style: { color: p.muted, background: 'transparent' },
    // The engine's order, never sorted: categories often run low to high.
    x: horizontal ? { label: axisLabel(c.y_label), tickFormat: (v: number) => onAxis(v, c.suffix) } : many ? { axis: null, domain: names, padding: 0.08 } : { label: axisLabel(c.x_label), domain: c.categories, padding: slim ? 0.5 : 0.3, ...named },
    y: horizontal ? (many ? { axis: null, domain: names, padding: 0.1 } : { label: null, domain: c.categories, padding: 0.3, tickFormat: left.label }) : { label: axisLabel(c.y_label), tickFormat: (v: number) => onAxis(v, c.suffix), nice: true, grid: false },
    fx: many && !horizontal ? { label: axisLabel(c.x_label), domain: c.categories, padding: 0.18, ...named } : undefined,
    fy: many && horizontal ? { label: null, domain: c.categories, padding: 0.15, tickFormat: left.label } : undefined,
    marks,
  });
  // The interval lines are named in the legend, so they are never read as part of the bars.
  const legend: LegendEntry[] = many ? series.map((s) => ({ name: s.name, colour: colour[s.name]! })) : [];
  if (c.errors) legend.push({ name: `${c.credible ? 'Credible' : 'Confidence'} interval${reach ? `, ${CUT_SHORT}` : ''}`, colour: p.ink, line: 'solid' });
  if (c.bounds?.length) legend.push({ name: c.bounds_name ?? 'Reference', colour: p.muted, line: 'dashed' });
  return { plot, legend };
}

function box(c: BoxChart, p: ChartTheme, width: number): Built {
  const g = c.groups;
  const outliers = g.flatMap((d) => d.outliers.map((v) => ({ name: d.name, v })));
  const axis = pointsAxis(g.flatMap((d) => [d.lo, d.hi, ...d.outliers]), c.words);
  const left = Math.max(64, axis.margin);
  const wide = Math.min(width, 96 + left + g.length * 140);
  const { room, ...named } = under(g.map((d) => d.name), (wide - left - 20) / (g.length + 0.55));
  const plot = render({
    width: wide,
    height: 300 + room,
    marginLeft: left,
    marginBottom: 40 + room,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_label), domain: g.map((d) => d.name), padding: 0.55, ...named },
    y: { label: axisLabel(c.y_label), nice: axis.y.ticks === undefined, ...axis.y },
    marks: [
      Plot.gridY({ stroke: p.grid, strokeOpacity: 1, ticks: axis.y.ticks }),
      Plot.ruleX(g, { x: 'name', y1: 'lo', y2: 'hi', stroke: p.ink, strokeWidth: 1.25 }),
      Plot.barY(g, { x: 'name', y1: 'q1', y2: 'q3', fill: p.surface, stroke: p.ink, strokeWidth: 1.5, rx: 3, tip: { lineWidth: TIP, channels: { Group: calledBy('name', c.x_label || 'Group'), Median: 'median', Mean: 'mean', N: 'n', Q1: 'q1', Q3: 'q3' }, format: { y1: false, y2: false, x: false } } }),
      Plot.tickY(g, { x: 'name', y: 'median', stroke: p.ink, strokeWidth: 2.5 }),
      Plot.dot(g, { x: 'name', y: 'mean', symbol: 'diamond2', r: 3.5, fill: p.ink }),
      Plot.dot(outliers, { x: 'name', y: 'v', r: 2.5, stroke: p.muted, fill: 'none', channels: { Of: calledBy('name', c.x_label || 'Group'), Is: calledBy('v', c.y_label || 'Value') }, tip: { lineWidth: TIP, format: { x: false, y: false } } }),
    ],
  });
  return { plot, legend: [] };
}

function hist(c: HistChart, p: ChartTheme, width: number): Built {
  const marks: Plot.Markish[] = [
    Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
    Plot.rectY(c.bins, { x1: 'x0', x2: 'x1', y: 'count', channels: { Cases: 'count', Values: (d: { x0: number; x1: number }) => `${Number(d.x0.toPrecision(5))} to ${Number(d.x1.toPrecision(5))}` }, fill: p.mark, fillOpacity: 0.85, insetLeft: 1, insetRight: 1, rx: 2, tip: { lineWidth: TIP, format: { x1: false, x2: false, x: false, y: false } } }),
    Plot.ruleY([0], { stroke: p.muted }),
  ];
  if (c.curve) marks.push(Plot.line(c.curve, { x: '0', y: '1', stroke: p.series[0], strokeWidth: 2, curve: 'basis' }));
  const plot = render({ width, height: 240, marginLeft: 48, style: { color: p.muted, background: 'transparent' }, x: { label: axisLabel(c.x_label) }, y: { label: axisLabel(c.y_label), nice: true }, marks });
  return { plot, legend: c.curve ? [{ name: 'Normal curve', colour: p.series[0]! }] : [] };
}

/** Which half of a circles matrix a cell falls in: a circle above the diagonal, the figure below it, the name on it. */
export function heatHalf(i: number, j: number): 'circle' | 'figure' | 'diagonal' {
  return j > i ? 'circle' : j < i ? 'figure' : 'diagonal';
}

function heatCircles(c: HeatChart, p: ChartTheme, width: number): Built {
  const cells = c.rows.flatMap((r, i) => c.cols.map((col, j) => ({ r, col, v: c.values[i]?.[j] ?? null, half: heatHalf(i, j) })));
  const size = Math.min(64, Math.max(36, (width - 120) / c.cols.length));
  const top = Math.max(Math.abs(c.min), Math.abs(c.max)) || 1;
  const circles = cells.filter((d) => d.half === 'circle' && d.v !== null);
  const figures = cells.filter((d) => d.half === 'figure' && d.v !== null);
  const plot = render({
    width: Math.min(width, 120 + size * c.cols.length),
    height: 40 + size * c.rows.length,
    marginLeft: 110,
    marginTop: 36,
    style: { color: p.muted, background: 'transparent' },
    x: { axis: 'top', label: null, domain: c.cols, tickRotate: c.cols.some((x) => x.length > 6) ? -30 : 0 },
    y: { label: null, domain: c.rows },
    color: { type: 'diverging', domain: [c.min, c.max], range: [p.diverge[0], p.diverge[1], p.diverge[2]], interpolate: 'rgb' },
    // The area, not the radius, follows the size of the value, so a correlation twice as strong looks twice as big.
    r: { type: 'sqrt', domain: [0, top], range: [0, size * 0.42] },
    marks: [
      Plot.cell(cells, { x: 'col', y: 'r', fill: p.grid, fillOpacity: 0.35, inset: 1, rx: 3 }),
      Plot.dot(circles, { x: called('col', 'Column'), y: called('r', 'Row'), r: (d: { v: number }) => Math.abs(d.v), fill: 'v', stroke: p.ink, strokeOpacity: 0.25, channels: { Value: 'v' }, tip: { lineWidth: TIP, format: { r: false, fill: false, Value: (v: number) => figure(v, c.decimals) } } }),
      Plot.text(figures, { x: 'col', y: 'r', text: (d: { v: number }) => figure(d.v, c.decimals), fill: p.ink, fontSize: 11 }),
    ],
  });
  return { plot, legend: [] };
}

/** How light a colour is, from 0 to 1, as WCAG reckons it; null for one that is written neither #rrggbb nor rgb(). */
function lightness(colour: string): number | null {
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(colour.trim())?.[1];
  const parts = hex
    ? (hex.length === 3 ? [...hex].map((x) => x + x) : [hex.slice(0, 2), hex.slice(2, 4), hex.slice(4, 6)]).map((x) => parseInt(x, 16))
    : (/^rgba?\(([^)]+)\)$/i.exec(colour.trim())?.[1] ?? '').split(/[\s,/]+/).filter(Boolean).slice(0, 3).map(Number);
  if (parts.length < 3 || parts.some((x) => !Number.isFinite(x))) return null;
  const [r, g, b] = parts.map((x) => (x / 255 <= 0.04045 ? x / 255 / 12.92 : ((x / 255 + 0.055) / 1.055) ** 2.4)) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** The ink or the paper's colour, whichever is easier to read on a coloured cell, in either scheme. */
export function clearerOn(fill: string, p: Pick<ChartTheme, 'ink' | 'surface'>): string {
  const [on, ink, surface] = [lightness(fill), lightness(p.ink), lightness(p.surface)];
  if (on === null || ink === null || surface === null) return p.ink;
  const apart = (a: number) => (Math.max(a, on) + 0.05) / (Math.min(a, on) + 0.05);
  return apart(surface) > apart(ink) ? p.surface : p.ink;
}

function heat(c: HeatChart, p: ChartTheme, width: number): Built {
  if (c.marks === 'circles' && c.rows.length === c.cols.length) return heatCircles(c, p, width);
  const cells = c.rows.flatMap((r, i) => c.cols.map((col, j) => ({ r, col, v: c.values[i]?.[j] ?? null })));
  const left = beside(c.rows);
  const margin = Math.max(110, left.margin);
  const size = Math.min(64, Math.max(36, (width - margin - 10) / c.cols.length));
  // A long list, such as every answer to every question, takes flatter rows so that it can be read in one look.
  const tall = c.flat || (c.rows.length > 12 && c.rows.length > c.cols.length) ? Math.min(size, 28) : size;
  const sequential = c.scale === 'sequential';
  // Long column names lean, and need the room above and to the right that leaning takes.
  const longest = Math.max(...c.cols.map((x) => x.length));
  const lean = longest > 6;
  const top = (lean ? Math.min(120, 14 + longest * 4.2) : 30) + (c.x_label ? 18 : 6);
  const right = lean ? Math.min(90, longest * 5.5) : 20;
  const shades = sequential
    ? ({ type: 'linear', domain: [c.min, c.max], range: [p.diverge[1], p.diverge[2]], interpolate: 'rgb' } as const)
    : ({ type: 'diverging', domain: [c.min, c.max], range: [p.diverge[0], p.diverge[1], p.diverge[2]], interpolate: 'rgb' } as const);
  const shade = Plot.scale({ color: shades });
  const plot = render({
    width: Math.min(width, margin + 10 + right + size * c.cols.length),
    height: top + 4 + tall * c.rows.length,
    marginLeft: margin,
    marginTop: top,
    marginRight: right,
    style: { color: p.muted, background: 'transparent' },
    x: { axis: 'top', label: c.x_label || null, labelAnchor: 'center', labelArrow: 'none', domain: c.cols, tickRotate: lean ? -30 : 0 },
    y: { label: c.y_label || null, labelAnchor: 'center', labelArrow: 'none', domain: c.rows, tickFormat: left.label },
    color: shades,
    marks: [
      Plot.cell(cells, { x: called('col', 'Column'), y: called('r', 'Row'), fill: called('v', 'Value'), inset: 1, rx: 3, tip: { lineWidth: TIP, format: { fill: (v: number) => figure(v, c.decimals) } } }),
      Plot.text(cells, { x: 'col', y: 'r', text: (d: { v: number | null }) => (d.v === null ? '' : figure(d.v, c.decimals)), fill: (d: { v: number | null }) => (d.v === null ? p.ink : clearerOn(String(shade.apply(d.v)), p)), fontSize: 11 }),
    ],
  });
  return { plot, legend: [] };
}

const CLOCK = /^(\d{4}-\d\d-\d\d) \d\d:\d\d(:\d\d)?$/;

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DAY = /^(\d{4})-(0[1-9]|1[0-2])(?:-(\d\d)( \d\d:\d\d)?)?$/;
/** 2010-11 beside 2011-12, which are years that run into the next and not November and December. */
const twoYears = (label: string): boolean => label.length === 7 && +label.slice(5) === (+label.slice(2, 4) + 1) % 100;

/** 2024-09-02 as 2 Sep 2024, 2024-09 as Sep 2024, and anything but a day or a month as it is. */
const longDay = (label: string): string => label.replace(DAY, (_, y: string, m: string, d = '', at = '') => `${d && `${+d} `}${MONTHS[+m - 1]} ${y}${at}`);

/** Days or months along an axis as people write them, 2 Sep, with the year on the first of each, or on every one where they are not in order. Null where they are not all days or all months. */
export function asDays(labels: readonly string[]): Map<string, string> | null {
  if (labels.length < 2 || !labels.every((label) => DAY.test(label) && (label.length > 7) === (labels[0]!.length > 7)) || labels.every(twoYears)) return null;
  const inOrder = labels.every((label, i) => !i || labels[i - 1]! < label);
  return new Map(labels.map((label, i) => [label, inOrder && i && labels[i - 1]!.slice(0, 4) === label.slice(0, 4) ? longDay(label).replace(/ \d{4}(?= |$)/, '') : longDay(label)]));
}

/** The labels an axis of many periods has room for, and how each is written: a day without its clock where no two are of one day. */
function spread(x: string[], width: number): { every: number; ticks: string[]; say: (label: string) => string } {
  const pick = (room: number) => {
    const every = Math.max(1, Math.ceil(x.length / Math.max(4, Math.floor(width / room))));
    return { every, ticks: x.filter((_, i) => i % every === 0) };
  };
  const some = pick(110);
  const days = some.ticks.map((label) => CLOCK.exec(label)?.[1]);
  if (some.every > 1 && days.every(Boolean) && new Set(days).size === days.length) return { ...some, say: (label) => CLOCK.exec(label)?.[1] ?? label };
  const longest = Math.max(0, ...some.ticks.map((label) => label.length));
  return { ...pick(Math.max(110, Math.min(longest, 24) * LETTER + 20)), say: (label) => label };
}

function line(sent: LineChart, p: ChartTheme, width: number): Built {
  // Places that are numbers, such as 1 to 6 classes, are names on this axis: a point at 1 is not at "1", and nothing at all was drawn.
  const c = sent.x_type === 'category' ? { ...sent, x: sent.x.map(String), points: sent.points?.map((m) => ({ ...m, x: String(m.x) })) } : sent;
  const series = c.series.slice(0, MAX_SERIES);
  // A dashed series is a reference (chance, a fitted curve): it stays muted
  // and out of the colour order, so it never repaints the real ones.
  const solid = series.filter((s) => !s.dashed);
  const many = solid.length > 1;
  const category = c.x_type === 'category';
  // A few categories are separate points, each with its own interval; a long
  // run of them (periods of a time series) reads as a line with a band, and
  // labels only every so often.
  const spaced = category && c.x.length <= 24;
  const { every, ticks, say } = category && !spaced ? spread(c.x.map(String), width) : { every: 1, ticks: [], say: String };
  const step = (width - 72) / (c.x.length - 1 + (spaced ? 0.6 : 0.2));
  const days = category ? asDays((every > 1 ? ticks : c.x.map(String)).map(say)) : null;
  const written = (x: string) => days?.get(say(x)) ?? say(x);
  // The last label is centred under a point that may be near the edge, and then has less room than the gap between two.
  const after = (c.x.length - 1) % every;
  const { room, ...named } = category ? under(days ? [...days.values()] : c.x.map((x) => say(String(x))), Math.min(step * every, (2 * after + (spaced ? 0.6 : 0.2)) * step + 40), undefined, days !== null) : { room: 0 };
  const rows = series.flatMap((s) =>
    c.x.map((x, i) => ({ x, y: s.values[i] ?? null, lo: s.lo?.[i] ?? null, hi: s.hi?.[i] ?? null, lo2: s.lo2?.[i] ?? null, hi2: s.hi2?.[i] ?? null, series: s.name })),
  );
  const colour = Object.fromEntries(series.map((s) => [s.name, s.dashed ? p.muted : many ? p.series[solid.indexOf(s)]! : p.mark]));
  const marks: Plot.Markish[] = [Plot.gridY({ stroke: p.grid, strokeOpacity: 1 })];
  const ranges = solid.some((s) => s.lo && s.hi);
  for (const s of series) {
    const mine = rows.filter((r) => r.series === s.name);
    const ranged = mine.filter((r) => r.lo !== null && r.hi !== null);
    // Between categories a band would claim values that do not exist, so
    // each point takes its own interval, nudged sideways so the series'
    // intervals do not hide each other's (an interaction plot). With no
    // intervals each stands at its place, or a time would read as another.
    const dx = spaced && many && ranges ? (solid.indexOf(s) - (solid.length - 1) / 2) * Math.min(7, (step * 0.6) / solid.length) : 0;
    // The limits around a reference hold all along it, however few the points.
    const shaded = !spaced || s.dashed;
    if (s.lo && s.hi && shaded) marks.push(Plot.areaY(ranged, { x: 'x', y1: 'lo', y2: 'hi', fill: colour[s.name], fillOpacity: LINE_BAND_OPACITY, curve: s.step ? 'step-after' : 'linear' }));
    if (s.lo2 && s.hi2 && !spaced) marks.push(Plot.areaY(mine.filter((r) => r.lo2 !== null && r.hi2 !== null), { x: 'x', y1: 'lo2', y2: 'hi2', fill: colour[s.name], fillOpacity: 0.22, curve: s.step ? 'step-after' : 'linear' }));
    if (s.lo && s.hi && !shaded) marks.push(Plot.ruleX(ranged, { x: 'x', y1: 'lo', y2: 'hi', stroke: colour[s.name], strokeWidth: 1.5, dx }));
    marks.push(Plot.line(mine, { x: 'x', y: 'y', dx, stroke: colour[s.name], strokeWidth: s.dashed ? 1.5 : 2, strokeDasharray: s.dashed ? '4 4' : undefined, curve: s.step ? 'step-after' : 'linear' }));
    if (spaced && !s.dashed) marks.push(Plot.dot(mine, { x: 'x', y: 'y', dx, r: solid.length > 4 && step < 60 ? 3 : 4, fill: colour[s.name], stroke: p.surface, strokeWidth: 2 }));
  }
  if (c.notes?.length) {
    // A person's note sits over the first line's value at its point, which is ringed.
    const first = series.find((x) => !x.dashed) ?? series[0]!;
    const noted = c.notes
      .map((n) => ({ ...n, i: c.x.findIndex((x) => String(x) === n.at) }))
      .filter((n) => n.i >= 0 && first.values[n.i] != null)
      .map((n) => ({ text: n.text, x: c.x[n.i]!, y: first.values[n.i]! }));
    marks.push(
      Plot.dot(noted, { x: 'x', y: 'y', r: 5, fill: 'none', stroke: p.ink, strokeWidth: 1.5 }),
      Plot.text(noted, { x: 'x', y: 'y', text: 'text', dy: -16, lineAnchor: 'bottom', fill: p.ink, fontSize: 11, fontStyle: 'italic', lineWidth: 14 }),
    );
  }
  const marked = (c.points ?? []).filter((m) => colour[m.series] !== undefined);
  if (marked.length) {
    // An open dot stands out from the plain ones on the same line.
    const [open, full] = [marked.filter((m) => m.open), marked.filter((m) => !m.open)];
    const own = (m: (typeof marked)[number]) => colour[m.series];
    marks.push(Plot.dot(full, { x: 'x', y: 'y', r: 5, fill: own, stroke: p.surface, strokeWidth: 2 }), Plot.dot(open, { x: 'x', y: 'y', r: 4.5, fill: p.surface, stroke: own, strokeWidth: 2 }));
    // Near the right edge a name goes to the left of its point, where there is room for it.
    const late = (m: (typeof marked)[number]) => category && c.x.map(String).indexOf(String(m.x)) > (c.x.length - 1) * 0.75;
    // A level just under a point on a rising line, such as the power wanted, would run through a name set there: it goes above, on the side the line leaves free.
    const height = (c.y_max ?? 0) - (c.y_min ?? 0);
    const struck = (m: (typeof marked)[number]) => {
      const i = c.x.findIndex((x) => Number(x) >= Number(m.x));
      return !category && height > 0 && i > (c.x.length - 1) * 0.2 && series.some((s) => s.name !== m.series && s.values[i] != null && m.y >= s.values[i]! && m.y - s.values[i]! < height * 0.1);
    };
    for (const [some, side, dy] of [[marked.filter((m) => !late(m) && !struck(m)), 1, 10], [marked.filter((m) => !late(m) && struck(m)), -1, -10], [marked.filter(late), -1, 10]] as const)
      marks.push(Plot.text(some, { x: 'x', y: 'y', text: 'label', dx: 9 * side, dy, textAnchor: side > 0 ? 'start' : 'end', fill: p.ink, stroke: p.surface, strokeWidth: 4, fontSize: 11 }));
  }
  marks.push(
    Plot.ruleX(rows, Plot.pointerX({ x: 'x', stroke: p.muted, strokeOpacity: 0.5 })),
    Plot.tip(rows, Plot.pointer({ x: 'x', y: 'y', lineWidth: TIP, channels: { Is: calledBy('y', c.y_label || 'Value'), At: calledBy('x', c.x_label), ...(c.series.length > 1 ? { Group: called('series', '') } : {}) }, format: { x: false, y: false, At: days ? longDay : true, ...(c.series.length > 1 ? { Group: true } : {}), Is: (v: number) => `${figure(v, tipDecimals(c))}${c.suffix}` } })),
  );
  // Where only the foot of the scale is given, such as 0 for what was added up, the top is the highest there is.
  const tallest = Math.max(...rows.flatMap((r) => [r.y, r.hi, r.hi2]).filter((v) => v !== null), ...(c.points ?? []).map((m) => m.y));
  const plot = render({
    width,
    height: 300 + room,
    marginLeft: 52,
    marginBottom: 40 + room,
    style: { color: p.muted, background: 'transparent' },
    x: category ? { type: 'point', label: axisLabel(c.x_label), domain: c.x.map(String), padding: spaced ? 0.3 : 0.1, ...named, ...(every > 1 || days ? { ...(every > 1 ? { ticks } : {}), tickFormat: (x: string) => ('tickFormat' in named ? named.tickFormat(written(x)) : written(x)) } : {}) } : { label: axisLabel(c.x_label) },
    y: { label: axisLabel(c.y_label), domain: c.y_min === undefined ? undefined : [c.y_min, c.y_max ?? tallest], nice: c.y_min === undefined ? series.some((s) => s.lo) : c.y_max === undefined, tickFormat: (v: number) => onAxis(v, c.suffix) },
    marks,
  });
  const legend: LegendEntry[] = series.length > 1 ? series.map((s) => ({ name: s.name, colour: colour[s.name]!, line: s.dashed ? ('dashed' as const) : ('solid' as const) })) : [];
  // A fan names its two bands: the outer at its own shade, the inner as the two shades laid together.
  for (const s of series) {
    if (s.bands && s.lo) legend.push({ name: s.bands[0], colour: colour[s.name]!, opacity: LINE_BAND_OPACITY });
    if (s.bands?.[1] && s.lo2) legend.push({ name: s.bands[1], colour: colour[s.name]!, opacity: LINE_BAND_OPACITY + 0.22 * 0.86 });
  }
  return { plot, legend };
}

function missingness(c: MissingnessChart, p: ChartTheme, width: number): Built {
  const size = Math.min(44, Math.max(24, (width - 230) / c.variables.length));
  const rows = c.patterns.map((_, i) => `Pattern ${i + 1}`);
  const foot = '% missing';
  const cells = c.patterns.flatMap((pt, i) => c.variables.map((v, j) => ({ row: rows[i]!, v, gone: pt.missing[j] ?? false })));
  const counts = c.patterns.map((pt, i) => ({ row: rows[i]!, text: `${pt.n.toLocaleString('en-GB')} (${figure(pt.pct, 1)}%)` }));
  const lean = c.variables.some((v) => v.length > 5);
  const plot = render({
    width: Math.min(width, 60 + size * c.variables.length + 130),
    height: (lean ? 90 : 40) + size * 0.8 * (rows.length + 1),
    marginLeft: 16,
    marginRight: 130,
    marginTop: lean ? 84 : 34,
    style: { color: p.muted, background: 'transparent' },
    x: { axis: 'top', label: null, domain: c.variables, tickRotate: lean ? -40 : 0, tickSize: 0 },
    y: { axis: null, domain: [...rows, foot] },
    marks: [
      Plot.cell(cells, { x: 'v', y: 'row', fill: (d: { gone: boolean }) => (d.gone ? p.ink : p.grid), fillOpacity: (d: { gone: boolean }) => (d.gone ? 0.85 : 0.45), inset: 1.5, rx: 2, title: (d: { v: string; gone: boolean }) => `${d.v}: ${d.gone ? 'missing' : 'present'}` }),
      Plot.text(counts, { y: 'row', text: 'text', frameAnchor: 'right', dx: 10, textAnchor: 'start', fill: p.ink, fontSize: 11 }),
      Plot.text(c.variables.map((v, j) => ({ v, t: `${figure(c.pct[j] ?? 0, 1)}%` })), { x: 'v', y: () => foot, text: 't', fill: p.muted, fontSize: 10.5 }),
      Plot.text([foot], { y: () => foot, text: () => 'missing, of all cases', frameAnchor: 'right', dx: 10, textAnchor: 'start', fill: p.muted, fontSize: 10.5 }),
    ],
  });
  return { plot, legend: [{ name: 'Missing', colour: p.ink, opacity: 0.85 }, { name: 'Present', colour: p.grid }] };
}

function panels(c: PanelsChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const NS = 'http://www.w3.org/2000/svg';
  const tall = 112;
  const axis = 34;
  const head = 20;
  const { ticks, say } = spread(c.x, width);
  const days = asDays(ticks.map(say));
  const out = doc.createElementNS(NS, 'svg') as SVGSVGElement;
  const h = c.panels.length * (tall + head) + axis;
  out.setAttribute('width', String(width));
  out.setAttribute('height', String(h));
  out.setAttribute('viewBox', `0 0 ${width} ${h}`);
  const g = doc.createElementNS(NS, 'g');
  out.append(g);
  c.panels.forEach((pn, k) => {
    const last = k === c.panels.length - 1;
    const rows = pn.series.flatMap((s) => c.x.map((x, i) => ({ x, y: s.values[i] ?? null, series: s.name })));
    const marks: Plot.Markish[] = [Plot.gridY({ stroke: p.grid, strokeOpacity: 1, ticks: 3 })];
    if (pn.ref !== undefined) marks.push(Plot.ruleY([pn.ref], { stroke: p.muted }));
    for (const s of pn.series)
      marks.push(Plot.line(rows.filter((r) => r.series === s.name), { x: 'x', y: 'y', stroke: s.dashed ? p.series[0] : p.mark, strokeWidth: s.dashed ? 1.5 : 1.75, strokeDasharray: s.dashed ? '5 3' : undefined }));
    const plot = render({
      width,
      height: tall + (last ? axis : 0),
      marginLeft: 60,
      marginRight: 16,
      marginTop: 6,
      marginBottom: last ? axis : 6,
      style: { color: p.muted, background: 'transparent' },
      x: { type: 'point', domain: c.x, ticks, tickFormat: (x: string) => days?.get(say(x)) ?? say(x), axis: last ? 'bottom' : null, label: last ? axisLabel(c.x_label ?? '') : null },
      y: { label: null, ticks: 3, nice: true, zero: false },
      marks,
    });
    const y0 = k * (tall + head);
    const label = doc.createElementNS(NS, 'text');
    label.setAttribute('x', '0');
    label.setAttribute('y', String(y0 + 14));
    label.setAttribute('fill', p.ink);
    label.setAttribute('font-size', '12');
    label.setAttribute('font-weight', '600');
    label.textContent = pn.name === pn.y_label || pn.series.length > 1 ? pn.name : `${pn.name} (${pn.y_label.toLowerCase()})`;
    g.append(label);
    plot.setAttribute('y', String(y0 + head));
    g.append(plot);
  });
  const dashed = c.panels.flatMap((pn) => pn.series.filter((s) => s.dashed));
  const legend: LegendEntry[] = dashed.length ? [{ name: dashed[0]!.name, colour: p.series[0]!, line: 'dashed' }] : [];
  return { plot: out, legend };
}

/** Arrows pointing almost the same way share one label at the longest tip, so their names do not pile up. */
export function arrowLabels(arrows: { name: string; x: number; y: number }[]): { name: string; x: number; y: number }[] {
  const sorted = arrows.map((a) => ({ ...a, angle: Math.atan2(a.y, a.x), length: Math.hypot(a.x, a.y) })).sort((a, b) => a.angle - b.angle);
  const groups: (typeof sorted)[] = [];
  for (const a of sorted) {
    const last = groups[groups.length - 1];
    if (last && a.angle - last[last.length - 1]!.angle < 0.15) last.push(a);
    else groups.push([a]);
  }
  return groups.map((g) => {
    const tip = g.reduce((m, a) => (a.length > m.length ? a : m));
    return { name: g.map((a) => a.name).join(', '), x: tip.x, y: tip.y };
  });
}

/** Ticks at each whole number, where that is all there is and they are few, as on a scale of 1 to 5: none at 1.5. */
function wholeTicks(values: number[]): number[] | undefined {
  const [lo, hi] = [Math.min(...values), Math.max(...values)];
  if (!(hi > lo) || hi - lo > 10 || !values.every(Number.isInteger)) return undefined;
  return Array.from({ length: hi - lo + 1 }, (_, i) => lo + i);
}

/** The least room between two values beside each other. */
const leastGap = (values: number[]) => {
  const each = [...new Set(values)].sort((a, b) => a - b);
  return Math.min(...each.slice(1).map((v, i) => v - each[i]!));
};

function scatter(c: ScatterChart, p: ChartTheme, width: number): Built {
  const groups = (c.groups ?? []).slice(0, MAX_SERIES);
  const grouped = groups.length > 0;
  const places = shared(c);
  const onDay = (x: number): number | Date => (c.x_days ? new Date(Math.round(x * 86_400_000)) : x);
  const pts = places
    ? places.map((a) => ({ x: onDay(a.x), at: a.x, aside: a.aside, y: a.y, group: grouped ? (groups[a.g] ?? 'Other') : '', label: undefined, n: a.n }))
    : c.points.map(([x, y, g], i) => ({ x: onDay(x!), at: x!, aside: 0, y: y!, group: grouped ? (groups[g ?? 0] ?? 'Other') : '', label: c.labels?.[i], n: 1 }));
  const dense = pts.length > 400;
  const [across, up] = [c.points.map((d) => d[0]!), pts.map((d) => d.y)];
  const wide = Math.min(width, 640);
  const high = Math.min(420, Math.max(280, wide * 0.66));
  // The biggest dot just clears its neighbours, and the smallest can still be seen.
  const room = (values: number[], pixels: number) => (new Set(values).size > 1 ? (leastGap(values) / (Math.max(...values) - Math.min(...values))) * pixels * 0.46 : 16);
  const abreast = 1 + 2 * Math.max(0, ...pts.map((d) => d.aside)); // how many groups stand side by side in one place
  // Side by side they are dots of one place, and need clear only the places of their own row.
  const rows = abreast > 1 ? [...new Set(pts.map((d) => d.y))].map((y) => pts.filter((d) => d.y === y).map((d) => d.at)).filter((xs) => new Set(xs).size > 1) : [];
  const rowGap = rows.length ? Math.min(...rows.map(leastGap)) / (Math.max(...across) - Math.min(...across)) : 1;
  const biggest = !places ? 0 : abreast > 1 ? Math.max(4, Math.min(8, (rowGap * (wide - 120) * 0.46) / abreast, room(up, high - 90))) : Math.max(4, Math.min(16, room(across, wide - 120), room(up, high - 90)));
  const onePixel = (Math.max(...across) - Math.min(...across)) / (wide - 120);
  const stands = (d: (typeof pts)[number]) => (d.aside ? onDay(d.at + d.aside * 1.7 * biggest * onePixel) : d.x);
  const most = places?.[0]?.n ?? 1;
  const size = (d: { n: number }) => Math.max(abreast > 1 ? 3 : 2, biggest * Math.sqrt(d.n / most));
  const inset = places ? Math.ceil(biggest) : c.named ? 14 : 0; // room for a name over a dot at the edge
  const [wholeX, wholeY] = [c.x_days ? undefined : wholeTicks(across), wholeTicks(up)];
  // The axis has the days and months, and gives the year only where a new one begins.
  const years = new Set(c.x_days ? across.map((x) => isoDay(onDay(x) as Date).slice(0, 4)) : []);
  // Over a few days there would be a mark at noon too.
  const ticksX = c.x_days && Math.max(...across) - Math.min(...across) <= 10 ? 'day' : wholeX;
  const colour = (name: string) => (grouped ? (p.series[groups.indexOf(name)] ?? p.muted) : p.mark);
  const lines = (c.lines ?? []).flatMap((l) => l.points.map(([x, y]) => ({ x: onDay(x), y, name: l.name })));
  const channels: Record<string, string | { value: string; label: string }> = { Across: calledBy('x', c.x_label || 'Across'), Up: calledBy('y', c.y_label || 'Up') };
  if (grouped) channels.Group = 'group';
  if (c.labels) channels.Case = 'label';
  if (places) channels['Points here'] = 'n';
  const plot = render({
    width: wide,
    height: high,
    marginLeft: 56,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_days && years.size === 1 ? `${c.x_label}, ${[...years][0]}`.replace(/^, /, '') : c.x_label), nice: true, inset: Math.max(inset * abreast, wholeX ? 6 : 0), ticks: ticksX, ...(abreast > 1 ? { domain: [onDay(Math.min(...across)), onDay(Math.max(...across))] } : {}), ...(c.x_days ? { type: 'utc' as const } : wholeX ? { tickFormat: 'd' } : {}) },
    y: { label: axisLabel(c.y_label), nice: true, reverse: c.flip_y ?? false, inset, ticks: wholeY, ...(wholeY ? { tickFormat: 'd' } : {}) },
    marks: [
      Plot.gridX({ stroke: p.grid, strokeOpacity: 1, ticks: ticksX }),
      Plot.gridY({ stroke: p.grid, strokeOpacity: 1, ticks: wholeY }),
      Plot.dot(pts, {
        x: stands,
        y: 'y',
        // Already in pixels, not to be put to a scale of Plot's own.
        r: places ? { value: size, scale: null } : dense ? 2.5 : 4,
        fill: (d: (typeof pts)[number]) => colour(d.group),
        fillOpacity: dense && !places ? 0.55 : 0.85,
        stroke: dense && !places ? 'none' : p.surface,
        strokeWidth: 1,
        channels,
        tip: { lineWidth: TIP, format: { x: false, y: false, r: false, Across: c.x_days ? (d: Date) => longDay(isoDay(d)) : true, Up: true } },
      }),
      // Where the points are things with short names, each has its own over it.
      ...(c.named && c.labels ? [Plot.text(pts, { x: 'x', y: 'y', text: 'label', dy: -7, lineAnchor: 'bottom', fill: p.ink, fontSize: 11, stroke: p.surface, strokeWidth: 3, paintOrder: 'stroke' })] : []),
      // A confidence band sits over the cases, light enough to see them through it.
      ...(c.band ? [Plot.areaY(c.band.points.map(([x, lo, hi]) => [onDay(x), lo, hi]), { x: '0', y1: '1', y2: '2', fill: p.series[0], fillOpacity: BAND_OPACITY })] : []),
      // Arrows sit over the cases in ink, each named just beyond its tip on the side it points to.
      ...(c.arrows?.length
        ? [
            Plot.arrow(c.arrows, { x1: 0, y1: 0, x2: 'x', y2: 'y', stroke: p.ink, strokeWidth: 1.5, headLength: 7 }),
            ...[1, -1].flatMap((sx) =>
              [1, -1].map((sy) =>
                Plot.text(
                  arrowLabels(c.arrows!).filter((a) => (a.x >= 0 ? 1 : -1) === sx && (a.y >= 0 ? 1 : -1) === sy),
                  { x: 'x', y: 'y', text: 'name', dx: 5 * sx, dy: -7 * sy * (c.flip_y ? -1 : 1), textAnchor: sx > 0 ? 'start' : 'end', fill: p.ink, fontSize: 11, fontWeight: 600, stroke: p.surface, strokeWidth: 3, paintOrder: 'stroke' },
                ),
              ),
            ),
          ]
        : []),
      // The first line is the estimate and is solid; any others are limits.
      Plot.line(lines.filter((l) => l.name === c.lines?.[0]?.name), { x: 'x', y: 'y', stroke: p.ink, strokeWidth: 1.5 }),
      Plot.line(lines.filter((l) => l.name !== c.lines?.[0]?.name), { x: 'x', y: 'y', z: 'name', stroke: p.ink, strokeWidth: 1.25, strokeDasharray: '4 4' }),
    ],
  });
  const legend = [
    ...groups.map((g) => ({ name: g, colour: colour(g) })),
    ...(places && most > 1 ? [{ name: 'A larger dot is more points', colour: grouped ? p.muted : p.mark }] : []),
    ...(c.lines ?? []).map((l, i) => ({ name: l.name, colour: p.ink, line: i === 0 ? ('solid' as const) : ('dashed' as const) })),
    ...(c.band ? [{ name: c.band.name, colour: p.series[0]!, opacity: BAND_OPACITY }] : []),
  ];
  return { plot, legend };
}

function segments(c: SegmentsChart, p: ChartTheme, width: number): Built {
  const paths = c.segments.flatMap((seg, i) => seg.map(([x, y]) => ({ x, y, i })));
  const ticks = c.leaves.map((_, i) => c.leaf_start + i * c.leaf_step);
  const span = c.leaf_start * 2 + (c.leaves.length - 1) * c.leaf_step;
  const leafAt = new Map(ticks.map((t, i) => [t, c.leaves[i]!]));
  const marks: Plot.Markish[] = [
    Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
    Plot.line(paths, { x: 'x', y: 'y', z: 'i', stroke: p.mark, strokeWidth: 1.5 }),
  ];
  if (c.cut != null) marks.push(Plot.ruleY([c.cut], { stroke: p.series[1], strokeWidth: 1.5, strokeDasharray: '5 4' }));
  const plot = render({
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

function forest(c: ForestChart, p: ChartTheme, width: number): Built {
  const rows = c.rows.map((r, i) => ({ ...r, key: `${i}`, name: r.label }));
  const weights = rows.map((r) => r.weight ?? 0);
  const top = Math.max(...weights, 0);
  const plain = rows.filter((r) => !r.summary);
  const pooled = rows.filter((r) => r.summary);
  const fmt = (v: number) => figure(v, 2);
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
      tip: { lineWidth: TIP, format: { y: false, x: false, r: false, Estimate: fmt, From: fmt, To: fmt } },
    }),
    Plot.dot(pooled, { y: 'key', x: 'est', symbol: 'diamond2', r: 7, fill: p.series[0], channels: { Row: 'name', ...tipChannels }, tip: { lineWidth: TIP, format: { y: false, x: false, Estimate: fmt, From: fmt, To: fmt } } }),
  ];
  // Each study's share of the pooled result, written at the right as a forest plot's weight column.
  const sum = weights.reduce((a, b) => a + b, 0);
  if (sum > 0) {
    marks.push(
      Plot.text(plain, { y: 'key', text: (d: (typeof rows)[number]) => `${figure((100 * (d.weight ?? 0)) / sum, 1)}%`, frameAnchor: 'right', dx: 52, textAnchor: 'end', fill: p.muted, fontSize: 10.5 }),
      Plot.text(['Weight'], { frameAnchor: 'top-right', dx: 52, dy: -14, textAnchor: 'end', fill: p.muted, fontSize: 10.5, fontWeight: 600 }),
    );
  }
  const label = new Map(rows.map((r) => [r.key, r.label]));
  const left = beside(rows.map((r) => r.label), rows.length > 24 ? 1 : 2);
  const plot = render({
    width,
    height: Math.max(140, rows.length * (rows.length > 24 ? 16 : 26) + 56),
    marginLeft: left.margin,
    marginRight: sum > 0 ? 64 : undefined,
    marginTop: sum > 0 ? 28 : undefined,
    style: { color: p.muted, background: 'transparent' },
    x: { type: c.log ? 'log' : 'linear', label: axisLabel(c.x_label), nice: !c.log, // A format given as a word would have the axis leave out 0.5 and 5, though logTicks chose no more than can be read.
      tickFormat: c.log ? (v: number) => String(v) : undefined, ticks },
    y: { domain: rows.map((r) => r.key), tickFormat: (k: string) => left.label(label.get(k) ?? ''), label: null, tickSize: 0, padding: 0.4 },
    marks,
  });
  return { plot, legend: pooled.length > 0 ? [{ name: pooled[0]!.label, colour: p.series[0]! }] : [] };
}

/** Where each answer's segment of an item's bar starts and ends, centred on the middle answer. */
export function divergingSegments(c: DivergingChart) {
  const k = c.categories.length;
  const below = c.neutral ?? k / 2;
  return c.items.flatMap((item, row) => {
    const v = c.categories.map((_, i) => item.values[i] ?? 0);
    let at = -(v.slice(0, below).reduce((a, b) => a + b, 0) + (c.neutral === null ? 0 : v[c.neutral]! / 2));
    return v.map((share, i) => {
      const seg = { row, item: item.name, answer: c.categories[i]!, index: i, share, x1: at, x2: at + share };
      at += share;
      return seg;
    });
  });
}

function diverging(c: DivergingChart, p: ChartTheme, width: number): Built {
  const k = c.categories.length;
  const segs = divergingSegments(c);
  const colour = Plot.scale({ color: { type: 'diverging', domain: [0, k - 1], pivot: (k - 1) / 2, range: [p.diverge[0], p.diverge[1], p.diverge[2]], interpolate: 'rgb' } });
  const fill = c.categories.map((_, i) => String(colour.apply(i)));
  const reach = Math.max(10, ...segs.map((s) => Math.max(-s.x1, s.x2)));
  const fmt = (v: number) => `${figure(v, c.decimals)}%`;
  const left = beside(c.items.map((i) => i.name));
  const keys = c.items.map((_, i) => String(i));
  const names = new Map(c.items.map((item, i) => [String(i), item.name]));
  const rows = segs.map((s) => ({ ...s, key: String(s.row), mid: (s.x1 + s.x2) / 2 }));
  const plot = render({
    width,
    height: Math.max(120, c.items.length * 34 + 56),
    marginLeft: left.margin,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_label), domain: [-reach, reach], nice: true, tickFormat: (v: number) => `${Math.abs(v)}%` },
    y: { domain: keys, tickFormat: (key: string) => left.label(names.get(key) ?? ''), label: null, tickSize: 0, padding: 0.25 },
    marks: [
      Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }),
      Plot.barX(rows, {
        y: 'key',
        x1: 'x1',
        x2: 'x2',
        fill: (d: (typeof rows)[number]) => fill[d.index],
        insetLeft: 1,
        insetRight: 1,
        channels: { Item: called('item', ''), Answer: called('answer', ''), Share: 'share' },
        tip: { lineWidth: TIP, format: { y: false, x1: false, x2: false, fill: false, Item: true, Answer: true, Share: fmt } },
      }),
      Plot.text(
        rows.filter((r) => r.share >= 7 && r.index !== c.neutral),
        { y: 'key', x: 'mid', text: (d: (typeof rows)[number]) => figure(d.share, 0), fill: (d: (typeof rows)[number]) => clearerOn(fill[d.index] ?? '', p), fontSize: 11 },
      ),
      // The middle answer's figure sits just right of the centre line, clear of it.
      Plot.text(
        rows.filter((r) => r.share >= 7 && r.index === c.neutral),
        { y: 'key', x: 0, dx: 6, textAnchor: 'start', text: (d: (typeof rows)[number]) => figure(d.share, 0), fill: p.ink, fontSize: 11 },
      ),
      Plot.ruleX([0], { stroke: p.ink, strokeWidth: 1.5 }),
    ],
  });
  return { plot, legend: c.categories.map((name, i) => ({ name, colour: fill[i]! })) };
}

/** A small, fixed spread for the points, so the same chart draws the same every time. */
const jitter = (i: number) => (((i * 2654435761) >>> 0) % 1000) / 1000;

function rain(c: RainChart, p: ChartTheme, width: number): Built {
  const g = c.groups;
  const top = Math.max(1e-12, ...g.flatMap((x) => x.density.map((d) => d[1])));
  // Each group sits on a band one unit tall: the cloud above its line, the box on it, the points below.
  const cloud = g.flatMap((x, i) => x.density.map(([v, d]) => ({ v, y1: i, y2: i - 0.55 * (d / top), name: x.name })));
  const rainDrops = g.flatMap((x, i) => x.points.map((v, k) => ({ v, y: i + 0.14 + 0.26 * jitter(k + 1), name: x.name })));
  const names = new Map(g.map((x, i) => [i, x.name]));
  const left = beside(g.map((x) => x.name), 3);
  const plot = render({
    width,
    height: Math.max(160, g.length * 120 + 50),
    marginLeft: g.length > 1 ? left.margin : 16,
    marginRight: 28,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_label), nice: true },
    y: { domain: [g.length - 0.5, -0.65], label: g.length > 1 ? axisLabel(c.y_label) : null, ticks: g.length > 1 ? g.map((_, i) => i) : [], tickFormat: (i: number) => left.label(names.get(i) ?? ''), tickSize: 0 },
    marks: [
      Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }),
      ...g.map((x) => Plot.areaY(cloud.filter((d) => d.name === x.name), { x: 'v', y1: 'y1', y2: 'y2', fill: p.mark, fillOpacity: 0.3, stroke: p.mark, strokeWidth: 1.5, curve: 'basis' })),
      Plot.ruleY(g.map((x, i) => ({ ...x, y: i + 0.06 })), { y: 'y', x1: 'lo', x2: 'hi', stroke: p.ink, strokeWidth: 1.25 }),
      Plot.rect(g.map((x, i) => ({ ...x, y1: i + 0.01, y2: i + 0.11 })), {
        x1: 'q1',
        x2: 'q3',
        y1: 'y1',
        y2: 'y2',
        fill: p.surface,
        stroke: p.ink,
        strokeWidth: 1.5,
        channels: { Group: 'name', N: 'n', Median: 'median', Mean: 'mean', Q1: 'q1', Q3: 'q3' },
        tip: { lineWidth: TIP, format: { x1: false, x2: false, y1: false, y2: false } },
      }),
      Plot.ruleX(g.map((x, i) => ({ ...x, y1: i + 0.01, y2: i + 0.11 })), { x: 'median', y1: 'y1', y2: 'y2', stroke: p.ink, strokeWidth: 2.5 }),
      Plot.dot(rainDrops, { x: 'v', y: 'y', r: 1.8, fill: p.mark, fillOpacity: 0.55 }),
    ],
  });
  return { plot, legend: [] };
}

function dots(c: DotChart, p: ChartTheme, width: number): Built {
  const rows = c.rows.map((r, i) => ({ ...r, key: String(i) }));
  const held = rows.filter((r): r is (typeof rows)[number] & { lo: number; hi: number } => typeof r.lo === 'number' && typeof r.hi === 'number');
  const names = new Map(rows.map((r) => [r.key, r.label]));
  const left = beside(rows.map((r) => r.label));
  const fmt = (v: number) => figure(v, c.decimals);
  // A band with an open end runs to the edge of the chart, so the chart's own ends are settled first.
  const far = reachOf([...rows.map((r) => r.est), ...(c.ref ? [c.ref.value] : [])], held.map((r) => [r.lo, r.hi] as const));
  const drawn = drawnTo(held, far, fmt);
  const reach = c.band ? [...rows.map((r) => r.est), ...drawn.shown.flatMap((r) => [r.from, r.to]), ...[c.band.lo, c.band.hi, c.ref?.value].filter((v) => v != null)] : [];
  const room = (Math.max(...reach) - Math.min(...reach)) * 0.08 || 1;
  const ends: [number, number] | undefined = c.band && [Math.min(...reach) - room, Math.max(...reach) + room];
  const plot = render({
    width,
    height: Math.max(120, rows.length * 30 + 56),
    marginLeft: left.margin,
    style: { color: p.muted, background: 'transparent' },
    x: { label: axisLabel(c.x_label), ...(ends ? { domain: ends } : { nice: true, inset: c.ref ? 12 : 0 }) }, // a line at the very end would pass for the axis
    y: { domain: rows.map((r) => r.key), tickFormat: (k: string) => left.label(names.get(k) ?? ''), label: null, tickSize: 0, padding: 0.4 },
    marks: [
      Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }),
      ...(c.band && ends
        ? [
            Plot.rectX([c.band], { x1: (b: { lo: number | null }) => b.lo ?? ends[0], x2: (b: { hi: number | null }) => b.hi ?? ends[1], fill: p.series[0], fillOpacity: BAND_OPACITY }),
            Plot.ruleX([c.band.lo, c.band.hi].filter((v) => v !== null), { stroke: p.series[0], strokeWidth: 1.5 }),
          ]
        : []),
      c.ref ? Plot.ruleX([c.ref.value], { stroke: p.muted, strokeWidth: 1.5, strokeDasharray: '4 4' }) : null,
      Plot.ruleY(drawn.shown, { y: 'key', x1: 'from', x2: 'to', stroke: p.ink, strokeWidth: 2 }),
      Plot.text(drawn.low, { y: 'key', x: 'from', text: (d) => `← ${d.says}`, textAnchor: 'start', dy: -8, fill: p.ink, fontSize: 10 }),
      Plot.text(drawn.high, { y: 'key', x: 'to', text: (d) => `${d.says} →`, textAnchor: 'end', dy: -8, fill: p.ink, fontSize: 10 }),
      Plot.dot(rows, {
        y: 'key',
        x: 'est',
        r: 5,
        fill: p.mark,
        stroke: p.surface,
        strokeWidth: 2,
        channels: { Variable: 'label', Estimate: 'est', ...(held.length ? { From: 'lo', To: 'hi' } : {}), N: 'n' },
        tip: { lineWidth: TIP, format: { y: false, x: false, Estimate: fmt, From: fmt, To: fmt } },
      }),
      rows.some((r) => r.letters) ? Plot.text(rows, { y: 'key', x: 'est', text: (r) => r.letters ?? '', dy: -11, fill: p.muted, fontSize: 11, fontWeight: 600 }) : null,
    ],
  });
  const legend: LegendEntry[] = held.length ? [{ name: `${c.level ?? 95}% ${c.credible ? 'credible' : 'confidence'} interval${far ? `, ${CUT_SHORT}` : ''}`, colour: p.ink, line: 'solid' }] : [];
  if (c.band) legend.push({ name: c.band.label, colour: p.series[0]!, opacity: BAND_OPACITY });
  if (c.ref) legend.push({ name: c.ref.label, colour: p.muted, line: 'dashed' });
  return { plot, legend };
}

/**
 * Where an estimation plot puts things. Both panels share one scale in the
 * measure's units: the difference's own axis is that scale moved so its zero
 * is level with the second group's mean, which is how the difference reads
 * as a distance from it. Groups sit at 0 and 1, the difference at 2.4.
 */
export function estimationLayout(c: EstimationChart) {
  const [a, b] = c.groups;
  const base = b?.mean ?? 0;
  const d = c.difference;
  const at = { diff: 2.4 };
  const lows = c.groups.flatMap((g) => [...g.points, g.lo ?? g.mean]).concat(base + d.lo, base);
  const highs = c.groups.flatMap((g) => [...g.points, g.hi ?? g.mean]).concat(base + d.hi, base);
  const span: [number, number] = [Math.min(...lows), Math.max(...highs)];
  // Ticks for the difference's axis: round differences, placed at base + difference.
  const step = niceStep((span[1] - span[0]) / 5);
  const ticks: number[] = [];
  for (let t = Math.ceil((span[0] - base) / step) * step; t <= span[1] - base + 1e-9; t += step) ticks.push(Number(t.toPrecision(12)));
  return { base, first: a?.mean ?? 0, at, span, ticks, step };
}

function niceStep(raw: number) {
  if (!(raw > 0) || !Number.isFinite(raw)) return 1;
  const p = 10 ** Math.floor(Math.log10(raw));
  const f = raw / p;
  return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p;
}

function estimation(c: EstimationChart, p: ChartTheme, width: number): Built {
  const L = estimationLayout(c);
  const groups = c.groups.slice(0, 2);
  const d = c.difference;
  const fmt = (v: number) => figure(v, c.decimals);
  const stepDecimals = Math.max(0, -Math.floor(Math.log10(L.step) + 1e-9));
  const drops = groups.flatMap((g, i) => g.points.map((v, k) => ({ x: i - 0.12 + 0.24 * jitter(k + 1), v, name: g.name })));
  const means = groups.map((g, i) => ({ x: i + 0.3, mean: g.mean, lo: g.lo ?? g.mean, hi: g.hi ?? g.mean, name: g.name, n: g.n ?? undefined }));
  const diff = [{ x: L.at.diff, y: L.base + d.est, y1: L.base + d.lo, y2: L.base + d.hi, est: d.est, lo: d.lo, hi: d.hi, label: d.label }];
  const names = new Map<number, string>([[0, groups[0]?.name ?? ''], [1, groups[1]?.name ?? ''], [L.at.diff, 'Difference']]);
  const { room, ...named } = under([...names.values()], (Math.min(width, 560) - 116) / (L.at.diff + 1));
  const plot = render({
    width: Math.min(width, 560),
    height: 340 + room,
    marginLeft: 56,
    marginRight: 60,
    marginBottom: 40 + room,
    style: { color: p.muted, background: 'transparent' },
    x: { domain: [-0.5, L.at.diff + 0.5], ticks: [0, 1, L.at.diff], tickFormat: (x: number) => named.tickFormat(names.get(x) ?? ''), tickRotate: named.tickRotate, tickSize: 0, label: null },
    y: { domain: L.span, nice: true },
    marks: [
      Plot.gridY({ stroke: p.grid, strokeOpacity: 1 }),
      // Level lines: the second group's mean is zero on the difference's axis, the first's is the difference.
      Plot.ruleY([L.base], { x1: 1.3, x2: L.at.diff + 0.35, stroke: p.muted, strokeDasharray: '3,3' }),
      Plot.ruleY([L.first], { x1: 0.3, x2: L.at.diff + 0.35, stroke: p.muted, strokeDasharray: '3,3' }),
      Plot.ruleX([1.85], { stroke: p.grid }),
      Plot.dot(drops, { x: 'x', y: 'v', r: 2.2, fill: p.mark, fillOpacity: 0.45 }),
      Plot.ruleX(means, { x: 'x', y1: 'lo', y2: 'hi', stroke: p.ink, strokeWidth: 2 }),
      Plot.dot(means, {
        x: 'x',
        y: 'mean',
        r: 5,
        fill: p.mark,
        stroke: p.surface,
        strokeWidth: 2,
        channels: { Group: 'name', N: 'n', Mean: 'mean', From: 'lo', To: 'hi' },
        tip: { lineWidth: TIP, format: { x: false, y: false, Mean: fmt, From: fmt, To: fmt } },
      }),
      Plot.ruleX(diff, { x: 'x', y1: 'y1', y2: 'y2', stroke: p.ink, strokeWidth: 2 }),
      Plot.dot(diff, {
        x: 'x',
        y: 'y',
        r: 6,
        fill: p.series[0],
        stroke: p.surface,
        strokeWidth: 2,
        channels: { Difference: 'label', Estimate: 'est', From: 'lo', To: 'hi' },
        tip: { lineWidth: TIP, format: { x: false, y: false, Estimate: fmt, From: fmt, To: fmt } },
      }),
      Plot.axisY({ anchor: 'left', label: axisLabel(c.y_label) }),
      Plot.axisY(L.ticks.map((t) => L.base + t), { anchor: 'right', tickFormat: (v: number) => figure(v - L.base, stepDecimals), label: 'Difference', labelAnchor: 'top' }),
    ],
  });
  return { plot, legend: [{ name: '95% confidence interval', colour: p.ink, line: 'solid' }] };
}

/** Which way each case moved from the first measure to the second. */
export const slopeWay = ([a, b]: [number, number]): 'up' | 'down' | 'same' => (b > a ? 'up' : b < a ? 'down' : 'same');

function slope(c: SlopeChart, p: ChartTheme, width: number): Built {
  const [first, second] = c.labels;
  // A question's name is too long for a legend, and is under the chart.
  const last = second.length > 24 ? 'the second' : second;
  const names = { up: `Higher on ${last}`, down: `Lower on ${last}`, same: 'The same' } as const;
  const colour = { up: p.series[0]!, down: p.series[1]!, same: p.muted };
  // On a rating many cases go the same way between the same two answers: one line for them all, as wide as they are many.
  const axis = pointsAxis(c.pairs.flat(), c.words);
  const together = new Map<string, { pair: [number, number]; n: number }>();
  for (const pair of c.pairs) {
    const key = pair.join(' ');
    together.set(key, { pair, n: (together.get(key)?.n ?? 0) + 1 });
  }
  const merged = axis.y.ticks !== undefined && together.size < c.pairs.length;
  const most = Math.max(...[...together.values()].map((t) => t.n));
  const ways = merged ? [...together.values()].sort((a, b) => b.n - a.n) : c.pairs.map((pair) => ({ pair, n: 1 }));
  const lines = ways.flatMap(({ pair, n }, i) => {
    const way = slopeWay(pair);
    const of = { id: i, way, n, thick: merged ? Math.max(1, (n / most) * 9) : 1 };
    return [
      { x: 0, v: pair[0], ...of },
      { x: 1, v: pair[1], ...of },
    ];
  });
  const fmt = (v: number) => figure(v, c.decimals);
  const centre = c.centre === 'median' ? 'Median' : 'Mean';
  const means = c.means.slice(0, 2).map((m, i) => ({ x: i === 0 ? -0.12 : 1.12, mean: m.mean, lo: m.lo ?? m.mean, hi: m.hi ?? m.mean, name: c.labels[i] }));
  const left = Math.max(56, axis.margin);
  const wide = Math.min(width, 384 + left);
  // The labels are centred under the two measures, so the right-hand edge is nearer than the other label.
  const { room, ...named } = under([first, second], ((wide - left - 24) / 1.6) * 0.6 + 48);
  const plot = render({
    width: wide,
    height: 340 + room,
    marginLeft: left,
    marginRight: 24,
    marginBottom: 40 + room,
    style: { color: p.muted, background: 'transparent' },
    x: { domain: [-0.3, 1.3], ticks: [0, 1], tickFormat: (x: number) => named.tickFormat(x === 0 ? first : second), tickRotate: named.tickRotate, tickSize: 0, label: null },
    y: { nice: axis.y.ticks === undefined, label: axisLabel(c.y_label), ...axis.y },
    marks: [
      Plot.gridY({ stroke: p.grid, strokeOpacity: 1, ticks: axis.y.ticks }),
      Plot.line(lines, { x: 'x', y: 'v', z: 'id', stroke: (d: (typeof lines)[number]) => colour[d.way], strokeOpacity: merged ? 0.55 : 0.4, strokeWidth: 'thick' }),
      Plot.line(means, { x: 'x', y: 'mean', stroke: p.ink, strokeWidth: 2.5 }),
      Plot.ruleX(means, { x: 'x', y1: 'lo', y2: 'hi', stroke: p.ink, strokeWidth: 2 }),
      Plot.dot(means, {
        x: 'x',
        y: 'mean',
        r: 5,
        fill: p.mark,
        stroke: p.surface,
        strokeWidth: 2,
        channels: { Measure: 'name', [centre]: 'mean', From: 'lo', To: 'hi' },
        tip: { lineWidth: TIP, format: { x: false, y: false, [centre]: fmt, From: fmt, To: fmt } },
      }),
    ],
  });
  const legend: LegendEntry[] = (['up', 'down', 'same'] as const).filter((w) => c.counts[w] > 0).map((w) => ({ name: `${names[w]} (${c.counts[w].toLocaleString('en-GB')})`, colour: colour[w], line: 'solid' }));
  if (merged) legend.push({ name: 'A wider line is more cases', colour: p.grid, line: 'solid' });
  return { plot, legend: [...legend, { name: `${centre}, with its 95% confidence interval`, colour: p.ink, line: 'solid' }] };
}

/** Where a path diagram's boxes sit, in a picture `w` wide and `h` high: X bottom left, M top centre, Y bottom right. */
export function pathLayout(w: number, h: number) {
  const bw = Math.min(170, w * 0.28);
  const bh = 44;
  return {
    box: { w: bw, h: bh },
    x: { cx: 12 + bw / 2, cy: h - 30 - bh / 2 },
    m: { cx: w / 2, cy: 16 + bh / 2 },
    y: { cx: w - 12 - bw / 2, cy: h - 30 - bh / 2 },
  };
}

// Each diagram names its own arrowhead, so two on one page never share an id.
let arrows = 0;

function paths(c: PathsChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const NS = 'http://www.w3.org/2000/svg';
  const w = Math.min(width, 620);
  const h = 250;
  const L = pathLayout(w, h);
  const el = (tag: string, attrs: Record<string, string | number>, text?: string) => {
    const e = doc.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const out = el('svg', { width: w, height: h, viewBox: `0 0 ${w} ${h}` }) as SVGSVGElement;
  const defs = el('defs', {});
  const arrowId = `tally-arrow-${++arrows}`;
  const marker = el('marker', { id: arrowId, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 8, markerHeight: 8, orient: 'auto-start-reverse' });
  marker.append(el('path', { d: 'M 0 0 L 10 5 L 0 10 z', fill: p.ink }));
  defs.append(marker);
  out.append(defs);
  const g = el('g', {});
  out.append(g);
  // Pence say nothing beside thousands: 23,854, not 23,854.297. A very small figure is not nought.
  const fmt = (v: number) => (v !== 0 && Math.abs(v) < 10 ** -c.decimals ? v.toPrecision(2) : figure(v, Math.abs(v) >= 1000 ? 0 : c.decimals));
  const star = (pv: number) => (pv < 0.001 ? 'p < .001' : `p = ${figure(pv, 3).replace(/^0/, '')}`);
  // Where a line from one box's centre towards another leaves the box's edge.
  const edge = (from: { cx: number; cy: number }, to: { cx: number; cy: number }) => {
    const dx = to.cx - from.cx;
    const dy = to.cy - from.cy;
    const k = Math.min(dx === 0 ? Infinity : L.box.w / 2 / Math.abs(dx), dy === 0 ? Infinity : L.box.h / 2 / Math.abs(dy));
    return { x: from.cx + dx * k, y: from.cy + dy * k };
  };
  for (const path of c.paths) {
    const a = L[path.from];
    const b = L[path.to];
    const s0 = edge(a, b);
    const s1 = edge(b, a);
    const clear = path.lo > 0 || path.hi < 0;
    g.append(el('line', { x1: s0.x, y1: s0.y, x2: s1.x, y2: s1.y, stroke: p.ink, 'stroke-width': clear ? 2 : 1.25, 'stroke-dasharray': clear ? '' : '5 4', 'marker-end': `url(#${arrowId})` }));
    const mx = (s0.x + s1.x) / 2;
    const my = (s0.y + s1.y) / 2;
    const above = path.from === 'x' && path.to === 'y';
    const side = path.from === 'x' ? -1 : 1;
    const tx = above ? mx : mx + side * 20;
    const ty = above ? my - 24 : my - 6;
    const anchor = above ? 'middle' : side < 0 ? 'end' : 'start';
    g.append(el('text', { x: tx, y: ty, 'text-anchor': anchor, fill: p.ink, 'font-size': 12, 'font-weight': 600 }, `${path.name} = ${fmt(path.b)}`));
    g.append(el('text', { x: tx, y: ty + 14, 'text-anchor': anchor, fill: p.muted, 'font-size': 11 }, `${star(path.p)}`));
  }
  for (const key of ['x', 'm', 'y'] as const) {
    const n = L[key];
    g.append(el('rect', { x: n.cx - L.box.w / 2, y: n.cy - L.box.h / 2, width: L.box.w, height: L.box.h, rx: 6, fill: p.surface, stroke: p.ink, 'stroke-width': 1.5 }));
    const lines = onLines(c.nodes[key], Math.floor((L.box.w - 10) / 6.6), 3).split('\n');
    const size = lines.length > 2 ? 11.5 : 12.5;
    lines.forEach((line, i) => g.append(el('text', { x: n.cx, y: n.cy + 4 + (i - (lines.length - 1) / 2) * (size + 1.5), 'text-anchor': 'middle', fill: p.ink, 'font-size': size }, line)));
  }
  g.append(el('text', { x: w / 2, y: h - 8, 'text-anchor': 'middle', fill: p.muted, 'font-size': 11 }, `Indirect effect a × b = ${fmt(c.indirect.b)} (95% CI ${fmt(c.indirect.lo)} to ${fmt(c.indirect.hi)}); total effect c = ${fmt(c.total.b)}`));
  return { plot: out, legend: [{ name: 'Interval clear of zero', colour: p.ink, line: 'solid' }, { name: 'Interval includes zero', colour: p.ink, line: 'dashed' }] };
}

/** What a branch of a tree is told by, on two lines where one is too short: the question, then its answer, which tells the branch from the one beside it. */
export function branch(rule: string, most: number): string[] {
  if (rule.length <= most) return [rule];
  const at = Math.max(...[' = ', ' ≠ ', ' ≤ ', ' > '].map((s) => rule.lastIndexOf(s)));
  return at < 0 ? [middleOut(rule, most)] : [middleOut(rule.slice(0, at), most), middleOut(rule.slice(at + 1), most)];
}

/** A name on at most two lines of about this many letters, cut short with an ellipsis if it needs more. */
export function twoLines(name: string, most: number): string[] {
  const lines = [''];
  for (const word of name.split(' ')) {
    const last = lines[lines.length - 1]!;
    if (last && last.length + 1 + word.length > most && lines.length < 2) lines.push(word);
    else lines[lines.length - 1] = last ? `${last} ${word}` : word;
  }
  return lines.map((l) => (l.length > most ? `${l.slice(0, most - 1).trimEnd()}…` : l));
}

/** Where a factor diagram's parts go: items down the right, each factor level with the middle of its items, its links curving out to the left. */
export function factorLayout(c: FactorsChart, width: number) {
  const row = 32;
  const oval = { w: 132, h: 44 };
  const w = Math.min(width, 720);
  // More curves than these cross too much to read; the figures stay in the table.
  const curves = c.factors.length <= 6 ? c.links : [];
  const span = Math.max(0, ...curves.map((l) => Math.abs(l.a - l.b)));
  const box = { w: Math.min(230, Math.max(70, 18 + Math.max(...c.items.map((n) => n.length)) * 6.6), w * 0.38), h: 24 };
  const need = c.factors.length * (oval.h + 16);
  const h = Math.max(c.items.length * row, need) + 16;
  const gap = (h - 16) / c.items.length;
  const items = c.items.map((_, i) => ({ x: w - box.w - 2, y: 8 + gap * (i + 0.5) }));
  // Level with its items, but never on top of the factor above, nor past the bottom.
  const middle = c.factors.map((f) => f.loads.reduce((sum, l) => sum + (items[l.item]?.y ?? 0), 0) / Math.max(1, f.loads.length));
  const order = middle.map((_, i) => i).sort((a, b) => middle[a]! - middle[b]!);
  const step = oval.h + 16;
  const y = [...middle];
  order.forEach((f, i) => (y[f] = Math.max(y[f]!, i === 0 ? 8 + oval.h / 2 : y[order[i - 1]!]! + step)));
  order.toReversed().forEach((f, i, all) => (y[f] = Math.min(y[f]!, i === 0 ? h - 8 - oval.h / 2 : y[all[i - 1]!]! - step)));
  const out = curves.length ? 34 + 30 * span : 4;
  return { w, h, box, oval, items, curves, factors: y.map((cy) => ({ cx: out + oval.w / 2, cy })) };
}

function factors(c: FactorsChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const el = (tag: string, attrs: Record<string, string | number>, text?: string) => {
    const e = doc.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const L = factorLayout(c, width);
  const out = el('svg', { width: L.w, height: L.h, viewBox: `0 0 ${L.w} ${L.h}` }) as SVGSVGElement;
  const lines = el('g', { fill: 'none', stroke: p.ink });
  const words = el('g', { 'font-size': 12, 'font-weight': 600, fill: p.ink, stroke: p.surface, 'stroke-width': 8, 'stroke-linejoin': 'round', 'paint-order': 'stroke', 'text-anchor': 'middle' });
  const shapes = el('g', {});
  out.append(lines, words, shapes);
  const dash = (v: number) => (v < 0 ? '5 4' : '');
  for (const l of L.curves) {
    const a = L.factors[l.a]!;
    const b = L.factors[l.b]!;
    const x = a.cx - L.oval.w / 2;
    const bow = x - 30 * Math.abs(l.a - l.b) * (4 / 3);
    lines.append(el('path', { d: `M ${x} ${a.cy} C ${bow} ${a.cy} ${bow} ${b.cy} ${x} ${b.cy}`, 'stroke-width': 1 + 2.5 * Math.min(1, Math.abs(l.r)), 'stroke-dasharray': dash(l.r) }));
    words.append(el('text', { x: x - 30 * Math.abs(l.a - l.b), y: (a.cy + b.cy) / 2 + 4 }, figure(l.r, c.decimals)));
  }
  c.factors.forEach((f, i) => {
    const from = L.factors[i]!;
    for (const l of f.loads) {
      const to = L.items[l.item]!;
      const x1 = from.cx + L.oval.w / 2;
      lines.append(el('line', { x1, y1: from.cy, x2: to.x, y2: to.y, 'stroke-width': 1 + 2.5 * Math.min(1, Math.abs(l.std)), 'stroke-dasharray': dash(l.std) }));
      // Nearer the item than the factor, where the lines have spread apart.
      words.append(el('text', { x: x1 + (to.x - x1) * 0.68, y: from.cy + (to.y - from.cy) * 0.68 + 4 }, figure(l.std, c.decimals)));
    }
  });
  c.factors.forEach((f, i) => {
    const { cx, cy } = L.factors[i]!;
    shapes.append(el('ellipse', { cx, cy, rx: L.oval.w / 2, ry: L.oval.h / 2, fill: p.surface, stroke: p.mark, 'stroke-width': 2 }));
    const said = twoLines(f.name, 17);
    said.forEach((t, k) => shapes.append(el('text', { x: cx, y: cy + 4 + (k - (said.length - 1) / 2) * 14, 'text-anchor': 'middle', fill: p.ink, 'font-size': 12, 'font-weight': 600 }, t)));
  });
  const fits = Math.floor((L.box.w - 12) / 6.4);
  c.items.forEach((n, i) => {
    const { x, y } = L.items[i]!;
    shapes.append(el('rect', { x, y: y - L.box.h / 2, width: L.box.w, height: L.box.h, rx: 4, fill: p.surface, stroke: p.muted, 'stroke-width': 1.25 }));
    shapes.append(el('text', { x: x + 8, y: y + 4, fill: p.ink, 'font-size': 12 }, n.length > fits ? `${n.slice(0, fits - 1).trimEnd()}…` : n));
  });
  const values = [...c.factors.flatMap((f) => f.loads.map((l) => l.std)), ...L.curves.map((l) => l.r)];
  return { plot: out, legend: values.some((v) => v < 0) ? [{ name: 'Goes with', colour: p.ink, line: 'solid' }, { name: 'Goes against', colour: p.ink, line: 'dashed' }] : [] };
}

function flow(c: FlowChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const el = (tag: string, attrs: Record<string, string | number>, text?: string) => {
    const e = doc.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const L = flowLayout(c, width);
  const out = el('svg', { width: L.w, height: L.h, viewBox: `0 0 ${L.w} ${L.h}` }) as SVGSVGElement;
  const head = `tally-arrow-${++arrows}`;
  const defs = el('defs', {});
  const marker = el('marker', { id: head, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, markerUnits: 'userSpaceOnUse', orient: 'auto' });
  marker.append(el('path', { d: 'M 0 0 L 10 5 L 0 10 z', fill: p.ink }));
  defs.append(marker);
  const links = el('g', { fill: 'none', stroke: p.muted });
  const lines = el('g', { fill: 'none', stroke: p.ink });
  const words = el('g', { 'font-size': 12, 'font-weight': 600, fill: p.ink, stroke: p.surface, 'stroke-width': 6, 'stroke-linejoin': 'round', 'paint-order': 'stroke', 'text-anchor': 'middle' });
  const shapes = el('g', { 'text-anchor': 'middle' });
  out.append(defs, links, lines, words, shapes);
  const unclear = (pv: number | null) => pv !== null && pv >= 0.05;
  const line = (size: number, pv: number | null) => ({ 'stroke-width': 1 + 2.5 * Math.min(1, Math.abs(size)), 'stroke-dasharray': unclear(pv) ? '5 4' : '' });
  for (const curve of L.curves) {
    const l = c.links[curve.link]!;
    const bow = curve.x + curve.side * curve.out * (4 / 3);
    links.append(el('path', { d: `M ${curve.x} ${curve.from} C ${bow} ${curve.from} ${bow} ${curve.to} ${curve.x} ${curve.to}`, ...line(l.r, l.p) }));
    words.append(el('text', { x: curve.x + curve.side * curve.out, y: (curve.from + curve.to) / 2 + 4, 'font-weight': 400, fill: p.muted }, figure(l.r, c.decimals)));
  }
  // The strongest get the middle of their arrows, and the rest what is left.
  const taken: { x: number; y: number }[] = [];
  for (const k of c.paths.map((_, i) => i).toSorted((a, b) => Math.abs(c.paths[b]!.std) - Math.abs(c.paths[a]!.std))) {
    const spot = clearSpot(L.lines[k]!, taken);
    taken.push(spot);
    words.append(el('text', { x: spot.x, y: spot.y + 4 }, figure(c.paths[k]!.std, c.decimals)));
  }
  c.paths.forEach((path, k) => lines.append(el('path', { d: throughPoints(L.lines[k]!), ...line(path.std, path.p), 'marker-end': `url(#${head})` })));
  c.things.forEach((x, i) => {
    const { cx, cy } = L.things[i]!;
    shapes.append(
      x.factor
        ? el('ellipse', { cx, cy, rx: L.box.w / 2, ry: L.box.h / 2, fill: p.surface, stroke: p.mark, 'stroke-width': 2 })
        : el('rect', { x: cx - L.box.w / 2, y: cy - L.box.h / 2, width: L.box.w, height: L.box.h, rx: 5, fill: p.surface, stroke: p.muted, 'stroke-width': 1.5 }),
    );
    const said = twoLines(x.name, Math.max(3, Math.floor((L.box.w - (x.factor ? 26 : 14)) / 6.6)));
    const rows = said.length + (x.r2 === null ? 0 : 1);
    said.forEach((t, k) => shapes.append(el('text', { x: cx, y: cy + 4 + (k - (rows - 1) / 2) * 13, fill: p.ink, 'font-size': 12, 'font-weight': 600 }, t)));
    if (x.r2 !== null) shapes.append(el('text', { x: cx, y: cy + 4 + ((rows - 1) / 2) * 13, fill: p.muted, 'font-size': 11 }, `R² ${figure(x.r2, c.decimals)}`));
  });
  const drawn = [...c.paths, ...L.curves.map((x) => c.links[x.link]!)];
  return { plot: out, legend: drawn.some((x) => unclear(x.p)) ? [{ name: 'Clear of nought', colour: p.ink, line: 'solid' }, { name: 'Not clear of nought', colour: p.ink, line: 'dashed' }] : [] };
}

function survival(c: SurvivalChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const NS = 'http://www.w3.org/2000/svg';
  const many = c.groups.length > 1;
  const colour = (i: number) => (many ? (p.series[i] ?? p.muted) : p.mark);
  const end = Math.max(...c.times, ...c.groups.map((g) => g.steps[g.steps.length - 1]?.[0] ?? 0));
  const left = Math.min(130, 24 + Math.max(...c.groups.map((g) => g.name.length)) * 6.2, 130);
  const margins = { marginLeft: Math.max(52, left + 18), marginRight: 20 };
  const x = { domain: [0, end], ticks: c.times, tickFormat: (v: number) => (Number.isInteger(v) ? String(v) : figure(v, 2)) };
  const tall = 300;
  const rows = c.groups.length;
  const riskHead = 26;
  const riskTall = 14 + rows * 18;
  const marks: Plot.Markish[] = [Plot.gridY({ stroke: p.grid, strokeOpacity: 1 })];
  c.groups.forEach((g, i) => {
    const steps = g.steps.map(([t, s, lo, hi]) => ({ t, s, lo, hi }));
    marks.push(
      Plot.areaY(steps, { x: 't', y1: 'lo', y2: 'hi', curve: 'step-after', fill: colour(i), fillOpacity: BAND_OPACITY * 0.7 }),
      Plot.line(steps, { x: 't', y: 's', curve: 'step-after', stroke: colour(i), strokeWidth: 2 }),
      // A censored case is a short upright tick on its curve.
      Plot.link(g.censored, { x1: '0', x2: '0', y1: (d: [number, number]) => d[1] - 2, y2: (d: [number, number]) => d[1] + 2, stroke: colour(i), strokeWidth: 1.25 }),
    );
  });
  const top = render({
    width,
    height: tall,
    ...margins,
    style: { color: p.muted, background: 'transparent' },
    x: { ...x, label: axisLabel(c.x_label) },
    y: { label: axisLabel(c.y_label), domain: [0, 100], tickFormat: (v: number) => `${v}%` },
    marks,
  });
  const risk = render({
    width,
    height: riskTall,
    ...margins,
    marginTop: 4,
    marginBottom: 6,
    style: { color: p.muted, background: 'transparent' },
    x: { ...x, axis: null },
    y: { domain: c.groups.map((g) => g.name), axis: 'left', tickSize: 0, tickPadding: 24, label: null },
    marks: [Plot.text(c.groups.flatMap((g) => g.at_risk.map((n, k) => ({ t: c.times[k]!, g: g.name, n: n.toLocaleString('en-GB') }))), { x: 't', y: 'g', text: 'n', fill: p.ink, fontSize: 11 })],
  });
  const out = doc.createElementNS(NS, 'svg') as SVGSVGElement;
  const h = tall + riskHead + riskTall;
  out.setAttribute('width', String(width));
  out.setAttribute('height', String(h));
  out.setAttribute('viewBox', `0 0 ${width} ${h}`);
  const g = doc.createElementNS(NS, 'g');
  out.append(g);
  g.append(top);
  const head = doc.createElementNS(NS, 'text');
  head.setAttribute('x', '0');
  head.setAttribute('y', String(tall + 18));
  head.setAttribute('fill', p.ink);
  head.setAttribute('font-size', '12');
  head.setAttribute('font-weight', '600');
  head.textContent = 'Number at risk';
  g.append(head);
  risk.setAttribute('y', String(tall + riskHead));
  g.append(risk);
  const legend: LegendEntry[] = many ? c.groups.map((gr, i) => ({ name: gr.name, colour: colour(i), line: 'solid' as const })) : [];
  return { plot: out, legend };
}

export interface TreeBox {
  node: TreeNode;
  x: number;
  y: number;
  depth: number;
  parent?: TreeBox;
}

/** Each box's centre: end groups spread evenly along the bottom in order, every other box centred over its two. */
export function treeLayout(root: TreeNode, slot: number, row: number): { boxes: TreeBox[]; leaves: number; depth: number } {
  const boxes: TreeBox[] = [];
  let leaf = 0;
  let deepest = 0;
  const place = (node: TreeNode, depth: number, parent?: TreeBox): TreeBox => {
    const box: TreeBox = { node, x: 0, y: depth * row, depth, parent };
    boxes.push(box);
    deepest = Math.max(deepest, depth);
    if (node.children.length === 0) box.x = (leaf++ + 0.5) * slot;
    else {
      const kids = node.children.map((k) => place(k, depth + 1, box));
      box.x = (kids[0]!.x + kids[kids.length - 1]!.x) / 2;
    }
    return box;
  };
  place(root, 0);
  return { boxes, leaves: leaf, depth: deepest };
}

function tree(c: TreeChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const NS = 'http://www.w3.org/2000/svg';
  const row = 104;
  const bw = 104;
  const bh = 40;
  const count = treeLayout(c.root, 1, row).leaves;
  const slot = Math.max(bw + 14, Math.min(180, width / count));
  const { boxes, depth } = treeLayout(c.root, slot, row);
  const w = slot * count;
  const h = depth * row + bh + 30;
  const el = (tag: string, attrs: Record<string, string | number>, text?: string) => {
    const e = doc.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    if (text !== undefined) e.textContent = text;
    return e;
  };
  // A wide tree is drawn whole and scaled down to the room there is, rather than cut off.
  const shown = Math.min(w, width);
  const out = el('svg', { width: shown, height: Math.round((h * shown) / w), viewBox: `0 0 ${w} ${h}` }) as SVGSVGElement;
  const g = el('g', { transform: 'translate(0, 24)' });
  out.append(g);
  const fit = (text: string, room: number) => (text.length * 5.6 > room ? `${text.slice(0, Math.max(3, Math.floor(room / 5.6) - 1))}…` : text);
  for (const b of boxes) {
    if (!b.parent) continue;
    const mid = b.parent.y + bh + (b.y - b.parent.y - bh) / 2;
    g.append(el('path', { d: `M ${b.parent.x} ${b.parent.y + bh} V ${mid} H ${b.x} V ${b.y}`, fill: 'none', stroke: p.muted, 'stroke-width': 1.25 }));
    // A halo in the surface colour keeps the rule legible where it crosses its line.
    const said = branch(b.node.rule, Math.floor((slot - 6) / 5.6));
    const label = el('text', { x: b.x, y: b.y - 7 - 12 * (said.length - 1), 'text-anchor': 'middle', 'font-size': 10.5, fill: p.ink, stroke: p.surface, 'stroke-width': 4, 'paint-order': 'stroke' });
    said.forEach((line, i) => label.append(el('tspan', { x: b.x, dy: i ? 12 : 0 }, line)));
    label.append(el('title', {}, b.node.rule));
    g.append(label);
  }
  for (const b of boxes) {
    const end = b.node.children.length === 0;
    g.append(el('rect', { x: b.x - bw / 2, y: b.y, width: bw, height: bh, rx: 5, fill: p.surface, stroke: end ? p.ink : p.grid, 'stroke-width': end ? 1.5 : 1.25 }));
    const head = c.classify ? b.node.label : `Mean ${b.node.label}`;
    g.append(el('text', { x: b.x, y: b.y + 16, 'text-anchor': 'middle', 'font-size': 12, 'font-weight': 600, fill: p.ink }, fit(head, bw - 8)));
    const sub = c.classify && b.node.share !== undefined ? `${figure(b.node.share, 0)}% · n ${b.node.n.toLocaleString('en-GB')}` : `n ${b.node.n.toLocaleString('en-GB')} (${figure(b.node.pct, 0)}%)`;
    g.append(el('text', { x: b.x, y: b.y + 31, 'text-anchor': 'middle', 'font-size': 10.5, fill: p.muted }, sub));
  }
  return { plot: out, legend: [] };
}

function splom(c: SplomChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const NS = 'http://www.w3.org/2000/svg';
  const k = c.variables.length;
  const cell = Math.max(96, Math.min(150, Math.floor((width - 8) / k)));
  const size = cell * k;
  const out = doc.createElementNS(NS, 'svg') as SVGSVGElement;
  out.setAttribute('width', String(size));
  out.setAttribute('height', String(size));
  out.setAttribute('viewBox', `0 0 ${size} ${size}`);
  const g = doc.createElementNS(NS, 'g');
  out.append(g);
  const text = (x: number, y: number, body: string, attrs: Record<string, string> = {}) => {
    const t = doc.createElementNS(NS, 'text');
    t.setAttribute('x', String(x));
    t.setAttribute('y', String(y));
    t.setAttribute('text-anchor', 'middle');
    t.setAttribute('fill', p.ink);
    for (const [a, v] of Object.entries(attrs)) t.setAttribute(a, v);
    t.textContent = body;
    g.append(t);
  };
  const dense = c.rows.length > 300;
  for (let i = 0; i < k; i++) {
    for (let j = 0; j < k; j++) {
      const x0 = j * cell;
      const y0 = i * cell;
      const frame = doc.createElementNS(NS, 'rect');
      for (const [a, v] of Object.entries({ x: x0 + 1, y: y0 + 1, width: cell - 2, height: cell - 2, rx: 4, fill: 'none', stroke: p.grid })) frame.setAttribute(a, String(v));
      g.append(frame);
      if (i === j) {
        text(x0 + cell / 2, y0 + cell / 2 + 4, c.variables[i]!, { 'font-size': '12', 'font-weight': '600' });
      } else if (j > i) {
        const r = c.r[i]?.[j];
        text(x0 + cell / 2, y0 + cell / 2 + 5, r === null || r === undefined ? '' : `${c.symbol} = ${figure(r, 2)}`, { 'font-size': String(11 + Math.round(Math.abs(r ?? 0) * 6)), fill: p.ink });
      } else {
        const pts = c.rows.map((row) => ({ x: row[j]!, y: row[i]! }));
        const plot = render({
          width: cell,
          height: cell,
          margin: 6,
          style: { color: p.muted, background: 'transparent' },
          x: { axis: null, nice: true },
          y: { axis: null, nice: true },
          marks: [Plot.dot(pts, { x: 'x', y: 'y', r: dense ? 1.2 : 1.8, fill: p.mark, fillOpacity: dense ? 0.35 : 0.55 })],
        });
        plot.setAttribute('x', String(x0));
        plot.setAttribute('y', String(y0));
        g.append(plot);
      }
    }
  }
  return { plot: out, legend: [] };
}

/** The four panels of a residual check, each with its points, line and labels, in reading order. */
export function residualPanels(c: ResidualsChart) {
  const pts = c.points.map(([fitted, resid, std, lev, cook, q]) => ({ fitted, resid, std, lev, cook, q, root: Math.sqrt(Math.abs(std)) }));
  const qs = pts.map((d) => d.q);
  const lo = Math.min(...qs);
  const hi = Math.max(...qs);
  return [
    { title: 'Residuals against fitted', x: 'fitted', y: 'resid', x_label: 'Predicted', y_label: 'Residual', zero: true, line: c.smooth.fitted, pts },
    { title: 'Normal Q-Q', x: 'q', y: 'std', x_label: 'Normal quantile', y_label: 'Standardised residual', zero: false, line: [[lo, lo], [hi, hi]] as [number, number][], pts },
    { title: 'Scale-location', x: 'fitted', y: 'root', x_label: 'Predicted', y_label: '√|Standardised residual|', zero: false, line: c.smooth.scale, pts },
    { title: 'Residuals against leverage', x: 'lev', y: 'std', x_label: 'Leverage', y_label: 'Standardised residual', zero: true, line: null, pts },
  ] as const;
}

function residuals(c: ResidualsChart, p: ChartTheme, width: number): Built {
  const doc = target ?? document;
  const NS = 'http://www.w3.org/2000/svg';
  const panel = Math.max(220, Math.min(380, Math.floor(width / 2)));
  const tall = Math.round(panel * 0.78);
  const head = 22;
  const out = doc.createElementNS(NS, 'svg') as SVGSVGElement;
  out.setAttribute('width', String(panel * 2));
  out.setAttribute('height', String((tall + head) * 2));
  out.setAttribute('viewBox', `0 0 ${panel * 2} ${(tall + head) * 2}`);
  const dense = c.points.length > 400;
  residualPanels(c).forEach((pn, i) => {
    const x0 = (i % 2) * panel;
    const y0 = Math.floor(i / 2) * (tall + head);
    const label = doc.createElementNS(NS, 'text');
    label.setAttribute('x', String(x0 + 8));
    label.setAttribute('y', String(y0 + 15));
    label.setAttribute('fill', p.ink);
    label.setAttribute('font-size', '12');
    label.setAttribute('font-weight', '600');
    label.textContent = pn.title;
    out.append(label);
    const marks: Plot.Markish[] = [Plot.gridX({ stroke: p.grid, strokeOpacity: 1 }), Plot.gridY({ stroke: p.grid, strokeOpacity: 1 })];
    if (pn.zero) marks.push(Plot.ruleY([0], { stroke: p.muted, strokeDasharray: '3,3' }));
    if (i === 3)
      for (const k of c.contours)
        for (const sign of [1, -1]) marks.push(Plot.line(k.points.map(([h, r]) => [h, sign * r]), { x: '0', y: '1', stroke: p.series[1], strokeWidth: 1.25, strokeDasharray: k.cook < 1 ? '4,3' : undefined, clip: true }));
    marks.push(Plot.dot(pn.pts, { x: pn.x, y: pn.y, r: dense ? 1.8 : 2.6, fill: p.mark, fillOpacity: dense ? 0.4 : 0.6, channels: { "Cook's distance": 'cook' }, tip: { lineWidth: TIP, format: { "Cook's distance": (v: number) => figure(v, 3) } } }));
    if (pn.line) marks.push(Plot.line(pn.line, { x: '0', y: '1', stroke: p.series[0], strokeWidth: 2, clip: true }));
    const xs = pn.pts.map((d) => d[pn.x]);
    const ys = pn.pts.map((d) => d[pn.y]);
    const standard = pn.y === 'std';
    const plot = render({
      width: panel,
      height: tall,
      marginLeft: 48,
      marginRight: 12,
      marginTop: 26,
      marginBottom: 36,
      style: { color: p.muted, background: 'transparent' },
      x: { label: pn.x_label, nice: true, domain: [Math.min(...xs), Math.max(...xs)] },
      // Cook's lines can run far off; the panel keeps to the cases, with nought always in it. Half a standardised
      // residual is little, but half a unit of the outcome can be a thousand times what there is to see.
      y: { label: pn.y_label, nice: true, domain: [Math.min(...ys, ...(pn.zero ? [standard ? -0.5 : 0] : [])), Math.max(...ys, ...(pn.zero ? [standard ? 0.5 : 0] : []))] },
      marks,
    });
    plot.setAttribute('x', String(x0));
    plot.setAttribute('y', String(y0 + head));
    out.append(plot);
  });
  const legend: LegendEntry[] = [
    { name: 'Smooth line (lowess) or the line a normal sample follows', colour: p.series[0]!, line: 'solid' },
    { name: "Cook's distance 0.5 (dashed) and 1", colour: p.series[1]!, line: 'solid' },
  ];
  return { plot: out, legend };
}

/** Where each tile of a mosaic sits: columns left to right with a gap between, the first answer at the top. */
export function mosaicTiles(c: MosaicChart, gap = 1) {
  let left = 0;
  return c.cols.flatMap((col, j) => {
    const w = c.widths[j] ?? 0;
    const x1 = left;
    left += w + gap;
    let top = 100;
    return c.rows.map((row, i) => {
      const h = c.heights[j]?.[i] ?? 0;
      const tile = { col, row, i, j, x1, x2: x1 + w, y1: top - h, y2: top, share: h, width: w };
      top -= h;
      return tile;
    });
  });
}

function mosaic(c: MosaicChart, p: ChartTheme, width: number): Built {
  const rows = c.rows.slice(0, MAX_SERIES);
  const tiles = mosaicTiles({ ...c, rows }).filter((t) => t.share > 0 && t.width > 0);
  const end = c.widths.reduce((a, b) => a + b, 0) + (c.cols.length - 1);
  const centres = c.cols.map((_, j) => {
    const t = tiles.find((x) => x.j === j);
    return t ? (t.x1 + t.x2) / 2 : NaN;
  });
  const names = new Map(centres.map((x, j) => [x, c.cols[j]!]));
  const fmt = (v: number) => `${figure(v, c.decimals)}%`;
  const shown = centres.filter(Number.isFinite);
  const nearest = Math.min(end, ...shown.slice(1).map((x, i) => x - shown[i]!));
  const scale = (width - 72) / (end || 1);
  // A column with nobody in it has no place, and no label.
  const { room, ...named } = under(c.cols, nearest * scale, centres.map((x, j) => ({ x: x * scale, size: c.widths[j] ?? 0 })));
  const plot = render({
    width,
    height: 320 + room,
    marginLeft: 52,
    marginBottom: 40 + room,
    style: { color: p.muted, background: 'transparent' },
    x: { domain: [0, end], label: axisLabel(c.x_label), ticks: shown, tickFormat: (x: number) => named.tickFormat(names.get(x) ?? ''), tickSize: 0, tickRotate: named.tickRotate },
    y: { domain: [0, 100], label: axisLabel(c.y_label), tickFormat: (v: number) => `${v}%` },
    marks: [
      Plot.rect(tiles, {
        x1: 'x1',
        x2: 'x2',
        y1: 'y1',
        y2: 'y2',
        fill: (d: (typeof tiles)[number]) => p.series[d.i],
        insetTop: 1,
        insetBottom: 1,
        channels: { Group: 'col', Answer: 'row', Share: 'share', 'Share of cases': 'width' },
        tip: { lineWidth: TIP, format: { x1: false, x2: false, y1: false, y2: false, fill: false, Share: fmt, 'Share of cases': fmt } },
      }),
    ],
  });
  return { plot, legend: rows.map((name, i) => ({ name, colour: p.series[i]! })) };
}

/** Draws a chart, or returns no plot for a kind this package does not know. */
export function build(chart: Chart, palette: ChartTheme, width: number): Built {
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
    case 'diverging':
      return diverging(chart, palette, width);
    case 'mosaic':
      return mosaic(chart, palette, width);
    case 'dots':
      return dots(chart, palette, width);
    case 'rain':
      return rain(chart, palette, width);
    case 'estimation':
      return estimation(chart, palette, width);
    case 'slope':
      return slope(chart, palette, width);
    case 'residuals':
      return residuals(chart, palette, width);
    case 'factors':
      return factors(chart, palette, width);
    case 'flow':
      return flow(chart, palette, width);
    case 'paths':
      return paths(chart, palette, width);
    case 'splom':
      return splom(chart, palette, width);
    case 'tree':
      return tree(chart, palette, width);
    case 'survival':
      return survival(chart, palette, width);
    case 'panels':
      return panels(chart, palette, width);
    case 'missingness':
      return missingness(chart, palette, width);
    default:
      return { plot: null, legend: [] };
  }
}

/** Years with no comma: an axis or a set of labels at a time, as the other axis may count to 3,000 by way of 2,000. */
function withoutCommas(plot: Element, years: [number, number]) {
  for (const group of new Set([...plot.querySelectorAll('text')].map((t) => t.parentElement!))) {
    const words = [...group.querySelectorAll('text, tspan')].filter((w) => !w.childElementCount && w.textContent);
    const said = words.map((w) => withYears(w.textContent!, years));
    if (!said.some((s) => /\d,\d{3}/.test(s))) words.forEach((w, i) => (w.textContent = said[i]!));
  }
}

/** Draws a chart from the engine's description. */
export function drawChart(chart: Chart, { theme, width, document }: DrawOptions): Drawn {
  target = document;
  try {
    const built = build(chart, theme, width);
    if (built.plot) {
      built.plot.setAttribute('role', 'img');
      if (chart.years) withoutCommas(built.plot, chart.years);
      // Plot labels its mark groups for its own use; on a plain group the label is not allowed, and the picture is named as a whole.
      for (const g of built.plot.querySelectorAll('g[aria-label]')) if (!g.hasAttribute('role')) g.removeAttribute('aria-label');
      built.plot.setAttribute('aria-label', `${chart.title}. ${describeChart(chart)}`);
    }
    return { svg: built.plot, legend: built.legend };
  } finally {
    target = undefined;
  }
}
