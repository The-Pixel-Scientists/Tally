// SPDX-License-Identifier: AGPL-3.0-or-later

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Margin, OptionValue, Procedure, ProcedureOption, Targets } from '../engine/types.ts';
import { missing } from './spec.ts';
import { TargetsField } from './TargetsField.tsx';

const GENDER: Margin = { vars: ['gender'], title: 'Gender', unanswered: 0, cells: [{ at: ['1'], label: 'Women', n: 287, share: 47.8 }, { at: ['2'], label: 'Men', n: 313, share: 52.2 }] };
const REGION: Margin = { vars: ['region'], title: 'Region', unanswered: 3, cells: ['North', 'South', 'East'].map((label, i) => ({ at: [String(i + 1)], label, n: 199, share: 33.3 })) };
const shares = vi.fn(async (_: string, { vars }: { vars: string[] }) => [GENDER, REGION].filter((m) => vars.includes(m.vars[0]!)));
const store = { engine: { shares }, file: { id: 'f', changed_at: 't' } };
vi.mock('../app/store.tsx', () => ({ useStore: () => store }));

const option: ProcedureOption = { id: 'targets', label: 'Population figures', type: 'targets', default: null, choices: [], hint: 'Percentages.', min: null, max: null, show_if: null, levels_of: '', of: 'vars', crossed_when: { method: ['cells'] }, start_from: 'start' };

let value: OptionValue;
function Dialog({ vars }: { vars: string[] }) {
  const [v, setV] = useState<OptionValue>(null);
  value = v;
  return <TargetsField option={option} value={v} vars={vars} crossed={false} start={null} onChange={setV} />;
}
const box = (name: string) => screen.findByRole('spinbutton', { name: `Population figure for ${name}` });

describe('population figures', () => {
  beforeEach(() => {
    shares.mockClear();
  });

  it('has a box for each category, and holds what is typed by code', async () => {
    render(<Dialog vars={['gender']} />);
    fireEvent.change(await box('Women, Gender'), { target: { value: '51' } });
    expect(value).toEqual([{ vars: ['gender'], cells: [{ at: ['1'], share: 51 }, { at: ['2'], share: null }] }]);
  });

  it('fills down from a pasted column', async () => {
    render(<Dialog vars={['region']} />);
    fireEvent.paste(await box('North, Region'), { clipboardData: { getData: () => 'North\t40%\nSouth\t35.5%\nEast\t24.5%\n' } });
    expect((value as Targets[])[0]!.cells.map((c) => c.share)).toEqual([40, 35.5, 24.5]);
    expect(screen.getByText('3 cases have no answer.')).toBeTruthy();
  });

  it('goes by the names beside the figures, whatever box and order they are pasted in', async () => {
    render(<Dialog vars={['region']} />);
    fireEvent.paste(await box('South, Region'), { clipboardData: { getData: () => 'Region\tCensus 2021\neast\t24.5\nNorth\t40\nSouth\t35.5\nTotal\t100\n' } });
    expect((value as Targets[])[0]!.cells.map((c) => c.share)).toEqual([40, 35.5, 24.5]);
  });

  it('says why and changes nothing when a paste does not fit', async () => {
    render(<Dialog vars={['region']} />);
    fireEvent.change(await box('North, Region'), { target: { value: '7' } });
    fireEvent.paste(await box('South, Region'), { clipboardData: { getData: () => '1\n2\n3' } });
    expect(screen.getByRole('alert').textContent).toContain('You pasted 3 figures and there are 2 boxes from this one down.');
    expect((value as Targets[])[0]!.cells.map((c) => c.share)).toEqual([7, null, null]);
    fireEvent.change(await box('South, Region'), { target: { value: '8' } });
    expect(screen.queryByText(/You pasted/)).toBeNull();
  });

  it('keeps figures when a variable is taken out and put back', async () => {
    const { rerender } = render(<Dialog vars={['gender', 'region']} />);
    fireEvent.change(await box('Men, Gender'), { target: { value: '49' } });
    rerender(<Dialog vars={['region']} />);
    await waitFor(() => expect(value).toHaveLength(1));
    rerender(<Dialog vars={['gender', 'region']} />);
    expect(((await box('Men, Gender')) as HTMLInputElement).value).toBe('49');
  });

  it('keeps the figures of a preset opened before any variable is chosen', async () => {
    function Preset({ vars }: { vars: string[] }) {
      const [v, setV] = useState<OptionValue>([{ vars: ['gender'], cells: [{ at: ['1'], share: 51 }, { at: ['2'], share: 49 }] }]);
      return <TargetsField option={option} value={v} vars={vars} crossed={false} start={null} onChange={setV} />;
    }
    const { rerender } = render(<Preset vars={[]} />);
    rerender(<Preset vars={['gender']} />);
    expect(((await box('Men, Gender')) as HTMLInputElement).value).toBe('49');
  });

  it('says when the figures do not add up to 100', async () => {
    render(<Dialog vars={['gender']} />);
    fireEvent.change(await box('Women, Gender'), { target: { value: '51' } });
    expect(screen.queryByText(/do not add up/)).toBeNull();
    fireEvent.change(await box('Men, Gender'), { target: { value: '39' } });
    expect(screen.getByText(/do not add up to 100/)).toBeTruthy();
  });
});

describe('typing at once', () => {
  it('keeps a figure typed before the boxes have settled', async () => {
    const said: OptionValue[] = [];
    // A parent that is slow to hand the value back: what the field says last must still hold what was typed.
    render(<TargetsField option={option} value={null} vars={['gender']} crossed={false} start={null} onChange={(v) => said.push(v)} />);
    fireEvent.change(await box('Women, Gender'), { target: { value: '51' } });
    expect((said.at(-1) as Targets[])[0]!.cells[0]!.share).toBe(51);
  });
});

describe('what still stops it running', () => {
  const p = { slots: [{ id: 'vars', label: 'What you know', measures: [], types: [], min: 1, max: 12, hint: '' }], options: [option] } as unknown as Procedure;
  const full = (vars: string[]): Targets => ({ vars, cells: [{ at: vars.map(() => '1'), share: 100 }] });
  it('asks for every figure, of each variable or of the combinations', () => {
    expect(missing(p, { vars: ['a', 'b'] }, { method: 'rake', targets: [full(['a'])] })).toBe('Give the population figure for every category of b.');
    expect(missing(p, { vars: ['a', 'b'] }, { method: 'rake', targets: [full(['a']), full(['b'])] })).toBeNull();
    expect(missing(p, { vars: ['a', 'b'] }, { method: 'cells', targets: [full(['a']), full(['b'])] })).toBe('Give the population figure for every category of a × b.');
    expect(missing(p, { vars: ['a', 'b'] }, { method: 'cells', targets: [full(['b', 'a'])] })).toBeNull();
  });
});
