// SPDX-License-Identifier: AGPL-3.0-or-later

import { fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { usePreview } from '../analyse/usePreview.ts';
import type { Engine } from '../engine/client.ts';
import type { Check, DataFile } from '../engine/types.ts';
import { CheckView, useCheck } from './CheckView.tsx';

// The engine's changed_at says when the data changed. Marking codes as missing changes the description of the data alone.
const before = { id: 'f', rows: 10, changed_at: '2026-12-24T12:00:00Z', weight: null, variables: [{ name: 'Age', missing: [] }] } as unknown as DataFile;
const after = { ...before, variables: [{ name: 'Age', missing: [999] }] } as unknown as DataFile;

const check = vi.fn(async () => ({ findings: [], counts: { fix: 0, look: 0, note: 0 } }));
const store = { engine: { check } };
vi.mock('../app/store.tsx', () => ({ useStore: () => store }));

describe('a finding about more variables than it names', () => {
  it('says how many more', () => {
    const found = { id: 'a_register', level: 'look', title: 'A register', detail: 'Marks.', vars: [{ name: 'd1', note: '' }], more: 2 } as const;
    const whole: Check = { cases: 10, variables: 3, counts: { fix: 0, look: 1, note: 0 }, findings: [{ ...found, vars: [...found.vars] }] };
    const { rerender } = render(<CheckView check={whole} error={null} />);
    expect(screen.getByText('and 2 more')).toBeTruthy();
    rerender(<CheckView check={{ ...whole, findings: [{ ...whole.findings[0]!, more: 0 }] }} error={null} />);
    expect(screen.queryByText(/more$/)).toBeNull();
  });
});

describe('several fixes at once', () => {
  const finding = (id: string, level: 'fix' | 'look', op: string | null) => ({ id, level, title: id, detail: '', vars: [], more: 0, ...(op ? { fix: { label: `Mend ${id}`, op, args: {} } } : { fix: null }) });
  const whole = (...findings: unknown[]) => ({ cases: 10, variables: 3, counts: { fix: 2, look: 1, note: 0 }, findings }) as unknown as Check;

  it('are made by one button, but for those that change what a row is', async () => {
    const mendAll = vi.fn(async () => undefined);
    Object.assign(store, { mendAll });
    const many = whole(finding('amounts', 'fix', 'as_numbers'), finding('turned', 'fix', 'transpose'), finding('dates', 'fix', 'as_dates'), finding('bands', 'look', 'autorecode'));
    const { rerender } = render(<CheckView check={many} error={null} />);
    const all = screen.getByRole('button', { name: 'Make both fixes' });
    all.focus();
    fireEvent.click(all);
    expect(mendAll).toHaveBeenCalledWith(['amounts', 'dates']);
    await screen.findByRole('button', { name: 'Make both fixes' });
    rerender(<CheckView check={whole(finding('turned', 'fix', 'transpose'))} error={null} />);
    expect(screen.queryByRole('button', { name: /^Make/ })).toBeNull();
    expect(document.activeElement?.textContent).toMatch(/^1 thing to look at/);
  });

  it('are left to their own button where there is only one', () => {
    render(<CheckView check={whole(finding('amounts', 'fix', 'as_numbers'), finding('bands', 'look', 'autorecode'))} error={null} />);
    expect(screen.queryByRole('button', { name: /^Make/ })).toBeNull();
  });
});

describe('a finding that only the person can settle', () => {
  it('has a button for each way, and is left out of the fixes made together', () => {
    const way = (first: string) => ({ label: `${first} first`, op: 'as_dates', args: { vars: ['When'], first } });
    const two = { id: 'dates_two_ways', level: 'fix', title: 'Dates', detail: '', vars: [], more: 0, ways: [way('day'), way('year')] };
    const transform = vi.fn();
    Object.assign(store, { transform });
    render(<CheckView check={{ cases: 9, variables: 2, counts: { fix: 1, look: 0, note: 0 }, findings: [two] } as unknown as Check} error={null} />);
    expect(screen.queryByRole('button', { name: /^Make/ })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'year first' }));
    expect(transform).toHaveBeenCalledWith({ op: 'as_dates', vars: ['When'], first: 'year' });
    expect(screen.getByRole('button', { name: 'day first' })).toBeTruthy();
  });
});

describe('a change to the labels, missing codes or measures of a file', () => {
  it('has the data check made again', async () => {
    const { rerender } = renderHook(({ file }) => useCheck(file), { initialProps: { file: before } });
    await waitFor(() => expect(check).toHaveBeenCalledTimes(1));
    rerender({ file: before });
    expect(check).toHaveBeenCalledTimes(1);
    rerender({ file: after });
    await waitFor(() => expect(check).toHaveBeenCalledTimes(2));
  });

  it('has the preview made again', async () => {
    const run = vi.fn(async () => ({ result: { title: 'Age' } }));
    const engine = { run } as unknown as Engine;
    const slots = { vars: ['Age'] };
    const { rerender } = renderHook(({ file }) => usePreview({ engine, file, procedure: 'descriptives', slots, options: {}, needs: null, cannotRun: false, running: false }), { initialProps: { file: before } });
    await waitFor(() => expect(run).toHaveBeenCalledTimes(1), { timeout: 3000 });
    rerender({ file: after });
    await waitFor(() => expect(run).toHaveBeenCalledTimes(2), { timeout: 3000 });
  });
});

describe('a finding that names the cases', () => {
  it('has a button that goes to each', () => {
    const far = { id: 'far_out', level: 'look', title: 'Far', detail: '', vars: [{ name: 'Height', note: '1 far above', cases: [1233] }], more: 0 };
    const copies = { id: 'duplicate_cases', level: 'look', title: 'Copies', detail: '', vars: [], more: 0, at: [4] };
    const onShow = vi.fn();
    render(<CheckView check={{ cases: 9000, variables: 2, counts: { fix: 0, look: 2, note: 0 }, findings: [far, copies] } as unknown as Check} error={null} onShow={onShow} />);
    fireEvent.click(screen.getByRole('button', { name: 'Show Height in case 1,234' }));
    expect(onShow).toHaveBeenLastCalledWith(1233, 'Height');
    fireEvent.click(screen.getByRole('button', { name: 'Show case 5' }));
    expect(onShow).toHaveBeenLastCalledWith(4, undefined);
  });

  it('asks what numbers mean only where that is what is wrong', () => {
    const codes = { id: 'codes_unnamed', level: 'look', title: 'Codes', detail: '', vars: [{ name: 'Gender', note: '1 and 2' }], more: 0 };
    const empty = { id: 'mostly_missing', level: 'look', title: 'Empty', detail: '', vars: [{ name: 'Fax', note: '90% missing' }], more: 0 };
    const onName = vi.fn();
    render(<CheckView check={{ cases: 90, variables: 2, counts: { fix: 0, look: 2, note: 0 }, findings: [codes, empty] } as unknown as Check} error={null} onName={onName} />);
    fireEvent.click(screen.getByRole('button', { name: 'Say what the numbers in Gender mean' }));
    expect(onName).toHaveBeenCalledWith('Gender');
    expect(screen.queryByRole('button', { name: /Fax/ })).toBeNull();
  });
});
