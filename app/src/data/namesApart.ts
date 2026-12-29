// SPDX-License-Identifier: AGPL-3.0-or-later

const PIECE = /[^\s_]+/g;
const COUNTED = /\s*\(\d+(?:-\d+)?\)$/;
/** A name that can stand alone: a word of three letters, or a year. */
const SAYS_ENOUGH = /\p{L}{3}|(^|\D)(19|20)\d\d(\D|$)/u;

/** What tells two files apart in their names, short enough to head a column: October 2026 and November 2026, for two that both begin Member survey. The names as they are where what is left would say too little. */
export function namesApart(a: string, b: string): [string, string] {
  // Microsoft Forms ends a name with the answers in it, (1-64), and a browser ends a second download with (1).
  const [bare, other] = [a, b].map((name) => name.replace(COUNTED, ''));
  return (bare && other && bare.toLowerCase() !== other.toLowerCase() && whatDiffers(bare, other)) || whatDiffers(a, b) || [a, b];
}

function whatDiffers(a: string, b: string): [string, string] | null {
  const words = (name: string) => [...name.matchAll(PIECE)].map((m) => ({ word: m[0].toLowerCase(), from: m.index, to: m.index + m[0].length }));
  const [one, two] = [words(a), words(b)];
  const most = Math.min(one.length, two.length) - 1;
  let start = 0;
  while (start < most && one[start]?.word === two[start]?.word) start += 1;
  let end = 0;
  // Words that both end with say nothing either, but a year or a number does.
  while (end < most - start && one.at(-1 - end)?.word === two.at(-1 - end)?.word && !/\d/.test(one.at(-1 - end)?.word ?? '')) end += 1;
  const cut = (name: string, pieces: ReturnType<typeof words>, from: number, less: number) => name.slice(pieces[from]?.from, pieces.at(-1 - less)?.to);
  for (const less of new Set([end, 0])) {
    for (let from = start; from >= 0; from -= 1) {
      const [first, second] = [cut(a, one, from, less), cut(b, two, from, less)];
      if (SAYS_ENOUGH.test(first) && SAYS_ENOUGH.test(second) && first.toLowerCase() !== second.toLowerCase()) return [first, second];
    }
  }
  return null;
}
