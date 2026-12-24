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
import { keepDraft } from '../data/sortDrafts.ts';
import type { Draft } from '../data/sortDrafts.ts';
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

it('says which sorted answers closing would lose, before anything else', async () => {
  const user = userEvent.setup();
  const answer = vi.fn();
  const file = (recording as unknown as Recording).files.files[0]!;
  const draft = { changed: true } as Draft;
  keepDraft(file.id, 'why', draft);
  keepDraft('A file since deleted', 'where', draft);
  show(false, answer);
  expect(await screen.findByText(new RegExp(`loses the sorting of why \\(${file.name}\\)\\.`))).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Go back' }));
  expect(answer).toHaveBeenLastCalledWith(false);
  await user.click(screen.getByRole('button', { name: 'Lose it and close' }));
  expect(answer).toHaveBeenLastCalledWith(true);
  keepDraft(file.id, 'why', { ...draft, changed: false });
  expect(await screen.findByText(/Changes you don’t save are kept/)).toBeTruthy();
});
