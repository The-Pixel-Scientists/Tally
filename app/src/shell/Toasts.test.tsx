// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Toasts keep clear of an open dialog's buttons (#115).

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';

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
