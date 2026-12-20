// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Chart colours read from the tokens (tally.css) at draw time, so a chart
// follows the colour scheme. Series take the colours in their fixed order and
// never cycle: a ninth series is not given a made-up colour.

import { themeFromCss } from '@tally/charts';
import type { ChartTheme } from '@tally/charts';
import { useEffect, useState } from 'react';

export type ChartPalette = ChartTheme;

const read = (): ChartPalette => themeFromCss(document.documentElement);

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
