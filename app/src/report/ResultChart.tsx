// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart from a result, drawn by @tally/charts (packages/charts) at the
// width of its card in the current colour scheme, with its legend in words.

import { drawChart } from '@tally/charts';
import type { Chart, LegendEntry } from '@tally/charts';
import { useEffect, useRef, useState } from 'react';

import { usePalette } from './palette.ts';

export function ResultChart({ chart }: { chart: Chart }) {
  const holder = useRef<HTMLDivElement>(null);
  const palette = usePalette();
  const [width, setWidth] = useState(0);
  const [legend, setLegend] = useState<LegendEntry[]>([]);

  useEffect(() => {
    const el = holder.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry?.contentRect.width ?? 0)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const el = holder.current;
    if (!el || width < 80) return;
    const drawn = drawChart(chart, { theme: palette, width: Math.min(width, 760) });
    setLegend(drawn.legend);
    if (!drawn.svg) return;
    el.replaceChildren(drawn.svg);
    return () => drawn.svg?.remove();
  }, [chart, palette, width]);

  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="text-sm font-semibold">{chart.title}</span>
        {legend.length > 0 && (
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="Legend">
            {legend.map((l) => (
              <li key={l.name} className="inline-flex items-center gap-1.5">
                {l.line ? (
                  <span aria-hidden="true" className="w-4 border-t-2" style={{ borderColor: l.colour, borderTopStyle: l.line }} />
                ) : (
                  <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: l.colour }} />
                )}
                {l.name}
              </li>
            ))}
          </ul>
        )}
      </figcaption>
      <div ref={holder} className="tally-chart min-h-10 w-full text-muted" />
      {'note' in chart && chart.note ? <p className="text-xs text-muted">{chart.note}</p> : null}
    </figure>
  );
}
