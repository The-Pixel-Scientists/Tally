// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Another file added to the open one: what the engine says will happen is
// shown first, and nothing is added while a question is open.

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile, FileSummary, LineUp } from '../engine/types.ts';
import { chooseChange } from '../ui/menu.testing.ts';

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
  await chooseChange(user, 'Combine and reshape files', 'Add cases or variables from another file');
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

it('says when the same people were asked twice, and puts their answers side by side at a press', async () => {
  const { user, look, dialog } = await opened({ ...FOUND, asks: [], twice: { key: 'gender', there: 'gender', matched: 29, of: 34 } });
  expect(await within(dialog).findByText(/^29 of the 34 people there are in this file too, by “.+”\./)).toBeTruthy();
  await user.click(within(dialog).getByRole('button', { name: 'Put their answers side by side' }));
  await waitFor(() => expect(look.mock.lastCall?.[1]).toMatchObject({ how: 'add_variables', keys: ['gender'], ending: '_survey_2026', called: { there: 'Survey 2026' } }));
  // The other way is still there to go back to.
  await user.click(within(dialog).getByRole('radio', { name: /Its cases, below these/ }));
  await waitFor(() => expect(look.mock.lastCall?.[1]).toMatchObject({ how: 'add_cases' }));
});

it('asks of a name that is nearly one here, and sends what is ticked', async () => {
  const { user, look, dialog } = await opened({ ...FOUND, asks: [], twice: { key: 'gender', there: 'gender', matched: 29, of: 34 }, near: [{ here: 'Bilal Ahmed', there: 'Billal Ahmed' }] });
  await user.click(await within(dialog).findByRole('button', { name: 'Put their answers side by side' }));
  const tick = await within(dialog).findByRole('checkbox', { name: 'Billal Ahmed there is Bilal Ahmed here' });
  expect(tick).toHaveProperty('checked', false);
  await user.click(tick);
  await waitFor(() => expect(look.mock.lastCall?.[1]).toMatchObject({ how: 'add_variables', same: { 'Billal Ahmed': 'Bilal Ahmed' } }));
  await user.click(within(dialog).getByRole('checkbox', { name: 'Billal Ahmed there is Bilal Ahmed here' }));
  await waitFor(() => expect(look.mock.lastCall?.[1]).not.toHaveProperty('same'));
});

it('turns to its variables when it has more about the same cases, with the key under its own name there', async () => {
  const names = [{ name: 'Person_No', label: 'Person No.' }, { name: 'mark', label: '' }];
  const { user, look, transform, dialog } = await opened({ ...FOUND, asks: [], notes: ['1 variable to add from Survey 2026; 480 of 600 cases found a match.'], beside: { key: 'gender', there: 'Person_No' }, names });
  await waitFor(() => expect(within(dialog).getByRole('radio', { name: /Its variables, beside these/ })).toHaveProperty('checked', true));
  const there = within(dialog).getByRole('combobox', { name: /^What .+ is called in Survey 2026$/ });
  expect(there).toHaveProperty('value', 'Person_No');
  expect([...there.querySelectorAll('option')].map((o) => o.textContent)).toEqual(['Choose', 'Person No.', 'mark']);
  const body = { other: 'WAVE2', how: 'add_variables', keys: ['gender'], named: { gender: 'Person_No' } };
  await waitFor(() => expect(look).toHaveBeenLastCalledWith(recording.file.id, body));
  await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Add' }).getAttribute('aria-disabled')).toBeNull());
  // Turned once and no more: the other way is the person's to choose.
  await user.click(within(dialog).getByRole('radio', { name: /Its cases, below these/ }));
  await waitFor(() => expect(look.mock.lastCall?.[1]).toMatchObject({ how: 'add_cases' }));
  expect(within(dialog).getByRole('radio', { name: /Its cases, below these/ })).toHaveProperty('checked', true);
  await user.click(within(dialog).getByRole('radio', { name: /Its variables, beside these/ }));
  await waitFor(() => expect(look).toHaveBeenLastCalledWith(recording.file.id, body));
  await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Add' }).getAttribute('aria-disabled')).toBeNull());
  await user.click(within(dialog).getByRole('button', { name: 'Add' }));
  expect(transform).toHaveBeenCalledWith(recording.file.id, { op: 'merge', ...body });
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

it('opens the other file from the dialog, and this file stays the one shown (#390)', async () => {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const [mine] = await engine.files();
  let brought = false;
  vi.spyOn(engine, 'files').mockImplementation(async () => (brought ? [mine!, { ...mine!, id: 'WAVE2', name: 'Survey 2026', rows: 500 }] : [mine!]));
  vi.spyOn(engine, 'upload').mockImplementation(async () => {
    brought = true;
    return { ...(recording.file as unknown as DataFile), id: 'WAVE2', name: 'Survey 2026' };
  });
  const look = vi.spyOn(engine, 'lineUp').mockResolvedValue(FOUND);
  const { container } = render(<App engine={engine} />);
  await screen.findByRole('grid');
  await chooseChange(user, 'Combine and reshape files', 'Add cases or variables from another file');
  const dialog = await screen.findByRole('dialog', { name: 'Add cases or variables from another file' });
  expect(within(dialog).getByText(/No other file is open/)).toBeTruthy();

  const picker = container.querySelector<HTMLInputElement>('input[type="file"]')!;
  const asked = vi.spyOn(picker, 'click').mockImplementation(() => {});
  await user.click(within(dialog).getByRole('button', { name: 'Open a file…' }));
  expect(asked).toHaveBeenCalledOnce();
  // As the browser's own picker hands it over, with no press outside the dialog.
  fireEvent.change(picker, { target: { files: [new File(['a\n1\n'], 'Survey 2026.csv', { type: 'text/csv' })] } });
  await waitFor(() => expect(engine.upload).toHaveBeenCalledOnce());
  await waitFor(() => expect(within(dialog).getByRole<HTMLSelectElement>('combobox', { name: 'From' }).value).toBe('WAVE2'));
  await waitFor(() => expect(look).toHaveBeenCalledWith(mine!.id, expect.objectContaining({ other: 'WAVE2', there: 'Survey 2026' })));

  await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Sample survey');
});
