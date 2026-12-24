// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sortings of open-text answers being worked on, by file and question. They
// live here and not in the view, so that going to another workspace and back
// loses nothing, and closing the window can ask first.

import { useSyncExternalStore } from 'react';

import type { OpenAnswers } from '../engine/types.ts';

export interface Category {
  code: number;
  label: string;
}

export type Sorted = Record<string, number[]>;

interface Work {
  categories: Category[];
  sorted: Sorted;
}

export interface Draft extends Work {
  look: OpenAnswers;
  /** What the sorted answers will be called. */
  name: string;
  many: boolean;
  /** As the file has it, or null when the file no longer has this sorting. */
  base: Work | null;
  /** What there was before each move, newest last, to take a slip back. */
  before: Work[];
  changed: boolean;
}

const drafts = new Map<string, { file: string; question: string; draft: Draft }>();
const listeners = new Set<() => void>();
let unsaved: { file: string; question: string }[] = [];

const key = (file: string, question: string) => `${file}\n${question}`;

export const draftOf = (file: string, question: string) => drafts.get(key(file, question))?.draft;

export function keepDraft(file: string, question: string, draft: Draft) {
  drafts.set(key(file, question), { file, question, draft });
  const now = [...drafts.values()].filter((d) => d.draft.changed);
  if (now.length === unsaved.length && now.every((d, i) => d.file === unsaved[i]!.file && d.question === unsaved[i]!.question)) return;
  unsaved = now.map((d) => ({ file: d.file, question: d.question }));
  listeners.forEach((tell) => tell());
}

function listen(tell: () => void) {
  listeners.add(tell);
  return () => void listeners.delete(tell);
}

/** Every sorting with work in it that is not saved in its file yet. */
export const useUnsavedSortings = () => useSyncExternalStore(listen, () => unsaved);
