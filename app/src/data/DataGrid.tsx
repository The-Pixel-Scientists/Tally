// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The cases, one row each, in a grid that draws only what is in view and asks
// the engine for rows a window at a time, so a file of a million cases scrolls
// as easily as one of a hundred. It is an ARIA grid: arrow keys move between
// cells, Home and End go along a row, Page Up and Page Down move a screenful.
// Enter, F2, a double-click or simply typing changes a value; Delete clears it.

import { useVirtualizer } from '@tanstack/react-virtual';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { Cell, DataFile } from '../engine/types.ts';
import { MeasureIcon } from '../ui/icons.tsx';
import { cutApart } from '../ui/cutApart.ts';
import { cellText } from './labels.ts';
import { useLongList } from './longList.ts';
import { ariaSort, nextSort, SortMark } from '../ui/SortHeading.tsx';
import type { Sort } from '../ui/SortHeading.tsx';
import { t } from '../i18n/index.ts';

const ROW = 30;
const PAGE = 200;
/** Variables in one window: the most the engine gives at once. A wider file is fetched a block of columns at a time. */
const BLOCK = 200;
const tile = (page: number, block: number) => `${page}:${block}`;
/** The case numbers' column: room for the longest, at 12 pixels a figure is about 7.5 wide. */
const numberCol = (rows: number) => Math.max(64, Math.ceil(String(rows).length * 7.5) + 28);

function widthOf(file: DataFile, name: string): number {
  const v = file.variables.find((x) => x.name === name);
  if (!v) return 120;
  const longest = Math.max(v.name.length, ...Object.values(v.values).map((l) => l.length * 0.8), v.type === 'text' ? 14 : 8);
  // Room for the measure icon and the sort mark as well as the name (#277).
  return Math.min(264, Math.max(112, Math.round(longest * 8 + 76)));
}

