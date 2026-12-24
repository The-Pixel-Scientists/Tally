// SPDX-License-Identifier: AGPL-3.0-or-later

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it, vi } from 'vitest';

import type { Variable } from '../engine/types.ts';
import { ValueLabels, rowsToLabel } from './ValueLabels.tsx';

function Form({ start, onSave }: { start: [string, string][]; onSave: (rows: [string, string][]) => void }) {
  const [values, setValues] = useState(start);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSave(values);
      }}
    >
      <ValueLabels values={values} onChange={setValues} numeric />
      <button type="submit">Save</button>
    </form>
  );
}

it('goes to the next row with Enter, makes one after the last, and saves with Ctrl+Enter (#414)', async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  render(<Form start={[]} onSave={onSave} />);
  await user.click(screen.getByRole('button', { name: 'Add a value label' }));
  expect(document.activeElement).toBe(screen.getByRole('textbox', { name: 'Value 1' }));
  await user.keyboard('1{Enter}Yes{Enter}2{Enter}No{Enter}');
  expect(document.activeElement).toBe(screen.getByRole('textbox', { name: 'Value 3' }));
  await user.keyboard('{Enter}{Enter}'); // an empty last row is not followed by more
  expect(screen.getAllByRole('textbox')).toHaveLength(6);
  expect(onSave).not.toHaveBeenCalled();
  await user.keyboard('{Control>}{Enter}{/Control}');
  expect(onSave).toHaveBeenCalledWith([['1', 'Yes'], ['2', 'No'], ['', '']]);
});

it('starts with the codes found and the labels they share', () => {
  const v = (values: Record<string, string>, few?: number[]) => ({ values, stats: { valid: 1, distinct: 1, few } }) as unknown as Variable;
  expect(rowsToLabel([v({ 1: 'Yes', 2: 'No' }, [1, 2]), v({ 1: 'Yes', 2: 'Nope' }, [1, 2, 9])])).toEqual([['1', 'Yes'], ['2', ''], ['9', '']]);
  expect(rowsToLabel([v({}, Array.from({ length: 30 }, (_, i) => i))])).toEqual([]);
  expect(rowsToLabel([v({})])).toEqual([]);
});
