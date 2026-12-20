// SPDX-License-Identifier: AGPL-3.0-or-later

import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { SideScroll } from './SideScroll.tsx';

// jsdom lays nothing out, so give the box a width and its content more.
function sized(client: number, scroll: number) {
  const proto = HTMLElement.prototype;
  const saved = [Object.getOwnPropertyDescriptor(proto, 'clientWidth'), Object.getOwnPropertyDescriptor(proto, 'scrollWidth')];
  Object.defineProperty(proto, 'clientWidth', { configurable: true, get: () => client });
  Object.defineProperty(proto, 'scrollWidth', { configurable: true, get: () => scroll });
  return () => {
    Object.defineProperty(proto, 'clientWidth', saved[0] ?? { configurable: true, value: 0 });
    Object.defineProperty(proto, 'scrollWidth', saved[1] ?? { configurable: true, value: 0 });
  };
}

let restore = () => {};
afterEach(() => restore());

describe('SideScroll', () => {
  it('says nothing when everything fits', () => {
    restore = sized(500, 500);
    render(<SideScroll label="Coefficients"><table /></SideScroll>);
    expect(screen.queryByRole('region')).toBeNull();
    expect(screen.queryByText(/More columns/)).toBeNull();
  });

  it('names a wide table, lets it take focus, and says there is more to the right', () => {
    restore = sized(400, 900);
    render(<SideScroll label="Coefficients"><table /></SideScroll>);
    const region = screen.getByRole('region', { name: 'Coefficients, scrolls sideways' });
    expect(region.tabIndex).toBe(0);
    expect(screen.getByText(/More columns to the right/)).toBeTruthy();
    region.scrollLeft = 500;
    fireEvent.scroll(region);
    expect(screen.getByText('Scrolled to the last column.')).toBeTruthy();
  });
});
