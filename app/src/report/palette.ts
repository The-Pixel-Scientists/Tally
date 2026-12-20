// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Chart colours read from the tokens (tally.css) at draw time, so a chart
// follows the colour scheme. Series take the colours in their fixed order and
// never cycle: a ninth series is not given a made-up colour.

import { useEffect, useState } from 'react';

export interface ChartPalette {
  series: string[];
  mark: string;
  ink: string;
  muted: string;
  grid: string;
  surface: string;
  diverge: [string, string, string];
}

function read(): ChartPalette {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(`--color-${name}`).trim() || '#888888';
  return {
    series: Array.from({ length: 8 }, (_, i) => v(`series-${i + 1}`)),
    mark: v('mark'),
    ink: v('ink'),
    muted: v('muted'),
    grid: v('grid'),
    surface: v('surface'),
    diverge: [v('diverge-low'), v('diverge-mid'), v('diverge-high')],
  };
}

/** The palette, read again whenever the page's colour scheme changes. */
export function usePalette(): ChartPalette {
  const [palette, setPalette] = useState(read);
  useEffect(() => {
    const observer = new MutationObserver(() => setPalette(read()));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-scheme'] });
    return () => observer.disconnect();
  }, []);
  return palette;
}
