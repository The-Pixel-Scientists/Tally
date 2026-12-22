// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What comes back for a file the person has since left: each file keeps its
// own data and Report, whatever is on show by then.

import { act, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { EngineError } from '../engine/client.ts';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { Engine } from '../engine/index.ts';
import { StoreProvider, useStore } from './store.tsx';

let store: ReturnType<typeof useStore>;
function Probe() {
  store = useStore();
  return (
    <>
      <p data-testid="probe">{`${store.file?.name ?? 'none'}: ${store.output.length} items, ${store.workspace}`}</p>
      <p data-testid="files">{store.files.map((f) => f.name).join(', ')}</p>
      <p data-testid="toasts">{store.toasts.map((x) => x.text).join(' | ')}</p>
    </>
  );
}
const probe = () => screen.getByTestId('probe').textContent;

async function two(): Promise<{ engine: Engine; sample: string; other: string; name: string }> {
  const engine = recordedEngine(recording as unknown as Recording);
  const sample = (await engine.files())[0]!;
  const other = await engine.upload(new File(['a,b\n1,2\n3,4\n'], 'other.csv'));
  render(
    <StoreProvider engine={engine}>
      <Probe />
    </StoreProvider>,
  );
  await waitFor(() => expect(store.file).toBeTruthy());
  await act(() => store.openFile(sample.id));
  return { engine, sample: sample.id, other: other.id, name: sample.name };
}

/** Starts an analysis on the open file that ends only when the answer is called. */
function startSlowly(engine: Engine): () => Promise<void> {
  let finish = () => {};
  const slow = new Promise<void>((done) => (finish = done));
  const real = engine.run.bind(engine);
  vi.spyOn(engine, 'run').mockImplementation(async (id, request) => {
    await slow;
    return real(id, request);
  });
  let run: Promise<unknown>;
  const first = store.results[0]!;
  act(() => void (run = store.run({ procedure: first.procedure, slots: first.spec.slots, options: first.spec.options })));
  return () =>
    act(async () => {
      finish();
      await run;
    });
}

it('keeps a result that finishes late in its own file, and offers to show it', async () => {
  const { engine, sample, other, name } = await two();
  const kept = await engine.output(sample);
  const finish = startSlowly(engine);
  await act(() => store.openFile(other));
  expect(probe()).toBe('other: 0 items, data');
  await finish();
  expect(probe()).toBe('other: 0 items, data');
  expect(screen.getByTestId('toasts').textContent).toContain(`It is in the Report of ${name}.`);
  await act(async () => store.act(store.toasts.at(-1)!.id));
  await waitFor(() => expect(probe()).toBe(`${name}: ${kept.length + 1} items, report`));
});

it('does not open a file that has been removed to show its result', async () => {
  const { engine, sample, other } = await two();
  const finish = startSlowly(engine);
  await act(() => store.openFile(other));
  act(() => store.removeFile(sample));
  await finish();
  expect(screen.getByTestId('toasts').textContent).not.toContain('has finished');
  expect(probe()).toBe('other: 0 items, data');
});

it('does not open one removed after the offer to show it', async () => {
  const { engine, sample, other, name } = await two();
  const finish = startSlowly(engine);
  await act(() => store.openFile(other));
  await finish();
  const offer = store.toasts.find((x) => x.text.includes('has finished'))!.id;
  act(() => store.removeFile(sample));
  await act(async () => store.act(offer));
  expect(screen.getByTestId('toasts').textContent).toContain(`${name} has been removed.`);
  expect(probe()).toBe('other: 0 items, data');
});

it('puts a removed result back in the file it came from', async () => {
  const { engine, sample, other } = await two();
  const kept = await engine.output(sample);
  await act(() => store.deleteResult(kept[1]!.id));
  await act(() => store.openFile(other));
  await act(async () => store.act(store.toasts.at(-1)!.id));
  await waitFor(async () => expect(await engine.output(sample)).toEqual(kept));
  expect(probe()).toBe('other: 0 items, data');
});

it('does not list a file being removed, and opens it afresh when asked for again', async () => {
  const { engine, other } = await two();
  act(() => store.removeFile(other));
  const remove = vi.spyOn(engine, 'deleteFile');
  await act(() => store.pasteTable('x\ty\n1\t2\n'));
  expect(screen.getByTestId('files').textContent).not.toContain('other');
  expect(remove).not.toHaveBeenCalled();
  vi.spyOn(engine, 'openPath').mockImplementation(async () => {
    if ((await engine.files()).some((f) => f.id === other)) return { ...(await engine.file(other)), alreadyOpen: true };
    return engine.upload(new File(['a,b\n1,2\n'], 'other.csv'));
  });
  await act(() => store.openPath('/data/other.csv'));
  expect(remove).toHaveBeenCalledWith(other);
  expect(probe()).toBe('other: 0 items, data');
  expect(store.file!.id).not.toBe(other);
});

it('leaves a removed file its Undo when another one is opened', async () => {
  const { engine, other } = await two();
  act(() => store.removeFile(other));
  const remove = vi.spyOn(engine, 'deleteFile');
  vi.spyOn(engine, 'openPath').mockImplementation(() => engine.upload(new File(['a,b\n1,2\n'], 'third.csv')));
  await act(() => store.openPath('/data/third.csv'));
  expect(remove).not.toHaveBeenCalled();
  await act(async () => store.act(store.toasts.find((x) => x.text.startsWith('Removed'))!.id));
  expect(screen.getByTestId('files').textContent).toContain('other');
});

it('does not bring a removed result back with the answer to an earlier move', async () => {
  const { engine, sample } = await two();
  const kept = await engine.output(sample);
  let answer = () => {};
  const slow = new Promise<void>((done) => (answer = done));
  const real = engine.reorderOutput.bind(engine);
  vi.spyOn(engine, 'reorderOutput').mockImplementation(async (id, order) => {
    await slow;
    return real(id, order);
  });
  let both: Promise<unknown>;
  act(() => void (both = store.moveReportItem(kept[0]!.id, 'down')));
  act(() => void (both = Promise.all([both, store.deleteResult(kept[1]!.id)])));
  await act(async () => {
    answer();
    await both;
  });
  expect(store.output.map((r) => r.id)).toEqual((await engine.output(sample)).map((r) => r.id));
  expect(store.output.some((r) => r.id === kept[1]!.id)).toBe(false);
});

it('asks about each of two snapshots opened together, one after the other', async () => {
  const { engine } = await two();
  const asked = new EngineError('Choose a table.', 409, { choose_table: { created: '2026-12-01T10:30:00.000Z', model_version: 10, tables: [] } });
  const upload = vi.spyOn(engine, 'upload').mockRejectedValue(asked);
  await act(async () => {
    await Promise.all([store.upload(new File([''], 'north.sql')), store.upload(new File([''], 'south.sql'))]);
  });
  expect(store.tableChoice?.name).toBe('north.sql');
  await act(async () => store.answerTable(null));
  expect(store.tableChoice?.name).toBe('south.sql');
  await act(async () => store.answerTable({ table: 'fct_commitment' }));
  expect(upload.mock.lastCall![0].name).toBe('south.sql');
  expect(upload.mock.lastCall![1]).toMatchObject({ table: 'fct_commitment' });
});
