// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, it } from 'vitest';
import type { ResponseSet } from '../engine/types.ts';
import { usedIn } from './folders.ts';

const travel: ResponseSet = { name: 'travel', label: 'How do you travel?', kind: 'dichotomy', vars: ['bus', 'car', 'walk'] };

it('names the answers to one question by the question, once', () => {
  expect(usedIn(['bus', 'car', 'walk', 'region'], [travel])).toBe('“How do you travel?”, region');
  expect(usedIn(['region', 'bus', 'car', 'walk'], [travel], (n) => n.toUpperCase())).toBe('REGION, “How do you travel?”');
});

it('names each variable where only some of the answers were chosen', () => {
  expect(usedIn(['bus', 'car'], [travel])).toBe('bus, car');
  expect(usedIn(['region', 'region'])).toBe('region');
});

it('counts the rest once there are many', () => {
  expect(usedIn(['a', 'b', 'c', 'd', 'e'], [], undefined, 3)).toBe('a, b, c and 2 more');
  expect(usedIn(['a', 'b', 'c'], [], undefined, 3)).toBe('a, b, c');
});
