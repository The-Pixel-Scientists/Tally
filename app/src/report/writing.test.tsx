// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Words still in an editor of the Report are never lost without a word (#392):
// not by Save, not by going to another page or file, not by closing.

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { isResult } from '../engine/types.ts';
import type { DataFile } from '../engine/types.ts';
import { endWriting, unkept } from './writing.ts';

const FILE = 'SampleSurveyFile000001';
const shell = vi.hoisted(() => ({ on: {} as { menu: (a: string) => void; closeRequested: (q: boolean) => void }, unsaved: vi.fn(async () => {}), close: vi.fn(async () => {}) }));
vi.mock('../shell/desktop.ts', async (real) => ({
  ...(await real<object>()),
  inDesktop: () => true,
  addRecentFile: async () => {},
  takePendingOpens: async () => [],
  listenToShell: async (on: typeof shell.on) => ((shell.on = on), () => {}),
  setWindowUnsaved: shell.unsaved,
  closeWindow: shell.close,
}));
vi.mock('@tauri-apps/api/webview', () => ({ getCurrentWebview: () => ({ onDragDropEvent: async () => () => {} }) }));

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
beforeAll(() => import('./RichEditor.tsx'), 30_000);
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tally.mode', 'expert');
  for (const w of unkept()) endWriting(w.file, w.place);
  vi.clearAllMocks();
});

/** A Report open over a project, whose file on disk holds what the engine had when it was last saved. */
async function openReport({ project = true } = {}) {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const read = engine.file.bind(engine);
  if (project) engine.file = async (id) => ({ ...(await read(id)), project: { path: '/work/Survey.tally', saved_at: '' }, unsaved: false }) as DataFile;
  let disk = '';
  engine.saveProject = vi.fn(async (id: string) => {
    disk = JSON.stringify(await engine.output(id));
    return engine.file(id);
  });
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.keyboard('{Control>}3{/Control}');
  await screen.findByRole('heading', { name: 'Frequencies' });
  return { user, engine, disk: () => disk };
}
const save = () => act(async () => shell.on.menu('save'));
const own = async (engine: ReturnType<typeof recordedEngine>) => (await engine.output(FILE)).filter((r) => !isResult(r));

it('saves a note as written so far, and leaves the person writing', async () => {
  const { user, engine, disk } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Add a note on Crosstabs' }));
  const words = await screen.findByRole('textbox', { name: 'Note on Crosstabs' });
  await user.type(words, 'Men worry less');
  await save();
  await waitFor(() => expect(disk()).toContain('Men worry less'));
  expect(await screen.findByText('Saved Survey.tally.')).toBeTruthy();
  await user.keyboard(' than women');
  await user.click(screen.getByRole('button', { name: 'Save' }));
  expect((await screen.findByRole('complementary', { name: 'Your note on Crosstabs' })).textContent).toContain('Men worry less than women');
  expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).toMatchObject({ note: 'Men worry less than women' });
});

it('adds a new note once, however often it is saved while it is written', async () => {
  const { user, engine, disk } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Note' }));
  const words = await screen.findByRole('textbox', { name: 'New note' });
  await user.type(words, 'First');
  await act(async () => {
    shell.on.menu('save');
    shell.on.menu('save');
  });
  await waitFor(() => expect(disk()).toContain('First'));
  await user.keyboard(' and second');
  await save();
  await waitFor(() => expect(disk()).toContain('First and second'));
  expect(await own(engine)).toHaveLength(1);
  expect(screen.queryByRole('region', { name: 'Your note' })).toBeNull(); // it is in the editor, and not under it as well
  await user.click(screen.getByRole('button', { name: 'Add the note' }));
  expect((await screen.findByRole('region', { name: 'Your note' })).textContent).toContain('First and second');
  expect(await own(engine)).toHaveLength(1);
});

