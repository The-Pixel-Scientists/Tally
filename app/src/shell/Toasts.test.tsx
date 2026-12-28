// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Toasts keep clear of an open dialog's buttons (#115), and close themselves
// on time however busy the window is.

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useEffect, useState } from 'react';
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { StoreProvider, useStore } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { Toasts } from './Toasts.tsx';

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
afterEach(() => {
  vi.useRealTimers();
});

it('moves the toasts to the top of the window while a dialog is open, and back after', async () => {
  const user = userEvent.setup();
  render(<App engine={recordedEngine(recording as unknown as Recording)} />);
  await screen.findByRole('grid');
  const stack = () => document.querySelector('[data-placement]')!;
  expect(stack().getAttribute('data-placement')).toBe('bottom');
  await user.keyboard('{Control>}k{/Control}');
  await screen.findByRole('dialog');
  await waitFor(() => expect(stack().getAttribute('data-placement')).toBe('top'));
  await user.keyboard('{Escape}');
  await waitFor(() => expect(stack().getAttribute('data-placement')).toBe('bottom'));
});

it("stands the toasts above an analysis's Run button at the foot of the window (#280)", async () => {
  const user = userEvent.setup();
  render(<App engine={recordedEngine(recording as unknown as Recording)} />);
  await screen.findByRole('grid');
  const stack = () => document.querySelector('[data-placement]')!;
  expect(stack().getAttribute('data-placement')).toBe('bottom');
  await user.keyboard('{Control>}2{/Control}');
  await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
  await waitFor(() => expect(stack().getAttribute('data-placement')).toBe('above'));
});

/** Says one thing, then keeps the window drawing again every half second. */
function Busy() {
  const { say } = useStore();
  const [, setTick] = useState(0);
  useEffect(() => void say('Opened study.csv.', 'success'), [say]);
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

it('holds the clock while the pointer is on a toast, and does not wind it back', async () => {
  vi.useFakeTimers();
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <Busy />
    </StoreProvider>,
  );
  const on = async (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
  await on(2500);
  const said = () => screen.queryByText('Opened study.csv.');
  fireEvent.mouseEnter(said()!.closest('.animate-rise')!);
  await on(20_000);
  expect(said()).toBeTruthy();
  fireEvent.mouseLeave(said()!.closest('.animate-rise')!);
  await on(2000);
  expect(said()).toBeTruthy();
  await on(1000);
  expect(said()).toBeNull();
});

/** Says one thing after another, as the clock is moved on. */
function Talk() {
  const { say } = useStore();
  useEffect(() => {
    say('Opened study.csv.', 'success');
    say('That file could not be read.', 'danger');
    const soon = setTimeout(() => say('Opened second.csv.', 'success'), 1000);
    const later = setTimeout(() => say('Opened third.csv.', 'success'), 3000);
    return () => {
      clearTimeout(soon);
      clearTimeout(later);
    };
  }, [say]);
  return <Toasts />;
}

it('lets a message that has been read give way to the next, and keeps a failure', async () => {
  vi.useFakeTimers();
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <Talk />
    </StoreProvider>,
  );
  const on = async (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
  await on(1100);
  expect(screen.getByText('Opened study.csv.')).toBeTruthy();
  expect(screen.getByText('Opened second.csv.')).toBeTruthy();
  await on(2000);
  expect(screen.queryByText('Opened study.csv.')).toBeNull();
  expect(screen.getByText('Opened third.csv.')).toBeTruthy();
  expect(screen.getByText('That file could not be read.')).toBeTruthy();
});
