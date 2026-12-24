// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Preferences opens at its top, on the choice of mode (#273).

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { PreferencesDialog } from './Preferences.tsx';

it('opens with focus on the chosen mode at the top, not on Done at the foot', async () => {
  localStorage.setItem('tally.mode', 'expert');
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <PreferencesDialog open onOpenChange={() => {}} addons={null} updates={null} />
    </StoreProvider>,
  );
  const expert = await screen.findByRole('radio', { name: /Expert/ });
  await expect.poll(() => document.activeElement).toBe(expert);
  expect(document.activeElement).not.toBe(screen.getByRole('button', { name: 'Done' }));
});

it('starts Basic with a few settings and the rest a press away, unless asked for one of them (#416)', async () => {
  localStorage.setItem('tally.mode', 'basic');
  const show = (at?: string) => (
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <PreferencesDialog open onOpenChange={() => {}} addons={null} updates={null} at={at} />
    </StoreProvider>
  );
  const first = render(show());
  expect(await screen.findByRole('heading', { name: 'Reading' })).toBeTruthy();
  expect(screen.queryByRole('heading', { name: 'Shortcuts' })).toBeNull();
  const more = screen.getByRole('button', { name: 'More settings' });
  expect(more.getAttribute('aria-expanded')).toBe('false');
  await userEvent.setup().click(more);
  expect(screen.getByRole('heading', { name: 'Shortcuts' })).toBeTruthy();
  first.unmount();

  render(show('pref-keys'));
  const asked = await screen.findByRole('heading', { name: 'Shortcuts' });
  await expect.poll(() => document.activeElement).toBe(asked);
  localStorage.setItem('tally.mode', 'expert');
});
