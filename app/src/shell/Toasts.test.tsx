// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Toasts close themselves on time, however busy the window is.

import { act, render, screen } from '@testing-library/react';
import { useEffect, useState } from 'react';
import { afterEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { StoreProvider, useStore } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { Toasts } from './Toasts.tsx';

afterEach(() => {
  vi.useRealTimers();
});

/** Says one thing, then keeps the window drawing again every half second. */
function Busy() {
  const { say } = useStore();
  const [, setTick] = useState(0);
  useEffect(() => say('Opened study.csv.', 'success'), [say]);
  useEffect(() => {
    const t = setInterval(() => setTick((n) => n + 1), 500);
    return () => clearInterval(t);
  }, []);
  return <Toasts />;
}

it('closes a toast after five seconds while the window keeps drawing', async () => {
  vi.useFakeTimers();
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <Busy />
    </StoreProvider>,
  );
  await act(async () => {
    await vi.advanceTimersByTimeAsync(100);
  });
  expect(screen.getByText('Opened study.csv.')).toBeTruthy();
  // Half a second at a time, so the window draws again between steps.
  for (let i = 0; i < 11; i++) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(500);
    });
  }
  expect(screen.queryByText('Opened study.csv.')).toBeNull();
});
