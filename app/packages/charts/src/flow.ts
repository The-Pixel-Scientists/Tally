// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Where the parts of a path model's diagram go. What nothing leads to is on
// the left and what leads nowhere further on the right, with a column for
// each step between. An arrow that passes a column takes a place of its own
// in it, so that no arrow runs through a box.

import type { FlowChart } from './types.ts';

interface Place {
  /** The thing that stands here, or none for an arrow on its way past. */
  thing: number | null;
  y: number;
  h: number;
}

export interface FlowLayout {
  w: number;
  h: number;
  box: { w: number; h: number };
  /** Each thing's middle. */
  things: { cx: number; cy: number; column: number }[];
  /** Each path's line, as the points it passes through, in the order of the chart's paths. */
  lines: { x: number; y: number }[][];
  /** The links drawn, as curves down the side their two things are on. */
  curves: { link: number; side: -1 | 1; x: number; from: number; to: number; out: number }[];
}

const GAP = 22;
const PASSING = 16;
/** More things than this down one side, and the curves between them cross too much to read. */
const MOST_CURVED = 4;

export function flowLayout(c: FlowChart, width: number): FlowLayout {
  const n = c.things.length;
  const column = Array.from({ length: n }, () => 0);
  for (let turn = 0; turn < n; turn++) for (const p of c.paths) column[p.to] = Math.max(column[p.to]!, column[p.from]! + 1);
  const last = Math.max(1, ...column);
  // An outcome stands with the last ones, however few steps lead to it.
  c.things.forEach((_, i) => {
    if (c.paths.some((p) => p.to === i) && !c.paths.some((p) => p.from === i)) column[i] = last;
  });

  const curved = (at: number) => c.things.filter((_, i) => column[i] === at).length <= MOST_CURVED;
  const ends = c.links.map((l, link) => ({ ...l, link })).filter((l) => column[l.a] === column[l.b] && (column[l.a] === 0 || column[l.a] === last) && curved(column[l.a]!));
  const room = (at: number) => {
    const spans = ends.filter((l) => column[l.a] === at);
    return spans.length ? 44 + 22 * (c.things.filter((_, i) => column[i] === at).length - 1) : 4;
  };
  const left = room(0);
  const right = room(last);
  const w = Math.min(width, 760);
  const h = 46;
  const each = (w - left - right) / (last + 1 + last * 0.62);
  const box = { w: Math.min(150, each), h };
  const step = (w - left - right - box.w) / last;
  const cx = (at: number) => left + box.w / 2 + at * step;

  // Each column's places, and what each is joined to in the column before and after.
  const columns: Place[][] = Array.from({ length: last + 1 }, () => []);
  const put = (at: number, place: Place) => {
    columns[at]!.push(place);
    return place;
  };
  const spot = c.things.map((_, i) => put(column[i]!, { thing: i, y: 0, h }));
  const ways = c.paths.map((p) => [spot[p.from]!, ...Array.from({ length: column[p.to]! - column[p.from]! - 1 }, (_, k) => put(column[p.from]! + 1 + k, { thing: null, y: 0, h: PASSING })), spot[p.to]!]);
  const joined = new Map<Place, { before: Place[]; after: Place[] }>(columns.flat().map((x) => [x, { before: [], after: [] }]));
  for (const way of ways)
    way.slice(1).forEach((x, i) => {
      joined.get(x)!.before.push(way[i]!);
      joined.get(way[i]!)!.after.push(x);
    });

  const tall = (places: Place[]) => places.reduce((sum, x) => sum + x.h + GAP, -GAP);
  const height = Math.max(...columns.map(tall)) + 16;
  const middle = (xs: Place[]) => xs.reduce((sum, x) => sum + x.y, 0) / xs.length;
  /** Put a column in the order it wants and as near to where it wants as leaves each its room. */
  const settle = (places: Place[], want: Map<Place, number>) => {
    places.sort((a, b) => want.get(a)! - want.get(b)!);
    places.forEach((x, i) => (x.y = i === 0 ? Math.max(want.get(x)!, 8 + x.h / 2) : Math.max(want.get(x)!, places[i - 1]!.y + (places[i - 1]!.h + x.h) / 2 + GAP)));
    places.toReversed().forEach((x, i, all) => (x.y = i === 0 ? Math.min(x.y, height - 8 - x.h / 2) : Math.min(x.y, all[i - 1]!.y - (all[i - 1]!.h + x.h) / 2 - GAP)));
  };
  for (const places of columns) {
    let y = (height - tall(places)) / 2;
    settle(places, new Map(places.map((x) => [x, (y += x.h + GAP) - GAP - x.h / 2])));
  }
  for (let turn = 0; turn < 6; turn++) {
    const down = turn % 2 === 0;
    for (const places of down ? columns.slice(1) : columns.slice(0, -1).toReversed()) {
      const near = (x: Place) => joined.get(x)![down ? 'before' : 'after'];
      settle(places, new Map(places.map((x) => [x, near(x).length ? middle(near(x)) : x.y])));
    }
  }

  const things = c.things.map((_, i) => ({ cx: cx(column[i]!), cy: spot[i]!.y, column: column[i]! }));
  const lines = ways.map((way, k) => {
    const from = column[c.paths[k]!.from]!;
    return way.flatMap((x, i) => {
      const at = cx(from + i);
      if (x.thing !== null) return [{ x: i === 0 ? at + box.w / 2 : at - box.w / 2, y: x.y }];
      return [{ x: at - box.w / 2, y: x.y }, { x: at + box.w / 2, y: x.y }];
    });
  });
  const order = (at: number) => c.things.map((_, i) => i).filter((i) => column[i] === at).toSorted((a, b) => things[a]!.cy - things[b]!.cy);
  const curves = ends.map((l) => {
    const at = column[l.a]!;
    const side = at === 0 ? (-1 as const) : (1 as const);
    const places = order(at);
    return { link: l.link, side, x: cx(at) + (side * box.w) / 2, from: things[l.a]!.cy, to: things[l.b]!.cy, out: 18 + 22 * Math.abs(places.indexOf(l.a) - places.indexOf(l.b)) };
  });
  return { w, h: height, box, things, lines, curves };
}

