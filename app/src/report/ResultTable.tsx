// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A table from a result, set as a statistics table is set: figures to the
// right in tabular numerals, a merged first column, totals ruled off, and the
// group a crosstab's columns belong to spanning them.

import { useId, useLayoutEffect, useMemo, useRef, useState } from 'react';

import { Icon } from '../ui/icons.tsx';
import { copyTable } from './tableCopy.ts';
import { useCopy } from './useCopy.ts';

import { cx } from '../fairfold/cx.ts';
import type { TableBlock } from '../engine/types.ts';
import { SideScroll } from '../ui/SideScroll.tsx';
import { downThePage, headingsOver, tableCells } from './format.ts';
import { ariaSort, SortButton, sortPositions } from '../ui/SortHeading.tsx';
import type { Sort } from '../ui/SortHeading.tsx';
import { ENGINE_LANGUAGE, t } from '../i18n/index.ts';

/** Long words wrap at these widths, so a question asked in full, or a heading such as "High: Agree or Strongly agree", does not push the figures out of sight. */
const WRAP = {
  first: 'inline-block w-max max-w-60 whitespace-normal',
  /** Where two columns name the rows, they share about the same room, or a crosstab of two long questions shows one column of figures. */
  firstOfTwo: 'inline-block w-max max-w-44 whitespace-normal',
  second: 'inline-block w-max max-w-36 whitespace-normal',
  heading: 'inline-block w-max max-w-24 whitespace-normal',
  section: 'inline-block w-max max-w-xl whitespace-normal',
};

