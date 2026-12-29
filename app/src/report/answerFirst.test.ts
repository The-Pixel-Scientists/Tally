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
  // A chart that checks the analysis stays after the tables.
  expect(answerFirst([...blocks, { type: 'chart', check: true, chart: {} } as unknown as Block])).toEqual([2, 3, 0, 1, 4]);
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

it('reads several measures one after another, each with its own chart and tables', () => {
  const ofEach = [
    { type: 'table', about: 'Reason' },
    { type: 'sentence', text: 'Most resigned.', about: 'Reason' },
    { type: 'chart', about: 'Reason' },
    { type: 'table', about: 'Grade' },
    { type: 'notice', level: 'info', text: 'Few cases.' },
    { type: 'sentence', text: 'Most were G5.', about: 'Grade' },
    { type: 'chart', about: 'Grade' },
  ] as unknown as Block[];
  expect(answerFirst(ofEach)).toEqual([1, 2, 0, 5, 4, 6, 3]);
  // With an everyday answer for them all, that leads, and what is of them all goes with it.
  const all = [
    { type: 'sentence', text: 'Pay and age were higher in Finance.', plain: true },
    { type: 'table', about: 'Pay' },
    { type: 'sentence', text: 'F = 9.1', about: 'Pay' },
    { type: 'table', about: 'Age' },
    { type: 'sentence', text: 'F = 7.2', about: 'Age' },
    { type: 'chart', about: 'Pay' },
    { type: 'chart' },
    { type: 'table' },
  ] as unknown as Block[];
  expect(answerFirst(all)).toEqual([0, 6, 5, 1, 2, 3, 4, 7]);
  // Each with an everyday answer of its own has that over its own chart, unless one chart is of them all.
  const answers = [
    { type: 'sentence', text: 'Pay was higher.', plain: true, about: 'Pay' },
    { type: 'sentence', text: 'Age was higher.', plain: true, about: 'Age' },
    { type: 'table', about: 'Pay' },
    { type: 'chart', about: 'Pay' },
    { type: 'table', about: 'Age' },
    { type: 'chart', about: 'Age' },
  ] as unknown as Block[];
  expect(answerFirst(answers)).toEqual([0, 3, 2, 1, 5, 4]);
  expect(answerFirst([...answers, { type: 'chart' } as unknown as Block])).toEqual([0, 1, 6, 3, 2, 5, 4]);
});
