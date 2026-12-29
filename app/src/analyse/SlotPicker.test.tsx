// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Picking variables for a slot by keyboard alone.

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it, vi } from 'vitest';

import type { Mode } from '../app/store.tsx';
import type { Slot, Variable } from '../engine/types.ts';
import { saysTheSame, SlotPicker } from './SlotPicker.tsx';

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

it('adds all that a search finds at once, and never by Enter alone', async () => {
  Element.prototype.scrollIntoView ??= () => {};
  const user = userEvent.setup();
  const marks = ['reading_autumn', 'maths_autumn', 'reading_spring', 'maths_spring', 'reading_summer'].map(variable);
  function Marks({ id, max }: { id: string; max: number | null }) {
    const [chosen, setChosen] = useState<string[]>([]);
    return (
      <>
        <SlotPicker slot={{ ...slot(max), id }} variables={marks} chosen={chosen} onChange={setChosen} />
        <output>{chosen.join(' ')}</output>
      </>
    );
  }
  const first = render(<Marks id="measures" max={null} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  expect(screen.queryByText(/^Add all/)).toBeNull();
  await user.keyboard('reading');
  expect(screen.getAllByRole('option')[0]!.textContent).toBe('All with “reading” Add all 3');
  expect(screen.getByRole('option', { selected: true }).textContent).toContain('reading_autumn');
  await user.keyboard('{ArrowUp}{Enter}');
  expect(screen.getByRole('status').textContent).toBe('reading_autumn reading_spring reading_summer');
  first.unmount();
  // No more than there is room for.
  const second = render(<Marks id="measures" max={2} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  await user.keyboard('reading');
  expect(screen.queryByText(/^Add all/)).toBeNull();
  second.unmount();
  // Where any variable will do, all of them are one press away.
  render(<Marks id="vars" max={null} />);
  await user.click(screen.getByRole('button', { name: 'Add a variable to Measures' }));
  await user.click(screen.getByRole('option', { name: 'Every variable here Add all 5' }));
  expect(screen.getByRole('status').textContent!.split(' ')).toHaveLength(5);
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
});

it('leaves out of every variable what holds nothing to count, and says so', async () => {
  const of = (name: string, more: Partial<Variable>): Variable => ({ ...variable(name), label: '', ...more });
  const survey = [
    of('Respondent_ID', { stats: { valid: 300, distinct: 300 } }),
    of('IP', { type: 'text', measure: 'nominal', stats: { valid: 300, distinct: 299 } }),
    of('Nickname', { stats: { valid: 0, distinct: 0 } }),
    of('Fee', { stats: { valid: 300, distinct: 298 } }),
    of('Region', { measure: 'nominal', stats: { valid: 290, distinct: 4 } }),
    of('Age', { stats: { valid: 288, distinct: 50 } }),
    of('_index', { stats: { valid: 300, distinct: 300, min: 1, max: 300 } }),
    of('gps_latitude', { stats: { valid: 300, distinct: 200, min: 1.2, max: 1.4 } }),
    of('Collector_ID', { stats: { valid: 300, distinct: 2 } }),
    of('Start_Date', { type: 'date', stats: { valid: 300, distinct: 20 } }),
    of('water', { label: 'Water', type: 'text', measure: 'nominal', stats: { valid: 300, distinct: 7 } }),
    of('water_well', { label: 'Water/well', stats: { valid: 300, distinct: 2 } }),
    of('water_tap', { label: 'Water/tap', stats: { valid: 300, distinct: 2 } }),
    of('Rank', { label: 'Rank these', type: 'text', measure: 'nominal', stats: { valid: 300, distinct: 20 } }),
    of('Rank_a', { label: 'Rank these: Tea', stats: { valid: 300, distinct: 2 } }),
    of('Rank_b', { label: 'Rank these: Cake', stats: { valid: 300, distinct: 2 } }),
  ];
  const chosen = vi.fn();
  const user = userEvent.setup();
  const any = { ...slot(null), id: 'vars', measures: ['scale', 'nominal'], types: ['number', 'text'] } as Slot;
  const first = render(<SlotPicker slot={any} variables={survey} counting chosen={[]} onChange={chosen} />);
  await user.click(screen.getByRole('button', { name: /^Add a variable/ }));
  await user.click(screen.getByRole('option', { name: 'Every variable here without Respondent_ID and 7 others: nothing there to count Add all 7' }));
  expect(chosen).toHaveBeenCalledWith(['Fee', 'Region', 'Age', 'water_well', 'water_tap', 'Rank_a', 'Rank_b']);
  first.unmount();
  // To look at what is missing, or to change them, they are all wanted.
  render(<SlotPicker slot={any} variables={survey} chosen={[]} onChange={chosen} />);
  await user.click(screen.getByRole('button', { name: /^Add a variable/ }));
  expect(screen.getByRole('option', { name: 'Every variable here Add all 15' })).toBeTruthy();
});

it('does not say a name again that is only its label with underscores', () => {
  expect(saysTheSame('Length_of_service', 'Length of service')).toBe(true);
  expect(saysTheSame('Q2_I_understand_how_my_work_contributes_', 'Q2. I understand how my work contributes to our goals')).toBe(true);
  expect(saysTheSame('q2', 'Q2. I understand how my work contributes')).toBe(false);
  expect(saysTheSame('engagement', 'engagement (mean of 8 questions)')).toBe(true);
  expect(saysTheSame('wt', 'Survey weight')).toBe(false);
});
