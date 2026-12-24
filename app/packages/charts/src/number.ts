// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Numbers as the engine writes them, so a chart's labels agree with the
// table beside it (tally_engine/results.py format_value).

/** v to d decimal places, an exact half going to the even neighbour as Python rounds it. */
export function fixed(v: number, d: number): string {
  const a = Math.abs(v);
  let s = a.toFixed(d);
  // Only a number halfway between two needs the long way, which is slow: most are told apart by one sum,
  // which can be trusted while it stays below the largest figure held to the unit.
  const halves = a * 2 * 10 ** d;
  const near = Math.round(halves);
  if (a < 1e15 && (halves > 2 ** 52 || (near % 2 === 1 && Math.abs(halves - near) <= halves * 1e-12))) {
    const long = a.toFixed(Math.min(100, d + 25));
    if (/^50*$/.test(long.slice(long.length - 25))) {
      const kept = long.slice(0, long.length - 25).replace(/\.$/, '');
      if (Number(kept.charAt(kept.length - 1)) % 2 === 0) s = kept;
    }
  }
  return (v < 0 ? '-' : '') + s;
}
