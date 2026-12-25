// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Undoing and redoing under Steps by keyboard alone.

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';

import type { DataFile, Step } from '../engine/types.ts';
import { StepsView } from './StepsView.tsx';

const store = { steps: [] as Step[], undoChange: vi.fn(), redoChange: vi.fn() };
vi.mock('../app/store.tsx', () => ({ useStore: () => store }));

const step = (id: string) => ({ id, say: `Change ${id}`, at: '2026-12-25T10:00:00Z' }) as Step;
const file = (redo?: string) => ({ id: 'f', name: 'File', steps: store.steps, redo }) as unknown as DataFile;

it('keeps the place on what can be pressed next, though the file is read again before the change is done', async () => {
  store.steps = [step('one')];
  const { rerender } = render(<StepsView file={file()} />);
  screen.getByRole('button', { name: 'Undo' }).focus();
  await userEvent.keyboard('{Enter}');
  expect(store.undoChange).toHaveBeenCalledOnce();

  store.steps = [step('one')]; // the same steps, read again
  rerender(<StepsView file={file()} />);
  store.steps = [];
  rerender(<StepsView file={file('Change one')} />);
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Redo' }));

  await userEvent.keyboard('{Enter}');
  store.steps = [step('one')];
  rerender(<StepsView file={file()} />);
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Undo' }));
});
