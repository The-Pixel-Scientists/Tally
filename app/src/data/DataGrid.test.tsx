// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Changing values in the grid and describing variables, against the
// recorded answers. jsdom has no layout, so the grid is given a size.

import { act, render, screen, waitFor, within } from '@testing-library/react';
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
  const does = engine.transform.bind(engine);
  const transform = vi.spyOn(engine, 'transform').mockImplementation(does);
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
    expect(screen.getByRole('button', { name: 'Let it hold words' })).toBeTruthy();
    // Leaving the cell with the same word in it asks nothing again.
    screen.getByRole('button', { name: 'Let it hold words' }).focus();
    expect(screen.getAllByText(/age holds numbers; “old” is not one/)).toHaveLength(1);
    within(grid).getByRole('textbox').focus();

    await user.keyboard('{Escape}');
    await user.keyboard('{Enter}');
    const again = within(grid).getByRole('textbox');
    await user.clear(again);
    await user.type(again, '30{Enter}');
    await waitFor(() => expect(cellOf(1, 'age').textContent).toBe('30'));
    expect(screen.queryByText(/age holds numbers/)).toBeNull();
    await user.click(screen.getAllByRole('button', { name: 'Undo' }).at(-1)!);
    await waitFor(() => expect(cellOf(1, 'age').textContent).toBe('23'));
  });
});

describe('Typing and pasting', () => {
  it('goes across with Tab and back under where it began with Enter', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    const grid = await screen.findByRole('grid');
    await loaded();
    grid.focus();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}31{Tab}');
    expect(within(grid).getByRole('textbox')).toBe(document.activeElement);
    expect(within(grid).getByRole('textbox').closest('[role=gridcell]')!.id).toBe('cell-0-4');
    await user.keyboard('{Enter}');
    expect(grid.getAttribute('aria-activedescendant')).toBe('cell-1-3');
    expect(document.activeElement).toBe(grid);
    await waitFor(() => expect(transform).toHaveBeenCalledTimes(1)); // the cell gone through was left as it was
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'cells', cells: [{ row: 0, var: 'age', value: '31' }] });
    await waitFor(() => expect(cellOf(1, 'age').textContent).toBe('31'));
  });

  it('adds a case and a variable where the empty ones are, and puts the cell back when the engine will not', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await user.upload(document.querySelector<HTMLInputElement>('input[type=file]')!, new File(['one,two\n1,2\n3,4\n'], 'small.csv', { type: 'text/csv' }));
    expect(await screen.findByRole('heading', { name: 'small', level: 1 })).toBeTruthy();
    await waitFor(() => cellOf(1, 'one'));
    const grid = screen.getByRole('grid');
    grid.focus();
    await user.keyboard('{Control>}{End}{/Control}{ArrowDown}{ArrowDown}');
    expect(grid.getAttribute('aria-activedescendant')).toBe('cell-2-1'); // the empty case, and none past it
    await user.keyboard('{ArrowRight}{ArrowRight}5{Enter}');
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'cells', at: { row: 2, column: 2 }, value: '5' });
    // The recorded answers cannot add a variable, which stands in for any refusal.
    expect(await screen.findByText(/add cases or variables/)).toBeTruthy();
    expect(screen.queryByText('5', { selector: '[role=gridcell] span' })).toBeNull();
  });

  it('saves what was typed in the file it was typed in, though another has been opened since', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    const grid = await screen.findByRole('grid');
    await loaded();
    let answer = () => {};
    const slow = new Promise<void>((resolve) => (answer = resolve));
    const real = transform.getMockImplementation()!;
    transform.mockImplementationOnce(async (...asked) => slow.then(() => real(...asked)));
    grid.focus();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}31{Enter}32{Enter}');
    expect(transform).toHaveBeenCalledTimes(1);
    await user.upload(document.querySelector<HTMLInputElement>('input[type=file]')!, new File(['one,two,three,four\n1,2,3,4\n'], 'small.csv', { type: 'text/csv' }));
    expect(await screen.findByRole('heading', { name: 'small', level: 1 })).toBeTruthy();
    answer();
    await waitFor(() => expect(transform).toHaveBeenCalledTimes(2));
    expect(transform.mock.calls[1]![0]).toBe(transform.mock.calls[0]![0]);
    expect(screen.getByRole('heading', { name: 'small', level: 1 })).toBeTruthy();
  });

  it('sends a block copied from a spreadsheet to the cell it is on, whole', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    const grid = await screen.findByRole('grid');
    await loaded();
    grid.focus();
    await user.keyboard('{ArrowRight}');
    await user.paste('1\t2\n3\t4\n');
    await waitFor(() => expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'cells', at: { row: 0, column: 1 }, text: '1\t2\n3\t4\n' }));
  });

  it('has no empty case, and takes no paste, while the cases are sorted', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    const grid = await screen.findByRole('grid');
    await loaded();
    const all = Number(grid.getAttribute('aria-rowcount'));
    await user.click(within(grid).getByRole('button', { name: /^age: sort ascending/ }));
    await waitFor(() => expect(Number(grid.getAttribute('aria-rowcount'))).toBe(all - 1));
    grid.focus();
    await user.paste('1\t2\n');
    expect(await screen.findByText(/Put the cases back in file order first/)).toBeTruthy();
    expect(transform).not.toHaveBeenCalled();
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

  it('reads missing codes as words for text', () => {
    expect(parseCodes('refused; don’t know, n/a')).toEqual(['refused', 'don’t know', 'n/a']);
    expect(parseCodes('  ')).toEqual([]);
  });
});

