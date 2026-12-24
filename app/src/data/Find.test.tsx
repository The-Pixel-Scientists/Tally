// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Find over the cases (#403), against the recorded answers.

import { render, screen, waitFor, within } from '@testing-library/react';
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

async function start() {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const find = vi.spyOn(engine, 'find');
  render(<App engine={engine} />);
  const csv = new File(['town,n\nLeeds,1\nYork,2\nNew York,12\n'], 'towns.csv', { type: 'text/csv' });
  await screen.findByRole('grid');
  await user.upload(document.querySelector<HTMLInputElement>('input[type=file]')!, csv);
  const grid = await screen.findByRole('grid', { name: 'Cases in towns' });
  expect(screen.queryByRole('search')).toBeNull();
  await user.keyboard('{Control>}f{/Control}');
  const bar = within(await screen.findByRole('search'));
  await waitFor(() => expect(document.activeElement).toBe(bar.getByRole('textbox')));
  return { user, find, grid, bar };
}

it('loses no step when Enter is pressed faster than the engine answers', async () => {
  const { user, find, grid, bar } = await start();
  await user.keyboard('york');
  await waitFor(() => expect(bar.getByRole('status').textContent).toBe('1 of 2: town, case 2'));
  await user.keyboard('{Enter}{Enter}{Enter}');
  await waitFor(() => expect(find).toHaveBeenCalledTimes(4));
  await waitFor(() => expect(bar.getByRole('status').textContent).toBe('2 of 2: town, case 3'));
  expect(grid.getAttribute('aria-activedescendant')).toBe('cell-2-0');
});

it('looks in one variable when asked, says when there is nothing, and passes on what the engine says', async () => {
  const { user, find, bar } = await start();
  await user.click(bar.getByRole('checkbox', { name: 'Only in town' }));
  await user.type(bar.getByRole('textbox'), '2{Enter}');
  await waitFor(() => expect(bar.getByRole('status').textContent).toBe('Nowhere in the data'));
  expect(find).toHaveBeenLastCalledWith(expect.any(String), expect.objectContaining({ text: '2', column: 0 }));
  await user.clear(bar.getByRole('textbox'));
  await user.type(bar.getByRole('textbox'), '#9{Enter}');
  await waitFor(() => expect(bar.getByRole('status').textContent).toBe('There is no case 9: the last is 3.'));
});

it('goes when another view is chosen, and the cases have the keyboard back on Escape', async () => {
  const { user, grid } = await start();
  await user.keyboard('{Escape}');
  expect(screen.queryByRole('search')).toBeNull();
  expect(document.activeElement).toBe(grid);
  await user.keyboard('{Control>}f{/Control}');
  await user.click(screen.getByRole('tab', { name: 'Steps' }));
  expect(screen.getByRole('tab', { name: 'Steps' }).getAttribute('aria-selected')).toBe('true');
  expect(screen.queryByRole('search')).toBeNull();
});
