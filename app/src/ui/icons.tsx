// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Line icons on a 16px grid at Fairfold's 1.5 stroke. Decoration only: every
// one sits beside words that say the same.

import { useMode } from '../app/store.tsx';
import type { ReactNode } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { Measure } from '../engine/types.ts';
import { msg, t, tr } from '../i18n/index.ts';

const paths = {
  data: (
    <>
      <rect x="2" y="2.5" width="12" height="11" rx="1.5" />
      <path d="M2 6h12M2 9.5h12M6.5 2.5v11" />
    </>
  ),
  analyse: <path d="M2.5 13.5h11M4.5 11V7.5M8 11V3.5M11.5 11V6" />,
  report: (
    <>
      <path d="M4 1.75h5.5L12.5 4.75v9.5H4z" />
      <path d="M9.25 1.75v3.25h3.25M6.25 8.5h4M6.25 11h4" />
    </>
  ),
  search: (
    <>
      <circle cx="7" cy="7" r="4.25" />
      <path d="m10.25 10.25 3.5 3.5" />
    </>
  ),
  open: <path d="M2 4.25A1.25 1.25 0 0 1 3.25 3H6.5l1.5 1.5h4.75A1.25 1.25 0 0 1 14 5.75V12a1.25 1.25 0 0 1-1.25 1.25h-9.5A1.25 1.25 0 0 1 2 12z" />,
  close: <path d="M4 4l8 8M12 4l-8 8" />,
  plus: <path d="M8 3.5v9M3.5 8h9" />,
  menu: <path d="M2.5 4h11M2.5 8h11M2.5 12h11" />,
  edit: <path d="M3 13l.6-2.8L10.7 3l2.3 2.3-7.2 7.1zM9.25 4.5l2.3 2.3" />,
  minus: <path d="M3.5 8h9" />,
  trash: <path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.75h5.8l.6-8.75" />,
  copy: (
    <>
      <rect x="5.5" y="5.5" width="8" height="8" rx="1.25" />
      <path d="M10.5 5.5V3.75A1.25 1.25 0 0 0 9.25 2.5h-5.5A1.25 1.25 0 0 0 2.5 3.75v5.5A1.25 1.25 0 0 0 3.75 10.5H5.5" />
    </>
  ),
  run: <path d="M5 3.25v9.5L12.5 8z" />,
  chevron: <path d="m6 3.5 4.5 4.5L6 12.5" />,
  weight: <path d="M8 2.5v1.75M3 13.5h10l-1.75-7.5h-6.5zM6.25 6a1.75 1.75 0 1 1 3.5 0" />,
  filter: <path d="M2.5 3h11l-4.25 5.25v4.5l-2.5 1.25V8.25z" />,
  split: <path d="M8 2.5v4M8 6.5l-4.5 4M8 6.5l4.5 4M3.5 10.5v3M12.5 10.5v3" />,
  code: <path d="m5.5 4.5-3.5 3.5 3.5 3.5M10.5 4.5l3.5 3.5-3.5 3.5" />,
  steps: <path d="M6 4h7.5M6 8h7.5M6 12h7.5M2.75 4h.5M2.75 8h.5M2.75 12h.5" />,
  check: <path d="m3.5 8.5 3 3 6-7" />,
  table: (
    <>
      <rect x="2" y="3" width="12" height="10" rx="1.25" />
      <path d="M2 6.5h12M6 6.5V13" />
    </>
  ),
  nominal: (
    <>
      <circle cx="4.5" cy="8" r="1.75" />
      <circle cx="11.5" cy="4.75" r="1.75" />
      <circle cx="11.5" cy="11.25" r="1.75" />
    </>
  ),
  date: <path d="M2.5 4h11v9.5h-11zM2.5 7h11M5.5 2.25V5M10.5 2.25V5" />,
  ordinal: <path d="M3 13V10M6.33 13V7.5M9.67 13V5M13 13V2.75" />,
  scale: <path d="M2 11.5 11.5 2l2.5 2.5L4.5 14zM5 8.5l1.25 1.25M7 6.5l1.75 1.75M9 4.5l1.25 1.25" />,
} as const satisfies Record<string, ReactNode>;

export type IconName = keyof typeof paths;

export function Icon({ name, className }: { name: IconName; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 16 16"
      className={cx('size-4 shrink-0', className)}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  );
}

/** The standard names, which Expert uses. */
export const measureWords: Record<Measure, string> = { nominal: msg('Nominal'), ordinal: msg('Ordinal'), scale: msg('Scale') };
/** Basic's everyday names for the same three (Aaron's choice, 22 Dec 2026). */
export const plainMeasureWords: Record<Measure, string> = { nominal: msg('Groups'), ordinal: msg('Groups in order'), scale: msg('Numbers') };

/** The names of the measures in the person's mode: everyday words in Basic, the standard terms otherwise. */
export function useMeasureWords(): Record<Measure, string> {
  const words = useMode() === 'basic' ? plainMeasureWords : measureWords;
  return { nominal: tr(words.nominal), ordinal: tr(words.ordinal), scale: tr(words.scale) };
}

/** A variable's measure as an icon with its name for assistive technology. A date is told as one: it is measured as a scale, and nobody thinks of it as numbers. */
export function MeasureIcon({ measure, type, className }: { measure: Measure; type?: string; className?: string }) {
  const measureWords = useMeasureWords();
  const word = type === 'date' ? t('Date') : measureWords[measure];
  return (
    <span className={cx('inline-flex text-muted', className)} title={word}>
      <Icon name={type === 'date' ? 'date' : measure} />
      <span className="sr-only">{word}</span>
    </span>
  );
}

/** A keyboard shortcut, as the system writes it. */
export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="inline-flex min-w-5 items-center justify-center rounded-sm border border-divider bg-surface px-1 font-sans text-xs text-muted shadow-(--shadow-raised)">
      {children}
    </kbd>
  );
}

export const isWindows = () => typeof navigator !== 'undefined' && /Windows/.test(navigator.userAgent);
export const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
export const modKey = isMac ? '⌘' : 'Ctrl';

/** A shortcut as words, such as Ctrl+1, or ⌘1 on a Mac. */
export const shortcut = (key: string) => (isMac ? `⌘${key}` : `Ctrl+${key}`);