export function DataGrid({ file, labels }: { file: DataFile; labels: boolean }) {
  const { engine, say, transform } = useStore();
  const scroller = useRef<HTMLDivElement>(null);
  // Windows of the data, by page of rows and block of columns (tile).
  const [pages, setPages] = useState<Map<string, Cell[][]>>(new Map());
  // Each loaded row's case number in the file, so a sorted view shows and changes the right case.
  const [cases, setCases] = useState<Map<number, number[]>>(new Map());
  // The order the cases are shown in (#154): a view only, which the engine works out.
  const [sort, setSort] = useState<Sort | null>(null);
  const asked = useRef(new Set<string>());
  const [active, setActive] = useState<[number, number]>([0, 0]);
  const [editing, setEditing] = useState<{ text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const cols = file.variables.map((v) => v.name);
  const widths = cols.map((c) => widthOf(file, c));
  const numbers = numberCol(file.rows);
  const total = numbers + widths.reduce((a, b) => a + b, 0);
  const { rows, height, show, toTop } = useLongList(scroller, file.rows, ROW, ROW + 1);

  // A new file starts at the top; a change to this one (a new copy of it) keeps the place and fetches the rows again.
  useEffect(() => {
    setActive([0, 0]);
    setEditing(null);
    toTop();
    scroller.current?.scrollTo({ left: 0 });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only for another file
  }, [file.id]);
  const sortBy = sort ? cols.indexOf(sort.key) : -1;
  // A sort by a variable the file no longer has is dropped.
  useEffect(() => {
    if (sort && sortBy < 0) setSort(null);
  }, [sort, sortBy]);
  useEffect(() => {
    setPages(new Map());
    setCases(new Map());
    asked.current = new Set();
  }, [file, sort]);

  const columns = useVirtualizer({ horizontal: true, count: cols.length, getScrollElement: () => scroller.current, estimateSize: (i) => widths[i] ?? 120, overscan: 4 });

  const need = useCallback(
    (page: number, block: number) => {
      const key = tile(page, block);
      if (!engine || asked.current.has(key)) return;
      asked.current.add(key);
      const order = sort && sortBy >= 0 ? { by: sortBy, desc: sort.dir === 'desc' } : undefined;
      engine.rows(file.id, { offset: page * PAGE, limit: PAGE, first: block * BLOCK, count: Math.min(BLOCK, cols.length - block * BLOCK), sort: order }).then(
        (w) => {
          if (order && !w.sort) {
            // An engine from before sorting: say so rather than show the file's order as sorted.
            setSort(null);
            say(t('This version of the engine cannot sort the cases yet.'));
            return;
          }
          setPages((m) => new Map(m).set(key, w.rows));
          if (w.case) setCases((m) => new Map(m).set(page, w.case!));
        },
        (error: unknown) => {
          asked.current.delete(key);
          say(error instanceof Error ? error.message : t('The rows did not load.'), 'danger');
        },
      );
    },
    // A new copy of the file means it changed: the rows in view are asked for again.
    [engine, file, cols.length, say, sort, sortBy],
  );

  const firstPage = Math.floor((rows[0]?.index ?? 0) / PAGE);
  const lastPage = Math.floor((rows.at(-1)?.index ?? 0) / PAGE);
  const virtualCols = columns.getVirtualItems();
  const firstBlock = Math.floor((virtualCols[0]?.index ?? 0) / BLOCK);
  const lastBlock = Math.floor((virtualCols.at(-1)?.index ?? 0) / BLOCK);
  useEffect(() => {
    for (let p = firstPage; p <= lastPage; p++) for (let b = firstBlock; b <= lastBlock; b++) need(p, b);
  }, [firstPage, lastPage, firstBlock, lastBlock, need]);

  const cell = (r: number, c: number): Cell | undefined => pages.get(tile(Math.floor(r / PAGE), Math.floor(c / BLOCK)))?.[r % PAGE]?.[c % BLOCK];
  const loadedAt = (r: number, c: number) => pages.has(tile(Math.floor(r / PAGE), Math.floor(c / BLOCK)));
  /** The case number shown in row r, from 1: the row's own place unless the view is sorted. */
  const caseOf = (r: number): number => cases.get(Math.floor(r / PAGE))?.[r % PAGE] ?? r + 1;

  const goTo = (target: [number, number]) => {
    const to: [number, number] = [Math.min(file.rows - 1, Math.max(0, target[0])), Math.min(cols.length - 1, Math.max(0, target[1]))];
    setActive(to);
    show(to[0]);
    columns.scrollToIndex(to[1], { align: 'auto' });
  };

  const raw = (r: number, c: number) => {
    const value = cell(r, c);
    return value == null ? '' : String(value);
  };

  async function save(text: string, then: [number, number] | null) {
    const [r, c] = active;
    const name = cols[c]!;
    setEditing(null);
    scroller.current?.focus({ preventScroll: true });
    if (text.trim() === raw(r, c).trim()) {
      if (then) goTo(then);
      return;
    }
    setSaving(true);
    const ok = await transform({ op: 'cells', cells: [{ row: caseOf(r) - 1, var: name, value: text }] });
    setSaving(false);
    if (ok && then) goTo(then);
    if (!ok) setEditing({ text });
  }

  function editKeys(event: KeyboardEvent<HTMLInputElement>) {
    const [r, c] = active;
    event.stopPropagation();
    const text = event.currentTarget.value;
    if (event.key === 'Escape') {
      event.preventDefault();
      setEditing(null);
      scroller.current?.focus({ preventScroll: true });
    } else if (event.key === 'Enter') {
      event.preventDefault();
      void save(text, [event.shiftKey ? r - 1 : r + 1, c]);
    } else if (event.key === 'Tab') {
      event.preventDefault();
      void save(text, [r, event.shiftKey ? c - 1 : c + 1]);
    }
  }

  function move(event: KeyboardEvent<HTMLDivElement>) {
    const [r, c] = active;
    if (editing || saving) return;
    if (event.key === 'Enter' || event.key === 'F2') {
      event.preventDefault();
      if (loadedAt(r, c)) setEditing({ text: raw(r, c) });
      return;
    }
    if ((event.key === 'Delete' || event.key === 'Backspace') && raw(r, c) !== '') {
      event.preventDefault();
      void transform({ op: 'cells', cells: [{ row: caseOf(r) - 1, var: cols[c], value: '' }] });
      return;
    }
    if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey && loadedAt(r, c)) {
      event.preventDefault();
      setEditing({ text: event.key });
      return;
    }
    // Sorting from the keyboard (#154): Alt+↑ sorts the active column ascending, Alt+↓ descending, pressed again for file order.
    if (event.altKey && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
      event.preventDefault();
      const dir = event.key === 'ArrowUp' ? 'asc' : 'desc';
      const key = cols[c]!;
      setSort(sort?.key === key && sort.dir === dir ? null : { key, dir });
      return;
    }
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
    goTo(to);
  }

  const activeId = `cell-${active[0]}-${active[1]}`;

  return (
    <div
      ref={scroller}
      role="grid"
      aria-label={t('Cases in {file}', { file: file.name })}
      aria-rowcount={file.rows + 1}
      aria-colcount={cols.length + 1}
      aria-activedescendant={editing ? undefined : activeId}
      aria-describedby="grid-how"
      aria-busy={saving || undefined}
      tabIndex={0}
      onKeyDown={move}
      className="tally-reading relative min-h-0 flex-1 overflow-auto bg-surface focus-visible:-outline-offset-3"
    >
      <p id="grid-how" className="sr-only">
        {t('Press Enter or start typing to change a value, Delete to clear it. Alt with the up or down arrow sorts the cases by the column, and again goes back to file order.')}
      </p>
      <div style={{ height: height + ROW + 1, width: total }} className="relative">
        {/* Column headings stay in view at the top. */}
        <div role="row" aria-rowindex={1} className="sticky top-0 z-20 flex border-b border-divider bg-surface/95 backdrop-blur-sm" style={{ height: ROW + 1, width: total }}>
          <div role="columnheader" aria-colindex={1} className="sticky left-0 z-10 flex items-center justify-end border-r border-divider bg-surface px-3 text-xs text-muted" style={{ width: numbers }}>
            <span className="sr-only">{t('Case')}</span>#
          </div>
          <div className="relative" style={{ width: columns.getTotalSize() }}>
            {columns.getVirtualItems().map((col) => {
              const v = file.variables[col.index]!;
              return (
                <div
                  key={col.key}
                  role="columnheader"
                  aria-colindex={col.index + 2}
                  aria-sort={ariaSort(sort, v.name)}
                  title={v.label && v.label !== v.name ? `${v.label} (${v.name})` : v.name}
                  className={cx('absolute top-0 flex h-full items-center border-r border-divider text-sm font-semibold', active[1] === col.index && 'bg-accent-soft')}
                  style={{ left: col.start, width: col.size }}
                >
                  <button
                    type="button"
                    tabIndex={-1}
                    onClick={() => setSort(nextSort(sort, v.name))}
                    aria-label={`${v.name}: ${sort?.key === v.name ? (sort.dir === 'asc' ? t('sorted ascending. Sort descending') : t('sorted descending. Back to file order')) : t('sort ascending')}`}
                    className="group/sort flex h-full min-w-0 flex-1 items-center gap-1.5 px-3 text-left hover:bg-sunken"
                  >
                    <MeasureIcon measure={v.measure} />
                    <span className="truncate">{cutApart(v.name, cols, Math.floor((col.size - 76) / 8))}</span>
                    <SortMark dir={sort?.key === v.name ? sort.dir : null} />
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        {rows.map((row) => {
          const loaded = cases.has(Math.floor(row.index / PAGE)) || loadedAt(row.index, virtualCols[0]?.index ?? 0);
          return (
            <div
              key={row.index}
              role="row"
              aria-rowindex={row.index + 2}
              className={cx('absolute left-0 flex border-b border-divider/70', row.index % 2 === 1 && 'bg-canvas/50')}
              style={{ top: row.top + ROW + 1, height: ROW, width: total }}
            >
              <div
                role="rowheader"
                aria-colindex={1}
                className={cx('sticky left-0 z-10 flex items-center justify-end border-r border-divider bg-surface px-3 text-xs text-muted', active[0] === row.index && 'bg-accent-soft font-semibold text-ink')}
                style={{ width: numbers }}
              >
                {loaded ? caseOf(row.index) : sort ? '' : row.index + 1}
              </div>
              <div className="relative" style={{ width: columns.getTotalSize() }}>
                {virtualCols.map((col) => {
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
                      onMouseDown={() => {
                        if (!isActive && editing) return;
                        setActive([row.index, col.index]);
                      }}
                      onDoubleClick={() => {
                        if (loadedAt(row.index, col.index) && !saving) setEditing({ text: raw(row.index, col.index) });
                      }}
                      className={cx(
                        'absolute top-0 flex h-full items-center border-r border-divider/70 px-3 text-sm',
                        numeric ? 'justify-end' : 'justify-start',
                        isActive && 'z-[1] bg-surface outline-2 -outline-offset-2 outline-focus',
                      )}
                      style={{ left: col.start, width: col.size }}
                    >
                      {isActive && editing && v ? (
                        <CellEditor
                          label={t('{variable}, case {n}', { variable: v.name, n: row.index + 1 })}
                          text={editing.text}
                          numeric={v.type === 'number'}
                          onKeyDown={editKeys}
                          onBlur={(text) => void save(text, null)}
                        />
                      ) : loaded ? (
                        value === null ? (
                          <span className="text-muted/70" aria-label={t('Missing')}>·</span>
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

function CellEditor({ label, text, numeric, onKeyDown, onBlur }: { label: string; text: string; numeric: boolean; onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => void; onBlur: (text: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const done = useRef(false);
  useEffect(() => {
    const el = input.current;
    if (!el) return;
    el.focus();
    // Typing a character replaces the value; Enter or F2 keeps it, with the caret at the end.
    el.setSelectionRange(el.value.length, el.value.length);
  }, []);
  return (
    <input
      ref={input}
      aria-label={label}
      defaultValue={text}
      inputMode={numeric ? 'decimal' : undefined}
      onKeyDown={(e) => {
        if (e.key === 'Escape' || e.key === 'Enter' || e.key === 'Tab') done.current = true;
        onKeyDown(e);
      }}
      onBlur={(e) => {
        if (!done.current) onBlur(e.currentTarget.value);
      }}
      onMouseDown={(e) => e.stopPropagation()}
      className={cx('absolute inset-0 z-[2] w-full bg-surface px-3 text-sm outline-2 -outline-offset-2 outline-accent', numeric && 'text-right')}
    />
  );
}
