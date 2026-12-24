// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A column heading that sorts its table with a click, or Enter or Space when
// focused (#154): ascending, then descending, then back to the table's own
// order. The heading cell carries aria-sort, so screen readers say which
// way the table is sorted.

import { cx } from '../fairfold/cx.ts';
import { t } from '../i18n/index.ts';

export type SortDir = 'asc' | 'desc';
export type Sort = { key: string; dir: SortDir };

export function nextSort(now: Sort | null, key: string): Sort | null {
  if (now?.key !== key) return { key, dir: 'asc' };
  return now.dir === 'asc' ? { key, dir: 'desc' } : null;
}

export const ariaSort = (sort: Sort | null, key: string) => (sort?.key === key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : undefined);

const words = new Intl.Collator('en-GB', { numeric: true, sensitivity: 'base' });

/** Compares two values for a sort: numbers as numbers, words ignoring case, missing values last either way. */
export function compareValues(x: unknown, y: unknown, dir: SortDir): number {
  const missing = (v: unknown) => v === null || v === undefined || v === '' || (typeof v === 'number' && Number.isNaN(v));
  if (missing(x) || missing(y)) return missing(x) === missing(y) ? 0 : missing(x) ? 1 : -1;
  const by = typeof x === 'number' && typeof y === 'number' ? x - y : words.compare(String(x), String(y));
  return dir === 'asc' ? by : -by;
}

/** Positions 0 to n-1 in sorted order; ties keep their own order. */
export function sortPositions(n: number, value: (i: number) => unknown, dir: SortDir): number[] {
  return Array.from({ length: n }, (_, i) => i).sort((a, b) => compareValues(value(a), value(b), dir) || a - b);
}

export function SortButton({ label, sort, sortKey, onSort, alignEnd, wrap }: { label: string; sort: Sort | null; sortKey: string; onSort: (next: Sort | null) => void; alignEnd?: boolean; /** How wide the words may grow before they wrap. */ wrap?: string }) {
  const dir = sort?.key === sortKey ? sort.dir : null;
  const name = label || t('First column');
  return (
    <button
      type="button"
      onClick={() => onSort(nextSort(sort, sortKey))}
      aria-label={
        dir === 'asc'
          ? t('{name}: sorted ascending. Sort descending', { name })
          : dir === 'desc'
            ? t('{name}: sorted descending. Back to the original order', { name })
            : t('{name}: sort ascending', { name })
      }
      className={cx('group/sort -mx-1 inline-flex items-center gap-1 rounded-sm px-1 hover:text-ink', alignEnd ? 'flex-row-reverse text-right' : 'text-left', dir && 'text-ink')}
    >
      <span className={wrap}>{label}</span>
      <SortMark dir={dir} />
    </button>
  );
}

/** The arrow beside a sorted heading; a faint pair on hover where the column is not sorted. */
export function SortMark({ dir }: { dir: SortDir | null }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 10 12" className={cx('size-2.5 shrink-0', dir ? 'opacity-100' : 'opacity-0 group-hover/sort:opacity-60 group-focus-visible/sort:opacity-60')} fill="currentColor">
      {dir !== 'desc' && <path d="M5 1 8.5 5h-7z" />}
      {dir !== 'asc' && <path d="M5 11 1.5 7h7z" />}
    </svg>
  );
}