/** A line through some points, each bend rounded, as an SVG path. */
export function throughPoints(points: { x: number; y: number }[]): string {
  const [first, ...rest] = points;
  if (!first) return '';
  let d = `M ${first.x.toFixed(1)} ${first.y.toFixed(1)}`;
  let at = first;
  for (const p of rest) {
    const half = (p.x - at.x) / 2;
    d += points.length === 2 ? ` L ${p.x.toFixed(1)} ${p.y.toFixed(1)}` : ` C ${(at.x + half).toFixed(1)} ${at.y.toFixed(1)} ${(p.x - half).toFixed(1)} ${p.y.toFixed(1)} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
    at = p;
  }
  return d;
}

/** Where along a line its figure reads clear of those already placed, trying the middle first. */
export function clearSpot(points: { x: number; y: number }[], taken: { x: number; y: number }[]): { x: number; y: number } {
  const lengths = points.slice(1).map((p, i) => Math.hypot(p.x - points[i]!.x, p.y - points[i]!.y));
  const whole = lengths.reduce((a, b) => a + b, 0);
  const at = (share: number) => {
    let far = share * whole;
    let i = 0;
    while (i < lengths.length - 1 && far > lengths[i]!) far -= lengths[i++]!;
    const k = lengths[i] ? far / lengths[i]! : 0;
    const [a, b] = [points[i]!, points[i + 1]!];
    // The bends are rounded, so where a figure sits on one it goes by the curve and not the straight line.
    const s = points.length === 2 ? k : k * k * (3 - 2 * k);
    return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * s };
  };
  const spots = [0.5, 0.38, 0.62, 0.28, 0.72, 0.2, 0.8].map(at);
  return spots.find((s) => taken.every((x) => Math.abs(x.x - s.x) > 34 || Math.abs(x.y - s.y) > 15)) ?? spots[0]!;
}