const firstCase = () => within(screen.getByRole('grid')).getAllByRole('rowheader')[0]!.textContent;

describe('Sorting the cases', () => {
  it('gives a column the room its first cases need, so a date is not cut off before its time', async () => {
    const engine = recordedEngine(recording as unknown as Recording);
    const rows = engine.rows.bind(engine);
    vi.spyOn(engine, 'rows').mockImplementation(async (id, at) => {
      const w = await rows(id, at);
      return { ...w, rows: w.rows.map((r) => ['2025-02-03 10:19:00', ...r.slice(1)]) };
    });
    render(<App engine={engine} />);
    await loaded();
    const [, first, second] = within(screen.getByRole('grid')).getAllByRole('columnheader');
    await waitFor(() => expect(parseInt(first!.style.width)).toBeGreaterThanOrEqual(170));
    expect(parseInt(second!.style.left)).toBe(parseInt(first!.style.width));
  });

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

describe('Naming a variable from its heading (#414)', () => {
  it('opens on a double-click with the order as it was, goes on with Tab, and refuses a name taken', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await loaded();
    await user.dblClick(screen.getByRole('button', { name: 'age: sort ascending' }));
    const box = screen.getByRole('textbox', { name: 'New name for age' });
    expect(document.activeElement).toBe(box);
    expect(firstCase()).toBe('1');
    await user.keyboard('Clinic{Enter}');
    expect(await screen.findByText('There is already a variable called Clinic.')).toBeTruthy();
    expect(transform).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(box);
    await user.clear(box);
    await user.keyboard('years{Tab}');
    expect(document.activeElement).toBe(screen.getByRole('textbox', { name: 'New name for clinic' }));
    await user.keyboard('{Escape}');
    expect(document.activeElement).toBe(screen.getByRole('grid'));
    expect(await screen.findByRole('button', { name: 'years: sort ascending' })).toBeTruthy();
    expect(transform.mock.calls.map((c) => c[1])).toEqual([{ op: 'cells', heading: { column: 3, name: 'years' } }]);
  });

  it('opens with Shift and F2 from the cases, and from the menu of a right-click', async () => {
    const user = userEvent.setup();
    start();
    await loaded();
    screen.getByRole('grid').focus();
    await user.keyboard('{ArrowRight}{Shift>}{F2}{/Shift}');
    expect(document.activeElement).toBe(screen.getByRole('textbox', { name: 'New name for region' }));
    await user.keyboard('{Escape}');
    await user.pointer({ keys: '[MouseRight]', target: screen.getByRole('button', { name: 'gender: sort ascending' }) });
    await user.click(await screen.findByRole('menuitem', { name: /^Rename/ }));
    const box = await screen.findByRole('textbox', { name: 'New name for gender' });
    await waitFor(() => expect(document.activeElement).toBe(box));
    await user.keyboard('{Escape}');
    await user.pointer({ keys: '[MouseRight]', target: screen.getByRole('button', { name: 'gender: sort ascending' }) });
    await user.click(await screen.findByRole('menuitem', { name: /^Labels, measure/ }));
    expect(await screen.findByRole('dialog', { name: 'Describe gender' })).toBeTruthy();
  });

  it('keeps the keys of the right-click menu from the cells behind it', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await loaded();
    screen.getByRole('grid').focus();
    await user.pointer({ keys: '[MouseRight]', target: screen.getByRole('button', { name: 'gender: sort ascending' }) });
    const rename = await screen.findByRole('menuitem', { name: /^Rename/ });
    await user.keyboard('{Delete}{Backspace}');
    expect(transform).not.toHaveBeenCalled();
    rename.focus();
    await user.keyboard('{Enter}');
    const box = await screen.findByRole('textbox', { name: 'New name for gender' });
    await waitFor(() => expect(document.activeElement).toBe(box));
    expect(screen.queryByRole('textbox', { name: /case 1/i })).toBeNull();
  });

  it('sends a name once when Enter saves it', async () => {
    const user = userEvent.setup();
    const { transform } = start();
    await loaded();
    await user.dblClick(screen.getByRole('button', { name: 'age: sort ascending' }));
    await user.keyboard('years{Enter}');
    expect(await screen.findByRole('button', { name: 'years: sort ascending' })).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByRole('grid'));
    expect(transform.mock.calls.filter((c) => c[1].op === 'cells')).toHaveLength(1);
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
      for (const [at, text] of drawn) expect(text).toBe(at > 260 ? '' : `c${at}v`); // after the last, the empty one to type in
    });
  });
});

it('leaves a cell being typed in alone when a search answers late (#403)', async () => {
  const user = userEvent.setup();
  const { engine } = start();
  await loaded();
  const real = engine.find.bind(engine);
  let answer = () => {};
  const find = vi.spyOn(engine, 'find').mockImplementation(async (...asked) => {
    await new Promise<void>((resolve) => (answer = resolve));
    return real(...asked);
  });
  await user.keyboard('{Control>}f{/Control}');
  const bar = within(await screen.findByRole('search'));
  await user.type(bar.getByRole('textbox'), '3');
  await waitFor(() => expect(find).toHaveBeenCalledTimes(1));
  await user.dblClick(cellOf(2, 'id'));
  const cell = await within(screen.getByRole('grid')).findByRole<HTMLInputElement>('textbox');
  await user.clear(cell);
  await user.type(cell, '77');
  await act(async () => answer());
  await waitFor(() => expect(bar.getByRole('status').textContent).toMatch(/^1 of /));
  expect(within(screen.getByRole('grid')).getByRole<HTMLInputElement>('textbox').value).toBe('77');
});
