// SPDX-License-Identifier: AGPL-3.0-or-later
import type { ScatterChart } from './types.ts';

/**
 * Points that share a place are drawn as one dot with an area to match, or a
 * scatter plot of two ratings is a grid of dots all alike that says nothing.
 * Only where a place has two or more of them on average, and none has a name.
 * Where groups share a place, as three judges' marks do, each has a dot of its
 * own there: aside is how many dots to the left or right of the middle it goes.
 */
export function shared(c: ScatterChart): { x: number; y: number; g: number; n: number; aside: number }[] | null {
  if (c.labels || c.points.length < 20) return null;
  const at = new Map<string, { x: number; y: number; g: number; n: number; aside: number }>();
  const spots = new Map<string, number[]>();
  for (const [x, y, g = 0] of c.points) {
    const spot = `${x} ${y}`;
    const key = `${spot} ${g}`;
    const here = at.get(key);
    if (here) here.n += 1;
    else {
      if (!spots.has(spot)) spots.set(spot, []);
      if (spots.size * 2 > c.points.length) return null;
      spots.get(spot)!.push(g);
      at.set(key, { x: x!, y: y!, g, n: 1, aside: 0 });
    }
  }
  if (spots.size < 2 || spots.size * 2 > c.points.length) return null;
  for (const [key, one] of at) {
    const here = spots.get(key.slice(0, key.lastIndexOf(' ')))!.sort((a, b) => a - b);
    one.aside = here.indexOf(one.g) - (here.length - 1) / 2;
  }
  return [...at.values()].sort((a, b) => b.n - a.n);
}
