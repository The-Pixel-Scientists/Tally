// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The Change menu, its dialogs and the steps list, against the recorded
// answers with the engine's change and undo stood in for.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { DataFile } from '../engine/types.ts';
import { CHANGES, needs, ruleFrom, ruleTo } from './changes.ts';
import { chooseChange } from '../ui/menu.testing.ts';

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

const change = (title: string) => CHANGES.find((c) => c.title === title)!;

describe('The changes', () => {
  it('reads recode rules as a person types them', () => {
    expect(ruleFrom('3')).toBe('3');
    expect(ruleFrom('18-24')).toEqual({ lo: 18, hi: 24 });
    expect(ruleFrom('lo - 17')).toEqual({ lo: null, hi: 17 });
    expect(ruleFrom('65 to hi')).toEqual({ lo: 65, hi: null });
    expect(ruleFrom('-5 to -1')).toEqual({ lo: -5, hi: -1 });
    expect(ruleFrom('Else')).toBe('else');
    expect(ruleTo('MISSING')).toBe('missing');
    expect(ruleTo('copy')).toBe('copy');
    expect(ruleTo('Young')).toBe('Young');
  });

  it('builds the bodies the engine reads', () => {
    expect(change('Recode values').body({ vars: ['age', 'q1'], into: 'new', names: 'age_r, q1_r', rules: JSON.stringify([{ from: '18-24', to: '1' }, { from: '', to: '' }, { from: 'else', to: 'missing' }]) })).toEqual({
      vars: ['age', 'q1'],
      rules: [
        { from: { lo: 18, hi: 24 }, to: '1' },
        { from: 'else', to: 'missing' },
      ],
      into: ['age_r', 'q1_r'],
    });
    expect(change('Recode values').body({ vars: ['q1'], into: 'same', rules: '[{"from":"1","to":"2"}]' })).not.toHaveProperty('into');
    const alike = ['How likely are you to come to us again this year', 'How likely are you to come to us again next year'];
    expect(change('Recode values').body({ vars: ['Q1', ...alike], into: 'new', rules: '[{"from":"1","to":"2"}]' })).toMatchObject({ into: ['q1_recoded', 'how_likely_are_you_to_come_to_us_again_t_recoded', 'how_likely_are_you_to_come_to_us_again_n_recoded'] });
    expect(change('Recode values').body({ vars: ['Q1'], into: 'new', names: 'Q one, two', rules: '[]' })).toMatchObject({ into: ['Q_one', 'two'] });
    expect(change('Cut into bands').body({ var: ['age'], into: 'band', method: 'cutpoints', n: '4', cuts: '24, 44 64' })).toEqual({ var: 'age', into: 'band', method: 'cutpoints', cuts: [24, 44, 64] });
    expect(change('Cut into bands').body({ var: ['age'], into: 'band', method: 'quantiles', n: '5' })).toEqual({ var: 'age', into: 'band', method: 'quantiles', n: 5 });
    expect(change('Sort cases').body({ by: ['region', 'age'], dir: 'desc' })).toEqual({ by: [{ var: 'region', dir: 'desc' }, { var: 'age', dir: 'desc' }] });
    expect(change('Weight cases').body({ var: ['wt'], kind: 'frequency', strata: ['region'] })).toEqual({ var: 'wt', kind: 'frequency' });
    expect(change('Weight cases').body({ var: ['wt'], kind: 'survey', cluster: ['clinic'] })).toEqual({ var: 'wt', kind: 'survey', strata: null, cluster: 'clinic' });
    expect(change('Mark values as missing').body({ vars: ['q1', 'q2'], codes: '8, 9' })).toEqual({ items: [{ name: 'q1', codes: ['8', '9'] }, { name: 'q2', codes: ['8', '9'] }] });
    expect(change('Select cases').body({ mode: 'sample', percent: '10', expr: 'x' })).toEqual({ mode: 'sample', percent: 10 });
    expect(change('Delete copies of cases').body({})).toEqual({ what: 'duplicates' });
  });

  it('starts from what the file has already', () => {
    const file = { weight: 'wt', design: null, base: 'asked', filter: { expr: 'age >= 18' }, split: ['region'] } as unknown as DataFile;
    expect(change('Weight cases').now!(file)).toEqual({ var: ['wt'], kind: 'survey', strata: [], cluster: [] });
    expect(change('Weight cases').now!({ ...file, design: { kind: 'frequency', strata: null, cluster: null } })).toMatchObject({ kind: 'frequency' });
    expect(change('Select cases').now!(file)).toEqual({ expr: 'age >= 18', by: 'formula' });
    const picked = [{ var: 'age', from: 18 }];
    expect(change('Select cases').now!({ ...file, filter: { expr: 'age >= 18', picked } })).toEqual({ expr: 'age >= 18', conditions: JSON.stringify(picked) });
    expect(change('Split the output').now!(file)).toEqual({ vars: ['region'] });
    expect(change('Base for percentages').now!(file)).toEqual({ base: 'asked' });
    expect(change('Weight cases').now!({ ...file, weight: null })).toEqual({});
  });

  it('builds aggregate and restructure bodies', () => {
    expect(
      change('Summarise by group into a new file').body({ by: ['region'], measures: JSON.stringify([{ var: 'income', fn: 'mean' }, { var: '', fn: 'sum' }]), name: '' }),
    ).toEqual({ by: ['region'], measures: [{ var: 'income', fn: 'mean' }] });
    const share = { kind: 'measures', id: 'measures', label: 'Summaries' } as const;
    const asked = (is?: string) => ({ by: ['region'], measures: JSON.stringify([{ var: 'vote', fn: 'share', is }, { var: 'income', fn: 'mean', is: '' }]), name: '' });
    expect(change('Summarise by group into a new file').body(asked(' Yes '))).toEqual({ by: ['region'], measures: [{ var: 'vote', fn: 'share', is: 'Yes' }, { var: 'income', fn: 'mean' }] });
    expect(needs(share, asked(' '))).toBe('Say which answer to vote to give the percentage of.');
    expect(needs(share, asked('Yes'))).toBeNull();
    const restructure = change('Restructure into a new file');
    expect(restructure.body({ to: 'long', id: ['id'], vars: ['score1', 'score2'], value_name: 'score' })).toEqual({ to: 'long', id: ['id'], vars: ['score1', 'score2'], value_name: 'score' });
    expect(restructure.body({ to: 'wide', id: ['id'], index: ['time'], vars: ['score'] })).toEqual({ to: 'wide', id: ['id'], index: 'time', vars: ['score'] });
    expect(restructure.body({ to: 'flip', id: ['name'], name: 'Upright' })).toEqual({ to: 'flip', id: ['name'], name: 'Upright' });
    const shown = (to: string) => restructure.fields.filter((f) => !f.when || f.when({ to })).map((f) => f.label);
    expect(shown('wide')).toContain('Says which measurement a row is');
    expect(shown('long')).not.toContain('Says which measurement a row is');
  });

  it('puts the dates of a new file together by the day, the week and so on, where the rows go by a date', () => {
    const summarise = change('Summarise by group into a new file');
    const file = { variables: [{ name: 'sold', type: 'date' }, { name: 'shop', type: 'text' }] } as unknown as DataFile;
    const shown = (by: string[]) => summarise.fields.filter((f) => !f.when || f.when({ by }, file)).map((f) => f.label);
    expect(shown(['shop'])).not.toContain('Dates go by');
    expect(shown(['sold', 'shop'])).toContain('Dates go by');
    const measures = JSON.stringify([{ var: 'total', fn: 'sum' }]);
    expect(summarise.body({ by: ['sold'], every: 'day', measures }, file)).toEqual({ by: ['sold'], every: 'day', measures: [{ var: 'total', fn: 'sum' }] });
    // the date was chosen and taken out again, or its dates stay as they are
    expect(summarise.body({ by: ['shop'], every: 'day', measures }, file)).not.toHaveProperty('every');
    expect(summarise.body({ by: ['sold'], every: '', measures }, file)).not.toHaveProperty('every');
  });

  it('makes a scale from questions, some turned round', () => {
    const scale = change('Make a scale');
    const shown = (v: Record<string, string | string[]>) => scale.fields.filter((f) => !f.when || f.when(v)).map((f) => f.label);
    expect(shown({ ...scale.start })).not.toContain('Worded the other way round');
    const all = { ...scale.start, vars: ['q1', 'q2', 'q3'], reverse: ['q3', 'q9'], into: 'content' };
    expect(shown(all)).toEqual(expect.arrayContaining(['Worded the other way round', 'Lowest answer possible']));
    // q9 is no longer one of the questions, so it is not sent
    expect(scale.body({ ...all, least: '2', hi: '5' })).toEqual({ vars: ['q1', 'q2', 'q3'], into: 'content', score: 'mean', reverse: ['q3'], least: 2, hi: 5 });
    // with nothing to turn round, the ends of the answers are neither asked for nor sent
    const plain = { ...all, reverse: ['q9'], hi: '5' };
    expect(shown(plain)).not.toContain('Highest answer possible');
    expect(scale.body(plain)).toEqual({ vars: ['q1', 'q2', 'q3'], into: 'content', score: 'mean' });
    expect(shown({ ...plain, score: 'percent' })).toContain('Highest answer possible');
  });

  it('says what is still needed', () => {
    const compute = change('Compute a variable');
    expect(compute.fields.map((f) => needs(f, {})).filter(Boolean)).toEqual(['Fill in Into.', 'Fill in Formula.']);
    const recode = change('Recode values');
    expect(recode.fields.map((f) => needs(f, recode.start!)).filter(Boolean)).toEqual(['Choose at least one variable for Variables.', 'Add at least one rule: an old value and its new value.']);
  });

  it('names every change once, and only engine changes', () => {
    const ops = new Set(['compute', 'recode', 'autorecode', 'bins', 'standardise', 'rank', 'count', 'scale', 'dummies', 'sort', 'select', 'weight', 'split', 'variable', 'delete_variables', 'reorder', 'cells', 'delete_cases', 'add_case', 'sets', 'aggregate', 'restructure', 'fill_periods', 'missing_codes', 'clean_cases', 'as_numbers', 'tidy_text', 'split_answers', 'one_choice', 'swap_dates', 'split_pair', 'one_date', 'clock_hours', 'first_part', 'study_effects', 'date_groups', 'time_between', 'age', 'count_table', 'base', 'measures', 'make_groups', 'group_answers', 'in_date']);
    expect(CHANGES.every((c) => ops.has(c.op))).toBe(true);
    expect(new Set(CHANGES.map((c) => c.title)).size).toBe(CHANGES.length);
  });
});

