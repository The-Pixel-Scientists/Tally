// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Another file added to the open one: what the engine says will happen is
// shown first, and nothing is added while a question is open.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile, FileSummary, LineUp } from '../engine/types.ts';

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

const FOUND: LineUp = {
  shared: 9,
  rows: 1100,
  notes: ['The codes differ, so answers are matched by their labels: sex.'],
  asks: [
    { var: 'q3', here: 'Why not?', there: 'Why not?', reworded: false, must: true, options: ['same', 'different', 'apart'], answers: [{ code: '3', here: 'Other', there: 'Rather not say' }] },
    { var: 'q5', here: 'How satisfied are you?', there: 'How satisfied were you?', reworded: true, must: false, options: ['same', 'apart'], answers: [] },
  ],
};

async function opened(found: LineUp | Error = FOUND) {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const list = await engine.files();
  vi.spyOn(engine, 'files').mockResolvedValue([...list, { ...(list[0] as FileSummary), id: 'WAVE2', name: 'Survey 2026', rows: 500 }]);
  const look = vi.spyOn(engine, 'lineUp');
  if (found instanceof Error) look.mockRejectedValue(found);
  else look.mockResolvedValue(found);
  const transform = vi.spyOn(engine, 'transform').mockResolvedValue({ file: recording.file as unknown as DataFile, say: '500 cases added from Survey 2026.' });
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.click(screen.getByRole('button', { name: 'Change' }));
  await user.click(screen.getByRole('menuitem', { name: 'Add cases or variables from another file…' }));
  const dialog = await screen.findByRole('dialog', { name: 'Add cases or variables from another file' });
  await user.selectOptions(within(dialog).getByRole('combobox', { name: 'From' }), 'WAVE2');
  return { user, look, transform, dialog };
}

it('says what will happen, and waits for the answer only a person can give', async () => {
  const { user, look, transform, dialog } = await opened();
  await within(dialog).findByText('The codes differ, so answers are matched by their labels: sex.');
  expect(within(dialog).getByText(/500 cases are added, and the file will have 1,100/).textContent).toContain('9 variables line up.');
  expect(within(dialog).getByRole('region', { name: 'The same code, another label' }).textContent).toContain('3 = Rather not say');
  await user.click(within(dialog).getByRole('button', { name: 'Add' }));
  expect(transform).not.toHaveBeenCalled();

  await user.selectOptions(within(dialog).getByRole('combobox', { name: 'What q3 is' }), 'different');
  await waitFor(() => expect(look).toHaveBeenLastCalledWith(recording.file.id, { other: 'WAVE2', how: 'add_cases', answers: { q3: 'different' }, mark: 'wave', here: 'Sample survey', there: 'Survey 2026' }));
  await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Add' }).getAttribute('aria-disabled')).toBeNull());
  await user.click(within(dialog).getByRole('button', { name: 'Add' }));
  expect(transform).toHaveBeenCalledWith(recording.file.id, { op: 'merge', other: 'WAVE2', how: 'add_cases', answers: { q3: 'different' }, mark: 'wave', here: 'Sample survey', there: 'Survey 2026' });
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
});

it('adds variables only once there is a key', async () => {
  const { user, look, dialog } = await opened({ ...FOUND, asks: [], notes: ['2 variables to add from Survey 2026; 480 of 600 cases found a match.'] });
  await user.click(within(dialog).getByRole('radio', { name: /Its variables, beside these/ }));
  expect(within(dialog).queryByText('What will happen')).toBeNull();
  expect(within(dialog).getByRole('button', { name: 'Add' }).getAttribute('aria-disabled')).toBe('true');
  await user.type(within(dialog).getByRole('textbox', { name: /Ending for variables/ }), '_2');
  expect(look.mock.calls.every(([, body]) => body['how'] === 'add_cases')).toBe(true);
});

it('gives the reason when the files cannot be added', async () => {
  const { dialog } = await opened(new Error('Survey 2026 already has a variable called wave.'));
  await within(dialog).findByText('Survey 2026 already has a variable called wave.');
  expect(within(dialog).getByRole('button', { name: 'Add' }).getAttribute('aria-disabled')).toBe('true');
});

it('offers words that differ only in their capitals as one answer, and takes no for one', async () => {
  const { user, look, dialog } = await opened({
    ...FOUND,
    asks: [{ var: 'gender', here: '', there: '', reworded: false, must: false, spelling: true, options: ['same', 'different', 'apart'], answers: [{ code: '', here: 'Female', there: 'female' }] }],
  });
  const part = await within(dialog).findByRole('region', { name: 'The same words, spelt differently' });
  expect(part.textContent).toMatch(/Here ?“Female”Added ?“female”/);
  const what = within(part).getByRole('combobox', { name: 'What gender is' });
  expect(what).toHaveProperty('value', 'same');
  await user.selectOptions(what, 'Different answers: count them apart');
  await waitFor(() => expect(look.mock.lastCall?.[1]).toMatchObject({ answers: { gender: 'different' } }));
});
