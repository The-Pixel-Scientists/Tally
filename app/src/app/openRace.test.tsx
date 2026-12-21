// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Opening a file while the files are still being opened at start (#256):
// the file asked for last is the one shown, with its own Report.

import { act, render, screen, waitFor } from '@testing-library/react';
import { useEffect } from 'react';
import { expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { StoreProvider, useStore } from './store.tsx';

function Probe({ path }: { path: string }) {
  const { file, results, openPath } = useStore();
  useEffect(() => {
    void openPath(path);
  }, [openPath, path]);
  return (
    <p data-testid="probe">
      {`${file?.name ?? 'none'}: ${results.length} results`}
    </p>
  );
}

it('shows the file opened from the system, not the one the start-up opening finished with later (#256)', async () => {
  const engine = recordedEngine(recording as unknown as Recording);
  const survey = await engine.upload(new File(['a,b\n1,2\n3,4\n'], 'survey.csv'));
  const files = await engine.files();
  const first = files[0]!.id;
  expect(first).not.toBe(survey.id);
  expect((await engine.output(first)).length).toBeGreaterThan(0);
  // The start-up opening of the first file comes back slowly; the file the system handed over is the one already open.
  let release = () => {};
  const slow = new Promise<void>((done) => (release = done));
  const file = engine.file.bind(engine);
  vi.spyOn(engine, 'file').mockImplementation(async (id) => {
    if (id === first) await slow;
    return file(id);
  });
  vi.spyOn(engine, 'openPath').mockImplementation(async () => ({ ...(await file(survey.id)), alreadyOpen: true }));

  render(
    <StoreProvider engine={engine}>
      <Probe path="/data/survey.csv" />
    </StoreProvider>,
  );
  await waitFor(() => expect(screen.getByTestId('probe').textContent).toBe('survey: 0 results'));
  await act(async () => {
    release();
    await slow;
  });
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.getByTestId('probe').textContent).toBe('survey: 0 results');
});
