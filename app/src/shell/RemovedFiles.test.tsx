// SPDX-License-Identifier: AGPL-3.0-or-later
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, expect, it, vi } from 'vitest';

import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import recording from '../../fixtures/recorded-engine.json';

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia ??= vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
  Element.prototype.scrollIntoView ??= () => {};
  Element.prototype.scrollTo ??= () => {};
  localStorage.setItem('tally.mode', 'expert');
});

it('lists removed files only while there are some, brings one back with its results, and deletes one only when asked twice', async () => {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const one = await engine.paste('a\n1\n2\n', 'First');
  const two = await engine.paste('b\n1\n2\n', 'Second');
  for (const f of [one, two]) await engine.deleteFile(f.id);
  render(<App engine={engine} />);

  const button = await screen.findByRole('button', { name: 'Removed files (2)' });
  await user.click(button);
  const dialog = await screen.findByRole('dialog', { name: 'Removed files' });
  await user.click(within(dialog).getByRole('button', { name: 'Delete First now' }));
  expect(document.activeElement?.textContent).toBe('Keep it');
  await user.keyboard('{Enter}');
  expect((await engine.removedFiles()).files).toHaveLength(2);

  await user.click(within(dialog).getByRole('button', { name: 'Delete First now' }));
  await user.click(within(within(dialog).getByRole('group', { name: 'Delete First for good?' })).getByRole('button', { name: 'Delete' }));
  await waitFor(() => expect(within(dialog).queryByText('First')).toBeNull());
  await waitFor(() => expect(document.activeElement?.textContent).toBe('Delete now'));

  await user.click(within(dialog).getByRole('button', { name: 'Bring back Second' }));
  expect(await screen.findByRole('heading', { name: 'Second' })).toBeTruthy();
  expect(screen.queryByRole('dialog')).toBeNull();
  await waitFor(() => expect(screen.queryByRole('button', { name: /^Removed files/ })).toBeNull());
  expect(document.activeElement).not.toBe(document.body);
});
