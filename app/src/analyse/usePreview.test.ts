// SPDX-License-Identifier: AGPL-3.0-or-later

import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import type { Engine } from '../engine/client.ts';
import type { DataFile, Result } from '../engine/types.ts';
import { PREVIEW_SLOW, PREVIEW_WAIT, usePreview } from './usePreview.ts';

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

const file = { id: 'F1', rows: 100, changed_at: 'then' } as unknown as DataFile;

function setUp() {
  const asked: { vars: string[]; answer: () => void }[] = [];
  const run = vi.fn((_id: string, request: { slots: Record<string, string[]> }) => {
    const vars = request.slots['vars']!;
    return new Promise<{ result: Result }>((done) => asked.push({ vars, answer: () => done({ result: { id: vars.join() } as unknown as Result }) }));
  });
  const engine = { run } as unknown as Engine;
  const options = {};
  const hook = renderHook(({ vars }: { vars: string[] }) => usePreview({ engine, file, procedure: 'frequencies', slots: { vars }, options, needs: null, cannotRun: false, running: false }), { initialProps: { vars: ['a'] } });
  const wait = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
  const answer = (i: number) => act(async () => void (asked[i]!.answer(), await vi.advanceTimersByTimeAsync(0)));
  return { asked, hook, wait, answer };
}

it('works out one preview at a time, and then only the latest choices', async () => {
  const { asked, hook, wait, answer } = setUp();
  await wait(PREVIEW_WAIT);
  for (const vars of [['a', 'b'], ['a', 'b', 'c']]) {
    hook.rerender({ vars });
    await wait(PREVIEW_WAIT);
  }
  expect(asked.map((x) => x.vars)).toEqual([['a']]);
  await answer(0);
  expect(hook.result.current.state).toBe('working');
  await wait(PREVIEW_WAIT);
  expect(asked.map((x) => x.vars)).toEqual([['a'], ['a', 'b', 'c']]);
  await answer(1);
  expect(hook.result.current).toMatchObject({ state: 'ready', result: { id: 'a,b,c' } });
  await wait(10 * PREVIEW_WAIT);
  expect(asked).toHaveLength(2);
});

it('stops after a slow one, even when the choices have moved on', async () => {
  const { asked, hook, wait, answer } = setUp();
  await wait(PREVIEW_WAIT);
  hook.rerender({ vars: ['a', 'b'] });
  await wait(PREVIEW_SLOW + 100);
  await answer(0);
  await wait(PREVIEW_WAIT);
  expect(asked).toHaveLength(1);
  expect(hook.result.current).toMatchObject({ state: 'off', why: expect.stringContaining('takes a moment') });
});
