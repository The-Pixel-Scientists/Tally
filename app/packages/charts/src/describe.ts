// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The words and numbers behind every chart: a short description of what it
// shows, and the figures it draws as a table. Both go beside the chart in
// the app and into every export, so nobody needs to see the chart to read
// it. They only restate what the chart draws; nothing here computes a
// statistic. Where the engine sends its own description (chart description
// version 2), that is used instead.

import { figure, tipDecimals, isoDay, withYears } from './number.ts';
import { shared } from './places.ts';
import type { Chart, SurvivalChart, TreeNode } from './types.ts';

export interface ChartTable {
  /** Says what the table holds, for its caption. */
  caption: string;
  columns: string[];
  rows: string[][];
  /** Set when the table holds only part of what the chart draws. */
  note?: string;
}

/** The most rows a table carries; a longer chart says how many it left out. */
export const TABLE_ROWS = 200;

const num = (v: number | null | undefined, d = 2) => (v === null || v === undefined || !Number.isFinite(v) ? '' : figure(v, d));
const auto = (v: number) => (Number.isInteger(v) ? String(v) : num(v, Math.abs(v) >= 100 ? 1 : 3));
/**
 * One column's way of writing its numbers: whole numbers alone stay whole, and
 * otherwise every figure takes the same places, so 68 reads "68.000" beside
 * "65.360" rather than "68" (#272).
 */