describe('Changing the file', () => {
  it('takes the last change back with Ctrl+Z outside a text box, one after another, and says what (#396)', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    let made = 0;
    vi.spyOn(engine, 'transform').mockImplementation(async (id) => ({ file: { ...(await engine.file(id)), changed_at: String(++made) }, say: `v${made} made.` }));
    const undo = vi.spyOn(engine, 'undo').mockImplementation(async (id) => ({ file: await engine.file(id), say: `Undone: v${made--} made.` }));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}z{/Control}');
    expect(await screen.findByText('There is nothing to undo.')).toBeTruthy();
    expect(undo).not.toHaveBeenCalled();

    const compute = async (into: string) => {
      await chooseChange(user, 'Variables', 'Compute a variable');
      const dialog = await screen.findByRole('dialog', { name: 'Compute a variable' });
      await user.type(within(dialog).getByRole('textbox', { name: /^Into/ }), into);
      await user.keyboard('{Control>}z{/Control}');
      expect(undo, 'in a text box the key is for the typing').not.toHaveBeenCalled();
      await user.type(within(dialog).getByRole('textbox', { name: /^Formula/ }), 'q1');
      await user.click(within(dialog).getByRole('button', { name: 'Compute' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    };
    await compute('one');
    await compute('two');
    // Both messages still offer Undo. The first press takes back the second change, and the next the first.
    (document.activeElement as HTMLElement | null)?.blur();
    await user.keyboard('{Control>}z{/Control}');
    expect(await screen.findByText('Undone: v2 made.')).toBeTruthy();
    await user.keyboard('{Control>}z{/Control}');
    expect(await screen.findByText('Undone: v1 made.')).toBeTruthy();
    expect(undo).toHaveBeenCalledTimes(2);
    expect(screen.queryByText(/Only the last change/)).toBeNull();
    await user.keyboard('{Control>}z{/Control}');
    await waitFor(() => expect(screen.getAllByText('There is nothing to undo.').length).toBeGreaterThan(0));
    expect(undo).toHaveBeenCalledTimes(2);
  });

  it('asks before Ctrl+Z takes back a change to the data from the Report, where it cannot be seen', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const id = (await engine.files())[0]!.id;
    const plain = engine.file.bind(engine);
    vi.spyOn(engine, 'file').mockImplementation(async (wanted) => ({ ...(await plain(wanted)), steps: [{ id: 's1', op: 'compute', say: 'pride made.', at: '2026-12-24T12:00:00Z' }] }));
    const undo = vi.spyOn(engine, 'undo').mockImplementation(async (wanted) => ({ file: { ...(await plain(wanted)), steps: [] }, say: 'Undone: pride made.' }));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await user.keyboard('{Control>}z{/Control}');
    await user.keyboard('{Control>}z{/Control}');
    expect(await screen.findAllByText('The last change was to the data. pride made.')).toHaveLength(1);
    expect(undo).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Undo it' }));
    expect(await screen.findByText('Undone: pride made.')).toBeTruthy();
    expect(undo).toHaveBeenCalledExactlyOnceWith(id, undefined);
  });

  it('computes a variable from the Change menu, lists the step, and undoes it', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    let current: DataFile | null = null;
    const transform = vi.spyOn(engine, 'transform').mockImplementation(async (id) => {
      current = { ...(await engine.file(id)), changed_at: new Date().toISOString() };
      return { file: current, say: 'total made.' };
    });
    const undo = vi.spyOn(engine, 'undo').mockImplementation(async (id) => ({ file: await engine.file(id), say: 'The last change was undone.' }));
    render(<App engine={engine} />);
    await screen.findByRole('grid');

    await chooseChange(user, 'Variables', 'Compute a variable');
    const dialog = await screen.findByRole('dialog', { name: 'Compute a variable' });
    await user.click(within(dialog).getByRole('button', { name: 'Compute' }));
    // Each field that lacks something says so under it, and the first of them has the focus.
    expect(within(dialog).getAllByRole('alert').map((a) => a.textContent)).toContain('Fill in Formula.');
    expect(document.activeElement).toBe(within(dialog).getAllByRole('textbox')[0]);
    expect(transform).not.toHaveBeenCalled();

    await user.type(within(dialog).getByRole('textbox', { name: /^Into/ }), 'total');
    await user.type(within(dialog).getByRole('textbox', { name: /^Formula/ }), 'q1 + q2');
    await user.click(within(dialog).getByRole('button', { name: 'Compute' }));
    expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'compute', target: 'total', expr: 'q1 + q2' });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());

    await user.click(screen.getByRole('tab', { name: 'Steps (1)' }));
    const list = screen.getByRole('list', { name: /Changes to/ });
    expect(within(list).getByText('total made.')).toBeTruthy();
    await user.click(within(list).getByRole('button', { name: 'Undo' }));
    expect(undo).toHaveBeenCalledWith(expect.any(String), undefined);
    expect(await screen.findByText('No changes yet')).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Steps' })).toBeTruthy();
  });

  it('marks the steps a connected assistant made', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const file = engine.file.bind(engine);
    vi.spyOn(engine, 'file').mockImplementation(async (id) => ({
      ...(await file(id)),
      steps: [
        { id: 's1', op: 'compute', say: 'total made.', at: '2026-12-21T02:00:00Z' },
        { id: 's2', op: 'recode', say: 'q1 recoded into q1r.', at: '2026-12-21T02:05:00Z', by: 'assistant' },
      ],
    }));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('tab', { name: 'Steps (2)' }));
    const items = within(screen.getByRole('list', { name: /Changes to/ })).getAllByRole('listitem');
    expect(items[0]!.textContent).not.toContain('by your assistant');
    expect(items[1]!.textContent).toContain('by your assistant');
  });

  it('opens the new file a summary by group makes, leaving this one unchanged', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const made = await engine.paste('region\tincome_mean\nNorth\t30000\nSouth\t25000\n', 'Sample survey (aggregated)');
    vi.spyOn(engine, 'transform').mockImplementation(async (id) => ({ file: await engine.file(id), say: 'A new file with 2 rows was made.', new_file: { id: made.id, name: made.name } }));
    render(<App engine={engine} />);
    await screen.findByRole('heading', { name: 'Sample survey', level: 1 });
    await chooseChange(user, 'Combine and reshape files', 'Summarise by group into a new file');
    const dialog = await screen.findByRole('dialog', { name: 'Summarise by group into a new file' });
    await user.click(within(dialog).getByRole('button', { name: 'Add a variable to One row for each' }));
    await user.keyboard('region{Enter}');
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Variable for summary 1' }), 'income');
    await user.click(within(dialog).getByRole('button', { name: 'Make the file' }));
    expect(await screen.findByRole('heading', { name: 'Sample survey (aggregated)', level: 1 })).toBeTruthy();
    expect(screen.getByText(/A new file with 2 rows was made. It is open as Sample survey \(aggregated\)./)).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Steps' })).toBeTruthy();
  });

  it('weights with a sampling design and sets the base, and the file bar says so', async () => {
    const user = userEvent.setup();
    render(<App engine={recordedEngine(recording as unknown as Recording)} />);
    await screen.findByRole('grid');
    await chooseChange(user, 'Weights and filters', 'Weight cases');
    let dialog = await screen.findByRole('dialog', { name: 'Weight cases' });
    await user.click(within(dialog).getByRole('button', { name: 'Add a variable to Weight' }));
    await user.keyboard('wt{Enter}');
    await user.click(within(dialog).getByRole('button', { name: 'Add a variable to Strata' }));
    await user.keyboard('region{Enter}');
    await user.click(within(dialog).getByRole('button', { name: 'Weight' }));
    expect(await screen.findByText('Weight wt (strata region)')).toBeTruthy();
    // The menu item that opened the dialog is gone, so focus goes back to the Change button.
    await waitFor(() => expect(document.activeElement?.textContent).toMatch(/^Change/));

    // Opened again, it starts from what is set: clusters are added without choosing the weight again.
    await chooseChange(user, 'Weights and filters', 'Weight cases');
    dialog = await screen.findByRole('dialog', { name: 'Weight cases' });
    await user.click(within(dialog).getByRole('button', { name: 'Add a variable to Clusters' }));
    await user.keyboard('clinic{Enter}');
    await user.click(within(dialog).getByRole('button', { name: 'Weight' }));
    expect(await screen.findByText('Weight wt (strata region, clusters clinic)')).toBeTruthy();

    await chooseChange(user, 'Weights and filters', 'Base for percentages');
    dialog = await screen.findByRole('dialog', { name: 'Base for percentages' });
    await user.click(within(dialog).getByRole('radio', { name: /Everyone asked/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Set' }));
    expect(await screen.findByText('Percentages of everyone asked')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Turn off weighting' }));
    await waitFor(() => expect(screen.queryByText(/^Weight wt/)).toBeNull());
    await user.click(screen.getByRole('button', { name: 'Base percentages on the cases with an answer' }));
    await waitFor(() => expect(screen.queryByText('Percentages of everyone asked')).toBeNull());
  });

  it('goes back to before any step where the engine keeps the history', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const base = await engine.file((await engine.files())[0]!.id);
    const steps = [
      { id: 's1', op: 'compute', say: 'total made.', at: '2026-12-20T10:00:00Z' },
      { id: 's2', op: 'sort', say: 'Cases sorted.', at: '2026-12-20T10:05:00Z' },
      { id: 's3', op: 'split', say: 'Output is split by region.', at: '2026-12-20T10:06:00Z' },
    ];
    vi.spyOn(engine, 'file').mockResolvedValue({ ...base, steps });
    const undo = vi.spyOn(engine, 'undo').mockResolvedValue({ file: { ...base, steps: steps.slice(0, 1) }, say: 'Back to before Cases sorted.' });
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('tab', { name: 'Steps (3)' }));
    const list = screen.getByRole('list', { name: /Changes to/ });
    expect(within(list).getAllByRole('listitem')).toHaveLength(3);
    await user.click(within(list).getByRole('button', { name: 'Go back to before this, undoing 2 changes' }));
    expect(undo).toHaveBeenCalledWith(base.id, 's2');
    await waitFor(() => expect(within(screen.getByRole('list', { name: /Changes to/ })).getAllByRole('listitem')).toHaveLength(1));
  });
});
