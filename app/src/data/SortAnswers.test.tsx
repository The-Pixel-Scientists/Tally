// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Open-text answers sorted by hand: by ticking, by number key, taken out,
// taken back, and nothing lost by going to another workspace and back.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile, OpenAnswers, Variable } from '../engine/types.ts';
import { draftOf, followRenames, keepDraft } from './sortDrafts.ts';
import type { Draft } from './sortDrafts.ts';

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

const PLAIN: OpenAnswers = {
  var: 'why',
  into: null,
  many: false,
  sortings: [],
  categories: [],
  cases: 7,
  blank: 2,
  behind: 0,
  answers: [
    { key: 'too dear', text: 'Too dear', cases: 4, codes: [] },
    { key: 'cost and distance', text: 'Cost and distance', cases: 2, codes: [] },
    { key: 'miles away', text: 'Miles away', cases: 1, codes: [] },
  ],
};

let made = 0;
async function opened(look = PLAIN) {
  const user = userEvent.setup();
  const base = recording as unknown as Recording;
  const why = { ...(base.file as unknown as DataFile).variables[0]!, name: 'why', label: 'Why did you leave?', type: 'text', measure: 'nominal', values: {}, missing: [] } as Variable;
  // A file of its own for each test, as work not saved yet is kept by file.
  const file = { ...(base.file as unknown as DataFile), id: `SORT${++made}` };
  file.variables = [...file.variables.filter((v) => v.type !== 'text'), why];
  const engine = recordedEngine({ ...base, file } as unknown as Recording);
  const answers = vi.spyOn(engine, 'answers').mockImplementation(async (_id, { into }) => (into || !look.into ? look : { ...look, into: null, many: false, categories: [], answers: look.answers.map((a) => ({ ...a, codes: [] })) }));
  const transform = vi.spyOn(engine, 'transform').mockImplementation(async (_id, body) => {
    const done: OpenAnswers = { ...look, behind: 0, into: String(body['into']), sortings: [{ into: String(body['into']), many: Boolean(body['many']) }], many: Boolean(body['many']), categories: body['categories'] as OpenAnswers['categories'], answers: look.answers.map((a) => ({ ...a, codes: (body['answers'] as Record<string, number[]>)[a.key] ?? [] })) };
    answers.mockResolvedValue(done);
    return { file: { ...file }, say: 'why sorted.' };
  });
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.click(screen.getByRole('button', { name: 'Change' }));
  await user.click(screen.getByRole('menuitem', { name: 'Sort open-text answers…' }));
  await screen.findByRole('checkbox', { name: /Too dear/ });
  const add = async (label: string) => {
    await user.type(screen.getByRole('textbox', { name: 'New category' }), `${label}{Enter}`);
  };
  const undo = vi.spyOn(engine, 'undo').mockImplementation(async () => ({ file: { ...file }, say: 'Undone.' }));
  return { user, answers, transform, undo, add, file };
}
const box = (name: RegExp) => screen.getByRole('checkbox', { name });

