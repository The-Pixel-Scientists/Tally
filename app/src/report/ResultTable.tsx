// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A table from a result, set as a statistics table is set: figures to the
// right in tabular numerals, a merged first column, totals ruled off, and the
// group a crosstab's columns belong to spanning them.

import { useId, useState } from 'react';

import { Icon } from '../ui/icons.tsx';
import { copyTable } from './tableCopy.ts';

import { cx } from '../fairfold/cx.ts';
import type { TableBlock } from '../engine/types.ts';
import { SideScroll } from '../ui/SideScroll.tsx';
import { tableCells } from './format.ts';

export function ResultTable({ block }: { block: TableBlock }) {
  const cells = tableCells(block);
  // The first column names the rows, so it reads from the left whatever it holds.
  const numeric = block.columns.map((c, i) => i > 0 && c.format !== 'text');
  const titleId = useId();
  const spannerFrom = block.spanner ? block.columns.findIndex((c, i) => i > 0 && c.format !== 'text') : -1;

  return (
    <figure className="flex flex-col gap-2">
      {/* The title sits outside the scroller, so it stays in view when the columns scroll. */}
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        {block.title ? (
          <p id={titleId} className="text-sm font-semibold text-ink">
            {block.title}
          </p>
        ) : (
          <span />
        )}
        <CopyTable block={block} />
      </div>
      <SideScroll label={block.title}>
        <table aria-labelledby={block.title ? titleId : undefined} className="w-auto min-w-[min(100%,28rem)] border-separate border-spacing-0 text-sm">
          <thead>
            {block.spanner && spannerFrom > 0 && (
              <tr>
                <td colSpan={spannerFrom} />
                <th scope="colgroup" colSpan={block.columns.length - spannerFrom} className="border-b border-divider px-3 pb-1 text-center text-xs font-semibold text-muted">
                  {block.spanner}
                </th>
              </tr>
            )}
            <tr>
              {block.columns.map((c, i) => (
                <th
                  key={c.key}
                  scope="col"
                  className={cx(
                    'border-b-2 border-ink/80 px-4 py-1.5 align-bottom text-xs font-semibold whitespace-nowrap text-muted first:pl-0',
                    numeric[i] ? 'text-right' : 'text-left',
                    // The first column names the rows, so it stays put while the rest scroll.
                    i === 0 && 'sticky left-0 z-10 bg-surface',
                  )}
                >
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {cells.map((row, r) => {
              const total = block.rows[r]?.['_total'] === true;
              const firstTotal = total && block.rows[r - 1]?.['_total'] !== true;
              const groupStart = block.columns[0]?.merge && row[0] !== '' && r > 0;
              return (
                <tr key={r} className={cx('group hover:bg-canvas', total && 'font-semibold')}>
                  {row.map((text, i) => {
                    const Cell = i === 0 ? 'th' : 'td';
                    return (
                      <Cell
                        key={i}
                        {...(i === 0 ? { scope: 'row' } : {})}
                        className={cx(
                          'px-4 py-1.5 whitespace-nowrap first:pl-0',
                          i === 0 ? 'sticky left-0 z-10 bg-surface text-left font-medium group-hover:bg-canvas' : '',
                          numeric[i] ? 'text-right' : 'text-left',
                          firstTotal ? 'border-t border-ink/60' : groupStart ? 'border-t border-divider' : '',
                        )}
                      >
                        {text}
                      </Cell>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </SideScroll>
      {block.footnotes && block.footnotes.length > 0 && (
        <figcaption className="flex flex-col gap-0.5 border-t border-divider pt-2 text-xs text-muted">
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
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        void copyTable(block).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1600);
        });
      }}
      aria-label={copied ? `Copied ${block.title || 'the table'}` : `Copy ${block.title || 'the table'}`}
      className="inline-flex min-h-target items-center gap-1.5 rounded-md px-1 text-xs text-muted hover:text-ink"
    >
      <Icon name={copied ? 'check' : 'copy'} className="size-3.5" />
      <span aria-live="polite">{copied ? 'Copied' : 'Copy table'}</span>
    </button>
  );
}
