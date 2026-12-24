// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The Download menu on the Data workspace: what it asks the engine for, and
// what it says when the file is there, differs, or could not be made.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia ??= vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
  Element.prototype.scrollIntoView ??= () => {};
  Element.prototype.scrollTo ??= () => {};
});
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tally.mode', 'expert');
});

async function opened() {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const saved = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved(this.download);
  });
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.click(screen.getByRole('button', { name: 'Download' }));
  return { user, engine, saved };
}

const from = (group: 'The data' | 'Codebook', item: RegExp) => within(screen.getByRole('group', { name: group })).getByRole('menuitem', { name: item });

it('downloads the data, and says what the format could not hold', async () => {
  const { user, engine, saved } = await opened();
  const made = vi.spyOn(engine, 'downloadData').mockResolvedValue({ file: new Blob(['data']), notes: ['SPSS does not take some of the names, so “to” is now “to_”.'] });
  await user.click(from('The data', /^SPSS file/));
  await waitFor(() => expect(saved).toHaveBeenCalledWith(expect.stringMatching(/\.sav$/)));
  expect(made).toHaveBeenLastCalledWith(recording.file.id, { format: 'sav', labels: false });
  expect(await screen.findByText(/^Downloaded .*\.sav\. SPSS does not take some of the names, so “to” is now “to_”\.$/)).toBeTruthy();

  await user.click(screen.getByRole('button', { name: 'Download' }));
  await user.click(from('The data', /^CSV with labels/));
  await waitFor(() => expect(saved).toHaveBeenLastCalledWith(expect.stringMatching(/ with labels\.csv$/)));
  expect(made).toHaveBeenLastCalledWith(recording.file.id, { format: 'csv', labels: true });
});

it('downloads the codebook in the report\'s look, and the workbook with none', async () => {
  const { user, engine, saved } = await opened();
  const made = vi.spyOn(engine, 'codebook').mockResolvedValue(new Blob(['book']));
  // A browser cannot lay out a PDF, so none is offered.
  expect(screen.queryByRole('menuitem', { name: /^PDF/ })).toBeNull();
  await user.click(from('Codebook', /^Word document/));
  await waitFor(() => expect(saved).toHaveBeenCalledWith(expect.stringMatching(/ codebook\.docx$/)));
  expect(made).toHaveBeenLastCalledWith(recording.file.id, { format: 'docx', theme: null });
  expect(await screen.findByText(/^Downloaded .* codebook\.docx\.$/)).toBeTruthy();

  await user.click(screen.getByRole('button', { name: 'Download' }));
  await user.click(from('Codebook', /^Excel workbook/));
  await waitFor(() => expect(made).toHaveBeenLastCalledWith(recording.file.id, { format: 'xlsx' }));
});

it('says why a codebook could not be made', async () => {
  const { user, engine, saved } = await opened();
  vi.spyOn(engine, 'codebook').mockRejectedValue(new Error('The disk is full.'));
  await user.click(screen.getByRole('menuitem', { name: /^Web page/ }));
  expect(await screen.findByText('The disk is full.')).toBeTruthy();
  expect(saved).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Download' })).toBeTruthy();
});
