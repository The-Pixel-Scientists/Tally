// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Picking variables for a slot by keyboard alone.

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';

import type { Slot, Variable } from '../engine/types.ts';
import { SlotPicker } from './SlotPicker.tsx';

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