it('sorts by ticking and by number, and saves it as one change', async () => {
  const { user, transform, add } = await opened();
  expect(screen.getByRole('button', { name: 'Save' }).getAttribute('aria-disabled')).toBe('true');
  await add('Cost');
  await add('Distance');
  await user.click(box(/Too dear/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Cost' }));
  // Sorted, so it leaves the list of those not sorted yet.
  expect(screen.queryByRole('checkbox', { name: /Too dear/ })).toBeNull();
  expect(screen.getByText('2 answers left to sort, from 3 cases.')).toBeTruthy();
  box(/Cost and distance/).focus();
  await user.keyboard('1');
  expect(document.activeElement).toBe(box(/Miles away/));
  await user.keyboard('2');
  expect(screen.getAllByText('Every answer is sorted.')).not.toHaveLength(0);
  await user.click(screen.getByRole('button', { name: 'Save' }));
  expect(transform).toHaveBeenCalledWith(expect.any(String), {
    op: 'sort_answers',
    var: 'why',
    into: 'why_sorted',
    new: true,
    many: false,
    categories: [{ code: 1, label: 'Cost' }, { code: 2, label: 'Distance' }],
    answers: { 'too dear': [1], 'cost and distance': [1], 'miles away': [2] },
  });
  await waitFor(() => expect(screen.queryByText('Not saved yet')).toBeNull());
  // Its name is settled now; the sorting is chosen by it.
  expect(screen.queryByRole('textbox', { name: 'Save as' })).toBeNull();
  expect((screen.getByRole('combobox', { name: 'Sorting' }) as HTMLSelectElement).value).toBe('why_sorted');
});

it('takes a number key on the box that ticks them all, and says why it does nothing before that', async () => {
  const { user, add } = await opened();
  await add('Cost');
  box(/^All 3 answers shown/).focus();
  await user.keyboard('1');
  expect(screen.getAllByText('Nothing is ticked yet. Tick answers first, then press 1.')).not.toHaveLength(0);
  expect(screen.getByText('3 answers left to sort, from 7 cases.')).toBeTruthy();
  await user.keyboard(' 1');
  expect(screen.getAllByText('Every answer is sorted.')).not.toHaveLength(0);
});

it('puts an answer in several categories only when asked to', async () => {
  const { user, transform, add } = await opened();
  await add('Cost');
  await add('Distance');
  await user.selectOptions(screen.getByRole('combobox', { name: 'Each answer goes in' }), 'As many as fit');
  await user.selectOptions(screen.getByRole('combobox', { name: 'Show' }), 'Every answer');
  await user.type(screen.getByRole('searchbox', { name: 'Find' }), 'cost');
  expect(screen.getAllByRole('checkbox')).toHaveLength(2); // the one found, and all of them
  await user.click(box(/The 1 answer shown/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Cost' }));
  await user.click(box(/Cost and distance/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Distance' }));
  await user.selectOptions(screen.getByRole('combobox', { name: 'Each answer goes in' }), 'One category');
  expect(screen.getByText(/1 answer is in more than one category/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Take “Cost and distance” out of Cost' }));
  expect(screen.queryByText(/in more than one category/)).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Save' }));
  expect(transform.mock.calls[0]![1]).toMatchObject({ many: false, answers: { 'cost and distance': [2] } });
});

it('takes back a removed category with its answers, and refuses the same name twice', async () => {
  const { user, add } = await opened();
  await add('Cost');
  await add('cost');
  expect(screen.getByText('There is a category with that name.')).toBeTruthy();
  await user.clear(screen.getByRole('textbox', { name: 'New category' }));
  await user.click(box(/Too dear/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Cost' }));
  await user.click(screen.getByRole('button', { name: 'Remove Cost' }));
  expect(box(/Too dear/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Take back the last move' }));
  expect(screen.queryByRole('checkbox', { name: /Too dear/ })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Rename Cost' }));
  await user.clear(screen.getByRole('textbox', { name: 'New name for Cost' }));
  await user.type(screen.getByRole('textbox', { name: 'New name for Cost' }), 'Price{Enter}');
  expect(within(screen.getByRole('region', { name: 'Categories' })).getByText('Price')).toBeTruthy();
});

it('keeps work that is not saved when the person goes elsewhere and comes back', async () => {
  const { user, add } = await opened();
  await add('Cost');
  await user.click(box(/Too dear/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Cost' }));
  await user.click(screen.getByRole('button', { name: 'Close' }));
  expect(screen.queryByText('Not saved yet')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Change' }));
  await user.click(screen.getByRole('menuitem', { name: 'Sort open-text answers…' }));
  expect(await screen.findByText('Not saved yet')).toBeTruthy();
  expect(screen.getByText('2 answers left to sort, from 3 cases.')).toBeTruthy();
});

it('keeps the work to be saved again when a save is undone, the first or a later one', async () => {
  const { user, answers, transform, add } = await opened();
  const save = async () => {
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.queryByText('Not saved yet')).toBeNull());
  };
  await add('Cost');
  await user.click(box(/Too dear/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Cost' }));
  await save();
  // The file is as it was before the save: this sorting is no longer in it.
  answers.mockResolvedValue(PLAIN);
  await user.click(screen.getAllByRole('button', { name: 'Undo' }).at(-1)!);
  expect(await screen.findByText('Not saved yet')).toBeTruthy();
  expect(screen.getByText('2 answers left to sort, from 3 cases.')).toBeTruthy();
  await save();

  const first = await answers.mock.results.at(-1)!.value;
  await user.click(box(/Miles away/));
  await user.click(screen.getByRole('button', { name: 'Put 1 answer in Cost' }));
  await save();
  expect(transform.mock.calls.at(-1)![1]).toMatchObject({ into: 'why_sorted', new: false });
  answers.mockResolvedValue(first);
  await user.click(screen.getAllByRole('button', { name: 'Undo' }).at(-1)!);
  expect(await screen.findByText('Not saved yet')).toBeTruthy();
  expect(screen.getByText('1 answer left to sort, from 2 cases.')).toBeTruthy();
});

it('gives a second sorting a name of its own', async () => {
  const { user } = await opened({ ...PLAIN, into: 'why_sorted', many: true, sortings: [{ into: 'why_sorted', many: true }], categories: [{ code: 1, label: 'Cost' }] });
  await user.selectOptions(screen.getByRole('combobox', { name: 'Sorting' }), 'A new one');
  expect(((await screen.findByRole('textbox', { name: 'Save as' })) as HTMLInputElement).value).toBe('why_sorted2');
});

it('takes the work along when the question is renamed, and when the sorting is', () => {
  const v = (...names: string[]) => names.map((name) => ({ name }) as Variable);
  const draft = { name: 'why_sorted', changed: true, look: { ...PLAIN, into: 'why_sorted' } } as unknown as Draft;
  keepDraft('RENAMED', 'why', draft);
  followRenames('RENAMED', v('id', 'why', 'why_sorted'), v('id', 'reason', 'why_sorted'));
  expect(draftOf('RENAMED', 'why')).toBeUndefined();
  expect(draftOf('RENAMED', 'reason')).toMatchObject({ look: { var: 'reason', into: 'why_sorted' }, changed: true });
  followRenames('RENAMED', v('id', 'reason', 'why_sorted'), v('id', 'reason', 'main_reason'));
  expect(draftOf('RENAMED', 'reason')).toMatchObject({ name: 'main_reason', look: { into: 'main_reason' } });
  // Variables put in another order are not renamed ones.
  followRenames('RENAMED', v('id', 'reason'), v('reason', 'id'));
  expect(draftOf('RENAMED', 'reason')).toBeDefined();
  keepDraft('RENAMED', 'reason', { ...draft, changed: false });
});

it('has nothing to save once every move is taken back', async () => {
  const { user, add } = await opened();
  await add('Cost');
  expect(screen.getByText('Not saved yet')).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Take back the last move' }));
  expect(screen.queryByText('Not saved yet')).toBeNull();
});

it('lets a sorting be saved again when cases were added since, though every answer is sorted', async () => {
  const { user, transform } = await opened({
    ...PLAIN,
    into: 'why_sorted',
    sortings: [{ into: 'why_sorted', many: false }],
    categories: [{ code: 1, label: 'Cost' }],
    answers: PLAIN.answers.map((a) => ({ ...a, codes: [1] })),
    behind: 3,
  });
  expect(screen.getByText(/^3 cases were added after this was saved/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Save' }));
  expect(transform.mock.calls[0]![1]).toMatchObject({ into: 'why_sorted', answers: { 'miles away': [1] } });
  await waitFor(() => expect(screen.queryByText(/were added after this was saved/)).toBeNull());
});
