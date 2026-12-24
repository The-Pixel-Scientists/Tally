// SPDX-License-Identifier: AGPL-3.0-or-later

import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it } from 'vitest';

import type { OptionValue, Procedure, ProcedureOption, VariableGroup } from '../engine/types.ts';
import { PathsField } from './PathsField.tsx';
import { circleIn, heldPaths, missing, thingsOf, toRun, withoutFactor } from './spec.ts';

const base = { default: null, choices: [], hint: '', min: null, max: null, show_if: null, levels_of: '' };
const groups: ProcedureOption = { ...base, id: 'factors', label: 'Which items measure which factor', type: 'groups', of: 'items' };
const option: ProcedureOption = { ...base, id: 'paths', label: 'What leads to what', type: 'paths', of: 'used', with: 'factors' };
const procedure = { slots: [{ id: 'items', label: 'Questions', min: 0 }, { id: 'used', label: 'Variables', min: 0 }], options: [groups, option] } as unknown as Procedure;

let value: OptionValue;
function Dialog({ slots, factors = null }: { slots: Record<string, string[]>; factors?: OptionValue }) {
  const [v, setV] = useState<OptionValue>(value);
  value = v;
  return <PathsField option={option} value={v} things={thingsOf(procedure, option, slots, { factors })} onChange={setV} />;
}
const sent = (slots: Record<string, string[]>, factors: OptionValue = null) => toRun(procedure, slots, { factors, paths: value }).paths;
const left = (slots: Record<string, string[]>, factors: OptionValue = null) => missing(procedure, slots, { factors, paths: value });

describe('saying what leads to what', () => {
  beforeEach(() => {
    value = null;
  });

  it('adds an outcome, ticks what leads to it, and says what is left to do', () => {
    const slots = { used: ['age', 'trust', 'vote'] };
    render(<Dialog slots={slots} />);
    expect(left(slots)).toBe('Say what leads to what.');
    fireEvent.click(screen.getByRole('button', { name: 'Add what leads to vote' }));
    expect(document.activeElement).toBe(screen.getByRole('checkbox', { name: 'age' }));
    expect(left(slots)).toBe('Say what leads to vote.');
    fireEvent.click(screen.getByRole('checkbox', { name: 'trust' }));
    fireEvent.change(screen.getByLabelText('Something also leads to'), { target: { value: 'trust' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add what leads to trust' }));
    fireEvent.click(screen.getAllByRole('checkbox', { name: 'vote' })[0]!);
    expect(left(slots)).toMatch(/^(vote → trust → vote|trust → vote → trust): that goes round in a circle/);
    fireEvent.click(screen.getAllByRole('checkbox', { name: 'vote' })[0]!);
    fireEvent.click(screen.getAllByRole('checkbox', { name: 'age' })[1]!);
    expect(left(slots)).toBeNull();
    expect(sent(slots)).toEqual([{ to: 'vote', from: ['trust'] }, { to: 'trust', from: ['age'] }]);
    fireEvent.click(screen.getByRole('button', { name: 'Remove the paths to vote' }));
    expect(document.activeElement).toBe(screen.getByRole('combobox'));
    expect(sent(slots)).toEqual([{ to: 'trust', from: ['age'] }]);
  });

  it('takes the factors with the variables, and passes over what has left the model', () => {
    const slots = { items: ['q1', 'q2', 'q3', 'q4'], used: ['age', 'vote'] };
    const factors: VariableGroup[] = [{ name: 'Trust', items: ['q1', 'q2'] }, { name: '', items: ['q3', 'q4'] }];
    // As a result run again gives it: by name.
    value = [{ to: 'Factor 2', from: ['Trust', 'age'] }, { to: 'vote', from: ['Factor 2', 'age'] }];
    render(<Dialog slots={slots} factors={factors} />);
    expect(screen.getAllByRole('group').map((g) => g.textContent)).toEqual(expect.arrayContaining([expect.stringContaining('What leads to Factor 2')]));
    expect(sent(slots, factors)).toEqual(value);
    expect(sent({ ...slots, used: ['vote'] }, factors)).toEqual([{ to: 'Factor 2', from: ['Trust'] }, { to: 'vote', from: ['Factor 2'] }]);
    expect(left({ ...slots, used: ['age'], items: [] })).toBe('Add at least two variables or factors to the model.');
  });

  it('keeps the paths to their factors whatever is typed for a name, and when one is taken out', () => {
    const slots = { items: ['q1', 'q2', 'q3', 'q4'], used: ['vote'] };
    const called = (...names: string[]): VariableGroup[] => names.map((name, i) => ({ name, items: i ? ['q3', 'q4'] : ['q1', 'q2'] }));
    const things = (f: VariableGroup[]) => thingsOf(procedure, option, slots, { factors: f });
    const first = called('Trust', '');
    value = heldPaths([{ to: 'Factor 2', from: ['Trust'] }, { to: 'vote', from: ['Factor 2'] }], things(first));
    // On the way to "Trust in police" the second factor is for a moment called the same as the first.
    value = heldPaths(value, things(called('Trust', 'Trust')));
    expect(sent(slots, called('Trust', 'Trust in police'))).toEqual([{ to: 'Trust in police', from: ['Trust'] }, { to: 'vote', from: ['Trust in police'] }]);
    value = withoutFactor(heldPaths(value, things(first)), 0);
    expect(sent(slots, [{ name: '', items: slots.items }])).toEqual([{ to: 'vote', from: ['Factor 1'] }]);
  });

  it('finds a circle and no other', () => {
    expect(circleIn([{ to: 'c', from: ['a', 'b'] }, { to: 'b', from: ['a'] }, { to: 'd', from: ['c', 'b', 'a'] }])).toBeNull();
    expect(circleIn([{ to: 'b', from: ['a'] }, { to: 'c', from: ['b'] }, { to: 'a', from: ['c'] }])).toHaveLength(4);
  });
});
