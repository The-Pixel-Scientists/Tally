// SPDX-License-Identifier: AGPL-3.0-or-later
//
// SPSS syntax on the Data workspace: what it would do is shown before it is
// used, from pasted text or a file in either of the letters SPSS saves.

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile } from '../engine/types.ts';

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
  const look = vi.spyOn(engine, 'lookAtSyntax').mockResolvedValue({ done: [{ line: 1, command: 'VARIABLE LABELS', say: '1 variable labelled.' }], left: [{ line: 2, command: 'FREQUENCIES', why: 'An analysis. Run it in the Analyse workspace.' }] });
  const transform = vi.spyOn(engine, 'transform').mockResolvedValue({ file: recording.file as unknown as DataFile, say: 'SPSS syntax used: 1 command. 1 left out.' });
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.click(screen.getByRole('button', { name: 'Change' }));
  await user.click(screen.getByRole('menuitem', { name: 'Use SPSS syntax…' }));
  const dialog = await screen.findByRole('dialog', { name: 'Use SPSS syntax' });
  return { user, look, transform, dialog };
}

it('says what the syntax would do, then does it', async () => {
  const { user, look, transform, dialog } = await opened();
  await user.click(within(dialog).getByRole('button', { name: 'Use the syntax' }));
  expect(transform).not.toHaveBeenCalled();
  const text = "VARIABLE LABELS age 'Age'.\nFREQUENCIES age.";
  fireEvent.change(within(dialog).getByRole('textbox', { name: 'Syntax' }), { target: { value: text } });
  const left = await within(dialog).findByRole('region', { name: '1 thing left out' });
  expect(left.textContent).toContain('Line 2FREQUENCIES An analysis. Run it in the Analyse workspace.');
  expect(within(dialog).getByRole('region', { name: '1 command Tally will use' }).textContent).toContain('1 variable labelled.');
  expect(look).toHaveBeenCalledExactlyOnceWith(recording.file.id, text);
  await user.click(within(dialog).getByRole('button', { name: 'Use the syntax' }));
  expect(transform).toHaveBeenCalledWith(recording.file.id, { op: 'syntax', text });
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(await screen.findByText('SPSS syntax used: 1 command. 1 left out.')).toBeTruthy();
});

it('reads a syntax file saved in Windows letters, and says what is wrong in words', async () => {
  const { user, look, dialog } = await opened();
  look.mockRejectedValue(new Error('That is more syntax than Tally can read at once.'));
  await user.upload(within(dialog).getByLabelText('SPSS syntax file'), new File([new Uint8Array([0x2a, 0x20, 0x63, 0x61, 0x66, 0xe9, 0x2e])], 'old.sps'));
  await waitFor(() => expect(within(dialog).getByRole<HTMLTextAreaElement>('textbox', { name: 'Syntax' }).value).toBe('* café.'));
  expect(await within(dialog).findByText('That is more syntax than Tally can read at once.')).toBeTruthy();
});
