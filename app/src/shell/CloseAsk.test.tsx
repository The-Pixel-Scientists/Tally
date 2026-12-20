// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Asking before a window with unsaved work closes (#157).

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { CloseAsk } from './CloseAsk.tsx';

const show = (quitting: boolean, onAnswer: (close: boolean) => void) =>
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <CloseAsk quitting={quitting} onAnswer={onAnswer} />
    </StoreProvider>,
  );

it('closes without saving, or keeps the window on Cancel', async () => {
  const user = userEvent.setup();
  const answer = vi.fn();
  show(true, answer);
  expect(await screen.findByText(/Tally is about to quit/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(answer).toHaveBeenLastCalledWith(false);
  await user.click(screen.getByRole('button', { name: 'Don’t save' }));
  expect(answer).toHaveBeenLastCalledWith(true);
});

it('keeps the window when the save does not happen', async () => {
  const user = userEvent.setup();
  const answer = vi.fn();
  show(false, answer);
  await user.click(await screen.findByRole('button', { name: 'Save' }));
  expect(answer).not.toHaveBeenCalledWith(true);
});
