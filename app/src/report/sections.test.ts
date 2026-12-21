// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Moving a section of the Report: a heading and everything under it (#93).

import { expect, it } from 'vitest';

import type { OutputItem } from '../engine/types.ts';
import { movedSection, sectionsOf } from './sections.ts';

const h = (id: string) => ({ id, kind: 'heading', text: id, at: '' }) as OutputItem;
const n = (id: string) => ({ id, kind: 'note', text: id, at: '' }) as OutputItem;
const ids = (items: OutputItem[] | null) => items?.map((i) => i.id).join(' ');

it('finds the sections, and what comes before the first heading', () => {
  expect(sectionsOf([n('a'), h('B'), n('b'), h('C')])).toEqual([
    { start: 0, end: 1 },
    { start: 1, end: 3 },
    { start: 3, end: 4 },
  ]);
});

it('moves a heading with what is under it past the section before or after it', () => {
  const items = [n('intro'), h('A'), n('a1'), n('a2'), h('B'), n('b1')];
  expect(ids(movedSection(items, 'B', 'up'))).toBe('intro B b1 A a1 a2');
  expect(ids(movedSection(items, 'A', 'down'))).toBe('intro B b1 A a1 a2');
  expect(ids(movedSection(items, 'A', 'up'))).toBe('A a1 a2 intro B b1');
  expect(movedSection(items, 'B', 'down')).toBeNull();
  expect(movedSection(items, 'a1', 'up')).toBeNull();
});
