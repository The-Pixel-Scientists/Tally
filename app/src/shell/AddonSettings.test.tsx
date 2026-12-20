// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The DuckDB add-on in Preferences (#137), against a stand-in for the shell.

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { AddonSettings } from './AddonSettings.tsx';
import type { AddonApi, AddonStatus } from './desktop.ts';

const absent: AddonStatus = { name: 'duckdb', installed: false, bundled: false, version: null, canDownload: true };

function shell(first: AddonStatus) {
  let now = first;
  let report: ((received: number, total: number | null) => void) | undefined;
  let finish: (() => void) | undefined;
  const api: AddonApi = {
    status: async () => now,
    install: (_name, progress) => {
      report = progress;
      return new Promise((done) => {
        finish = () => {
          now = { ...now, installed: true, version: '1.4.3' };
          done(now);
        };
      });
    },
    remove: async () => {
      now = absent;
      return now;
    },
  };
  return { api, progress: (r: number, t: number | null) => report!(r, t), finish: () => finish!() };
}

const show = (api: AddonApi) =>
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <AddonSettings api={api} />
    </StoreProvider>,
  );

it('installs DuckDB with progress, then offers to remove it', async () => {
  const user = userEvent.setup();
  const s = shell(absent);
  show(s.api);
  expect(await screen.findByText('Not installed.')).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Install' }));
  expect(await screen.findByText('Starting the download…')).toBeTruthy();
  s.progress(5_242_880, 20_971_520);
  expect(await screen.findByText('Downloading: 25% of 20 MB')).toBeTruthy();
  s.finish();
  expect(await screen.findByText(/version 1\.4\.3/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Remove' }));
  expect(await screen.findByText('Not installed.')).toBeTruthy();
});

it('says why it cannot be downloaded, and offers no button', async () => {
  show(shell({ ...absent, canDownload: false, reason: 'Add-ons are not offered for this kind of computer yet.' }).api);
  expect(await screen.findByText('Add-ons are not offered for this kind of computer yet.')).toBeTruthy();
  expect(screen.queryByRole('button')).toBeNull();
});

it('cannot remove a copy that came with Tally', async () => {
  show(shell({ ...absent, installed: true, bundled: true, version: '1.4.3' }).api);
  expect(await screen.findByText('Installed with Tally.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Remove' })).toBeNull();
});
