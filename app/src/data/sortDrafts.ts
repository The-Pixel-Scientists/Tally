// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sortings of open-text answers being worked on, by file and question. They
// live here and not in the view, so that going to another workspace and back
// loses nothing, and closing the window can ask first.

import { useSyncExternalStore } from 'react';

import type { OpenAnswers, Variable } from '../engine/types.ts';

export interface Category {
  code: number;
  label: string;
}

export type Sorted = Record<string, number[]>;

interface Work {
  many: boolean;
  categories: Category[];
  sorted: Sorted;
}

export interface Draft extends Work {
  look: OpenAnswers;
  /** What the sorted answers will be called. */
  name: string;
  /** As the file has it, or null when the file no longer has what was saved. */
  base: Work | null;
  /** What there was before each move, newest last, to take a slip back. */
  before: Work[];
  changed: boolean;
  /** A change to the file was undone since the answers were last read, and it may have been the saving of these. */
  undone?: boolean;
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

/** The question last worked on in a file. */
export const lastQuestion = new Map<string, string>();

/** A change to this file was undone. */
export function markUndone(file: string) {
  for (const d of drafts.values()) if (d.file === file) d.draft = { ...d.draft, undone: true };
}

/** A renamed question takes its work along, and so does a renamed sorting. The same goes for undoing a rename. */
export function followRenames(file: string, before: Variable[], after: Variable[]) {
  if (before.length !== after.length) return;
  const was = new Set(before.map((v) => v.name));
  const is = new Set(after.map((v) => v.name));
  before.forEach((v, i) => {
    const to = after[i]!.name;
    if (v.name === to || is.has(v.name) || was.has(to)) return;
    if (lastQuestion.get(file) === v.name) lastQuestion.set(file, to);
    const of = drafts.get(key(file, v.name));
    if (of) {
      drafts.delete(key(file, v.name));
      keepDraft(file, to, { ...of.draft, look: { ...of.draft.look, var: to } });
    }
    for (const d of drafts.values()) if (d.file === file && d.draft.look.into === v.name && !d.draft.look.many) d.draft = { ...d.draft, name: to, look: { ...d.draft.look, into: to } };
  });
}

/** Every sorting with work in it that is not saved in its file yet. */
export const useUnsavedSortings = () => useSyncExternalStore(listen, () => unsaved);
