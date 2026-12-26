// SPDX-License-Identifier: AGPL-3.0-or-later
//
// How the person likes to read (docs/INTERFACE-PRINCIPLES.md, principles 6
// and 7): the text size, the font for what they read, and whether results
// stay dark on light in the dark scheme. Kept in localStorage and set on the
// page element as data attributes, which reading.css reads.

import { useSyncExternalStore } from 'react';
import { msg } from '../i18n/index.ts';

export type ReadingSize = 'standard' | 'large' | 'larger' | 'largest';
export type ReadingFont = 'tally' | 'system' | 'serif' | 'wide';
/** "light": what is read stays dark on light in the dark scheme. "follow": it follows the scheme. */
export type ReadingPage = 'light' | 'follow';

export interface Reading {
  size: ReadingSize;
  font: ReadingFont;
  page: ReadingPage;
}

export const READING_DEFAULT: Reading = { size: 'standard', font: 'tally', page: 'light' };

export const SIZES: { value: ReadingSize; label: string }[] = [
  { value: 'standard', label: msg('Standard') },
  { value: 'large', label: msg('Large') },
  { value: 'larger', label: msg('Larger') },
  { value: 'largest', label: msg('Largest') },
];

/** How much larger each size is than the first (reading.css). A chart is drawn in its own units, so it is told. */
export const TIMES: Record<ReadingSize, number> = { standard: 1, large: 1.125, larger: 1.25, largest: 1.375 };

export const FONTS: { value: ReadingFont; label: string; about: string }[] = [
  { value: 'tally', label: 'Atkinson Hyperlegible', about: msg("Tally's own, drawn so letters are hard to mistake.") },
  { value: 'system', label: msg('Your system font'), about: msg('The one your computer uses everywhere else.') },
  { value: 'serif', label: msg('Serif'), about: msg('A book face, for long reading.') },
  { value: 'wide', label: msg('Wide'), about: msg('Generous letters and spacing, as Verdana.') },
];

const KEY = 'tally.reading';
const listeners = new Set<() => void>();
let current: Reading = load();

function load(): Reading {
  try {
    const kept = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Partial<Reading>;
    return {
      size: SIZES.some((s) => s.value === kept.size) ? kept.size! : READING_DEFAULT.size,
      font: FONTS.some((f) => f.value === kept.font) ? kept.font! : READING_DEFAULT.font,
      page: kept.page === 'follow' ? 'follow' : 'light',
    };
  } catch {
    return { ...READING_DEFAULT };
  }
}

/** Puts the settings on the page element, where reading.css finds them. */
export function applyReading(reading: Reading = current, root: HTMLElement = document.documentElement) {
  root.setAttribute('data-reading-size', reading.size);
  root.setAttribute('data-reading-font', reading.font);
  root.setAttribute('data-reading-page', reading.page);
}

export function setReading(change: Partial<Reading>) {
  current = { ...current, ...change };
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // Kept for this session only.
  }
  applyReading(current);
  for (const listener of listeners) listener();
}

/** Reads the settings again, as after the person's storage was cleared in a test. */
export function reloadReading() {
  current = load();
  applyReading(current);
  for (const listener of listeners) listener();
}

export function useReading(): Reading {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}
