// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Presets: an analysis's settings, saved under a name to use again
// (docs/INTERFACE-PRINCIPLES.md, principle 4, the Expert layer). Only the
// options are kept, never the variables, since those belong to one file. One
// preset per analysis may be its starting point, which the dialog opens with.
// Kept in localStorage.

import { useSyncExternalStore } from 'react';

import type { OptionValue } from '../engine/types.ts';

export interface Preset {
  name: string;
  options: Record<string, OptionValue>;
  /** The dialog opens with this one. */
  start?: boolean;
}

type Kept = Record<string, Preset[]>;

const KEY = 'tally.presets';
const NONE: Preset[] = [];
const listeners = new Set<() => void>();
let kept: Kept = load();

function load(): Kept {
  try {
    const value = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Kept;
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  } catch {
    return {};
  }
}

function change(procedure: string, presets: Preset[]) {
  kept = { ...kept, [procedure]: presets };
  if (presets.length === 0) delete kept[procedure];
  try {
    localStorage.setItem(KEY, JSON.stringify(kept));
  } catch {
    // Kept for this session only.
  }
  for (const listener of listeners) listener();
}

export const presetsFor = (procedure: string): Preset[] => kept[procedure] ?? NONE;

/** The options the dialog opens with: the starting preset's, if there is one. */
export const startingOptions = (procedure: string) => presetsFor(procedure).find((p) => p.start)?.options;

/** Saves under a name, replacing a preset of the same name (case ignored). */
export function savePreset(procedure: string, name: string, options: Record<string, OptionValue>, start = false) {
  const clean = name.trim();
  if (!clean) return;
  const others = presetsFor(procedure).filter((p) => p.name.toLowerCase() !== clean.toLowerCase());
  const was = presetsFor(procedure).find((p) => p.name.toLowerCase() === clean.toLowerCase());
  const next = others.map((p) => (start ? { ...p, start: false } : p));
  next.push({ name: clean, options: structuredClone(options), start: start || (was?.start ?? false) });
  change(procedure, next.sort((a, b) => a.name.localeCompare(b.name)));
}

export function removePreset(procedure: string, name: string) {
  change(
    procedure,
    presetsFor(procedure).filter((p) => p.name !== name),
  );
}

/** Makes one preset the starting point, or none with null. */
export function startWith(procedure: string, name: string | null) {
  change(
    procedure,
    presetsFor(procedure).map((p) => ({ ...p, start: p.name === name })),
  );
}

export function reloadPresets() {
  kept = load();
  for (const listener of listeners) listener();
}

export function usePresets(procedure: string): Preset[] {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => presetsFor(procedure),
  );
}
