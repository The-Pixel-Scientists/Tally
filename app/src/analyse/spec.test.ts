// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import type { Catalogue, DataFile, Slot, Variable } from '../engine/types.ts';
import { defaults, fits, missing, offeredTo, shown, slotShown, stillThere } from './spec.ts';

const catalogue = recording.catalogue as unknown as Catalogue;
const file = recording.file as unknown as DataFile;
const procedure = (id: string) => catalogue.procedures.find((p) => p.id === id)!;
const variable = (name: string) => file.variables.find((v) => v.name === name)!;

describe('analysis rules', () => {
  it('lets a question with two answers into a place for scales that takes them', () => {
    const slot = { id: 'items', label: 'Items', measures: ['scale', 'ordinal'], types: ['number'], min: 2, max: null, hint: '' } as Slot;
    const yes = { ...variable('score1'), measure: 'nominal', missing: [9], stats: { valid: 100, distinct: 3, answers: 2 } } as Variable;
    expect(fits(slot, yes)).toBe(false);
    expect(fits({ ...slot, two: true }, yes)).toBe(true);
    expect(fits({ ...slot, two: true }, { ...yes, missing: [8, 9], stats: { valid: 100, distinct: 4, answers: 4 } })).toBe(false);
    // a file saved before the answers were counted
    expect(fits({ ...slot, two: true }, { ...yes, stats: { valid: 100, distinct: 3 } })).toBe(false);
    expect(fits({ ...slot, two: true }, { ...yes, missing: [], stats: { valid: 100, distinct: 2 } })).toBe(true);
    expect(fits({ ...slot, two: true }, { ...yes, type: 'text' })).toBe(false);
  });

  it('lets a scale measure into a t-test outcome and keeps text out', () => {
    const [vars] = procedure('ttest_independent').slots;
    expect(fits(vars!, variable('score1'))).toBe(true);
    expect(fits(vars!, variable('transport'))).toBe(false);
  });

  it('says what is missing before an analysis can run', () => {
    expect(missing(procedure('crosstabs'), {})).toMatch(/^Add a variable to /);
    expect(missing(procedure('frequencies'), { vars: ['region'] })).toBeNull();
  });

  it('asks for one of a group of optional boxes when the engine says one is needed', () => {
    const p = { ...procedure('regression_linear'), one_of: [{ slots: ['covariates', 'factors'], message: 'Add at least one predictor.' }] };
    expect(missing(p, { dependent: ['score1'] })).toBe('Add at least one predictor.');
    expect(missing(p, { dependent: ['score1'], factors: ['region'] })).toBeNull();
  });

  it('offers two that work together from the predictors alone, once there are two', () => {
    const p = procedure('regression_linear');
    const together = p.slots.find((s) => s.id === 'together')!;
    expect(slotShown(together, { covariates: ['age'] })).toBe(false);
    const chosen = { dependent: ['score1'], covariates: ['age'], factors: ['region', 'gender'], together: ['age', 'region'] };
    expect(slotShown(together, chosen)).toBe(true);
    expect(offeredTo(together, chosen, file.variables).map((v) => v.name).sort()).toEqual(['age', 'gender', 'region']);
    expect(offeredTo(p.slots[0]!, chosen, file.variables)).toBe(file.variables);
    expect(missing(p, chosen)).toBeNull();
    const without = stillThere(p, { ...chosen, factors: ['gender'] });
    expect(without.together).toEqual(['age']);
    expect(missing(p, without)).toBe('Add another variable to Two that may work together, or take the one there out.');
  });

  it('starts every option at its default', () => {
    expect(defaults(procedure('frequencies'))).toEqual({ chart: 'bar', order: 'value', ci: false, hide: null, statistics: false });
  });

  it('shows an option only while its condition holds', () => {
    const withCondition = catalogue.procedures.flatMap((p) => p.options).find((o) => o.show_if)!;
    const [id, allowed] = Object.entries(withCondition.show_if!)[0] as [string, (string | number | boolean)[]];
    expect(shown(withCondition, { [id]: allowed[0]! })).toBe(true);
    expect(shown(withCondition, { [id]: '__none__' })).toBe(false);
  });

  it('can draw a dialog for every procedure in the catalogue', () => {
    expect(catalogue.procedures).toHaveLength(82);
    for (const p of catalogue.procedures) {
      for (const o of p.options) expect(['select', 'check', 'checks', 'number', 'text', 'targets', 'groups', 'paths']).toContain(o.type);
      for (const s of p.slots) expect(s.min).toBeGreaterThanOrEqual(0);
    }
  });
});
