// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart from a result, drawn by @tally/charts (packages/charts) at the
// width of its card in the current colour scheme, with its legend in words.

import { chartFooter, chartTable, describeChart, drawChart } from '@tally/charts';
import type { Chart, LegendEntry } from '@tally/charts';
import { DropdownMenu } from 'radix-ui';
import { useEffect, useRef, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { chartPicture, svgToPng } from './exportImages.ts';
import { saveMade } from './saveFile.ts';

import { usePalette } from './palette.ts';

export function ResultChart({ chart }: { chart: Chart }) {
  const holder = useRef<HTMLDivElement>(null);
  const palette = usePalette(holder);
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
      <div className="flex flex-wrap items-start gap-x-2">
        <Behind chart={chart} />
        <SaveChart chart={chart} />
      </div>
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

const fileSafe = (s: string) => s.replace(/[^A-Za-z0-9 ._()-]+/g, '_').trim().slice(0, 80) || 'chart';

/** Saves the chart as a picture: SVG to edit or scale, PNG at twice its size to paste (#25). Drawn in the light colours, legend included. */
function SaveChart({ chart }: { chart: Chart }) {
  const { say } = useStore();
  const [busy, setBusy] = useState(false);

  async function save(format: 'svg' | 'png') {
    setBusy(true);
    try {
      const picture = chartPicture(chart);
      if (!picture) throw new Error('This chart could not be drawn as a picture.');
      const blob =
        format === 'svg'
          ? new Blob([`<?xml version="1.0" encoding="UTF-8"?>\n${picture.svg}`], { type: 'image/svg+xml' })
          : await (await fetch(await svgToPng(picture.svg, picture.width, picture.height))).blob();
      const name = `${fileSafe(chart.headline ?? chart.title)}.${format}`;
      const told = await saveMade(blob, name, format === 'svg' ? { name: 'SVG picture', extensions: ['svg'] } : { name: 'PNG picture', extensions: ['png'] });
      if (told) say(told, 'success');
    } catch (error) {
      say(error instanceof Error ? error.message : 'The picture was not saved.', 'danger');
    } finally {
      setBusy(false);
    }
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="inline-flex min-h-target items-center gap-1.5 rounded-md px-1 text-sm text-muted hover:text-ink" aria-busy={busy || undefined}>
        Save chart
        <Icon name="chevron" className="size-3.5 rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={4} className="z-50 w-64 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          <DropdownMenu.Item onSelect={() => void save('svg')} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
            <span className="text-sm">
              SVG picture <span className="text-muted">.svg</span>
            </span>
            <span className="text-xs text-muted">Sharp at any size; edits in Inkscape or Illustrator.</span>
          </DropdownMenu.Item>
          <DropdownMenu.Item onSelect={() => void save('png')} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
            <span className="text-sm">
              PNG picture <span className="text-muted">.png</span>
            </span>
            <span className="text-xs text-muted">At twice screen size, for documents and slides.</span>
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