function column(values: readonly (number | null | undefined)[]): (v: number) => string {
  const seen = values.filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  if (seen.every(Number.isInteger)) return (v) => num(v, 0);
  const d = seen.some((v) => !Number.isInteger(v) && Math.abs(v) < 100) ? 3 : 1;
  return (v) => num(v, d);
}
/** Each of a set of groups' five figures and mean, written column by column. */
function boxRows(groups: { name: string; n: number; lo: number; q1: number; median: number; q3: number; hi: number; mean: number }[]): string[][] {
  const keys = ['lo', 'q1', 'median', 'q3', 'hi', 'mean'] as const;
  const f = keys.map((k) => column(groups.map((g) => g[k])));
  return groups.map((g) => [g.name, String(g.n), ...keys.map((k, i) => f[i]!(g[k]))]);
}
const list = (items: string[]) => (items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`);
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-GB')} ${n === 1 ? one : many}`;

function cap(rows: string[][], what: string): { rows: string[][]; note?: string } {
  if (rows.length <= TABLE_ROWS) return { rows };
  return { rows: rows.slice(0, TABLE_ROWS), note: `The first ${TABLE_ROWS.toLocaleString('en-GB')} of ${rows.length.toLocaleString('en-GB')} ${what}.` };
}

/** The chart's figures as a table. */
export function chartTable(chart: Chart): ChartTable | null {
  const table = tableOf(chart);
  if (!table || !chart.years) return table;
  // A column at a time: one that counts to 3,000 keeps its 2,000.
  const said = table.rows.map((r) => r.map((cell) => withYears(cell, chart.years)));
  const mixed = table.columns.map((_, j) => said.some((r) => /\d,\d{3}/.test(r[j] ?? '')));
  return { ...table, rows: table.rows.map((r, i) => r.map((cell, j) => (mixed[j] ? cell : said[i]![j]!))) };
}

function tableOf(chart: Chart): ChartTable | null {
  switch (chart.kind) {
    case 'bar': {
      const v = (x: number | null | undefined) => (x === undefined || x === null ? '' : `${figure(x, chart.decimals)}${chart.suffix}`);
      const rows = chart.categories.map((cat, ci) => [
        cat,
        ...chart.series.map((s, si) => {
          const e = chart.errors?.[si]?.[ci];
          return e ? `${v(s.values[ci])} (${v(e[0])} to ${v(e[1])})` : v(s.values[ci]);
        }),
      ]);
      const letters = chart.series.length === 1 && chart.letters?.length === chart.categories.length ? chart.letters : null;
      return {
        caption: chart.title,
        columns: [chart.x_label || 'Category', ...chart.series.map((s) => s.name || chart.y_label || 'Value'), ...(letters ? ['Letters'] : [])],
        rows: letters ? rows.map((r, i) => [...r, letters[i]!]) : rows,
        ...(letters && chart.letters_note ? { note: chart.letters_note } : {}),
      };
    }
    case 'box':
      return {
        caption: chart.title,
        columns: [chart.x_label || 'Group', 'N', 'Lowest', 'Lower quartile', 'Median', 'Upper quartile', 'Highest', 'Mean'],
        rows: boxRows(chart.groups),
      };
    case 'hist': {
      const edge = column(chart.bins.flatMap((b) => [b.x0, b.x1]));
      return { caption: chart.title, columns: ['From', 'To', chart.y_label || 'Count'], rows: chart.bins.map((b) => [edge(b.x0), edge(b.x1), String(b.count)]) };
    }
    case 'heat':
      return { caption: chart.title, columns: [chart.y_label && chart.x_label ? `${chart.y_label} by ${chart.x_label.toLowerCase()}` : '', ...chart.cols], rows: chart.rows.map((r, i) => [r, ...chart.cols.map((_, j) => num(chart.values[i]?.[j], chart.decimals))]) };
    case 'line': {
      const v = (x: number | null | undefined) => (x === null || x === undefined ? '' : `${figure(x, tipDecimals(chart))}${chart.suffix}`);
      const at = column(chart.x.filter((x): x is number => typeof x === 'number'));
      const all = chart.x.map((x, i) => [
        typeof x === 'number' ? at(x) : x,
        ...chart.series.map((s) => (s.lo && s.hi && s.lo[i] != null ? `${v(s.values[i])} (${v(s.lo[i])} to ${v(s.hi[i])}${s.lo2 && s.hi2 && s.lo2[i] != null ? `; ${s.bands?.[1] ?? 'inner'} ${v(s.lo2[i])} to ${v(s.hi2[i])}` : ''})` : v(s.values[i]))),
      ]);
      return { caption: chart.title, columns: [chart.x_label || 'x', ...chart.series.map((s) => s.name)], ...cap(all, 'points') };
    }
    case 'scatter': {
      const grouped = Boolean(chart.groups?.length);
      const fx = chart.x_days ? (x: number) => isoDay(new Date(Math.round(x * 86_400_000))) : column(chart.points.map((p) => p[0]));
      const fy = column(chart.points.map((p) => p[1]));
      const places = shared(chart);
      if (places) {
        const rows = places.map((a) => [fx(a.x), fy(a.y), ...(grouped ? [chart.groups![a.g] ?? ''] : []), String(a.n)]);
        return { caption: chart.title, columns: [chart.x_label || 'x', chart.y_label || 'y', ...(grouped ? ['Group'] : []), 'Points'], ...cap(rows, 'places') };
      }
      const all = chart.points.map(([x, y, g], i) => [
        ...(chart.labels ? [chart.labels[i] ?? ''] : []),
        fx(x!),
        fy(y!),
        ...(grouped ? [chart.groups![g ?? 0] ?? ''] : []),
      ]);
      return {
        caption: chart.title,
        columns: [...(chart.labels ? ['Case'] : []), chart.x_label || 'x', chart.y_label || 'y', ...(grouped ? ['Group'] : [])],
        ...cap(all, 'points'),
      };
    }
    case 'segments': {
      // Each joined pair, by the height at which it joined, lowest first.
      const joins = chart.segments.map((s) => Math.max(...s.map((p) => p[1]))).sort((a, b) => a - b);
      const height = column(joins);
      return { caption: chart.title, columns: ['Join', chart.y_label || 'Height'], ...cap(joins.map((h, i) => [String(i + 1), height(h)]), 'joins') };
    }
    case 'forest':
      return {
        caption: chart.title,
        columns: ['', 'Estimate', '95% CI from', 'to', ...(chart.rows.some((r) => r.weight !== undefined) ? ['Weight'] : [])],
        rows: chart.rows.map((r) => [r.label, num(r.est), num(r.lo), num(r.hi), ...(chart.rows.some((x) => x.weight !== undefined) ? [r.weight === undefined ? '' : num(r.weight, 1)] : [])]),
      };
    case 'rain':
      return {
        caption: chart.title,
        columns: [chart.y_label || 'Group', 'N', 'Lowest', 'Lower quartile', 'Median', 'Upper quartile', 'Highest', 'Mean'],
        rows: boxRows(chart.groups),
      };
    case 'dots': {
      const held = chart.rows.some((r) => r.lo !== null && r.hi !== null);
      const counted = chart.rows.some((r) => r.n !== undefined);
      const lettered = chart.rows.some((r) => r.letters);
      return {
        caption: chart.title,
        columns: ['', chart.x_label || 'Estimate', ...(held ? [`${chart.level ?? 95}% ${chart.credible ? 'credible interval' : 'CI'} from`, 'to'] : []), ...(counted ? ['N'] : []), ...(lettered ? ['Letters'] : [])],
        rows: chart.rows.map((r) => [
          r.label,
          num(r.est, chart.decimals),
          ...(held ? [r.lo, r.hi].map((v) => (v === null ? '' : num(v, chart.decimals))) : []),
          ...(counted ? [r.n === undefined ? '' : r.n.toLocaleString('en-GB')] : []),
          ...(lettered ? [r.letters ?? ''] : []),
        ]),
        ...(lettered && chart.letters_note ? { note: chart.letters_note } : {}),
      };
    }
    case 'estimation': {
      const g = chart.groups;
      const d = chart.difference;
      const f = (v: number | null | undefined) => num(v, chart.decimals);
      return {
        caption: chart.title,
        columns: ['', 'N', chart.y_label ? `Mean ${chart.y_label}` : 'Mean', '95% CI from', 'to'],
        rows: [...g.map((x) => [x.name, x.n == null ? '' : x.n.toLocaleString('en-GB'), f(x.mean), f(x.lo), f(x.hi)]), [`Difference, ${d.label}`, '', f(d.est), f(d.lo), f(d.hi)]],
      };
    }
    case 'slope': {
      const [a, b] = chart.labels;
      const fa = column(chart.pairs.map((p) => p[0]));
      const fb = column(chart.pairs.map((p) => p[1]));
      const fd = column(chart.pairs.map(([x, y]) => y - x));
      const all = chart.pairs.map(([x, y], i) => [String(i + 1), fa(x), fb(y), fd(y - x)]);
      return { caption: chart.title, columns: ['Case', a, b, `${b} less ${a}`], ...cap(all, 'cases') };
    }
    case 'residuals': {
      const s = chart.summary;
      return {
        caption: chart.title,
        columns: ['Check', 'Value'],
        rows: [
          ['Cases', chart.n.toLocaleString('en-GB')],
          ['Cases with a standardised residual beyond ±3', String(s.beyond3)],
          ["Largest Cook's distance", num(s.max_cook, 3)],
          ['Largest leverage', num(s.max_leverage, 3)],
        ],
      };
    }
    case 'missingness':
      return {
        caption: chart.title,
        columns: ['Cases', '%', ...chart.variables],
        rows: [
          ...chart.patterns.map((pt) => [pt.n.toLocaleString('en-GB'), `${figure(pt.pct, 1)}%`, ...pt.missing.map((m) => (m ? 'Missing' : ''))]),
          ['% missing', '', ...chart.pct.map((v) => `${figure(v, 1)}%`)],
        ],
      };
    case 'panels': {
      const cols = chart.panels.flatMap((pn) => pn.series.map((s) => s.name));
      const uniq = [...new Set(cols)];
      const value = (name: string, i: number) => chart.panels.flatMap((pn) => pn.series).find((s) => s.name === name)?.values[i];
      const rows = chart.x.map((x, i) => [x, ...uniq.map((n) => num(value(n, i)))]);
      return { caption: chart.title, columns: [chart.x_label || 'Period', ...uniq], ...cap(rows, 'periods') };
    }
    case 'survival': {
      const pct = (v: number) => `${figure(v, 1)}%`;
      const at = (g: SurvivalChart['groups'][number], t: number) => [...g.steps].reverse().find((st) => st[0] <= t) ?? g.steps[0]!;
      const time = column(chart.times);
      const rows = chart.times.flatMap((t, k) =>
        chart.groups.map((g) => {
          const [, s, lo, hi] = at(g, t);
          return [time(t), ...(chart.groups.length > 1 ? [g.name] : []), pct(s), `${pct(lo)} to ${pct(hi)}`, (g.at_risk[k] ?? 0).toLocaleString('en-GB')];
        }),
      );
      return { caption: chart.title, columns: [chart.x_label || 'Time', ...(chart.groups.length > 1 ? ['Group'] : []), chart.y_label || 'Surviving', '95% band', 'At risk'], rows };
    }
    case 'tree': {
      const rows: string[][] = [];
      const walk = (n: TreeNode, path: string[]) => {
        const here = n.rule ? [...path, n.rule] : path;
        rows.push([here.length ? here.join(', ') : 'All cases', n.children.length ? '' : 'Yes', n.label, ...(chart.classify ? [n.share === undefined ? '' : `${figure(n.share, 1)}%`] : []), n.n.toLocaleString('en-GB'), `${figure(n.pct, 1)}%`]);
        n.children.forEach((k) => walk(k, here));
      };
      walk(chart.root, []);
      return { caption: chart.title, columns: ['Rule', 'End group', chart.classify ? 'Predicted' : 'Mean', ...(chart.classify ? ['% in it'] : []), 'N', '% of cases'], ...cap(rows, 'groups') };
    }
    case 'splom': {
      const v = chart.variables;
      const pairs = v.flatMap((a, i) => v.slice(i + 1).map((b, k) => [a, b, num(chart.r[i]?.[i + 1 + k] ?? null, 2)]));
      return { caption: chart.title, columns: ['Variable', 'with', chart.symbol], rows: pairs };
    }
    case 'paths': {
      const f = (v: number) => num(v, chart.decimals);
      const name = (k: 'x' | 'm' | 'y') => chart.nodes[k];
      return {
        caption: chart.title,
        columns: ['Path', 'B', '95% CI from', 'to'],
        rows: [
          ...chart.paths.map((p) => [`${p.name}: ${name(p.from)} → ${name(p.to)}`, f(p.b), f(p.lo), f(p.hi)]),
          [`c: total effect of ${name('x')} on ${name('y')}`, f(chart.total.b), f(chart.total.lo), f(chart.total.hi)],
          ['Indirect effect, a × b (bootstrap)', f(chart.indirect.b), f(chart.indirect.lo), f(chart.indirect.hi)],
        ],
      };
    }
    case 'factors': {
      const f = (v: number) => num(v, chart.decimals);
      const name = (i: number) => chart.factors[i]?.name ?? '';
      return {
        caption: chart.title,
        columns: ['From', 'To', 'Standardised'],
        rows: [...chart.factors.flatMap((x) => x.loads.map((l) => [x.name, chart.items[l.item] ?? '', f(l.std)])), ...chart.links.map((l) => [name(l.a), `${name(l.b)} (correlation)`, f(l.r)])],
      };
    }
    case 'flow': {
      const f = (v: number) => num(v, chart.decimals);
      const name = (i: number) => chart.things[i]?.name ?? '';
      return {
        caption: chart.title,
        columns: ['From', 'To', 'Standardised'],
        rows: [...chart.paths.map((x) => [name(x.from), name(x.to), f(x.std)]), ...chart.links.map((l) => [name(l.a), `${name(l.b)} (go together, with no arrow)`, f(l.r)])],
      };
    }
    case 'mosaic':
      return {
        caption: chart.title,
        columns: [chart.x_label || 'Group', '% of cases', ...chart.rows],
        rows: chart.cols.map((col, j) => [col, `${figure(chart.widths[j] ?? 0, chart.decimals)}%`, ...chart.rows.map((_, i) => `${figure(chart.heights[j]?.[i] ?? 0, chart.decimals)}%`)]),
      };
    case 'diverging':
      return {
        caption: chart.title,
        columns: ['Item', ...chart.categories],
        rows: chart.items.map((item) => [item.name, ...chart.categories.map((_, i) => `${figure(item.values[i] ?? 0, chart.decimals)}%`)]),
      };
    default:
      return null;
  }
}

/** What the chart shows, in a sentence or two. */
export function describeChart(chart: Chart): string {
  return withYears(sayChart(chart), chart.years);
}

function sayChart(chart: Chart): string {
  const own = chart.description;
  if (typeof own === 'string' && own.trim()) return own;
  switch (chart.kind) {
    case 'bar': {
      const what = chart.y_label || 'Values';
      const by = chart.x_label ? ` by ${chart.x_label}` : '';
      const shape = chart.horizontal ? 'Horizontal bar chart' : 'Bar chart';
      const lines = chart.errors?.length ? ` A line through each bar shows its ${chart.credible ? 'credible' : 'confidence'} interval.` : '';
      if (chart.series.length > 1) return `${shape} of ${what}${by}: ${plural(chart.categories.length, 'category', 'categories')}, each with ${list(chart.series.map((s) => s.name))}.${lines}`;
      const vals = chart.categories.map((c, i) => ({ c, v: chart.series[0]?.values[i] ?? NaN })).filter((x) => Number.isFinite(x.v));
      if (vals.length === 0) return `${shape} of ${what}${by}.${lines}`;
      const hi = vals.reduce((a, b) => (b.v > a.v ? b : a));
      const lo = vals.reduce((a, b) => (b.v < a.v ? b : a));
      const f = (v: number) => `${figure(v, chart.decimals)}${chart.suffix}`;
      const letters = chart.letters?.length === chart.categories.length ? ` Each bar carries letters: ${chart.letters_note ?? 'bars that share a letter were not found to differ.'} Letters by bar: ${list(chart.categories.map((c, i) => `${c} (${chart.letters![i]})`))}.` : '';
      return `${shape} of ${what}${by}, ${plural(vals.length, 'category', 'categories')}. Highest: ${hi.c}, ${f(hi.v)}. Lowest: ${lo.c}, ${f(lo.v)}.${lines}${letters}`;
    }
    case 'box':
      return `Box plot of ${chart.y_label || 'values'}${chart.x_label ? ` for each ${chart.x_label}` : ''}: ${list(chart.groups.map((g) => `${g.name}, median ${auto(g.median)}`))}. Each box runs from the lower to the upper quartile.`;
    case 'hist': {
      const n = chart.bins.reduce((a, b) => a + b.count, 0);
      const top = chart.bins.reduce((a, b) => (b.count > a.count ? b : a), chart.bins[0]!);
      return `Histogram of ${chart.x_label || 'values'}: ${plural(n, 'case')} in ${plural(chart.bins.length, 'band')}, most of them (${top.count}) between ${auto(top.x0)} and ${auto(top.x1)}.${chart.curve ? ' A normal curve is drawn over it for comparison.' : ''}`;
    }
    case 'heat':
      if (chart.marks === 'circles') return `Matrix of ${chart.title} for ${list(chart.rows)}: above the diagonal each pair is a circle, its area the size of the value and its colour the sign, from ${auto(chart.min)} to ${auto(chart.max)}; below the diagonal the values are written out.`;
      if (chart.x_label && chart.y_label) return `Grid of ${chart.title}, a row for each ${chart.y_label.toLowerCase()} (${list(chart.rows)}) and a column for each ${chart.x_label.toLowerCase()}, shaded from ${auto(chart.min)} to ${auto(chart.max)}, with each value written in its cell.`;
      return `Grid of ${chart.title} for ${list(chart.rows)}, coloured from ${auto(chart.min)} to ${auto(chart.max)}, with each value written in its cell.`;
    case 'line':
      return `Line chart of ${chart.y_label || 'values'} against ${chart.x_label || 'x'}, ${chart.series.length === 1 ? 'one line' : `${chart.series.length} lines: ${list(chart.series.map((s) => (s.dashed ? `${s.name} (dashed)` : s.name)))}`}.${chart.points?.length ? ` Marked: ${list(chart.points.map((m) => `${m.series}, ${m.label}`))}.` : ''}`;
    case 'scatter':
      return `Scatter plot of ${chart.y_label || 'y'} against ${chart.x_label || 'x'}, ${plural(chart.points.length, 'point')}${chart.groups?.length ? ` in ${plural(chart.groups.length, 'group')}` : ''}${chart.lines?.length ? `, with ${list([...chart.lines.map((l) => l.name.toLowerCase()), ...(chart.band ? [`a shaded ${chart.band.name.replace(/^\d+% /, (m) => m).toLowerCase()}`] : [])])} drawn over them` : ''}.${shared(chart) ? ' Many points share a place: the larger the dot, the more there are.' : ''}${chart.arrows?.length ? ` Arrows from the centre: ${list(chart.arrows.map((a) => a.name))}.` : ''}${chart.note ? ` ${chart.note}` : ''}`;
    case 'segments':
      return `Dendrogram of ${plural(chart.leaves.length, 'branch', 'branches')}, joined from the bottom up; the height of each join is the ${(chart.y_label || 'distance').toLowerCase()} at which the two joined.${chart.cut != null ? ` The dashed line at ${auto(chart.cut)} marks where the clusters are cut.` : ''}`;
    case 'forest': {
      const summary = chart.rows.find((r) => r.summary);
      return `Forest plot of ${plural(chart.rows.filter((r) => !r.summary).length, 'estimate')} with 95% confidence intervals, against a reference line at ${auto(chart.ref)}${chart.log ? ' on a log scale' : ''}.${summary ? ` ${summary.label}: ${num(summary.est)} (${num(summary.lo)} to ${num(summary.hi)}).` : ''}`;
    }
    case 'rain':
      return `Raincloud plot of ${chart.x_label || 'values'}${chart.groups.length > 1 ? ` for ${plural(chart.groups.length, 'group')}` : ''}: for each, a curve for the shape of the spread, a box for the middle half of the cases with a line at the median (${list(chart.groups.map((g) => `${g.name}, ${auto(g.median)}`))}), and the cases as points.${chart.note ? ` ${chart.note}` : ''}`;
    case 'dots':
      return `Dot plot of ${plural(chart.rows.length, 'estimate')}${chart.x_label ? ` of the ${chart.x_label.toLowerCase()}` : ''}${chart.rows.some((r) => r.lo !== null) ? `, each with a line for its ${chart.level ?? 95}% ${chart.credible ? 'credible' : 'confidence'} interval` : ''}: ${list(chart.rows.slice(0, 6).map((r) => `${r.label}, ${num(r.est, chart.decimals)}`))}${chart.rows.length > 6 ? ' and more' : ''}.${chart.band ? ` Shaded: ${chart.band.label}.` : ''}${chart.ref ? ` A dashed line marks ${chart.ref.label}.` : ''}${chart.rows.some((r) => r.letters) ? ` Each dot carries letters: ${chart.letters_note ?? 'groups that share a letter were not found to differ.'}` : ''}`;
    case 'estimation': {
      const d = chart.difference;
      const zero = d.lo > 0 || d.hi < 0 ? 'does not include zero' : 'includes zero';
      return `Estimation plot of ${chart.y_label || 'the measure'}: each case as a point for ${list(chart.groups.map((g) => g.name))}, with each mean and its 95% confidence interval; then the difference, ${d.label}, of ${num(d.est, chart.decimals)} on an axis of its own, with a 95% interval from ${num(d.lo, chart.decimals)} to ${num(d.hi, chart.decimals)} that ${zero}.${chart.note ? ` ${chart.note}` : ''}`;
    }
    case 'slope': {
      const [a, b] = chart.labels;
      const k = chart.counts;
      return `Slope chart from ${a} to ${b}: each case as a line, ${plural(k.up, 'case')} higher on ${b}, ${plural(k.down, 'case')} lower and ${plural(k.same, 'case')} the same. A dark line joins the ${chart.centre === 'median' ? 'medians' : 'means'}, ${num(chart.means[0]?.mean, chart.decimals)} and ${num(chart.means[1]?.mean, chart.decimals)}.${chart.note ? ` ${chart.note}` : ''}`;
    }
    case 'residuals':
      return `Four checks of the model for ${plural(chart.n, 'case')}: residuals against predicted values, a normal Q-Q plot, scale-location, and residuals against leverage with Cook's distance 0.5 and 1 marked. ${plural(chart.summary.beyond3, 'case')} with a standardised residual beyond ±3; the largest Cook's distance is ${num(chart.summary.max_cook, 3)}.${chart.note ? ` ${chart.note}` : ''}`;
    case 'missingness':
      return `Grid of the ${plural(chart.patterns.length, 'commonest pattern')} of missing values${chart.total > chart.patterns.length ? ` (of ${chart.total.toLocaleString('en-GB')})` : ''} across ${list(chart.variables)}: a dark cell is a missing value, with the number of cases beside each pattern and the % missing under each variable.`;
    case 'panels':
      return `${plural(chart.panels.length, 'panel')} on one shared axis of ${plural(chart.footer?.n_label === 'periods' && chart.footer.n ? chart.footer.n : chart.x.length, 'period')}: ${list(chart.panels.map((pn) => pn.name))}.`;
    case 'survival':
      return `Kaplan-Meier ${chart.groups.length > 1 ? `curves for ${list(chart.groups.map((g) => g.name))}` : 'curve'}: the % still without the event over ${chart.x_label || 'time'}, as step lines with a shaded 95% band and a tick for each censored case, with the number still at risk at ${list(chart.times.map(auto))} below.${chart.note ? ` ${chart.note}` : ''}`;
    case 'tree': {
      const ends: TreeNode[] = [];
      const walk = (n: TreeNode) => (n.children.length ? n.children.forEach(walk) : ends.push(n));
      walk(chart.root);
      return `Tree diagram from all ${chart.root.n.toLocaleString('en-GB')} cases down to ${plural(ends.length, 'end group')}, each split labelled with its rule. End groups: ${list(ends.map((e) => `${chart.classify ? e.label : `mean ${e.label}`} (n ${e.n.toLocaleString('en-GB')})`))}.`;
    }
    case 'splom':
      return `Scatterplot matrix of ${list(chart.variables)}: each pair as a small scatter plot below the diagonal for ${plural(chart.rows.length, 'case')}, with its ${chart.symbol} above.${chart.note ? ` ${chart.note}` : ''}`;
    case 'paths':
      return `Path diagram from ${chart.nodes.x} to ${chart.nodes.y} through ${chart.nodes.m}: ${list(chart.paths.map((p) => `${p.name} = ${num(p.b, chart.decimals)}`))}. The indirect effect a × b is ${num(chart.indirect.b, chart.decimals)}, 95% interval ${num(chart.indirect.lo, chart.decimals)} to ${num(chart.indirect.hi, chart.decimals)}.`;
    case 'factors': {
      const drawn = chart.factors.map((x) => `${x.name} (${list(x.loads.map((l) => `${chart.items[l.item] ?? ''} ${num(l.std, chart.decimals)}`))})`);
      const links = chart.links.map((l) => `${chart.factors[l.a]?.name ?? ''} with ${chart.factors[l.b]?.name ?? ''} ${num(l.r, chart.decimals)}`);
      return `Diagram of a measurement model, with a line from each factor to each of its items, labelled with the standardised loading: ${list(drawn)}.${links.length ? ` Correlations between factors: ${list(links)}.` : ''}`;
    }
    case 'flow': {
      const name = (i: number) => chart.things[i]?.name ?? '';
      return `Diagram of a path model, with an arrow for each path labelled with its standardised value: ${list(chart.paths.map((x) => `${name(x.from)} to ${name(x.to)} ${num(x.std, chart.decimals)}`))}.${chart.links.length ? ` Going together with no arrow: ${list(chart.links.map((l) => `${name(l.a)} with ${name(l.b)} ${num(l.r, chart.decimals)}`))}.` : ''}`;
    }
    case 'mosaic':
      return `Mosaic of ${plural(chart.cols.length, 'group')}${chart.x_label ? ` of ${chart.x_label}` : ''}, each a column as wide as its share of the cases, split into the share giving each of ${list(chart.rows)}.`;
    case 'diverging':
      return `Stacked bars for ${plural(chart.items.length, 'item')}, each split into the answers ${list(chart.categories)}, lowest to the left and centred on ${chart.neutral === null ? 'the line between the two middle answers' : `the middle answer, ${chart.categories[chart.neutral]}`}.`;
    default:
      return (chart as { title?: string }).title ?? '';
  }
}

/** The line under a chart: its source and, when the engine gives it, the cases behind it. Null when the chart has no footer. */
export function chartFooter(chart: Chart): string | null {
  const f = chart.footer;
  if (!f?.source) return null;
  if (typeof f.n !== 'number' || !Number.isFinite(f.n)) return `Source: ${f.source}`;
  return `Source: ${f.source} · N = ${f.n.toLocaleString('en-GB')}${f.n_label ? ` ${f.n_label}` : ''}`;
}
