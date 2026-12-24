// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The figures a document takes from the Report (#407): sent with every save
// of the project, and as a download of their own.

import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider, useStore } from '../app/store.tsx';
import type { Engine } from '../engine/index.ts';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile } from '../engine/types.ts';
import { ExportMenu } from './ExportMenu.tsx';
import { reloadThemes } from './theme.ts';

let store: ReturnType<typeof useStore>;
let engine: Engine;
function Probe() {
  store = useStore();
  return null;
}

beforeAll(() => {
  Element.prototype.scrollIntoView ??= () => {};
});
beforeEach(async () => {
  localStorage.clear();
  reloadThemes();
  engine = recordedEngine(recording as unknown as Recording);
  render(
    <StoreProvider engine={engine}>
      <Probe />
      <ExportMenu />
    </StoreProvider>,
  );
  await waitFor(() => expect(store.results.length).toBeGreaterThan(0));
});
afterEach(() => vi.restoreAllMocks());

/** Every chart of the results in the report, by result and place. */
const charts = () => store.results.filter((r) => !r.left_out).flatMap((r) => r.blocks.flatMap((b, i) => (b.type === 'chart' ? [`${r.id}/${i}`] : [])));

it('sends each chart of the report, drawn and described, when the project is saved', async () => {
  const save = vi.spyOn(engine, 'saveProject').mockImplementation(async (id, path) => ({ ...(await engine.file(id)), project: { path: path ?? '', saved_at: '' } }) as DataFile);
  await act(async () => void (await store.saveProject({ path: '/work/Survey.tally' })));
  const drawn = save.mock.calls[0]![3]!;
  expect(charts().length).toBeGreaterThan(3);
  expect(Object.keys(drawn.drawings).sort()).toEqual(charts().sort());
  expect(Object.keys(drawn.charts).sort()).toEqual(charts().sort());
  for (const svg of Object.values(drawn.drawings)) expect(svg).toMatch(/^<svg [^>]*xmlns="http:\/\/www.w3.org\/2000\/svg"/);
  for (const { description } of Object.values(drawn.charts)) expect(description.length).toBeGreaterThan(10);

  // One left out of the report is not for a document.
  const left = store.results.find((r) => r.blocks.some((b) => b.type === 'chart'))!;
  await act(async () => void (await store.editReportItem(left.id, { left_out: true })));
  await act(async () => void (await store.saveProject({ path: '/work/Survey.tally' })));
  const keys = Object.keys(save.mock.calls[1]![3]!.drawings);
  expect(keys.length).toBeGreaterThan(0);
  expect(keys.some((k) => k.startsWith(`${left.id}/`))).toBe(false);
});

it('downloads the figures on their own, for a writer without the data', async () => {
  const user = userEvent.setup();
  const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['{}']));
  const clicked = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    clicked(this.download);
  });
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  await user.click(screen.getByRole('button', { name: /^Download/ }));
  await user.click(await screen.findByRole('menuitem', { name: /^Figures for Quoin/ }));
  await waitFor(() => expect(clicked).toHaveBeenCalledWith('Sample survey figures.json'));
  const asked = made.mock.calls[0]![1];
  expect(asked.format).toBe('figures');
  expect(Object.keys(asked.drawings!).sort()).toEqual(charts().sort());
});
