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
 * scheme (reading.css) takes the light colours.
 */
export function usePalette(at?: RefObject<Element | null>): ChartPalette {
  const [palette, setPalette] = useState(() => read(at?.current));
  useEffect(() => {
    const again = () => setPalette(read(at?.current));
    again();
    const observer = new MutationObserver(again);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-scheme', 'data-reading-page'] });
    return () => observer.disconnect();
  }, [at]);
  return palette;
}
