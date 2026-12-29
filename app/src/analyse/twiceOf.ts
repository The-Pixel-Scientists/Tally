// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Variable } from '../engine/types.ts';
import { byWhen } from './waveOf.ts';

const WITH_ITS_TIME = /^(.*\S)\s*\(([^()]+)\)$/;
const SAYS_WHEN = /before|after|\bpre|\bpost|baseline|follow|start|\bend|entry|exit|first|second|last|\btime|wave|round|week|month|year|term|autumn|winter|spring|summer|(^|\D)(19|20)\d\d(\D|$)|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|^[tw]?\s?\d$/i;
const FIRST_TIME = /before|\bpre|baseline|start|entry|first/i;
const LATER_TIME = /later|follow/i;
const MOST_WORDS = 12; // more different answers than this are people's own words, or names

/** The one figure in a name that is otherwise a word at most, as in Time 2, w1 and 2025; 0 for any other. */
const figure = (time: string) => Number(/^[a-z]*\s?(\d+)$/i.exec(time)?.[1] ?? 0);

/** The questions that the same people answered twice or more, as putting a second file's answers beside the first names them: How sure are you? (before) and How sure are you? (after). Null where there are none. */
export function twiceOf(variables: readonly Variable[]): { first: string; last: string; names: string[] } | null {
  const asked = new Map<string, Variable[]>();
  for (const v of variables) {
    const [, question, time] = WITH_ITS_TIME.exec(v.label) ?? [];
    if (!question || !time || v.type === 'date' || (v.type === 'text' && (v.stats.distinct ?? 0) > MOST_WORDS)) continue;
    asked.set(question, [...(asked.get(question) ?? []), v]);
  }
  const several = [...asked.values()].filter((q) => q.length >= 2 && q.every((v) => v.type === q[0]?.type));
  const at = (v: Variable) => WITH_ITS_TIME.exec(v.label)?.[2] ?? '';
  const times = [...new Set(several.flatMap((q) => q.map(at)))];
  // The same times for each: Height (cm) and Height (in) beside Mood (before) and Mood (after) is something else.
  if (times.length < 2 || !times.every((x) => SAYS_WHEN.test(x)) || several.some((q) => q.length !== times.length || new Set(q.map(at)).size < q.length)) return null;
  if (several.length < 2 && times.every((x) => /^\d$/.test(x))) return null; // Mood (1), (2) and (3) may be three questions about it
  const turn = inTurn(times);
  return { first: turn[0] ?? '', last: turn.at(-1) ?? '', names: turn.flatMap((time) => several.flatMap((q) => q.find((v) => at(v) === time)?.name ?? [])) };
}

/** The times, the earliest first: the later of two files may be the one that was open when the earlier was put beside it. As they are where their names do not say. */
function inTurn(times: string[]): string[] {
  const place = (time: string) => (FIRST_TIME.test(time) ? 0 : LATER_TIME.test(time) ? 2 : 1);
  if (times.some((x) => place(x) !== 1)) return [...times].sort((a, b) => place(a) - place(b) || figure(a) - figure(b));
  return new Set(times.map(figure)).size === times.length ? [...times].sort((a, b) => figure(a) - figure(b)) : byWhen(times);
}
