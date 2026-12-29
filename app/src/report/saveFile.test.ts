// SPDX-License-Identifier: AGPL-3.0-or-later
import { beforeEach, expect, it, vi } from 'vitest';

const shell = vi.hoisted(() => ({ desktop: true, invoke: vi.fn() }));
vi.mock('../shell/desktop.ts', () => ({ inDesktop: () => shell.desktop }));
vi.mock('@tauri-apps/api/core', () => ({ invoke: shell.invoke }));

import { fileSafe, saidSaved } from './saveFile.ts';

beforeEach(() => {
  shell.desktop = true;
  shell.invoke.mockReset().mockResolvedValue(undefined);
});

it('keeps letters of every language and £ in the name of a file, and nothing a system refuses', () => {
  expect(fileSafe('Clinic Takings (£) by Tŷ Gwyn, 25% & up')).toBe('Clinic Takings (£) by Tŷ Gwyn, 25% & up');
  expect(fileSafe('“Did not attend”: 9/10 <b> a|b?*\\')).toBe('Did not attend_ 9_10 _b_ a_b_');
  expect(fileSafe('  ')).toBe('chart');
  expect(fileSafe('  ', 'output')).toBe('output');
});

it('offers to open what was saved, in the window only and never a script', async () => {
  const say = vi.fn();
  const told = saidSaved('C:\\Users\\a\\Clinic new.pptx', say);
  expect(told.text).toBe('Saved Clinic new.pptx.');
  told.extra!.action.run();
  await vi.waitFor(() => expect(shell.invoke).toHaveBeenCalledWith('open_saved', { path: 'C:\\Users\\a\\Clinic new.pptx' }));
  expect(say).not.toHaveBeenCalled();
  shell.invoke.mockRejectedValue('no program');
  told.extra!.action.run();
  await vi.waitFor(() => expect(say).toHaveBeenCalledWith('Clinic new.pptx could not be opened from here. It is where you saved it.', 'danger'));
  expect(saidSaved('/home/a/again.py', say).extra).toBeUndefined();
  shell.desktop = false;
  expect(saidSaved('/home/a/report.docx', say).extra).toBeUndefined();
});