export function ResultTable({ block }: { block: TableBlock }) {
  const cells = useMemo(() => tableCells(block), [block]);
  const [sort, setSort] = useState<Sort | null>(null);
  const sortable = canSort(block);
  const order = sortable && sort ? sortedRows(block, sort) : block.rows.map((_, r) => r);
  // The first column names the rows, so it reads from the left whatever it holds.
  const numeric = block.columns.map((c, i) => i > 0 && c.format !== 'text');
  const titleId = useId();
  // A merged table names each group once, over the rows of it. The rows under it say the group again to a screen
  // reader, and what they hold ("% within c") names them too, so no row is read as figures alone.
  const merged = block.columns[0]?.merge === true;
  const group: string[] = [];
  if (merged) cells.forEach((row, r) => group.push(row[0] || (group[r - 1] ?? '')));
  const names = merged && numeric[1] === false ? 2 : 1;
  const over = headingsOver(block);
  const down = downThePage(block);
  // Where two columns name the rows, both stay put, the second beside the first, as long as that leaves most of the width for the figures (#417).
  const first = useRef<HTMLTableCellElement>(null);
  const [beside, setBeside] = useState<number | null>(null);
  useLayoutEffect(() => {
    const cell = first.current;
    const second = cell?.nextElementSibling as HTMLElement | null;
    const view = cell?.closest('table')?.parentElement;
    if (names < 2 || !cell || !second || !view || typeof ResizeObserver === 'undefined') return setBeside(null);
    const look = () => setBeside(cell.offsetWidth + second.offsetWidth <= view.clientWidth / 2 ? cell.offsetWidth : null);
    // The observer calls once at the start too, before anything is painted, and for all the tables of a Report together.
    const watch = new ResizeObserver(look);
    for (const element of [cell, second, view]) watch.observe(element);
    return () => watch.disconnect();
  }, [names, block]);
  const held = (i: number) => (i === 1 && beside !== null ? { left: beside } : undefined);

  return (
    <figure className="flex flex-col gap-2">
      {/* The title sits outside the scroller, so it stays in view when the columns scroll. */}
      <div className="flex items-baseline justify-between gap-x-4">
        {block.title ? (
          <p id={titleId} lang={ENGINE_LANGUAGE} className="min-w-0 text-sm font-semibold wrap-anywhere text-ink">
            {block.title}
          </p>
        ) : (
          <span />
        )}
        <CopyTable block={block} />
      </div>
      {down ? (
        <table lang={ENGINE_LANGUAGE} aria-labelledby={block.title ? titleId : undefined} className="w-max max-w-full border-separate border-spacing-0 text-sm">
          <tbody className="[&>tr:first-child>*]:border-t-2 [&>tr:first-child>*]:border-ink/80">
            {block.columns.map((c, i) => (
              <tr key={c.key} className="hover:bg-canvas">
                <th scope="row" className="py-1 pr-8 text-left font-medium">
                  {down[i]}
                </th>
                <td className="py-1 text-right whitespace-nowrap">{cells[0]![i]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <SideScroll label={block.title}>
          <table lang={ENGINE_LANGUAGE} aria-labelledby={block.title ? titleId : undefined} className="w-auto min-w-[min(100%,28rem)] border-separate border-spacing-0 text-sm">
            <thead>
              {over[0] && (
                <tr>
                  <td colSpan={over[0].from} />
                  {over.map((o) => (
                    <th key={o.from} scope="colgroup" colSpan={o.to - o.from} className="px-1 pb-0 text-center text-xs font-semibold text-muted">
                      <span className="block border-b border-divider px-2 pb-1">{o.text}</span>
                    </th>
                  ))}
                </tr>
              )}
              <tr>
                {block.columns.map((c, i) => {
                  return (
                    <th
                      key={c.key}
                      ref={i === 0 ? first : undefined}
                      style={held(i)}
                      scope="col"
                      aria-sort={ariaSort(sort, c.key)}
                      className={cx(
                        'border-b-2 border-ink/80 align-bottom text-xs font-semibold whitespace-nowrap text-muted first:pl-0',
                        // Where no column has a name there is only the line over the first row.
                        block.columns.some((k) => k.label) ? 'py-1.5' : 'py-0 leading-none',
                        names > 1 ? 'px-3' : 'px-4',
                        numeric[i] ? 'text-right' : 'text-left',
                        // The first column names the rows, so it stays put while the rest scroll.
                        i === 0 ? 'sticky left-0 z-10 bg-surface' : held(i) && 'sticky z-10 bg-surface',
                      )}
                    >
                      {sortable ? (
                        <SortButton label={c.label} sort={sort} sortKey={c.key} onSort={setSort} alignEnd={numeric[i]} wrap={WRAP[i ? 'heading' : names > 1 ? 'firstOfTwo' : 'first']} />
                      ) : (
                        <span className={cx('relative', WRAP[i ? 'heading' : names > 1 ? 'firstOfTwo' : 'first'])}>{c.label || (i < names && <span className="sr-only">{t('What the row holds')}</span>)}</span>
                      )}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {order.map((r) => {
                const row = cells[r]!;
                const total = block.rows[r]?.['_total'] === true;
                const firstTotal = total && block.rows[r - 1]?.['_total'] !== true;
                if (block.rows[r]?.['_section'] === true)
                  return (
                    <tr key={r}>
                      <th scope="colgroup" colSpan={row.length} className={cx('pb-1 text-left font-semibold', r > 0 && 'pt-4')}>
                        <span className={cx('sticky left-0', WRAP.section)}>{row[0]}</span>
                      </th>
                    </tr>
                  );
                const groupStart = block.columns[0]?.merge && row[0] !== '' && r > 0;
                return (
                  <tr key={r} className={cx('group hover:bg-canvas', total && 'font-semibold')}>
                    {row.map((text, i) => {
                      const Cell = i < names ? 'th' : 'td';
                      return (
                        <Cell
                          key={i}
                          style={held(i)}
                          {...(i < names ? { scope: 'row' } : {})}
                          className={cx(
                            names > 1 ? 'px-3 py-1.5 align-top whitespace-nowrap first:pl-0' : 'px-4 py-1.5 whitespace-nowrap first:pl-0',
                            i === 0 ? 'sticky left-0 z-10 bg-surface text-left font-medium group-hover:bg-canvas' : i < names && !total ? 'font-normal' : '',
                            held(i) && 'sticky z-10 bg-surface group-hover:bg-canvas',
                            numeric[i] ? 'text-right' : 'text-left',
                            firstTotal ? 'border-t border-ink/60' : groupStart ? 'border-t border-divider' : '',
                          )}
                        >
                          {i === 0 ? (
                            <span className={WRAP[names > 1 ? 'firstOfTwo' : 'first']}>{text || (group[r] && <span className="sr-only">{group[r]}</span>)}</span>
                          ) : i < names ? (
                            <span className={WRAP.second}>{text}</span>
                          ) : (
                            text
                          )}
                        </Cell>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </SideScroll>
      )}
      {block.footnotes && block.footnotes.length > 0 && (
        <figcaption lang={ENGINE_LANGUAGE} className="flex flex-col gap-0.5 border-t border-divider pt-2 text-xs text-muted">
          {block.footnotes.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </figcaption>
      )}
    </figure>
  );
}

/** Copies the table so it pastes into Word as a table, ruled as here, or into a spreadsheet as cells (#25). */
function CopyTable({ block }: { block: TableBlock }) {
  const [copied, copy] = useCopy();
  return (
    <button
      type="button"
      onClick={() => {
        copy(() => copyTable(block));
      }}
      // The name starts with the words shown, as speech recognition users say them.
      aria-label={copied ? t('Copied table: {name}', { name: block.title || t('the table') }) : t('Copy table: {name}', { name: block.title || t('the table') })}
      className="inline-flex min-h-target shrink-0 items-center gap-1.5 rounded-md px-1 text-xs text-muted hover:text-ink"
    >
      <Icon name={copied ? 'check' : 'copy'} className="size-3.5" />
      <span aria-live="polite">{copied ? t('Copied') : t('Copy table')}</span>
    </button>
  );
}

/**
 * A result table sorts by a click on its column headings (#154): ascending,
 * then descending, then back to the order the engine gave. Not a
 * table with merged cells, whose groups a sort would break, nor one too
 * short to need it. Totals stay at the foot.
 */
export function canSort(block: TableBlock): boolean {
  return !block.columns.some((c) => c.merge) && block.rows.filter((r) => r['_total'] !== true).length >= 3;
}

/** Row positions in the sorted order: missing values last either way, ties in the engine's order, totals at the foot. */
export function sortedRows(block: TableBlock, { key, dir }: Sort): number[] {
  const all = block.rows.map((_, r) => r);
  const body = all.filter((r) => block.rows[r]!['_total'] !== true);
  const totals = all.filter((r) => block.rows[r]!['_total'] === true);
  const sorted = sortPositions(body.length, (i) => block.rows[body[i]!]![key], dir).map((i) => body[i]!);
  return [...sorted, ...totals];
}
