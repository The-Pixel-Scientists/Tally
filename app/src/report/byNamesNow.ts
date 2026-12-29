// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A result keeps the names its variables had when it ran. One that has been
// renamed since is still the variable it is about, so its card, and "Change",
// go by the name it has now. The engine does the same as it runs it again
// (fresh.py).

import { isResult } from '../engine/types.ts';
import type { OptionValue, OutputItem, Result, Variable } from '../engine/types.ts';

const moved = (x: unknown, now: Map<string, string>): unknown =>
  typeof x === 'string' ? (now.get(x) ?? x) : Array.isArray(x) ? x.map((y) => moved(y, now)) : x && typeof x === 'object' ? Object.fromEntries(Object.entries(x).map(([k, y]) => [k, moved(y, now)])) : x;

function follow(result: Result, variables: readonly Variable[], here: ReadonlySet<string>): Result {
  const names = new Set(Object.values(result.spec.slots).flat());
  const now = new Map<string, string>();
  for (const n of names) {
    if (here.has(n)) continue;
    const whose = variables.filter((v) => v.called?.includes(n));
    if (whose.length === 1 && !names.has(whose[0]!.name)) now.set(n, whose[0]!.name);
  }
  if (!now.size) return result;
  // Lists of names, such as the items to turn round, are typed with commas or "with" between them. A label somebody typed stays.
  const words = (text: string) => text.split(/([\s,]+)/).map((w) => now.get(w) ?? w).join('');
  const options = Object.fromEntries(
    Object.entries(result.spec.options).map(([id, v]) => [id, v && typeof v === 'object' ? (moved(v, now) as OptionValue) : (id === 'reverse' || id === 'errors') && typeof v === 'string' ? words(v) : v]),
  );
  return { ...result, spec: { ...result.spec, slots: moved(result.spec.slots, now) as Result['spec']['slots'], options } };
}

export function byNamesNow(output: OutputItem[], variables: readonly Variable[]): OutputItem[] {
  if (!variables.some((v) => v.called?.length)) return output;
  const here = new Set(variables.map((v) => v.name));
  const out = output.map((item) => (isResult(item) ? follow(item, variables, here) : item));
  return out.some((item, i) => item !== output[i]) ? out : output;
}
