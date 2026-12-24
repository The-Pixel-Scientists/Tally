// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Notes and headings being written in the Report and not added to it yet, by
// file and place. They live here and not in the editor, so that going to
// another workspace or file and back loses nothing, and saving, downloading
// and closing keep them first (#392): `keepWriting` in store.tsx.

import { useSyncExternalStore } from 'react';

import type { OwnItem } from '../engine/types.ts';

export type Place =
  /** The note on a result. */
  | { on: 'result'; id: string }
  /** A heading or note already in the Report. */
  | { on: 'item'; id: string }
  /** One not in it yet, and the item it will follow (null: at the top). Saving meanwhile adds it, as `made`. */
  | { on: 'new'; kind: OwnItem['kind']; after: string | null; made?: string };

export interface Writing {
  file: string;
  place: Place;
  text: string;
  /** The words as the Report has them, or as the editor opened. */
  kept: string;
}

/** The most the engine keeps of a heading and of a note. */
export const MOST = { heading: 200, note: 4000 } as const;

const all = new Map<string, Writing>();
const listeners = new Set<() => void>();
const keyOf = (file: string, place: Place) => `${file}\n${place.on === 'new' ? 'new' : `${place.on} ${place.id}`}`;

const tell = () => listeners.forEach((l) => l());

export const writingAt = (file: string | undefined, place: Place) => (file === undefined ? undefined : all.get(keyOf(file, place)));

/** What the editor at a place holds now; `was` is what it opened with. */
export function setWords(file: string, place: Place, text: string, was: string) {
  const key = keyOf(file, place);
  const at = all.get(key);
  if (at ? at.text === text : text === was) return;
  all.set(key, at ? { ...at, text } : { file, place, text, kept: was });
  tell();
}

/** The Report now has these words, though the editor may be open still and further on. */
export function markKept(w: Writing, made?: string) {
  const key = keyOf(w.file, w.place);
  const at = all.get(key);
  if (!at) return;
  all.set(key, { ...at, kept: w.text, place: made !== undefined && at.place.on === 'new' ? { ...at.place, made } : at.place });
  tell();
}

/** The editor was closed by the person, with Save or Cancel. */
export function endWriting(file: string, place: Place) {
  if (all.delete(keyOf(file, place))) tell();
}

/** The editor went away with its page: words not kept stay here for when it is back. */
export function leaveWriting(file: string, place: Place) {
  const at = writingAt(file, place);
  if (at && at.text === at.kept) endWriting(file, place);
}

function listen(l: () => void) {
  listeners.add(l);
  return () => void listeners.delete(l);
}

/** Words the Report does not have yet. */
export const unkept = () => [...all.values()].filter((w) => w.text !== w.kept);

// Each gives a plain value, so a key typed in a note draws nothing again but its editor.

/** Whether anything is being written that the Report does not have yet. */
export const useUnkept = () => useSyncExternalStore(listen, () => unkept().length > 0);

/** The item that the note or heading being added to a file already is, once saving has put it there. */
export const useMade = (file: string | undefined) =>
  useSyncExternalStore(listen, () => {
    const at = writingAt(file, { on: 'new', kind: 'note', after: null })?.place;
    return at?.on === 'new' ? at.made : undefined;
  });
