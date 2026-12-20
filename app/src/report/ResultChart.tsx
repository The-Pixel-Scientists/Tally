// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart from a result, drawn by @tally/charts (packages/charts) at the
// width of its card in the current colour scheme, with its legend in words.

import { chartFooter, chartTable, describeChart, drawChart } from '@tally/charts';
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

  const footer = chartFooter(chart);
  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex flex-col gap-1">
        {chart.headline && <span className="text-base font-semibold text-balance">{chart.headline}</span>}
        {chart.headline && chart.subtitle && <span className="text-sm text-muted">{chart.subtitle}</span>}
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <span className={chart.headline ? 'text-sm text-muted' : 'text-sm font-semibold'}>{chart.title}</span>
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
        </div>
      </figcaption>
      <div ref={holder} className="tally-chart min-h-10 w-full text-muted" />
      {'note' in chart && chart.note ? <p className="text-xs text-muted">{chart.note}</p> : null}
      {!chart.headline && chart.subtitle && <p className="text-xs text-muted">{chart.subtitle}</p>}
      {footer && <p className="text-xs text-muted">{footer}</p>}
      <Behind chart={chart} />
    </figure>
  );
}

/** The words and numbers behind the chart, one keypress away for anyone who cannot see it. */
function Behind({ chart }: { chart: Chart }) {
  const table = chartTable(chart);
  return (
    <details className="group rounded-md text-sm">
      <summary className="inline-flex min-h-target cursor-pointer items-center gap-1.5 rounded-md px-1 text-muted marker:content-none hover:text-ink">
        <span aria-hidden="true" className="inline-block transition-transform duration-(--motion-fast) group-open:rotate-90">
          ›
        </span>
        Description and data
      </summary>
      <div className="flex flex-col gap-3 pt-2 pl-4">
        <p>{describeChart(chart)}</p>
        {table && (
          <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label={`Data for ${chart.title}`}>
            <table className="border-collapse text-sm tabular-nums">
              <caption className="sr-only">Figures in the chart: {table.caption}</caption>
              <thead>
                <tr>
                  {table.columns.map((c, i) => (
                    <th key={i} scope="col" className={`border-b border-ink px-3 py-1.5 text-xs font-semibold text-muted ${i === 0 ? 'text-left' : 'text-right'}`}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((r, ri) => (
                  <tr key={ri} className="border-b border-divider">
                    {r.map((cell, ci) =>
                      ci === 0 ? (
                        <th key={ci} scope="row" className="px-3 py-1.5 text-left font-normal">
                          {cell}
                        </th>
                      ) : (
                        <td key={ci} className="px-3 py-1.5 text-right">
                          {cell}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
            {table.note && <p className="pt-1 text-xs text-muted">{table.note}</p>}
          </div>
        )}
      </div>
    </details>
  );
}