it('has the words still after a visit to another page, and saves them from there', async () => {
  const { user, disk } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Heading' }));
  await user.type(screen.getByLabelText('New heading'), 'Who worries');
  await user.keyboard('{Control>}1{/Control}');
  await screen.findByRole('grid');
  await user.keyboard('{Control>}3{/Control}');
  expect(await screen.findByLabelText('New heading')).toHaveProperty('value', 'Who worries');
  await user.keyboard('{Control>}1{/Control}');
  await screen.findByRole('grid');
  await save();
  await waitFor(() => expect(disk()).toContain('Who worries'));
});

it('keeps nothing of what was cancelled', async () => {
  const { user, engine } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Note' }));
  await user.type(await screen.findByRole('textbox', { name: 'New note' }), 'Never mind');
  await user.click(screen.getByRole('button', { name: 'Cancel' }));
  await save();
  expect(await screen.findByText('Saved Survey.tally.')).toBeTruthy();
  expect(await own(engine)).toHaveLength(0);
});

it('does not say Saved when the note cannot be kept', async () => {
  const { user, engine } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Note' }));
  await user.type(await screen.findByRole('textbox', { name: 'New note' }), 'Lost?');
  vi.spyOn(engine, 'addToOutput').mockRejectedValue(new Error('There is no room left on this disk.'));
  await save();
  expect(await screen.findByText('There is no room left on this disk.')).toBeTruthy();
  expect(engine.saveProject).not.toHaveBeenCalled();
  expect(screen.queryByText('Saved Survey.tally.')).toBeNull();
});

it('asks about a project when it closes with a note half written, and keeps the note in Tally', async () => {
  const { user, engine } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Note' }));
  await user.type(await screen.findByRole('textbox', { name: 'New note' }), 'Half a th');
  await waitFor(() => expect(shell.unsaved).toHaveBeenLastCalledWith(true));
  await act(async () => shell.on.closeRequested(true));
  expect(await screen.findByText('Save the changes to Survey.tally?')).toBeTruthy();
  expect(shell.close).not.toHaveBeenCalled();
  expect(await own(engine)).toMatchObject([{ text: 'Half a th' }]);
});

it('closes at once when the file is no project, with the note kept in Tally', async () => {
  const { user, engine } = await openReport({ project: false });
  await user.click(screen.getByRole('button', { name: 'Note' }));
  await user.type(await screen.findByRole('textbox', { name: 'New note' }), 'Half a th');
  await act(async () => shell.on.closeRequested(false));
  await waitFor(() => expect(shell.close).toHaveBeenCalledWith(false));
  expect(await own(engine)).toMatchObject([{ text: 'Half a th' }]);
});

it('asks before it closes when the note cannot be kept, and can close without it', async () => {
  const { user, engine } = await openReport({ project: false });
  await user.click(screen.getByRole('button', { name: 'Note' }));
  await user.type(await screen.findByRole('textbox', { name: 'New note' }), 'Half a th');
  vi.spyOn(engine, 'addToOutput').mockRejectedValue(new Error('There is no room left on this disk.'));
  await act(async () => shell.on.closeRequested(true));
  const title = 'The note you are writing could not be kept';
  await user.click(within(await screen.findByRole('dialog', { name: title })).getByRole('button', { name: 'Go back' }));
  expect(shell.close).not.toHaveBeenCalled();
  expect(screen.getByRole('textbox', { name: 'New note' }).textContent).toContain('Half a th');
  await act(async () => shell.on.closeRequested(true));
  await user.click(within(await screen.findByRole('dialog', { name: title })).getByRole('button', { name: 'Lose it and close' }));
  await waitFor(() => expect(shell.close).toHaveBeenCalledWith(true));
});

it('closes from any page once the note is let go', async () => {
  const { user, engine } = await openReport();
  await user.click(screen.getByRole('button', { name: 'Note' }));
  await user.type(await screen.findByRole('textbox', { name: 'New note' }), 'Half a th');
  vi.spyOn(engine, 'addToOutput').mockRejectedValue(new Error('The engine has stopped.'));
  await user.keyboard('{Control>}1{/Control}');
  await act(async () => shell.on.closeRequested(false));
  await user.click(await screen.findByRole('button', { name: 'Lose it and close' }));
  await waitFor(() => expect(shell.close).toHaveBeenCalledWith(false));
});
