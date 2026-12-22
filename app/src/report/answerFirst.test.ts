// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Basic reads a result answer first (#275).

import { expect, it } from 'vitest';

import type { Block } from '../engine/types.ts';
import { answerFirst } from './ResultCard.tsx';

it('puts the answer, any warning and the chart before the statistics, keeping each block its own number', () => {
  const blocks = [
    { type: 'heading', text: 'Ranks' },
    { type: 'sentence', text: 'Confidence rose.' },
    { type: 'table' },
    { type: 'sentence', text: 'A second sentence.' },
    { type: 'notice', level: 'warn', text: 'Few cases.' },
    { type: 'chart' },
  ] as unknown as Block[];
  expect(answerFirst(blocks)).toEqual([1, 4, 5, 0, 2, 3]);
  expect(answerFirst([])).toEqual([]);
});
