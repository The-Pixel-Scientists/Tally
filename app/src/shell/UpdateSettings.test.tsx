// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Updates in Preferences (#27), against a stand-in for the shell.

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { UpdateSettings } from './UpdateSettings.tsx';
import type { UpdateApi, UpdateInfo, UpdateStatus } from './desktop.ts';

const on: UpdateStatus = { enabled: true, decided: 'on', currentVersion: '0.1.0' };

function shell(first: UpdateStatus, found: UpdateInfo | null = null) {
  let now = first;
  const api: UpdateApi = {
    status: async () => now,
    setChecks: async (enabled) => {
      now = { ...now, enabled, decided: enabled ? 'on' : 'user' };
      return now;
    },
    check: async () => found,
    install: vi.fn(async () => {}),
  };
  return api;
}

const show = (api: UpdateApi) =>
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <UpdateSettings api={api} />
    </StoreProvider>,
  );

const box = () => screen.getByRole('checkbox', { name: /Check for updates when Tally starts/ });

it('switches the check off and on, and checks only while it is on', async () => {
  const user = userEvent.setup();
  show(shell(on));
  expect(await screen.findByText('This is Tally 0.1.0.')).toBeTruthy();
  expect((box() as HTMLInputElement).checked).toBe(true);
  await user.click(screen.getByRole('button', { name: 'Check now' }));
  expect(await screen.findByText('Tally is up to date.')).toBeTruthy();
  await user.click(box());
  expect((box() as HTMLInputElement).checked).toBe(false);
  expect(screen.queryByRole('button', { name: 'Check now' })).toBeNull();
  expect(screen.queryByText('Tally is up to date.')).toBeNull();
  await user.click(box());
  expect(await screen.findByRole('button', { name: 'Check now' })).toBeTruthy();
});

it('offers an update it finds, and installs it when asked', async () => {
  const user = userEvent.setup();
  const api = shell(on, { version: '0.2.0', notes: 'Faster charts.' });
  show(api);
  await user.click(await screen.findByRole('button', { name: 'Check now' }));
  expect(await screen.findByText('Tally 0.2.0 is available')).toBeTruthy();
  expect(screen.getByText('Faster charts.')).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Install and restart' }));
  expect(api.install).toHaveBeenCalledOnce();
});

it('says when an organisation manages the check, with no switch to use', async () => {
  show(shell({ enabled: false, decided: 'policy', currentVersion: '0.1.0' }));
  expect(await screen.findByText(/Your organisation manages update checks/)).toBeTruthy();
  expect((box() as HTMLInputElement).disabled).toBe(true);
  expect(screen.queryByRole('button', { name: 'Check now' })).toBeNull();
});

it('says when this copy cannot update itself', async () => {
  show(shell({ enabled: false, decided: 'unavailable', currentVersion: '0.1.0' }));
  expect(await screen.findByText(/cannot update itself/)).toBeTruthy();
  expect((box() as HTMLInputElement).disabled).toBe(true);
  expect(box().getAttribute('aria-describedby')).toBe('pref-updates-about');
});

it('shows the shell’s words when it refuses', async () => {
  const user = userEvent.setup();
  const api = shell(on);
  api.check = async () => {
    throw new Error('The network is not reachable.');
  };
  show(api);
  await user.click(await screen.findByRole('button', { name: 'Check now' }));
  expect((await screen.findByRole('alert')).textContent).toBe('Tally could not check for updates: The network is not reachable.');
});
