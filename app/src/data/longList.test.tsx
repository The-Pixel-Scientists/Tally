// SPDX-License-Identifier: AGPL-3.0-or-later

import { act, render, screen } from '@testing-library/react';
import { useRef } from 'react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { LONGEST, barFor, placeFor, useLongList } from './longList.ts';
import type { LongList } from './longList.ts';

const ROW = 30;
const HEAD = 31;
const VIEW = 600;
const lengths = (rows: number) => ({ list: rows * ROW, page: Math.min(rows * ROW, LONGEST), view: VIEW });

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
});

describe('the place in a long list', () => {
  it('is the scroll bar itself while the browser can hold the whole list', () => {
    const short = lengths(100_000);
    expect(barFor(1234, short)).toBe(1234);
    expect(placeFor(0, 0, 2_000_000, short)).toBe(2_000_000);
  });

  it.each([600_000, 2_000_000, 10_000_000])('goes from the first of %i rows to the last, and back', (rows) => {
    const long = lengths(rows);
    const [most, reach] = [long.list - VIEW, long.page - VIEW];
    expect(barFor(0, long)).toBe(0);
    expect(barFor(most, long)).toBe(reach);
    expect(placeFor(0, 0, reach, long)).toBe(most);
    expect(placeFor(most, reach, 0, long)).toBe(0);
    // by hand it moves by as much as it says, wherever it is, with the bar never meeting an end first
    for (const at of [0, 150, 3000, 5000, most / 3, most - 5000, most - 150, most]) {
      const bar = barFor(at, long);
      expect(bar).toBeGreaterThanOrEqual(Math.min(at, 4000));
      expect(reach - bar).toBeGreaterThanOrEqual(Math.min(most - at, 4000));
      if (at >= 120) expect(placeFor(at, bar, bar - 120, long)).toBeCloseTo(at - 120, 6);
      if (at <= most - 120) expect(placeFor(at, bar, bar + 120, long)).toBeCloseTo(at + 120, 6);
    }
  });
});

describe('a long list on the page', () => {
  let list: LongList;
  function Rows({ count }: { count: number }) {
    const scroller = useRef<HTMLDivElement>(null);
    list = useLongList(scroller, count, ROW, HEAD);
    return <div ref={scroller} data-testid="scroller" />;
  }
  /** The rows that can be seen whole, by where they are drawn. */
  const seen = () => {
    const top = screen.getByTestId('scroller').scrollTop;
    const whole = list.rows.filter((r) => r.top >= top - 0.5 && r.top + ROW <= top + VIEW + 0.5).map((r) => r.index);
    return [whole[0], whole.at(-1)];
  };
  const scrollTo = (to: number) =>
    act(() => {
      const el = screen.getByTestId('scroller');
      el.scrollTop = to;
      el.dispatchEvent(new Event('scroll'));
    });

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(VIEW + HEAD);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('draws only the rows in view, and shows the last of two million cases', () => {
    render(<Rows count={2_000_000} />);
    expect(list.height).toBe(LONGEST);
    expect(seen()).toEqual([0, 19]);
    expect(list.rows.length).toBeLessThan(40);
    act(() => list.show(1_999_999));
    expect(seen()).toEqual([1_999_980, 1_999_999]);
    act(() => list.show(1_999_980)); // in view already
    expect(seen()).toEqual([1_999_980, 1_999_999]);
    act(() => list.toTop());
    expect(seen()).toEqual([0, 19]);
  });

  it('keeps the same rows in view when the bar settles, and scrolls on by hand from there', () => {
    render(<Rows count={2_000_000} />);
    scrollTo((LONGEST - VIEW) / 2);
    const [middle] = seen();
    expect(Math.abs(middle! - 1_000_000)).toBeLessThan(30);
    const el = screen.getByTestId('scroller');
    for (let i = 1; i <= 50; i++) scrollTo(el.scrollTop + 300);
    expect(seen()[0]).toBe(middle! + 500);
    act(() => void vi.advanceTimersByTime(200));
    expect(seen()[0]).toBe(middle! + 500);
    scrollTo(el.scrollTop - 300);
    expect(seen()[0]).toBe(middle! + 490);
  });

  it('stays at the end when the list becomes shorter', () => {
    const { rerender } = render(<Rows count={2_000_000} />);
    act(() => list.show(1_999_999));
    rerender(<Rows count={100} />);
    expect(seen()).toEqual([80, 99]);
    expect(list.height).toBe(3000);
  });
});
