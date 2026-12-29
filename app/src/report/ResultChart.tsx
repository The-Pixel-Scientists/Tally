// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A chart from a result, drawn by @tally/charts (packages/charts) at the
// width of its card in the current colour scheme, with its legend in words.

import { SIZES, applyEdits, chartFooter, chartTable, describeChart, drawChart, keepTipsIn } from '@tally/charts';
import type { Chart, ChartEdits, ChartSize, LegendEntry } from '@tally/charts';
import { DropdownMenu } from 'radix-ui';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';

import { TIMES, useReading } from '../app/reading.ts';
import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { ChartEditor } from './ChartEditor.tsx';
import { chartPicture, dataUrlBytes, svgToPng, wholePicture } from './exportImages.ts';
import { chartReport, savePdf } from './exportPdf.ts';
import { fileName, pickSavePath, saveMade } from './saveFile.ts';
import { inDesktop } from '../shell/desktop.ts';

import { usePalette } from './palette.ts';
import { copyPicture, useCopy } from './useCopy.ts';
import { ENGINE_LANGUAGE, t } from '../i18n/index.ts';

/** A chart in the Report can be changed (#87): its edits, and how to save new ones. */
export interface ChartEditing {
  edits: ChartEdits | undefined;
  save: (edits: ChartEdits | null) => Promise<boolean>;
}

export function ResultChart({ chart: described, editing }: { chart: Chart; editing?: ChartEditing }) {
  const edits = editing?.edits;
  const { chart, missed } = useMemo(() => applyEdits(described, edits), [described, edits]);
  const [editorOpen, setEditorOpen] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [legend, setLegend] = useState<LegendEntry[]>([]);

  useEffect(() => {
    const el = holder.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry?.contentRect.width ?? 0)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // A long report draws each chart as it comes near the window, not all of
  // them at once when the Report opens: a hundred charts drawn together held
  // the window for a second. Once drawn, a chart stays drawn.
  const [near, setNear] = useState(() => typeof IntersectionObserver === 'undefined');
  useEffect(() => {
    const el = holder.current;
    if (!el || near) return;
    // Watched against the column that scrolls (the Report marks its own), so the margin reaches past its edges.
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) setNear(true);
      },
      { root: el.closest<HTMLElement>('[data-scroll-root]'), rootMargin: '800px 0px' },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [near]);

  const palette = usePalette(holder, near);
  const times = TIMES[useReading().size];

  useEffect(() => {
    const el = holder.current;
    if (!el || !near || !palette || width < 80) return;
    // Drawn for less room and shown larger, so that its words grow with the rest of the page and still have their places.
    const drawn = drawChart(chart, { theme: palette, width: Math.min(Math.floor(width / times), 760) });
    setLegend(drawn.legend);
    if (!drawn.svg) return;
    if (times > 1) for (const side of ['width', 'height']) drawn.svg.setAttribute(side, String(Number(drawn.svg.getAttribute(side)) * times));
    el.replaceChildren(drawn.svg);
    const free = keepTipsIn(drawn.svg, el);
    return () => {
      free();
      drawn.svg?.remove();
    };
  }, [chart, palette, width, near, times]);

  const footer = chartFooter(chart);
  return (
    <figure className="flex flex-col gap-2">
      <figcaption lang={ENGINE_LANGUAGE} className="flex flex-col gap-1">
        {chart.headline && <span className="text-base font-semibold text-balance">{chart.headline}</span>}
        {chart.headline && chart.subtitle && <span className="text-sm text-muted">{chart.subtitle}</span>}
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <span className={chart.headline ? 'text-sm text-muted' : 'text-sm font-semibold'}>{chart.title}</span>
          {legend.length > 0 && (
            <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label={t('Legend')}>
              {legend.map((l) => (
                <li key={l.name} className="inline-flex items-center gap-1.5">
                  {l.line ? (
                    <span aria-hidden="true" className="w-4 border-t-2" style={{ borderColor: l.colour, borderTopStyle: l.line }} />
                  ) : (
                    <span aria-hidden="true" className="size-2.5 rounded-[3px]" style={{ background: l.colour, opacity: l.opacity }} />
                  )}
                  {l.name}
                </li>
              ))}
            </ul>
          )}
        </div>
      </figcaption>
      <ChartKeys chart={chart}>
        <div ref={holder} className="tally-chart min-h-10 w-full text-muted" style={near ? undefined : { minHeight: '20rem' }} />
      </ChartKeys>
      {'note' in chart && chart.note ? <p className="text-xs text-muted">{chart.note}</p> : null}
      {'letters_note' in chart && chart.letters_note && (chart.kind === 'dots' ? chart.rows.some((r) => r.letters) : chart.letters?.length) ? <p className="text-xs text-muted">{chart.letters_note}</p> : null}
      {!chart.headline && chart.subtitle && <p className="text-xs text-muted">{chart.subtitle}</p>}
      {footer && <p className="text-xs text-muted">{footer}</p>}
      {missed.length > 0 && (
        <p className="text-xs text-muted">
          <span className="font-semibold">{t('Not kept from your changes: ')}</span>
          {missed.join('; ')}.
        </p>
      )}
      <div className="flex flex-wrap items-start gap-x-2">
        <Behind chart={chart} />
        {editing && (
          <button type="button" onClick={() => setEditorOpen(true)} className="inline-flex min-h-target items-center gap-1.5 rounded-md px-1 text-sm text-muted hover:text-ink">
            {edits ? t('Edit chart (changed)') : t('Edit chart')}
          </button>
        )}
        <CopyChart chart={chart} size={edits?.size} />
        <SaveChart chart={chart} size={edits?.size} />
      </div>
      {editing && editorOpen && <ChartEditor chart={described} edits={edits} onSave={editing.save} onClose={() => setEditorOpen(false)} />}
    </figure>
  );
}

