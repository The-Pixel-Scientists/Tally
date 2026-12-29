// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Variable } from '../engine/types.ts';
import { byWhen } from './waveOf.ts';

const WITH_ITS_TIME = /^(.*\S)\s*\(([^()]+)\)$/;
const SAYS_WHEN = /before|after|\bpre|\bpost|baseline|follow|start|\bend|entry|exit|first|second|last|\btime|wave|round|week|month|year|term|autumn|winter|spring|summer|(^|\D)(19|20)\d\d(\D|$)|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|^[tw]?\s?\d$/i;
const FIRST_TIME = /before|\bpre|baseline|start|entry|first/i;
const MOST_WORDS = 12; // more different answers than this are people's own words, or names

/** The one figure in a name that is otherwise a word at most, as in Time 2, w1 and 2025; 0 for any other. */
const figure = (time: string) => Number(/^[a-z]*\s?(\d+)$/i.exec(time)?.[1] ?? 0);

/** The questions that the same people answered twice, as putting a second file's answers beside the first names them: How sure are you? (before) and How sure are you? (after). Null where there are none, or more times than two. */
export function twiceOf(variables: readonly Variable[]): { first: string; last: string; names: string[] } | null {
  const asked = new Map<string, Variable[]>();
  const times: string[] = [];
  for (const v of variables) {
    const [, question, time] = WITH_ITS_TIME.exec(v.label) ?? [];
    if (!question || !time || v.type === 'date' || (v.type === 'text' && (v.stats.distinct ?? 0) > MOST_WORDS)) continue;
    asked.set(question, [...(asked.get(question) ?? []), v]);
  }
  const pairs = [...asked.values()].filter((p) => p.length === 2 && p[0]?.type === p[1]?.type);
  for (const p of pairs) for (const v of p) times.push(WITH_ITS_TIME.exec(v.label)?.[2] ?? '');
  const [first, last] = [...new Set(times)];
  // The same two times, in the same order, for each: Height (cm) and Height (in) beside Mood (before) and Mood (after) is something else.
  if (!first || !last || !SAYS_WHEN.test(first) || !SAYS_WHEN.test(last) || new Set(times).size > 2 || pairs.some((p) => !p[0]?.label.endsWith(`(${first})`))) return null;
  // The later of the two files may be the one that was open when the earlier was put beside it.
  const later = FIRST_TIME.test(first) !== FIRST_TIME.test(last) ? FIRST_TIME.test(last) : figure(first) !== figure(last) ? figure(first) > figure(last) : byWhen([first, last])[0] === last;
  if (later) return { first: last, last: first, names: [1, 0].flatMap((i) => pairs.flatMap((p) => p[i]?.name ?? [])) };
  return { first, last, names: [0, 1].flatMap((i) => pairs.flatMap((p) => p[i]?.name ?? [])) };
}
