// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The codebook menu on the Data workspace: what it asks the engine for, and
// what it says when the file is there or could not be made.

import { render, screen, waitFor } from '@testing-library/react';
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
  await user.click(screen.getByRole('button', { name: 'Codebook' }));
  return { user, engine, saved };
}

it('downloads the codebook in the report\'s look, and the workbook with none', async () => {
  const { user, engine, saved } = await opened();
  const made = vi.spyOn(engine, 'codebook').mockResolvedValue(new Blob(['book']));
  // A browser cannot lay out a PDF, so none is offered.
  expect(screen.queryByRole('menuitem', { name: /^PDF/ })).toBeNull();
  await user.click(screen.getByRole('menuitem', { name: /^Word document/ }));
  await waitFor(() => expect(saved).toHaveBeenCalledWith(expect.stringMatching(/ codebook\.docx$/)));
  expect(made).toHaveBeenLastCalledWith(recording.file.id, { format: 'docx', theme: null });
  expect(await screen.findByText(/^Downloaded .* codebook\.docx\.$/)).toBeTruthy();

  await user.click(screen.getByRole('button', { name: 'Codebook' }));
  await user.click(screen.getByRole('menuitem', { name: /^Excel workbook/ }));
  await waitFor(() => expect(made).toHaveBeenLastCalledWith(recording.file.id, { format: 'xlsx' }));
});

it('says why a codebook could not be made', async () => {
  const { user, engine, saved } = await opened();
  vi.spyOn(engine, 'codebook').mockRejectedValue(new Error('The disk is full.'));
  await user.click(screen.getByRole('menuitem', { name: /^Web page/ }));
  expect(await screen.findByText('The disk is full.')).toBeTruthy();
  expect(saved).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Codebook' })).toBeTruthy();
});
