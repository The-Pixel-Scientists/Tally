// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Picking variables for a slot by keyboard alone.

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it, vi } from 'vitest';

import type { Mode } from '../app/store.tsx';
import type { Slot, Variable } from '../engine/types.ts';
import { SlotPicker } from './SlotPicker.tsx';

const now = vi.hoisted(() => ({ mode: null as Mode | null }));
vi.mock('../app/store.tsx', async (real) => ({ ...(await real<typeof import('../app/store.tsx')>()), useMode: () => now.mode }));

const variable = (name: string): Variable => ({
  name,
  label: `${name} label`,
  type: 'number',
  measure: 'scale',
  values: {},
  missing: [],
  missing_range: null,
  decimals: 0,
  stats: { valid: 10, distinct: 10 },
});
const variables = ['age', 'income', 'score'].map(variable);
const slot = (max: number | null): Slot => ({ id: 's', label: 'Measures', measures: ['scale'], types: ['number'], min: 1, max, hint: '' });

function Picker({ max }: { max: number | null }) {
  const [chosen, setChosen] = useState<string[]>([]);
  return (
    <>
      <SlotPicker slot={slot(max)} variables={variables} chosen={chosen} onChange={setChosen} />
      <button type="button">Next thing</button>
    </>
  );
}

it('lets Tab leave the list of variables, back to the button that opened it', async () => {
  const user = userEvent.setup();
  render(<Picker max={null} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  await user.keyboard('inc{Enter}');
  expect(document.activeElement).toBe(screen.getByRole('combobox', { name: 'Find a variable for Measures' }));
  await user.keyboard('{Tab}');
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Add another to Measures' }));
  await user.keyboard('{Tab}');
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Next thing' }));
});

it('keeps focus in the slot when picking fills it and its button goes', async () => {
  const user = userEvent.setup();
  render(<Picker max={1} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  await user.keyboard('score{Enter}');
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Remove score' }));
});

const filed = (name: string, folder?: string): Variable => ({ ...variable(name), ...(folder ? { folder } : {}) });
const inFolder = [filed('age', 'About you'), filed('q1', 'Safety'), filed('weight'), filed('q2', 'Safety'), filed('income', 'About you'), filed('q3', 'Safety')];
function Filed({ max }: { max: number | null }) {
  const [chosen, setChosen] = useState<string[]>([]);
  return (
    <>
      <SlotPicker slot={slot(max)} variables={inFolder} chosen={chosen} onChange={setChosen} />
      <output>{chosen.join(' ')}</output>
    </>
  );
}

it('lists the variables by folder, and adds a whole folder at once', async () => {
  Element.prototype.scrollIntoView ??= () => {};
  const user = userEvent.setup();
  render(<Filed max={null} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  const places = () => screen.getAllByRole('option').map((o) => o.textContent!.replace(/^Scale| label.*/g, ''));
  expect(places()).toEqual(['About you Add all 2', 'age', 'income', 'Safety Add all 3', 'q1', 'q2', 'q3', 'weight']);
  expect(screen.getByRole('group', { name: 'In no folder' })).toBeTruthy();
  // Enter takes the first variable, never a whole folder that nobody asked for.
  await user.keyboard('{Enter}');
  expect(screen.getByRole('status').textContent).toBe('age');
  await user.type(screen.getByRole('combobox'), 'safe');
  expect(places()).toEqual(['Safety Add all 3', 'q1', 'q2', 'q3']);
  await user.keyboard('{ArrowUp}');
  expect(screen.getByRole('option', { selected: true }).textContent).toBe('Safety Add all 3');
  await user.keyboard('{Enter}');
  expect(screen.getByRole('status').textContent).toBe('age q1 q2 q3');
});

it('does not offer more of a folder than the slot has room for', async () => {
  const user = userEvent.setup();
  render(<Filed max={2} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  expect(screen.getAllByText(/^Add all/).map((e) => e.textContent)).toEqual(['Add all 2']);
});

it('puts the answers to one question under it, and adds them together', async () => {
  Element.prototype.scrollIntoView ??= () => {};
  const user = userEvent.setup();
  const ways = [{ name: 'ways', label: 'How do you travel?', kind: 'dichotomy' as const, vars: ['way_bus', 'way_train'], counted: 1 }];
  function Asked() {
    const [chosen, setChosen] = useState<string[]>([]);
    return (
      <>
        <SlotPicker slot={slot(null)} variables={['age', 'way_bus', 'way_train'].map((n) => variable(n))} sets={ways} chosen={chosen} onChange={setChosen} />
        <output>{chosen.join(' ')}</output>
      </>
    );
  }
  render(<Asked />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  // The file has no folders, so none is mentioned.
  expect(screen.getByRole('group', { name: 'Everything else' })).toBeTruthy();
  await user.type(screen.getByRole('combobox'), 'travel');
  await user.click(screen.getByRole('option', { name: 'How do you travel? Add all 2' }));
  expect(screen.getByRole('status').textContent).toBe('way_bus way_train');
  await user.keyboard('{Tab}');
  // All of it is one thing to read and to remove.
  await user.click(screen.getByRole('button', { name: 'Remove How do you travel?' }));
  expect(screen.getByRole('status').textContent).toBe('');
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  // Taken apart, one answer can be left out.
  await user.click(document.activeElement!);
  await user.click(screen.getByRole('option', { name: 'How do you travel? Add all 2' }));
  await user.keyboard('{Tab}');
  await user.click(screen.getByRole('button', { name: '2 answers' }));
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Remove way_bus' }));
  await user.keyboard('{Enter}');
  expect(screen.getByRole('status').textContent).toBe('way_train');
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Remove way_train' }));
});

it('lists last a question that another slot already holds', async () => {
  const user = userEvent.setup();
  const ways = [{ name: 'ways', label: 'How do you travel?', kind: 'dichotomy' as const, vars: ['way_bus', 'way_train'], counted: 1 }];
  render(<SlotPicker slot={slot(null)} variables={['way_bus', 'way_train', 'age'].map((n) => variable(n))} sets={ways} elsewhere={['way_bus', 'way_train']} chosen={[]} onChange={() => {}} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  expect(screen.getAllByRole('group').slice(-2).map((g) => g.getAttribute('aria-label'))).toEqual(['Everything else', 'How do you travel?']);
});

it('leads with the question in Basic, and with the short name in Expert', () => {
  const asked = [{ ...variable('q3'), label: 'How old are you?' }];
  const shown = (mode: Mode) => {
    now.mode = mode;
    const { container, unmount } = render(<SlotPicker slot={slot(null)} variables={asked} chosen={['q3']} onChange={() => {}} />);
    const words = container.textContent!;
    unmount();
    now.mode = null;
    return words.indexOf('How old are you?') < words.indexOf('q3');
  };
  expect(shown('basic')).toBe(true);
  expect(shown('expert')).toBe(false);
});
