// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The cases, one row each, in a grid that draws only what is in view and asks
// the engine for rows a window at a time, so a file of a million cases scrolls
// as easily as one of a hundred. It is an ARIA grid: arrow keys move between
// cells, Home and End go along a row, Page Up and Page Down move a screenful.

import { useVirtualizer } from '@tanstack/react-virtual';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { Cell, DataFile } from '../engine/types.ts';
import { MeasureIcon } from '../ui/icons.tsx';
import { cellText } from './labels.ts';

const ROW = 30;
const PAGE = 200;
const NUMBER_COL = 64;

function widthOf(file: DataFile, name: string): number {
  const v = file.variables.find((x) => x.name === name);
  if (!v) return 120;
  const longest = Math.max(v.name.length, ...Object.values(v.values).map((l) => l.length * 0.8), v.type === 'text' ? 14 : 8);
  return Math.min(220, Math.max(96, Math.round(longest * 8 + 40)));
}

export function DataGrid({ file, labels }: { file: DataFile; labels: boolean }) {
  const { engine, say } = useStore();
  const scroller = useRef<HTMLDivElement>(null);
  const [pages, setPages] = useState<Map<number, Cell[][]>>(new Map());
  const asked = useRef(new Set<number>());
  const [active, setActive] = useState<[number, number]>([0, 0]);
  const cols = file.variables.map((v) => v.name);
  const widths = cols.map((c) => widthOf(file, c));
  const total = NUMBER_COL + widths.reduce((a, b) => a + b, 0);

  useEffect(() => {
    setPages(new Map());
    asked.current = new Set();
    setActive([0, 0]);
    scroller.current?.scrollTo({ top: 0, left: 0 });
  }, [file.id, file.changed_at]);

  const rows = useVirtualizer({ count: file.rows, getScrollElement: () => scroller.current, estimateSize: () => ROW, overscan: 12 });
  const columns = useVirtualizer({ horizontal: true, count: cols.length, getScrollElement: () => scroller.current, estimateSize: (i) => widths[i] ?? 120, overscan: 4 });

  const need = useCallback(
    (page: number) => {
      if (!engine || asked.current.has(page)) return;
      asked.current.add(page);
      engine.rows(file.id, { offset: page * PAGE, limit: PAGE, first: 0, count: cols.length }).then(
        (w) => setPages((m) => new Map(m).set(page, w.rows)),
        (error: unknown) => {
          asked.current.delete(page);
          say(error instanceof Error ? error.message : 'The rows did not load.', 'danger');
        },
      );
    },
    [engine, file.id, cols.length, say],
  );

  const virtualRows = rows.getVirtualItems();
  const firstPage = Math.floor((virtualRows[0]?.index ?? 0) / PAGE);
  const lastPage = Math.floor((virtualRows.at(-1)?.index ?? 0) / PAGE);
  useEffect(() => {
    for (let p = firstPage; p <= lastPage; p++) need(p);
  }, [firstPage, lastPage, need]);

  const cell = (r: number, c: number): Cell | undefined => pages.get(Math.floor(r / PAGE))?.[r % PAGE]?.[c];

  function move(event: KeyboardEvent<HTMLDivElement>) {
    const [r, c] = active;
    const screen = Math.max(1, Math.floor((scroller.current?.clientHeight ?? 300) / ROW) - 2);
    const next: Record<string, [number, number]> = {
      ArrowDown: [r + 1, c],
      ArrowUp: [r - 1, c],
      ArrowRight: [r, c + 1],
      ArrowLeft: [r, c - 1],
      Home: event.ctrlKey || event.metaKey ? [0, 0] : [r, 0],
      End: event.ctrlKey || event.metaKey ? [file.rows - 1, cols.length - 1] : [r, cols.length - 1],
      PageDown: [r + screen, c],
      PageUp: [r - screen, c],
    };
    const to = next[event.key];
    if (!to) return;
    event.preventDefault();
    const target: [number, number] = [Math.min(file.rows - 1, Math.max(0, to[0])), Math.min(cols.length - 1, Math.max(0, to[1]))];
    setActive(target);
    rows.scrollToIndex(target[0], { align: 'auto' });
    columns.scrollToIndex(target[1], { align: 'auto' });
  }

  const activeId = `cell-${active[0]}-${active[1]}`;

  return (
    <div
      ref={scroller}
      role="grid"
      aria-label={`Cases in ${file.name}`}
      aria-rowcount={file.rows + 1}
      aria-colcount={cols.length + 1}
      aria-activedescendant={activeId}
      tabIndex={0}
      onKeyDown={move}
      className="relative min-h-0 flex-1 overflow-auto focus-visible:-outline-offset-3"
    >
      <div style={{ height: rows.getTotalSize() + ROW + 1, width: total }} className="relative">
        {/* Column headings stay in view at the top. */}
        <div role="row" aria-rowindex={1} className="sticky top-0 z-20 flex border-b border-divider bg-surface/95 backdrop-blur-sm" style={{ height: ROW + 1, width: total }}>
          <div role="columnheader" aria-colindex={1} className="sticky left-0 z-10 flex items-center justify-end border-r border-divider bg-surface px-3 text-xs text-muted" style={{ width: NUMBER_COL }}>
            <span className="sr-only">Case</span>#
          </div>
          <div className="relative" style={{ width: columns.getTotalSize() }}>
            {columns.getVirtualItems().map((col) => {
              const v = file.variables[col.index]!;
              return (
                <div
                  key={col.key}
                  role="columnheader"
                  aria-colindex={col.index + 2}
                  title={v.label || undefined}
                  className={cx('absolute top-0 flex h-full items-center gap-1.5 border-r border-divider px-3 text-sm font-semibold', active[1] === col.index && 'bg-accent-soft')}
                  style={{ left: col.start, width: col.size }}
                >
                  <MeasureIcon measure={v.measure} />
                  <span className="truncate">{v.name}</span>
                </div>
              );
            })}
          </div>
        </div>

        {virtualRows.map((row) => {
          const loaded = pages.has(Math.floor(row.index / PAGE));
          return (
            <div
              key={row.key}
              role="row"
              aria-rowindex={row.index + 2}
              className={cx('absolute left-0 flex border-b border-divider/70', row.index % 2 === 1 && 'bg-canvas/50')}
              style={{ top: row.start + ROW + 1, height: ROW, width: total }}
            >
              <div
                role="rowheader"
                aria-colindex={1}
                className={cx('sticky left-0 z-10 flex items-center justify-end border-r border-divider bg-surface px-3 text-xs text-muted', active[0] === row.index && 'bg-accent-soft font-semibold text-ink')}
                style={{ width: NUMBER_COL }}
              >
                {row.index + 1}
              </div>
              <div className="relative" style={{ width: columns.getTotalSize() }}>
                {columns.getVirtualItems().map((col) => {
                  const v = file.variables[col.index];
                  const value = cell(row.index, col.index);
                  const isActive = active[0] === row.index && active[1] === col.index;
                  const numeric = v?.type === 'number' && !(labels && value != null && v.values[String(value)]);
                  return (
                    <div
                      key={col.key}
                      id={`cell-${row.index}-${col.index}`}
                      role="gridcell"
                      aria-colindex={col.index + 2}
                      aria-selected={isActive}
                      onMouseDown={() => setActive([row.index, col.index])}
                      className={cx(
                        'absolute top-0 flex h-full items-center border-r border-divider/70 px-3 text-sm',
                        numeric ? 'justify-end' : 'justify-start',
                        isActive && 'z-[1] bg-surface outline-2 -outline-offset-2 outline-focus',
                      )}
                      style={{ left: col.start, width: col.size }}
                    >
                      {loaded ? (
                        value === null ? (
                          <span className="text-muted/70" aria-label="Missing">·</span>
                        ) : (
                          <span className="truncate">{cellText(value ?? null, v, labels)}</span>
                        )
                      ) : (
                        <span aria-hidden="true" className="h-2 w-3/5 rounded-full bg-sunken" />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