/**
 * Moving through a chart by keyboard (#89). The chart takes focus; the arrow
 * keys step through its values, as the data table behind it holds them, and
 * each is shown under the chart and read out. Left and Right move along the
 * categories or points, Up and Down between the series, Home and End to the
 * ends. Nothing moves or animates, so it reads the same with reduced motion.
 */
function ChartKeys({ chart, children }: { chart: Chart; children: ReactNode }) {
  const table = useMemo(() => chartTable(chart), [chart]);
  const [at, setAt] = useState<[number, number] | null>(null);
  const shown = useId();
  if (!table || table.rows.length === 0 || table.columns.length < 2) return <>{children}</>;
  const rows = table.rows.length;
  const cols = table.columns.length - 1;
  const [r, c] = at ?? [0, 1];
  const row = table.rows[r]!;
  const words = `${row[0]}${cols > 1 ? `, ${table.columns[c]}` : ''}: ${row[c] || t('no value')}. ${t('{n} of {all}.', { n: r + 1, all: rows })}`;

  function keys(event: KeyboardEvent<HTMLDivElement>) {
    const moves: Record<string, [number, number]> = {
      ArrowRight: [Math.min(rows - 1, r + 1), c],
      ArrowLeft: [Math.max(0, r - 1), c],
      ArrowDown: cols > 1 ? [r, Math.min(cols, c + 1)] : [Math.min(rows - 1, r + 1), c],
      ArrowUp: cols > 1 ? [r, Math.max(1, c - 1)] : [Math.max(0, r - 1), c],
      Home: [0, c],
      End: [rows - 1, c],
    };
    const to = moves[event.key];
    if (to) {
      event.preventDefault();
      setAt(to);
    } else if (event.key === 'Escape' && at) {
      event.preventDefault();
      setAt(null);
    }
  }

  return (
    <div className="flex flex-col gap-1">
      <div
        tabIndex={0}
        role="group"
        aria-roledescription={t('chart')}
        aria-label={t('{title}. Use the arrow keys to read its values.', { title: chart.title })}
        aria-describedby={at ? shown : undefined}
        onKeyDown={keys}
        onFocus={() => setAt((now) => now ?? [0, 1])}
        onBlur={() => setAt(null)}
        className="rounded-md focus-visible:outline-(length:--focus-ring-width) focus-visible:outline-offset-(length:--focus-ring-offset) focus-visible:outline-focus focus-visible:outline-solid"
      >
        {children}
      </div>
      <p id={shown} aria-live="polite" className={at ? 'text-sm font-medium text-ink' : 'sr-only'}>
        {at ? words : ''}
      </p>
    </div>
  );
}

