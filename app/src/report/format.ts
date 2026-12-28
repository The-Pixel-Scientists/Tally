// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A table cell as text. A port of Stats Studio's page, which follows
// format_value in the engine (engine/tally_engine), so the screen, Word and
// Excel show one number one way.

import { commas, fixed } from '@tally/charts';
import type { Cell, ColumnFormat, ColumnHeading, TableBlock } from '../engine/types.ts';

export { fixed };

export function formatValue(v: Cell | boolean | undefined, format: ColumnFormat = 'num'): string {
  if (v === null || v === undefined || (typeof v === 'number' && !Number.isFinite(v))) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  const whole = Math.floor(v) === v;
  let f: string = format;
  if (f === 'text') {
    if (whole && Math.abs(v) < 1e15) return String(v);
    f = 'num';
  }
  if (f === 'int') return commas(fixed(v, 0));
  if (f === 'year') return fixed(v, whole ? 0 : 2);
  if (f === 'n') return commas(fixed(v, whole || Math.abs(v) >= 100 ? 0 : 1));
  if (f === 'pct') {
    // One place, and more for a share so small, or so nearly all, that one would say none or everybody: 0.04% and 99.96%.
    const off = Math.min(Math.abs(v), Math.abs(100 - v));
    return `${fixed(v, off >= 1e-5 && off < 0.05 ? Math.ceil(-Math.log10(off) - 1e-9) : 1)}%`;
  }
  if (f === 'p') return v < 0.001 ? '<.001' : v < 1 ? fixed(v, 3).replace(/^0+/, '') : '1.000';
  if (f === 'num3') {
    // A share of 1, a correlation or an effect size: always three places, so that -0.001 sits beside 0.003,
    // and one that rounds to nought has no sign.
    const text = commas(fixed(v, 3));
    return Number(text) === 0 ? '0.000' : text;
  }
  if (/^num\d$/.test(f)) return commas(fixed(v, Number(f.charAt(3))));
  if (f === 'auto' && whole && Math.abs(v) < 1e15) return commas(fixed(v, 0));
  // 0.00312 and 0.000348 say more than 0.003 and 3.48e-04.
  if (f !== 'bf' && Math.abs(v) >= 1e-5 && Math.abs(v) < 0.01) return fixed(v, 2 - Math.floor(Math.log10(Math.abs(v))));
  // A Bayes factor can run to hundreds of digits.
  if ((v !== 0 && Math.abs(v) < 0.001) || (f === 'bf' && v >= 1e6)) {
    const [mantissa, e = '0'] = v.toExponential(2).split('e');
    const exp = Number(e);
    return `${mantissa}e${exp < 0 ? '-' : '+'}${Math.abs(exp) < 10 ? '0' : ''}${Math.abs(exp)}`;
  }
  return Math.abs(v) >= 100 ? commas(fixed(v, 2)) : fixed(v, 3);
}

/** The headings over a table's columns of figures. The engine works them out the same way (export.py). */
export function headingsOver(block: TableBlock): ColumnHeading[] {
  if (block.spans?.length) return block.spans;
  const from = block.columns.findIndex((c, i) => i > 0 && c.format !== 'text');
  return block.spanner && from > 0 ? [{ text: block.spanner, from, to: block.columns.length }] : [];
}

/** What a table has room for in a result beside the menu, in pixels, and what its headings and figures take. */
const ROOM = 880;
const HEADING = { letter: 6.6, most: 96 };
const FIGURE = 8.4;
const BETWEEN = 32;

/**
 * One row of ten figures runs out of sight to the right, so it is read down
 * the page: this gives the name of each line, or null for a table set as
 * usual. Beside "95% CI from" a heading of "to" is enough, but a line of its
 * own says what it is the end of.
 */
export function downThePage(block: TableBlock): string[] | null {
  const labels = block.columns.map((c) => c.label);
  if (block.rows.length !== 1 || !labels.every(Boolean) || headingsOver(block).length) return null;
  const figures = tableCells(block)[0]!;
  const wide = labels.map((label, i) => Math.max(Math.min(label.length * HEADING.letter, HEADING.most), figures[i]!.length * FIGURE) + BETWEEN);
  if (wide.reduce((a, b) => a + b, 0) <= ROOM) return null;
  return labels.map((label, i) => (label === 'to' && labels[i - 1]?.endsWith(' from') ? `${labels[i - 1]!.replace(/ from$/, '')} to` : label));
}

/** What a column is called on its own: under a banner, the question before the answer, since two questions can both have a "Yes". */
export function columnName(block: TableBlock, column: number): string {
  const label = block.columns[column]?.label ?? '';
  const over = block.spans?.find((s) => s.from <= column && column < s.to);
  return over ? `${over.text}: ${label}` : label;
}

/** The body of a table as text, a merged column's repeats left blank. */
export function tableCells(block: TableBlock): string[][] {
  const last: Record<string, string> = {};
  return block.rows.map((row) =>
    block.columns.map((c) => {
      let f: ColumnFormat = c.format || 'num';
      const own = row['_format'];
      if (f !== 'text' && typeof own === 'string') f = own as ColumnFormat;
      let text = formatValue(row[c.key] as Cell | boolean | undefined, f);
      if (c.merge) {
        if (last[c.key] === text) text = '';
        else last[c.key] = text;
      }
      return text;
    }),
  );
}
