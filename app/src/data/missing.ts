// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What a variable sets as missing, in words and back again, and its counts
// without those cases. An SPSS file can set a range as well as single codes
// ("98 THRU HI"), which has to be seen here as it is in the codebook (#393).
import type { Variable } from '../engine/types.ts';
import { t } from '../i18n/index.ts';

/** How many cases answered, how many different answers they gave and between what ends: less every case set as missing. */
export function counted(v: Variable): { valid: number; distinct: number; min?: number; max?: number } {
  return v.stats.said ?? v.stats;
}

export function rangeWords(v: Variable): string {
  const { min, max } = counted(v);
  return min !== undefined && max !== undefined ? t('{low} to {high}', { low: min, high: max }) : '';
}

/** "8, 9, 98 and above", as the codebook says it. */
export function missingWords(v: Variable): string {
  const [low, high] = v.missing_range ?? [null, null];
  const range =
    low === null && high === null ? [] : low === null ? [t('{n} and below', { n: high! })] : high === null ? [t('{n} and above', { n: low })] : [t('{low} to {high}', { low, high })];
  return [...v.missing, ...range].join(', ');
}

const NUMBER = '[-\u2212]?\\d+(?:\\.\\d+)?';
const RANGE = new RegExp(`(?<low>${NUMBER})\\s*(?:to|thru|through)\\s*(?<high>${NUMBER})|(?<from>${NUMBER})\\s*(?:and|or)\\s+(?:above|over|more|higher|up)|(?<upTo>${NUMBER})\\s*(?:and|or)\\s+(?:below|under|less|lower)`, 'gi');

/** The codes and ranges typed for a number variable. The engine keeps one range, so more than one is for the person to put right. */
export function parseMissing(text: string): { missing: (string | number)[]; ranges: [number | null, number | null][] } {
  const ranges: [number | null, number | null][] = [];
  const number = (x: string) => Number(x.replace('\u2212', '-'));
  const rest = text.replace(RANGE, (...args) => {
    const g = args.at(-1) as Record<string, string | undefined>;
    if (g['from'] !== undefined) ranges.push([number(g['from']), null]);
    else if (g['upTo'] !== undefined) ranges.push([null, number(g['upTo'])]);
    else {
      const ends = [number(g['low']!), number(g['high']!)].sort((a, b) => a - b);
      ranges.push([ends[0]!, ends[1]!]);
    }
    return ',';
  });
  const missing = rest
    .split(/[,;\s]+/)
    .filter((p) => p && p.toLowerCase() !== 'and')
    .map((p) => (Number.isFinite(number(p)) ? number(p) : p));
  return { missing, ranges };
}
