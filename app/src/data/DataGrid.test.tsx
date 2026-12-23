// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Changing values in the grid and describing variables, against the
// recorded answers. jsdom has no layout, so the grid is given a size.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { parseCodes } from './VariableEditor.tsx';

const sizes = { offsetHeight: 600, offsetWidth: 1200, clientHeight: 600, clientWidth: 1200 };
const saved: [keyof typeof sizes, PropertyDescriptor | undefined][] = [];

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia ??= vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
  Element.prototype.scrollIntoView ??= () => {};
  Element.prototype.scrollTo ??= () => {};
  for (const key of Object.keys(sizes) as (keyof typeof sizes)[]) {
    saved.push([key, Object.getOwnPropertyDescriptor(HTMLElement.prototype, key)]);
    Object.defineProperty(HTMLElement.prototype, key, { configurable: true, get: () => sizes[key] });
  }
});
afterAll(() => {
  for (const [key, d] of saved) if (d) Object.defineProperty(HTMLElement.prototype, key, d);
});
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tally.mode', 'expert');
});

function start() {
  const engine = recordedEngine(recording as unknown as Recording);
  const transform = vi.spyOn(engine, 'transform');
  render(<App engine={engine} />);
  return { engine, transform };
}

/** A cell, by case (from 1) and variable name, once its rows have loaded. */
function cellOf(row: number, name: string) {
  const grid = screen.getByRole('grid');
  const col = within(grid).getAllByRole('columnheader').findIndex((h) => h.textContent?.includes(name));
  const r = within(grid).getAllByRole('row').find((x) => x.getAttribute('aria-rowindex') === String(row + 1));
  const c = r && within(r).getAllByRole('gridcell').find((x) => x.getAttribute('aria-colindex') === String(col + 1));
  if (!c || c.querySelector('.rounded-full')) throw new Error(`Case ${row}, ${name} has not loaded`);
  return c;
}
const loaded = () => waitFor(() => cellOf(1, 'id'));

describe('The headings', () => {
  it('keep the part of a long name that tells it from the next', async () => {
    const engine = recordedEngine(recording as unknown as Recording);
    const full = ['before', 'after'].map((w) => `How_confident_do_you_feel_about_managing_your_money_${w}_the_workshop`);
    const file = engine.file.bind(engine);
    vi.spyOn(engine, 'file').mockImplementation(async (id) => {
      const f = await file(id);
      return { ...f, variables: f.variables.map((v, i) => ({ ...v, name: full[i] ?? v.name })) };
    });
    render(<App engine={engine} />);
    const heads = within(await screen.findByRole('grid')).getAllByRole('columnheader');
    expect(heads[1]!.textContent).toContain('…before_the');
    expect(heads[2]!.textContent).toContain('…after_the');
    // The whole name is there for a pointer and a screen reader.
    expect(heads.slice(1, 3).map((h) => h.getAttribute('title'))).toEqual(full.map((name) => expect.stringContaining(name)));
    expect(within(heads[1]!).getByRole('button', { name: `${full[0]}: sort ascending` })).toBeTruthy();
  });
});

describe('Changing values', () => {
  it('changes a value from the keyboard and moves down, as in a spreadsheet', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    const grid = await screen.findByRole('grid');
    await loaded();
    grid.focus();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}'); // age
    await user.keyboard('{Enter}');
    const box = within(grid).getByRole('textbox', { name: 'age, case 1' });
    expect((box as HTMLInputElement).value).toBe('23');
    await user.clear(box);
    await user.type(box, '24{Enter}');
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'cells', cells: [{ row: 0, var: 'age', value: '24' }] });
    await waitFor(() => expect(cellOf(1, 'age').textContent).toBe('24'));
    expect(grid.getAttribute('aria-activedescendant')).toBe('cell-1-3');
    expect(document.activeElement).toBe(grid);
    expect(screen.getByText('1 value changed.')).toBeTruthy();
  });

  it('starts with the key typed, leaves the value on Escape, and clears it on Delete', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    const grid = await screen.findByRole('grid');
    await loaded();
    grid.focus();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}7');
    const box = within(grid).getByRole('textbox', { name: 'age, case 1' });
    expect((box as HTMLInputElement).value).toBe('7');
    await user.keyboard('{Escape}');
    expect(within(grid).queryByRole('textbox')).toBeNull();
    expect(transform).not.toHaveBeenCalled();

    await user.keyboard('{Delete}');
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'cells', cells: [{ row: 0, var: 'age', value: '' }] });
    await waitFor(() => expect(cellOf(1, 'age').querySelector('[aria-label="Missing"]')).toBeTruthy());
  });

  it('keeps the editor open with the engine’s reason when a value will not do, and Undo takes a change back', async () => {
    const user = userEvent.setup();
    start();
    const grid = await screen.findByRole('grid');
    await loaded();
    grid.focus();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}{Enter}');
    const box = within(grid).getByRole('textbox');
    await user.clear(box);
    await user.type(box, 'old{Enter}');
    expect(await screen.findByText(/age holds numbers; “old” is not one/)).toBeTruthy();
    expect((within(grid).getByRole('textbox') as HTMLInputElement).value).toBe('old');

    await user.keyboard('{Escape}');
    await user.keyboard('{Enter}');
    const again = within(grid).getByRole('textbox');
    await user.clear(again);
    await user.type(again, '30{Enter}');
    await waitFor(() => expect(cellOf(1, 'age').textContent).toBe('30'));
    await user.click(screen.getAllByRole('button', { name: 'Undo' }).at(-1)!);
    await waitFor(() => expect(cellOf(1, 'age').textContent).toBe('23'));
  });
});

