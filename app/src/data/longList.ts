// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A long list of rows, all of one height, that draws only the rows in view and
// has no limit to its length. A browser stops at about 33 million pixels, which
// at 30 pixels a row is a little over a million cases: in a longer file the rest
// could not be reached. So past LONGEST the page is kept at that height and the
// place in the list is kept here. A wheel, a finger or an arrow key moves by as
// much as it says; dragging the scroll bar moves in proportion.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { RefObject } from 'react';

/** The tallest the page is made, in pixels: well inside every browser's limit. */
export const LONGEST = 15_000_000;
/** Kept free above and below, so that scrolling by hand never meets the page's edge before the list's. */
const ROOM = 4000;
/** Rows drawn past each edge, so that a quick scroll does not show a gap. */
const EXTRA = 12;

export interface Lengths {
  /** The list's own height, the page's height, and how much of it is in view. */
  list: number;
  page: number;
  view: number;
}

/** Where the scroll bar stands for a place in the list: in proportion, but close to either end by the same distance as the list is. */
export function barFor(at: number, { list, page, view }: Lengths): number {
  const [most, reach] = [Math.max(0, list - view), Math.max(0, page - view)];
  if (page >= list) return Math.min(at, reach);
  const share = (at / most) * reach;
  return Math.min(Math.max(share, Math.min(at, ROOM)), reach - Math.min(most - at, ROOM));
}

/** The place in the list once the scroll bar has gone from one place to another. */
export function placeFor(at: number, from: number, to: number, { list, page, view }: Lengths): number {
  const [most, reach] = [Math.max(0, list - view), Math.max(0, page - view)];
  if (page >= list) return Math.min(Math.max(to, 0), most);
  // Further than a hand scrolls at once: the bar was dragged, or the page was sent somewhere.
  const place = Math.abs(to - from) > 3 * view ? (to / reach) * most : at + to - from;
  return Math.min(Math.max(place, 0), most);
}

export interface LongList {
  /** The rows to draw, and where each one's top edge goes on the page. */
  rows: { index: number; top: number }[];
  height: number;
  /** Bring a row into view, moving no further than it takes. */
  show: (index: number) => void;
  toTop: () => void;
}

/** head: the height of a heading that stays at the top, over the rows. */
export function useLongList(scroller: RefObject<HTMLElement | null>, count: number, row: number, head: number): LongList {
  const list = count * row;
  const page = Math.min(list, LONGEST);
  // The place in the list, and where the scroll bar was when it was worked out.
  const place = useRef({ at: 0, bar: 0 });
  const [view, setView] = useState(0);
  const [drawn, setDrawn] = useState({ first: 0, shift: 0 });

  const lengths = useCallback((): Lengths => ({ list, page, view: Math.max(0, (scroller.current?.clientHeight ?? 0) - head) }), [scroller, list, page, head]);
  const draw = useCallback(() => {
    const next = { first: Math.floor(place.current.at / row), shift: page < list ? place.current.at - place.current.bar : 0 };
    setDrawn((was) => (was.first === next.first && was.shift === next.shift ? was : next));
  }, [row, page, list]);
  /** Put the bar where this place in the list belongs. */
  const settle = useCallback(
    (at: number) => {
      const el = scroller.current;
      if (!el) return;
      const bar = barFor(at, lengths());
      if (Math.abs(el.scrollTop - bar) >= 1) el.scrollTop = bar;
      place.current = { at, bar: el.scrollTop };
      draw();
    },
    [scroller, lengths, draw],
  );

  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const measure = () => setView(el.clientHeight);
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [scroller]);

  // A file that has become shorter keeps its place, or its end when the place has gone.
  useLayoutEffect(() => {
    const { list: long, view: seen } = lengths();
    settle(Math.min(place.current.at, Math.max(0, long - seen)));
  }, [lengths, settle, view]);

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    let still: ReturnType<typeof setTimeout> | undefined;
    const moved = () => {
      const now = lengths();
      const bar = el.scrollTop;
      if (bar === place.current.bar) return; // sideways, or put there by settle
      place.current = { at: placeFor(place.current.at, place.current.bar, bar, now), bar };
      draw();
      if (now.page >= now.list) return;
      clearTimeout(still);
      // At once when the bar has met its end and the list has not; otherwise once the hand has stopped.
      if (bar <= 0 || bar >= now.page - now.view - 1) settle(place.current.at);
      else still = setTimeout(() => settle(place.current.at), 150);
    };
    el.addEventListener('scroll', moved, { passive: true });
    return () => {
      clearTimeout(still);
      el.removeEventListener('scroll', moved);
    };
  }, [scroller, lengths, draw, settle]);

  const show = useCallback(
    (index: number) => {
      const { view: seen } = lengths();
      const [top, { at }] = [index * row, place.current];
      if (top < at) settle(top);
      else if (top + row > at + seen) settle(Math.max(0, top + row - seen));
    },
    [lengths, row, settle],
  );
  const toTop = useCallback(() => settle(0), [settle]);

  const from = Math.max(0, drawn.first - EXTRA);
  const to = Math.min(count, drawn.first + Math.ceil(view / row) + 1 + EXTRA);
  const rows = view > 0 ? Array.from({ length: Math.max(0, to - from) }, (_, i) => ({ index: from + i, top: (from + i) * row - drawn.shift })) : [];
  return { rows, height: page, show, toTop };
}
