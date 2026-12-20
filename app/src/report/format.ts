// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A table cell as text. A port of formatValue in Stats Studio's
// tools/admin/stats-charts.js, which follows format_value in the engine's
// results.py, so the screen, Word and Excel show one number one way.

import type { Cell, ColumnFormat, TableBlock } from '../engine/types.ts';

function commas(text: string): string {
  const negative = text.startsWith('-');
  const s = negative ? text.slice(1) : text;
  const dot = s.indexOf('.');
  const whole = dot < 0 ? s : s.slice(0, dot);
  return (negative ? '-' : '') + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (dot < 0 ? '' : s.slice(dot));
}

/** v to d decimal places, an exact half going to the even neighbour as Python rounds it. */
export function fixed(v: number, d: number): string {
  const a = Math.abs(v);
  let s = a.toFixed(d);
  if (a < 1e15) {
    const long = a.toFixed(Math.min(100, d + 25));
    if (/^50*$/.test(long.slice(long.length - 25))) {
      const kept = long.slice(0, long.length - 25).replace(/\.$/, '');
      if (Number(kept.charAt(kept.length - 1)) % 2 === 0) s = kept;
    }
  }
  return (v < 0 ? '-' : '') + s;
}

export function formatValue(v: Cell | boolean | undefined, format: ColumnFormat | 'num2' | 'num4' = 'num'): string {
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
  if (f === 'n') return commas(fixed(v, whole || Math.abs(v) >= 100 ? 0 : 1));
  if (f === 'pct') return `${fixed(v, 1)}%`;
  if (f === 'p') return v < 0.001 ? '<.001' : v < 1 ? fixed(v, 3).replace(/^0+/, '') : '1.000';
  if (f === 'num1' || f === 'num2' || f === 'num4') return commas(fixed(v, Number(f.charAt(3))));
  if (f === 'auto' && whole && Math.abs(v) < 1e15) return commas(fixed(v, 0));
  if (v !== 0 && Math.abs(v) < 0.001) {
    const [mantissa, e = '0'] = v.toExponential(2).split('e');
    const exp = Number(e);
    return `${mantissa}e${exp < 0 ? '-' : '+'}${Math.abs(exp) < 10 ? '0' : ''}${Math.abs(exp)}`;
  }
  return Math.abs(v) >= 100 ? commas(fixed(v, 2)) : fixed(v, 3);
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
