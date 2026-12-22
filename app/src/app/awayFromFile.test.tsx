// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What comes back for a file the person has since left: each file keeps its
// own data and Report, whatever is on show by then.

import { act, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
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

it('keeps a result that finishes late in its own file, and offers to show it', async () => {
  const { engine, sample, other, name } = await two();
  const kept = await engine.output(sample);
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
  await act(() => store.openFile(other));
  expect(probe()).toBe('other: 0 items, data');
  await act(async () => {
    finish();
    await run;
  });
  expect(probe()).toBe('other: 0 items, data');
  expect(screen.getByTestId('toasts').textContent).toContain(`It is in the Report of ${name}.`);
  await act(async () => store.act(store.toasts.at(-1)!.id));
  await waitFor(() => expect(probe()).toBe(`${name}: ${kept.length + 1} items, report`));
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
    expect(remove).toHaveBeenCalledWith(other);
    expect((await engine.files()).some((f) => f.id === other)).toBe(false);
    return engine.upload(new File(['a,b\n1,2\n'], 'other.csv'));
  });
  await act(() => store.openPath('/data/other.csv'));
  expect(probe()).toBe('other: 0 items, data');
});
