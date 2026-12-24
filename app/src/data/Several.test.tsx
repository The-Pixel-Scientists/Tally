// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Several variables ticked and described in one step, against the recorded
// answers (#402).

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
  const transform = vi.spyOn(engine, 'transform');
  render(<App engine={engine} />);
  await user.click(await screen.findByRole('tab', { name: 'Variables' }));
  await screen.findByRole('checkbox', { name: 'Tick q1' });
  return { user, transform };
}
const tick = (name: string) => screen.getByRole<HTMLInputElement>('checkbox', { name: `Tick ${name}` });

it('shows its bar only while something is ticked, and ticks a run with Shift', async () => {
  const { user } = await start();
  expect(screen.queryByRole('group', { name: 'The variables ticked' })).toBeNull();
  await user.click(tick('q1'));
  await user.keyboard('{Shift>}');
  await user.click(tick('q3'));
  await user.keyboard('{/Shift}');
  expect(screen.getByText('3 variables ticked')).toBeTruthy();
  const every = screen.getByRole<HTMLInputElement>('checkbox', { name: 'Tick every variable' });
  expect(every.indeterminate).toBe(true);
  await user.click(screen.getByRole('button', { name: 'Untick all' }));
  expect(screen.queryByRole('group', { name: 'The variables ticked' })).toBeNull();
  expect(document.activeElement).toBe(every); // the button pressed has gone
});

it('copies one variable’s labels to the rest, and sends nothing that was not chosen', async () => {
  const { user, transform } = await start();
  for (const name of ['q1', 'q2']) await user.click(tick(name));
  await user.click(screen.getByRole('button', { name: 'Use the labels of…' }));
  const dialog = await screen.findByRole('dialog', { name: 'Describe 2 variables' });
  await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Use the labels of' }), 'worry');
  await user.click(within(dialog).getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'variables', vars: ['q1', 'q2'], like: 'worry' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(screen.getByText('2 variables ticked')).toBeTruthy(); // still there for the next change
});

it('says what is still to be chosen, and sends typed labels, codes and measure together', async () => {
  const { user, transform } = await start();
  for (const name of ['q1', 'q2']) await user.click(tick(name));
  await user.click(screen.getByRole('button', { name: 'Describe them…' }));
  const dialog = await screen.findByRole('dialog');
  const save = within(dialog).getByRole('button', { name: 'Save' });
  await user.click(save);
  expect(within(dialog).getByRole('alert').textContent).toBe('Choose something to change first.');
  await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Value labels' }), 'typed');
  await user.click(save);
  expect(within(dialog).getByRole('alert').textContent).toBe('Type a value and its label first.');
  await user.type(within(dialog).getByRole('textbox', { name: 'Value 1' }), '1');
  await user.type(within(dialog).getByRole('textbox', { name: 'Label for value 1' }), 'Never');
  await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Measure' }), 'ordinal');
  await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Missing codes' }), 'typed');
  await user.type(within(dialog).getByRole('textbox', { name: /^Missing codes for all of them/ }), '8, 90 and above');
  expect(transform).not.toHaveBeenCalled();
  await user.click(save);
  await waitFor(() =>
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'variables', vars: ['q1', 'q2'], measure: 'ordinal', values: { 1: 'Never' }, missing: [8], missing_range: [90, null] }),
  );
});

it('puts what is ticked in a folder, which closes, and is found by its name', async () => {
  const { user, transform } = await start();
  for (const name of ['q1', 'q3']) await user.click(tick(name));
  await user.click(screen.getByRole('button', { name: 'Put in a folder…' }));
  const dialog = await screen.findByRole('dialog', { name: 'Put 2 variables in a folder' });
  await user.click(within(dialog).getByRole('button', { name: 'Save' }));
  expect(within(dialog).getByRole('alert').textContent).toBe('Type a name for the folder first.');
  await user.type(within(dialog).getByRole('combobox', { name: 'Folder' }), 'Safety{Enter}');
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(transform.mock.calls.at(-1)![1]).toEqual({ op: 'variables', vars: ['q1', 'q3'], folder: 'Safety' });
  const heading = await screen.findByRole('button', { name: 'Safety 2' });
  expect(screen.getByRole('button', { name: /^In no folder/ })).toBeTruthy();
  expect(screen.getByRole<HTMLInputElement>('checkbox', { name: 'Tick every variable in Safety' }).checked).toBe(true);
  await user.click(heading);
  expect(heading.getAttribute('aria-expanded')).toBe('false');
  expect(screen.queryByRole('checkbox', { name: 'Tick q1' })).toBeNull();
  expect(tick('q2')).toBeTruthy();
  await user.keyboard('{Control>}f{/Control}');
  await user.type(await screen.findByRole('textbox', { name: 'Show the variables whose name or label has' }), 'safe');
  expect(screen.getAllByRole('checkbox', { name: /^Tick q/ })).toHaveLength(2);

  await user.click(screen.getByRole('button', { name: 'Put in a folder…' }));
  const again = await screen.findByRole('dialog', { name: 'Put 2 variables in a folder' });
  await user.clear(within(again).getByRole('combobox', { name: 'Folder' }));
  await user.keyboard('{Enter}');
  await waitFor(() => expect(screen.queryByText('In no folder')).toBeNull());
});
