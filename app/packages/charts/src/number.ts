// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Numbers as the engine writes them, so a chart's labels agree with the
// table beside it (tally_engine/results.py format_value).

/** v to d decimal places, an exact half going to the even neighbour as Python rounds it. */
export function fixed(v: number, d: number): string {
  const a = Math.abs(v);
  let s = a.toFixed(d);
  // Only a number halfway between two needs the long way, which is slow: most are told apart by one sum,
  // which can be trusted while it stays below the largest figure held to the unit.
  const halves = a * 2 * 10 ** d;
  const near = Math.round(halves);
  if (a < 1e15 && (halves > 2 ** 52 || (near % 2 === 1 && Math.abs(halves - near) <= halves * 1e-12))) {
    const long = a.toFixed(Math.min(100, d + 25));
    if (/^50*$/.test(long.slice(long.length - 25))) {
      const kept = long.slice(0, long.length - 25).replace(/\.$/, '');
      if (Number(kept.charAt(kept.length - 1)) % 2 === 0) s = kept;
    }
  }
  return (v < 0 ? '-' : '') + s;
}

/** Commas between the thousands of a number already written out: 1234.50 as 1,234.50. */
export function commas(text: string): string {
  const negative = text.startsWith('-');
  const s = negative ? text.slice(1) : text;
  const dot = s.indexOf('.');
  const whole = dot < 0 ? s : s.slice(0, dot);
  return (negative ? '-' : '') + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (dot < 0 ? '' : s.slice(dot));
}

const FIGURE = /(^|[^\d,.])(\d,\d{3}(?:\.\d+)?)(?![\d,]| (?:cases|people)\b)/g;

/** Words of a chart that is of years, in which 1,983.62 is 1983.62. ends: the first and the last year; an axis runs a little past them. */
export function withYears(text: string, ends: [number, number] | undefined): string {
  if (!ends) return text;
  const room = Math.max(10, ends[1] - ends[0]);
  return text.replace(FIGURE, (all, before: string, said: string) => {
    const bare = said.replace(',', '');
    return Number(bare) >= ends[0] - room && Number(bare) <= ends[1] + room ? before + bare : all;
  });
}

/** A figure as it is shown on a chart, the same as in the table beside it. */
export const figure = (v: number, d: number): string => commas(fixed(v, d));

/** A moment as 2024-09-02, with its clock where it has one. */
export const isoDay = (d: Date): string => d.toISOString().slice(0, 16).replace('T', ' ').replace(' 00:00', '');

/** The places for a figure on a line: at least one, as a line is often of averages drawn beside whole numbers, but none where all of it is counts. */
export const tipDecimals = (c: { decimals: number; series: { values: (number | null)[] }[] }): number =>
  c.decimals === 0 && c.series.every((s) => s.values.every((v) => v === null || Number.isInteger(v))) ? 0 : Math.max(1, c.decimals);
