// SPDX-License-Identifier: AGPL-3.0-or-later

import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it } from 'vitest';

import type { OptionValue, Procedure, ProcedureOption } from '../engine/types.ts';
import { GroupsField } from './GroupsField.tsx';
import { missing } from './spec.ts';

const option: ProcedureOption = { id: 'factors', label: 'Which items measure which factor', type: 'groups', default: null, choices: [], hint: '', min: null, max: null, show_if: null, levels_of: '', of: 'items' };
const procedure = { slots: [{ id: 'items', label: 'Items', min: 3 }], options: [option] } as unknown as Procedure;

let value: OptionValue;
function Dialog({ vars }: { vars: string[] }) {
  const [v, setV] = useState<OptionValue>(value);
  value = v;
  return <GroupsField option={option} value={v} vars={vars} onChange={setV} />;
}
const left = (vars: string[]) => missing(procedure, { items: vars }, { factors: value });

describe('sorting items into factors', () => {
  beforeEach(() => {
    value = null;
  });

  it('starts with one factor for everything, and needs nothing typed', () => {
    render(<Dialog vars={['a', 'b', 'c']} />);
    expect(screen.queryByRole('table')).toBeNull();
    expect(value).toBeNull();
    expect(left(['a', 'b', 'c'])).toBeNull();
  });

  it('moves an item with one click once there is a second factor', () => {
    const vars = ['a', 'b', 'c', 'd'];
    render(<Dialog vars={vars} />);
    fireEvent.change(screen.getByLabelText('Name of factor 1'), { target: { value: 'Trust' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add a factor' }));
    expect(document.activeElement).toBe(screen.getByLabelText('Name of factor 2'));
    expect(left(vars)).toBe('Give Factor 2 at least two items.');
    fireEvent.click(screen.getByLabelText('d measures Factor 2'));
    fireEvent.click(screen.getByLabelText('c measures Factor 2'));
    expect(value).toEqual([{ name: 'Trust', items: ['a', 'b'] }, { name: '', items: ['c', 'd'] }]);
    expect(left(vars)).toBeNull();
    fireEvent.change(screen.getByLabelText('Name of factor 2'), { target: { value: 'trust' } });
    expect(left(vars)).toMatch(/called trust/);
  });

  it('lets an item measure two factors when asked, and goes back to one', () => {
    value = [{ name: 'A', items: ['a', 'b', 'c'] }, { name: 'B', items: ['d', 'e'] }];
    render(<Dialog vars={['a', 'b', 'c', 'd', 'e']} />);
    const more = screen.getByLabelText('An item may measure more than one factor');
    fireEvent.click(more);
    fireEvent.click(screen.getByLabelText('c measures B'));
    expect(value).toEqual([{ name: 'A', items: ['a', 'b', 'c'] }, { name: 'B', items: ['c', 'd', 'e'] }]);
    fireEvent.click(more);
    expect(value).toEqual([{ name: 'A', items: ['a', 'b', 'c'] }, { name: 'B', items: ['d', 'e'] }]);
  });

  it('follows the items chosen, and gives everything back to the last factor left', () => {
    value = [{ name: 'A', items: ['a', 'b'] }, { name: 'B', items: ['c', 'd'] }];
    const { rerender } = render(<Dialog vars={['a', 'b', 'c', 'd', 'e']} />);
    expect(left(['a', 'b', 'c', 'd', 'e'])).toBe('Say which factor e measures.');
    rerender(<Dialog vars={['a', 'b', 'c']} />);
    expect(value).toEqual([{ name: 'A', items: ['a', 'b'] }, { name: 'B', items: ['c'] }]);
    fireEvent.click(screen.getByRole('button', { name: 'Remove B' }));
    expect(value).toEqual([{ name: 'A', items: ['a', 'b', 'c'] }]);
  });
});
