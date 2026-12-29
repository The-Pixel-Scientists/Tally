// SPDX-License-Identifier: AGPL-3.0-or-later
import { counted } from '../data/missing.ts';
import type { Variable } from '../engine/types.ts';
import { toolsOwn } from './worthCounting.ts';

// The day somebody came and the day they went, in pairs that belong together.
const PAIRS: [began: RegExp, ended: RegExp][] = [
  [/\b(joined|joining|hired|employed|enrol(led|ment)|registered)\b/, /\b(left|leaving|leaver|resigned|withdrawn|cancelled|ended)\b/],
  [/\b(opened|raised|referred|referral|received)\b/, /\b(closed|resolved|discharged?|completed)\b/],
  [/\b(admitted|admission|arrived|arrival)\b/, /\b(discharged?|departed|departure|left)\b/],
  [/\bmoved in\b|\bmove in\b/, /\bmoved out\b|\bmove out\b/],
  [/\b(start(ed)?|began|from)\b/, /\b(end(ed)?|finish(ed)?|left|leaving|to|until)\b/],
];
const TIME_OFF = /\b(off|absen(t|ces?)|sick(ness)?|leave|holidays?)\b/;
const PLANNED = /\b(due|target|planned|expected|estimated|scheduled|renewals?|updated)\b/;
const ENOUGH = 10;

/** The two dates that say when each began and when it ended, where the file holds one such pair and some have not ended yet: members, staff, cases, tenancies. */
export function stayOf(variables: readonly Variable[]): { start: string; end: string; labels: [string, string] } | null {
  const own = toolsOwn([...variables]);
  const said = (v: Variable) => (v.label || v.name).replace(/_/g, ' ').toLowerCase();
  const dates = variables.filter((v) => v.type === 'date' && !own.has(v.name) && !PLANNED.test(said(v)) && !TIME_OFF.test(said(v)));
  for (const [began, ended] of PAIRS) {
    const from = dates.filter((v) => began.test(said(v)) && !ended.test(said(v)));
    const to = dates.filter((v) => ended.test(said(v)) && !began.test(said(v)));
    const [start, end] = [from[0], to[0]];
    if (from.length !== 1 || to.length !== 1 || !start || !end) continue;
    const [all, over] = [counted(start).valid, counted(end).valid];
    if (all >= ENOUGH && over > 0 && over < all) return { start: start.name, end: end.name, labels: [start.label || start.name, end.label || end.name] };
  }
  return null;
}
