// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Numbers as the engine writes them, so a chart's labels agree with the
// table beside it (tally_engine/results.py format_value).

/** v to d decimal places, an exact half going to the even neighbour as Python rounds it. */
export function fixed(v: number, d: number): string {
  const a = Math.abs(v);
  let s = a.toFixed(d);
  if (a < 1e15) {
    const long = a.toFixed(Math.min(100, d + 25));
    if (/^50*$/.test(long.slice(long.length - 25))) {
      const kept = long.slice(0, long.length - 25).replace(/\.$/, '');
      if (Number(kept.charAt(kept.length - 1)) % 2 === 0) s = kept;
    }
  }
  return (v < 0 ? '-' : '') + s;
}
