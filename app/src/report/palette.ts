// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Chart colours read from the tokens (tally.css) at draw time, so a chart
// follows the colour scheme. Series take the colours in their fixed order and
// never cycle: a ninth series is not given a made-up colour.

import { themeFromCss } from '@tally/charts';
import type { ChartTheme } from '@tally/charts';
import { useEffect, useState } from 'react';
import type { RefObject } from 'react';

export type ChartPalette = ChartTheme;

const read = (at?: Element | null): ChartPalette => themeFromCss(at ?? document.documentElement);

/**
 * The palette where the chart sits, read again whenever the colour scheme or
 * the reading page changes: a chart on a result kept light in the dark
 * scheme (reading.css) takes the light colours. Null until it is wanted:
 * reading it makes the browser settle the styles of the whole page.
 */
export function usePalette(at: RefObject<Element | null>, wanted: boolean): ChartPalette | null {
  const [palette, setPalette] = useState<ChartPalette | null>(null);
  useEffect(() => {
    if (!wanted) return;
    const again = () => setPalette(read(at.current));
    again();
    const observer = new MutationObserver(again);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-scheme', 'data-reading-page'] });
    return () => observer.disconnect();
  }, [at, wanted]);
  return palette;
}
