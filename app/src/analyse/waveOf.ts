// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Variable } from '../engine/types.ts';

const A_WAVE = /(^|[^a-z])(waves?|sweeps?|survey rounds?|time ?points?)([^a-z]|$)/i;
const MOST = 12;

const MONTH = /^(?:.*[^a-z])?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\W*(?:\d{1,2}\W+)?((?:19|20)\d\d)(?:\D.*)?$/i;
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

/** The months that waves are called after, by when they were: an earlier one may have been added last. As they are where the names are no months. */
export function byWhen(names: string[]): string[] {
  const when = (name: string) => {
    const [, month = '', year = ''] = MONTH.exec(name) ?? [];
    return year ? Number(year) * 12 + MONTHS.indexOf(month.toLowerCase()) : NaN;
  };
  const at = names.map(when);
  return at.some(Number.isNaN) || new Set(at).size < at.length ? names : [...names].sort((a, b) => when(a) - when(b));
}

/** The variable that says which wave of a survey each case is from, with the names of the first wave and the last; null where there is none with two waves or more. */
export function waveOf(variables: readonly Variable[]): { by: string; first: string; last: string; count: number } | null {
  for (const v of variables) {
    if (v.type !== 'number' || !(A_WAVE.test(v.name) || (v.label.length <= 30 && A_WAVE.test(v.label)))) continue;
    const here = (v.stats.few ?? []).filter((code) => !v.missing.includes(code)).sort((a, b) => a - b);
    if (here.length < 2 || here.length > MOST) continue;
    const names = here.map((code) => v.values[String(code)] ?? '');
    if (!names[0] || !names.at(-1)) continue; // 1 and 2 with no names would read as "from 1 to 2"
    const inTurn = byWhen(names);
    return { by: v.name, first: inTurn[0] ?? '', last: inTurn.at(-1) ?? '', count: here.length };
  }
  return null;
}
