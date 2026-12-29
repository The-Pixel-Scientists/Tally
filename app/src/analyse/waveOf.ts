// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Variable } from '../engine/types.ts';

const A_WAVE = /(^|[^a-z])(waves?|sweeps?|survey rounds?|time ?points?)([^a-z]|$)/i;
const MOST = 12;

/** The variable that says which wave of a survey each case is from, with the names of the first wave and the last; null where there is none with two waves or more. */
export function waveOf(variables: readonly Variable[]): { by: string; first: string; last: string; count: number } | null {
  for (const v of variables) {
    if (v.type !== 'number' || !(A_WAVE.test(v.name) || (v.label.length <= 30 && A_WAVE.test(v.label)))) continue;
    const here = (v.stats.few ?? []).filter((code) => !v.missing.includes(code)).sort((a, b) => a - b);
    if (here.length < 2 || here.length > MOST) continue;
    const [first, last] = [here[0], here.at(-1)].map((code) => v.values[String(code)]);
    if (first && last) return { by: v.name, first, last, count: here.length }; // 1 and 2 with no names would read as "from 1 to 2"
  }
  return null;
}