/** The words and numbers behind the chart, one keypress away for anyone who cannot see it. */
function Behind({ chart }: { chart: Chart }) {
  const [open, setOpen] = useState(false); // worked out once it is asked for: a long Report has a hundred of these
  const table = useMemo(() => (open ? chartTable(chart) : null), [chart, open]);
  return (
    <details className="group rounded-md text-sm" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="inline-flex min-h-target cursor-pointer items-center gap-1.5 rounded-md px-1 text-muted marker:content-none hover:text-ink">
        <span aria-hidden="true" className="inline-block transition-transform duration-(--motion-fast) group-open:rotate-90">
          ›
        </span>
        {t('Description and data')}
      </summary>
      <div className="flex flex-col gap-3 pt-2 pl-4">
        {open && <p lang={ENGINE_LANGUAGE}>{describeChart(chart)}</p>}
        {table && (
          <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label={t('Data for {title}', { title: chart.title })}>
            <table lang={ENGINE_LANGUAGE} className="border-collapse text-sm tabular-nums">
              <caption className="sr-only">{t('Figures in the chart: {title}', { title: table.caption })}</caption>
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

/** Written plain: 1920, not 1,920. */
const pixels = (size: ChartSize) => ({ width: String(SIZES[size].frame?.width), height: String(SIZES[size].frame?.height) });

const fileSafe = (s: string) => s.replace(/[^A-Za-z0-9 ._()-]+/g, '_').trim().slice(0, 80) || 'chart';

/** The chart as a PNG, in the light colours with its legend, twice the size it is seen at or in the frame chosen for it. */
async function chartPng(chart: Chart, size?: ChartEdits['size']): Promise<Blob> {
  const made = SIZES[size ?? 'report'];
  const picture = wholePicture(chart, made.width);
  if (!picture) throw new Error(t('This chart could not be drawn as a picture.'));
  try {
    return new Blob([dataUrlBytes(await svgToPng(picture.svg, picture.width, picture.height, made.frame))], { type: 'image/png' });
  } catch {
    throw new Error(t('This chart could not be drawn as a picture.'));          // what a web view says of it is no help to anybody
  }
}

/** Puts the chart on the clipboard, to be pasted where it is wanted. */
function CopyChart({ chart, size }: { chart: Chart; size?: ChartEdits['size'] }) {
  const [copied, copy] = useCopy();
  return (
    <button
      type="button"
      onClick={() => copy(() => copyPicture(chartPng(chart, size)), t('The chart could not be copied here. Save chart makes a picture of it that you can put anywhere.'))}
      className="inline-flex min-h-target items-center gap-1.5 rounded-md px-1 text-sm text-muted hover:text-ink"
    >
      <Icon name={copied ? 'check' : 'copy'} className="size-3.5" />
      <span aria-live="polite">{copied ? t('Copied') : t('Copy chart')}</span>
    </button>
  );
}

/** Saves the chart as a picture: SVG to edit or scale, PNG at twice its size to paste (#25). Drawn in the light colours, legend included. */
function SaveChart({ chart, size }: { chart: Chart; size?: ChartEdits['size'] }) {
  const { say } = useStore();
  const [busy, setBusy] = useState(false);

  async function save(format: 'svg' | 'png' | 'pdf') {
    setBusy(true);
    try {
      const { width } = SIZES[size ?? 'report'];
      const picture = format === 'pdf' ? chartPicture(chart, undefined, width) : wholePicture(chart, width);
      if (!picture) throw new Error(t('This chart could not be drawn as a picture.'));
      if (format === 'pdf') {
        // Laid out by the desktop app's Typst, tagged, with the description the screen reader reads (#25).
        const path = await pickSavePath(`${fileSafe(chart.headline ?? chart.title)}.pdf`, { name: t('PDF document'), extensions: ['pdf'] });
        if (!path) return;
        say(t('Saved {name}.', { name: fileName(await savePdf(chartReport(chart, picture.svg), path)) }), 'success');
        return;
      }
      const blob =
        format === 'svg'
          ? new Blob([`<?xml version="1.0" encoding="UTF-8"?>\n${picture.svg}`], { type: 'image/svg+xml' })
          : await chartPng(chart, size);
      const name = `${fileSafe(chart.headline ?? chart.title)}.${format}`;
      const told = await saveMade(blob, name, format === 'svg' ? { name: t('SVG picture'), extensions: ['svg'] } : { name: t('PNG picture'), extensions: ['png'] });
      if (told) say(told, 'success');
    } catch (error) {
      say(error instanceof Error ? error.message : t('The picture was not saved.'), 'danger');
    } finally {
      setBusy(false);
    }
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="inline-flex min-h-target items-center gap-1.5 rounded-md px-1 text-sm text-muted hover:text-ink" aria-busy={busy || undefined}>
        {t('Save chart')}
        <Icon name="chevron" className="size-3.5 rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content collisionPadding={8} align="start" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto w-64 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          <DropdownMenu.Item onSelect={() => void save('svg')} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
            <span className="text-sm">
              {t('SVG picture')} <span className="text-muted">.svg</span>
            </span>
            <span className="text-xs text-muted">{t('Sharp at any size; edits in Inkscape or Illustrator.')}</span>
          </DropdownMenu.Item>
          <DropdownMenu.Item onSelect={() => void save('png')} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
            <span className="text-sm">
              {t('PNG picture')} <span className="text-muted">.png</span>
            </span>
            <span className="text-xs text-muted">{size && SIZES[size].frame ? size === 'slide' ? t('{width} by {height} pixels, for a slide.', pixels(size)) : t('{width} by {height} pixels, for a social post.', pixels(size)) : t('At twice screen size, for documents and slides.')}</span>
          </DropdownMenu.Item>
          {inDesktop() && (
            <DropdownMenu.Item onSelect={() => void save('pdf')} className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken">
              <span className="text-sm">
                PDF <span className="text-muted">.pdf</span>
              </span>
              <span className="text-xs text-muted">{t('One page, sharp at any size, tagged for screen readers.')}</span>
            </DropdownMenu.Item>
          )}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