describe('Describing a variable', () => {
  it('renames and labels a variable, adds a value label and missing codes, in one change', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('tab', { name: /Variables/ }));
    await user.click(screen.getByRole('button', { name: /^age, change its description/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Describe age' });
    const name = within(dialog).getByRole('textbox', { name: /^Name/ });
    await user.clear(name);
    await user.type(name, 'age_years');
    const label = within(dialog).getByRole('textbox', { name: 'Label' });
    await user.clear(label);
    await user.type(label, 'Age, years');
    await user.click(within(dialog).getByRole('button', { name: 'Add a value label' }));
    await user.type(within(dialog).getByRole('textbox', { name: 'Value 1' }), '99');
    await user.type(within(dialog).getByRole('textbox', { name: 'Label for value 1' }), 'Refused');
    await user.type(within(dialog).getByRole('textbox', { name: /^Missing codes/ }), '99, 98');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));

    expect(transform).toHaveBeenCalledWith(expect.any(String), {
      op: 'variable',
      name: 'age',
      rename: 'age_years',
      label: 'Age, years',
      measure: 'scale',
      values: { '99': 'Refused' },
      missing: [99, 98],
    });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByRole('button', { name: /^age_years, change its description/ })).toBeTruthy();
    expect(screen.getByText('Age, years')).toBeTruthy();
  });

  it('sends no missing codes when they were not touched, so a long list stays as it is', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('tab', { name: /Variables/ }));
    await user.click(screen.getByRole('button', { name: /^age, change its description/ }));
    await user.type(await screen.findByRole('textbox', { name: 'Label' }), ' now');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(transform.mock.calls.at(-1)![1]).not.toHaveProperty('missing');
  });

  it('reads missing codes as numbers for number variables and as words for text', () => {
    expect(parseCodes('8, 9 -1', true)).toEqual([8, 9, -1]);
    expect(parseCodes('refused; don’t know, n/a', false)).toEqual(['refused', 'don’t know', 'n/a']);
    expect(parseCodes('  ', true)).toEqual([]);
  });
});

describe('Sorting the cases', () => {
  const firstCase = () => within(screen.getByRole('grid')).getAllByRole('rowheader')[0]!.textContent;

  it('sorts by a click on a heading, and changes the right case in the sorted view', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await loaded();
    await user.click(screen.getByRole('button', { name: 'age: sort ascending' }));
    await user.click(await screen.findByRole('button', { name: 'age: sorted ascending. Sort descending' }));
    // Case 11 is the oldest in the recorded sample.
    await waitFor(() => expect(firstCase()).toBe('11'));
    expect(within(screen.getByRole('grid')).getAllByRole('columnheader').find((h) => h.textContent?.includes('age'))!.getAttribute('aria-sort')).toBe('descending');
    screen.getByRole('grid').focus();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}{Delete}');
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'cells', cells: [{ row: 10, var: 'age', value: '' }] });
  });

  it('sorts from the keyboard with Alt and an arrow, and goes back to file order', async () => {
    const user = userEvent.setup();
    start();
    await loaded();
    screen.getByRole('grid').focus();
    await user.keyboard('{Alt>}{ArrowDown}{/Alt}');
    await waitFor(() => expect(firstCase()).toBe('100'));
    await user.keyboard('{Alt>}{ArrowDown}{/Alt}');
    await waitFor(() => expect(firstCase()).toBe('1'));
  });
});

describe('A wide file', () => {
  it('fetches the columns in view, a block at a time, past the 200 the engine gives at once', async () => {
    const user = userEvent.setup();
    const { engine } = start();
    const rows = vi.spyOn(engine, 'rows');
    const names = Array.from({ length: 260 }, (_, i) => `c${i + 1}`);
    const csv = new File([`${names.join(',')}\n${names.map((n) => `${n}v`).join(',')}\n`], 'wide.csv', { type: 'text/csv' });
    await user.upload(document.querySelector<HTMLInputElement>('input[type=file]')!, csv);
    expect(await screen.findByRole('heading', { name: 'wide', level: 1 })).toBeTruthy();
    await waitFor(() => cellOf(1, 'c1'));
    expect(rows.mock.calls.every(([, w]) => (w.count ?? 0) <= 200)).toBe(true);
    const grid = screen.getByRole('grid');
    grid.focus();
    await user.keyboard('{End}');
    // jsdom does no layout, so scroll the grid to its far side by hand, as End does in a browser.
    grid.scrollLeft = 260 * 240;
    grid.dispatchEvent(new Event('scroll'));
    await waitFor(() => expect(rows).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ first: 200, count: 60 })));
    // Only the columns in view are drawn: each must show its own value, the ones past the 200th too.
    await waitFor(() => {
      const drawn = [...grid.querySelectorAll('[role=row][aria-rowindex="2"] [role=gridcell]')].map((c) => [Number(c.getAttribute('aria-colindex')) - 1, c.textContent] as const);
      expect(drawn.some(([at]) => at > 200)).toBe(true);
      for (const [at, text] of drawn) expect(text).toBe(`c${at}v`);
    });
  });
});
