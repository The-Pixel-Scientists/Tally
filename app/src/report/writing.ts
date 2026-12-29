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
  /** Which bringing back these words came from, if they were let go and asked for again. */
  brought?: number;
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

/** The editor was closed without keeping its words: what they were, if there was anything to lose. */
export function letGo(file: string, place: Place): Writing | null {
  const at = writingAt(file, place);
  endWriting(file, place);
  return at && at.text !== at.kept && at.text.trim() ? at : null;
}

let times = 0;
const taken = new Set<number>();

/** Words let go, asked for again. Any begun in the same place since go after them. */
export function bringBack(w: Writing, between: string) {
  const since = writingAt(w.file, w.place);
  const text = since && since.text !== since.kept && since.text.trim() ? `${w.text}${between}${since.text}` : w.text;
  all.set(keyOf(w.file, w.place), { ...w, text, brought: ++times });
  tell();
}

/** Whether words brought back are to have the keyboard, which they are once: not each time their page is come back to. */
export function takesKeyboard(w: Writing): boolean {
  if (!w.brought || taken.has(w.brought)) return false;
  taken.add(w.brought);
  return true;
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

/** Which bringing back the words at a place came from, or 0: an editor opens for them, afresh each time. */
export const useBrought = (file: string | undefined, place: Place) => useSyncExternalStore(listen, () => writingAt(file, place)?.brought ?? 0);

/** The item that the note or heading being added to a file already is, once saving has put it there. */
export const useMade = (file: string | undefined) =>
  useSyncExternalStore(listen, () => {
    const at = writingAt(file, { on: 'new', kind: 'note', after: null })?.place;
    return at?.on === 'new' ? at.made : undefined;
  });
