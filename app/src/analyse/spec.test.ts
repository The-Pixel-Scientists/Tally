// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import type { Catalogue, DataFile } from '../engine/types.ts';
import { defaults, fits, missing, shown } from './spec.ts';

const catalogue = recording.catalogue as unknown as Catalogue;
const file = recording.file as unknown as DataFile;
const procedure = (id: string) => catalogue.procedures.find((p) => p.id === id)!;
const variable = (name: string) => file.variables.find((v) => v.name === name)!;

describe('analysis rules', () => {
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

  it('starts every option at its default', () => {
    expect(defaults(procedure('frequencies'))).toEqual({ chart: 'bar', order: 'value', ci: false, statistics: false });
  });

  it('shows an option only while its condition holds', () => {
    const withCondition = catalogue.procedures.flatMap((p) => p.options).find((o) => o.show_if)!;
    const [id, allowed] = Object.entries(withCondition.show_if!)[0] as [string, (string | number | boolean)[]];
    expect(shown(withCondition, { [id]: allowed[0]! })).toBe(true);
    expect(shown(withCondition, { [id]: '__none__' })).toBe(false);
  });

  it('can draw a dialog for every procedure in the catalogue', () => {
    expect(catalogue.procedures).toHaveLength(65);
    for (const p of catalogue.procedures) {
      for (const o of p.options) expect(['select', 'check', 'checks', 'number', 'text', 'targets', 'groups']).toContain(o.type);
      for (const s of p.slots) expect(s.min).toBeGreaterThanOrEqual(0);
    }
  });
});
