// SPDX-License-Identifier: AGPL-3.0-or-later
//
// "Every variable here" to count or to average leaves out what holds nothing
// to be counted: case numbers, addresses, the same thing in every case, a
// moment for each. They are in the list still, to be added by themselves.

import { counted } from '../data/missing.ts';
import type { ResponseSet, Variable } from '../engine/types.ts';

const A_NUMBER_FOR_EACH = /(^|[\s_])(id|identifier|number|no|ref|reference|code)$/i;
const ENOUGH = 20; // cases before "a different one in each" says anything

/** The questions that have been taken apart since, into a tick for each answer or a place for each thing: those are counted in their stead. */
export function takenApart(v: Variable, variables: Variable[], sets: ResponseSet[]): boolean {
  if (v.type !== 'text') return false;
  const asked = v.label || v.name;
  return sets.some((s) => s.label === asked && !s.vars.includes(v.name)) || variables.filter((x) => x.type === 'number' && x.label.startsWith(`${asked.replace(/[ :.]+$/, '')}: `)).length > 1;
}

export function worthCounting(v: Variable): boolean {
  const { valid, distinct } = counted(v);
  if (valid === 0 || (distinct === 1 && valid >= 3)) return false;
  if (v.type === 'date') return distinct <= 31;
  if (valid < ENOUGH || distinct < 0.95 * valid) return true;
  // A different one in nearly every case: words or a number that names it. Amounts are averaged and not counted.
  return v.type === 'number' && !A_NUMBER_FOR_EACH.test(v.name) && !A_NUMBER_FOR_EACH.test(v.label);
}
