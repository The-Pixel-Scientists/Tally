// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';

import type { DataFile, PickedCases } from '../engine/types.ts';
import { filterBy } from './changes.ts';
import { boxesOf, lacking, typedNumber, wholeFormula } from './conditions.ts';

const file = {
  filter: null,
  variables: [
    { name: 'age', label: 'Age', type: 'number', values: {} },
    { name: 'region', label: 'Region', type: 'number', values: { '1': 'North', '2': 'South' } },
    { name: 'town', label: '', type: 'text', values: {} },
    { name: 'due', label: 'Due date', type: 'date', values: {} },
  ],
} as unknown as DataFile;

describe('conditions chosen from lists', () => {
  it.each<[PickedCases[], string]>([
    [[{ var: 'region', answers: [1] }], 'region = 1'],
    [[{ var: 'region', answers: [1, 2], missing: true }], 'any(region, 1, 2) or missing(region)'],
    [[{ var: 'region', leave: [2] }], 'not any(region, 2)'],
    [[{ var: 'region', leave: [] }], 'not missing(region)'],
    [[{ var: 'region', answers: [], missing: true }], 'missing(region)'],
    [[{ var: 'town', answers: ['St "Ives"', 'Bath'] }], 'any(town, "St \\"Ives\\"", "Bath")'],
    [[{ var: 'town', contains: ' bury ' }], 'contains(town, "bury")'],
    [[{ var: 'age', from: '18', to: '' }], 'age >= 18'],
    [[{ var: 'age', from: 18, to: 24, missing: true }], '(age >= 18 and age <= 24) or missing(age)'],
    [[{ var: 'age', from: '£1,000', to: '2,500.50' }], 'age >= 1000 and age <= 2500.50'],
    [[{ var: 'due', from: '2026-01-01', to: '2026-03-31' }], 'due >= "2026-01-01" and days_between("2026-03-31", due) < 1'],
    [[{ var: 'region', answers: [1], missing: true }, { var: 'age', from: '18' }], '(region = 1 or missing(region)) and age >= 18'],
  ])('come to a formula: %j', (boxes, formula) => {
    expect(wholeFormula(boxes, file)).toBe(formula);
    expect(lacking(boxes, file)).toBeNull();
  });

  it.each<[PickedCases[], RegExp]>([
    [boxesOf(''), /Choose the variable/],
    [[{ var: 'region', answers: [] }], /Tick at least one answer to Region/],
    [[{ var: 'region', leave: [], missing: true }], /Take a tick off one/],
    [[{ var: 'region' }], /Say which cases to use, going by Region/],
    [[{ var: 'age', from: '', to: '' }], /Say where Age starts/],
    [[{ var: 'age', from: 'ten' }], /Type them in figures/],
    [[{ var: 'town', contains: ' ' }], /letters to look for in town/],
    [[{ var: 'age', from: '1' }, { var: '' }], /Choose the variable/],
  ])('say what is still wanted: %j', (boxes, says) => {
    expect(wholeFormula(boxes, file)).toBe('');
    expect(lacking(boxes, file)).toMatch(says);
  });

  it('reads a number as people type them', () => {
    expect(['12', ' -3.5 ', '+4', '1,234,567', '£20', '-£20', '.5', '1,2', 'x', '', '1e3', '12px'].map(typedNumber)).toEqual(['12', '-3.5', '4', '1234567', '20', '-20', '.5', null, null, null, null, null]);
  });

  it('starts with the variable of the heading it was asked for from, beside what is set', () => {
    const kept = (filter: DataFile['filter'], name?: string) => filterBy(name).now!({ ...file, filter });
    expect(kept(null, 'age')).toEqual({ conditions: '[{"var":"age"}]' });
    expect(kept({ expr: 'region = 1', picked: [{ var: 'region', answers: [1] }] }, 'age').conditions).toBe('[{"var":"region","answers":[1]},{"var":"age"}]');
    expect(kept({ expr: 'age >= 18', picked: [{ var: 'age', from: 18 }] }, 'age').conditions).toBe('[{"var":"age","from":18}]');
    expect(kept({ expr: 'age * 2 > 5' }, 'age')).toEqual({ expr: 'age * 2 > 5', by: 'formula' });
  });
});
