// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A Save that does not work out, and a file changed outside this window.

import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { EngineError } from '../engine/client.ts';
import type { Engine } from '../engine/index.ts';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile } from '../engine/types.ts';
import { NotSavedDialog } from '../shell/NotSavedDialog.tsx';
import { StoreProvider, useStore } from './store.tsx';

const picked = vi.hoisted(() => vi.fn());
vi.mock('../report/saveFile.ts', async (real) => ({ ...(await real<object>()), pickSavePath: picked }));
vi.mock('../shell/desktop.ts', async (real) => ({ ...(await real<object>()), inDesktop: () => true, addRecentFile: () => Promise.resolve() }));

let store: ReturnType<typeof useStore>;
function Probe() {
  store = useStore();
  return <p data-testid="toasts">{store.toasts.map((x) => x.text).join(' | ')}</p>;
}
const toasts = () => screen.getByTestId('toasts').textContent;

let engine: Engine;
beforeEach(async () => {
  engine = recordedEngine(recording as unknown as Recording);
  render(
    <StoreProvider engine={engine}>
      <Probe />
      <NotSavedDialog />
    </StoreProvider>,
  );
  await waitFor(() => expect(store.file).toBeTruthy());
});
afterEach(() => vi.restoreAllMocks());

/** An engine that saves where it is told, but for the first time, when it refuses. */
function refusesOnce(message: string, detail: Record<string, unknown>) {
  let first = true;
  return vi.spyOn(engine, 'saveProject').mockImplementation(async (id, path) => {
    if (first) {
      first = false;
      throw new EngineError(message, 507, { error: message, elsewhere: true, ...detail });
    }
    return { ...(await engine.file(id)), project: { path: path ?? '/work/Work.tally', saved_at: '' } } as DataFile;
  });
}

it('offers another place when a project will not save where it was asked to', async () => {
  const user = userEvent.setup();
  picked.mockResolvedValueOnce('/full/Work.tally').mockResolvedValueOnce('/other/Work.tally');
  const save = refusesOnce('There is no room left on that disk.', {});
  let done: Promise<boolean>;
  act(() => void (done = store.saveProject()));
  expect(await screen.findByText('There is no room left on that disk. Your work is still in Tally.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Replace theirs' })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Save somewhere else…' }));
  await act(async () => expect(await done!).toBe(true));
  expect(save).toHaveBeenLastCalledWith(store.file!.id, '/other/Work.tally', true, expect.objectContaining({ drawings: expect.any(Object) }));
  expect(toasts()).toContain('Saved Work.tally.');
});

it('asks before it saves over what someone else saved', async () => {
  const user = userEvent.setup();
  picked.mockResolvedValueOnce('/work/Work.tally');
  let save = refusesOnce('Not used.', {});
  save.mockImplementation(async (id) => ({ ...(await engine.file(id)), project: { path: '/work/Work.tally', saved_at: '' } }) as DataFile);
  await act(async () => void (await store.saveProject()));
  save.mockRestore();
  save = refusesOnce('Work.tally has been saved by someone else.', { over: 'changed' });
  let done: Promise<boolean>;
  act(() => void (done = store.saveProject()));
  await user.click(await screen.findByRole('button', { name: 'Replace theirs' }));
  await act(async () => expect(await done!).toBe(true));
  expect(save.mock.calls.map((c) => c.slice(1, 3))).toEqual([
    [undefined, undefined],
    [undefined, true],
  ]);
});

it('is not saved when the person cancels', async () => {
  const user = userEvent.setup();
  picked.mockResolvedValueOnce('/full/Work.tally');
  refusesOnce('There is no room left on that disk.', {});
  let done: Promise<boolean>;
  act(() => void (done = store.saveProject()));
  await user.click(await screen.findByRole('button', { name: 'Cancel' }));
  await act(async () => expect(await done!).toBe(false));
  expect(toasts()).toBe('');
});

const comeBack = () => act(async () => void window.dispatchEvent(new Event('focus')));

it('catches up with a change made in another window when the person comes back to this one', async () => {
  const before = store.file!;
  await comeBack();
  expect(toasts()).toBe('');
  expect(store.file).toBe(before);
  await engine.renameFile(before.id, 'Renamed elsewhere');
  await engine.deleteResult(before.id, store.output[0]!.id);
  const left = store.output.length - 1;
  await comeBack();
  await waitFor(() => expect(store.file!.name).toBe('Renamed elsewhere'));
  expect(store.files.some((f) => f.name === 'Renamed elsewhere')).toBe(true);
  expect(store.output).toHaveLength(left);
  expect(toasts()).toBe('Renamed elsewhere was changed outside this window. This is how it stands now.');
});

it('goes to another file when the one on show was removed in another window', async () => {
  const gone = store.file!;
  const other = await engine.upload(new File(['a,b\n1,2\n3,4\n'], 'other.csv'));
  await engine.deleteFile(gone.id);
  await comeBack();
  await waitFor(() => expect(store.file!.id).toBe(other.id));
  expect(toasts()).toBe(`${gone.name} was removed in another window.`);
});

it('leaves what the person did meanwhile alone', async () => {
  const before = store.file!;
  let answer = () => {};
  const real = engine.file.bind(engine);
  vi.spyOn(engine, 'file').mockImplementationOnce(async (id) => {
    const old = structuredClone(await real(id));
    await new Promise<void>((go) => (answer = go));
    return { ...old, name: 'An old answer' };
  });
  await comeBack();
  await act(() => store.renameFile(before.id, 'Mine'));
  await act(async () => answer());
  expect(store.file!.name).toBe('Mine');
});

it('runs an analysis again without the one variable that stopped it', async () => {
  const why = 'Total follows exactly from the variables beside it. Take it out.';
  const asked = vi.spyOn(engine, 'run').mockRejectedValue(new EngineError(why, 400, { error: why, spare: ['total'] }));
  const request = { procedure: 'regression_linear', slots: { dependent: ['age'], covariates: ['q1', 'total'], factors: [] }, options: {} };
  await act(async () => void (await store.run(request)));
  const said = store.toasts.at(-1)!;
  expect(said.text).toBe(why);
  await act(async () => said.action!.run());
  expect(said.action!.label).toBe('Take it out and run again');
  expect(asked).toHaveBeenLastCalledWith(store.file!.id, { ...request, slots: { dependent: ['age'], covariates: ['q1'], factors: [] } });
  // Gone to another file since: it is still the file it was asked of that is run again.
  const of = store.file!.id;
  const other = await engine.upload(new File(['age,q1\n1,2\n3,4\n'], 'other-wave.csv'));
  await act(() => store.openFile(other.id));
  await waitFor(() => expect(store.file!.id).toBe(other.id));
  await act(async () => said.action!.run());
  expect(asked).toHaveBeenLastCalledWith(of, { ...request, slots: { dependent: ['age'], covariates: ['q1'], factors: [] } });
  // With nothing left to run, and with nothing named, there is only the reason.
  await act(async () => void (await store.run({ ...request, slots: { dependent: ['age'], covariates: ['total'] } })));
  expect(store.toasts.at(-1)!.action).toBeUndefined();
  asked.mockRejectedValue(new EngineError(why, 400, { error: why }));
  await act(async () => void (await store.run(request)));
  expect(store.toasts.at(-1)!.action).toBeUndefined();
});
