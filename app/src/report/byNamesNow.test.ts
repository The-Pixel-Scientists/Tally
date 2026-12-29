// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';

import type { OutputItem, Variable } from '../engine/types.ts';
import { byNamesNow } from './byNamesNow.ts';

const v = (name: string, ...called: string[]) => ({ name, label: '', ...(called.length ? { called } : {}) }) as unknown as Variable;
const item = (slots: Record<string, string[]>, options: Record<string, unknown> = {}) => ({ id: 'r', procedure: 'x', title: 'X', blocks: [], spec: { slots, options } }) as unknown as OutputItem;

test('a result goes by the names its variables have now', () => {
  const output = [item({ items: ['Q1', 'Q2'], by: ['Sex'] }, { reverse: 'Q1, Q2', factors: [{ name: 'Trust', items: ['Q1'] }], name: 'Q1', chart: true }), { id: 'n', kind: 'note', text: 'Q1' } as unknown as OutputItem];
  const now = byNamesNow(output, [v('Ages', 'Q1'), v('Q2'), v('Sex')]);
  expect(now[0]).toMatchObject({ spec: { slots: { items: ['Ages', 'Q2'], by: ['Sex'] }, options: { reverse: 'Ages, Q2', factors: [{ name: 'Trust', items: ['Ages'] }], name: 'Q1', chart: true } } });
  expect(now[1]).toBe(output[1]);
});

test('the results are the very same where no name is another', () => {
  const output = [item({ vars: ['Q1'] })];
  expect(byNamesNow(output, [v('Q1'), v('Q2', 'Old')])).toBe(output);
  expect(byNamesNow(output, [v('Q1'), v('Ages', 'Q1')])).toBe(output);
  expect(byNamesNow(output, [v('A', 'Q1'), v('B', 'Q1')])).toBe(output);
});
