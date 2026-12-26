// SPDX-License-Identifier: AGPL-3.0-or-later
import type { ScatterChart } from './types.ts';

/**
 * Points that share a place are drawn as one dot with an area to match, or a
 * scatter plot of two ratings is a grid of dots all alike that says nothing.
 * Only where a place has two or more of them on average, and none has a name.
 */
export function shared(c: ScatterChart): { x: number; y: number; g: number; n: number }[] | null {
  if (c.labels || c.points.length < 20) return null;
  const at = new Map<string, { x: number; y: number; g: number; n: number }>();
  for (const [x, y, g = 0] of c.points) {
    const key = `${x} ${y} ${g}`;
    const here = at.get(key);
    if (here) here.n += 1;
    else if (at.size * 2 > c.points.length) return null;
    else at.set(key, { x: x!, y: y!, g, n: 1 });
  }
  return at.size > 1 && at.size * 2 <= c.points.length ? [...at.values()].sort((a, b) => b.n - a.n) : null;
}
