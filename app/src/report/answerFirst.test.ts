// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Basic reads a result answer first (#275).

import { expect, it } from 'vitest';

import type { Block } from '../engine/types.ts';
import { answerFirst, expertOrder } from './ResultCard.tsx';

it('puts the answer, any warning and the chart before the statistics, keeping each block its own number', () => {
  const blocks = [
    { type: 'text', text: 'Ranks' },
    { type: 'sentence', text: 'Confidence rose.' },
    { type: 'table' },
    { type: 'sentence', text: 'A second sentence.' },
    { type: 'notice', level: 'warn', text: 'Few cases.' },
    { type: 'chart' },
  ] as unknown as Block[];
  expect(answerFirst(blocks)).toEqual([1, 4, 5, 0, 2, 3]);
  expect(answerFirst([])).toEqual([]);
});

it('leads Basic with the everyday-words answer, and leaves it out of Expert', () => {
  const blocks = [
    { type: 'sentence', text: 'z = -5.31, p < .001.' },
    { type: 'table' },
    { type: 'sentence', text: 'More people felt more confident after the workshop.', plain: true },
    { type: 'chart' },
  ] as unknown as Block[];
  expect(answerFirst(blocks)).toEqual([2, 3, 0, 1]);
  expect(expertOrder(blocks)).toEqual([0, 1, 3]);
});

it('keeps the answer for each group of a split file under its heading', () => {
  const blocks = [
    { type: 'heading', text: 'Region = North' },
    { type: 'table' },
    { type: 'sentence', text: 'Women scored higher.', plain: true },
    { type: 'chart' },
    { type: 'heading', text: 'Region = South' },
    { type: 'table' },
    { type: 'sentence', text: 'Men scored higher.', plain: true },
  ] as unknown as Block[];
  expect(answerFirst(blocks)).toEqual([0, 2, 3, 1, 4, 6, 5]);
});
