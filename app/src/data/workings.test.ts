// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';

import type { DataFile } from '../engine/types.ts';
import { asName, formulaOfWorking, freeName, lackingOfWorking, nameOfWorking, workingOf } from './workings.ts';
import type { WorkingStep } from './workings.ts';

const file = {
  variables: [
    { name: 'income', label: 'Income (£)', type: 'number' },
    { name: 'costs', label: 'Costs (£)', type: 'number' },
    { name: 'staff', label: 'Staff', type: 'number' },
    { name: 'income_less_costs', label: '', type: 'number' },
  ],
} as unknown as DataFile;
const step = (op: WorkingStep['op'], what: string, number?: string): WorkingStep => ({ op, what, ...(number === undefined ? {} : { number }) });

describe('one variable worked out from others', () => {
  it.each<[WorkingStep[], string, string]>([
    [[step('less', 'costs')], 'income - costs', 'Income less Costs (£)'],
    [[step('plus', 'costs')], 'income + costs', 'Income plus Costs (£)'],
    [[step('over', 'staff')], 'income / staff', 'Income (£) divided by Staff'],
    [[step('times', '#', '1.2')], 'income * 1.2', 'Income times 1.2 (£)'],
    [[step('percent', 'costs')], '100 * income / costs', 'Income as a percentage of Costs'],
    [[step('change', 'costs')], '100 * (income - costs) / costs', 'Income, percentage change from Costs'],
    [[step('less', 'costs'), step('percent', 'income')], '100 * (income - costs) / income', 'Income less Costs, as a percentage of Income'],
    [[step('plus', 'costs'), step('times', '#', '-2')], '(income + costs) * (-2)', 'Income plus Costs times -2 (£)'],
    [[step('less', '#', '1,000')], 'income - 1000', 'Income less 1,000 (£)'],
  ])('%j', (steps, formula, name) => {
    expect(formulaOfWorking({ first: 'income', steps })).toBe(formula);
    expect(nameOfWorking({ first: 'income', steps }, file)).toBe(name);
    expect(lackingOfWorking({ first: 'income', steps })).toBeNull();
  });

  it('says what is still to be chosen', () => {
    expect(lackingOfWorking(workingOf(''))).toMatch(/start from/);
    expect(lackingOfWorking({ first: 'income', steps: [step('plus', '')] })).toMatch(/what goes with it/);
    expect(lackingOfWorking({ first: 'income', steps: [step('plus', '#', 'ten')] })).toMatch(/in figures/);
    expect(formulaOfWorking({ first: 'income', steps: [step('plus', '#')] })).toBe('');
  });

  it('has a name of its own', () => {
    expect(freeName('Income less Costs (£)', file.variables)).toBe('income_less_costs_2');
    expect(freeName('Été 2026', [])).toBe('ete_2026');
    expect(freeName('2026 (£)', [])).toBe('worked_out_2026');
  });
});

it('a name typed as words is made one a formula can use', () => {
  expect(asName(' Age band ')).toBe('Age_band');
  expect(asName('age_band')).toBe('age_band');
  expect(asName('2024 score')).toBe('v_2024_score');
  expect(asName('Café size')).toBe('Cafe_size');
  expect(asName('  ')).toBe('');
  expect(asName('年齢')).toBe('年齢');
});
