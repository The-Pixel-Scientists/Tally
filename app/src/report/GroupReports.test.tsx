// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One file for each group: which groups it offers, what it asks the engine
// for, and what it says at the end.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { groupFileNames } from './GroupReports.tsx';

vi.mock('./exportImages.ts', async (original) => ({ ...(await original<typeof import('./exportImages.ts')>()), chartImages: vi.fn(async () => ({})) }));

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

const GROUPS = [
  { at: '1', label: 'North', n: 173 },
  { at: '2', label: 'South', n: 152 },
  { at: '3', label: 'East', n: 12 },
];

/** The dialog, open on the sample's Report, with an engine that answers for three groups. */
async function opened() {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  const results = await engine.output(recording.file.id);
  vi.spyOn(engine, 'groups').mockResolvedValue({ title: 'Region', groups: GROUPS });
  const ran = vi.spyOn(engine, 'groupOutput').mockImplementation(async (_, __, at) => ({
    made: at === '3' ? null : `made-${at}`,
    title: `Region: ${at}`,
    results: at === '3' ? [] : results.slice(0, 1),
    alike: [{ title: 'Frequencies', var: 'Region' }],
    skipped: at === '1' ? [] : [{ id: 'r2', title: 'One-way ANOVA', reason: 'There is one group.' }],
  }));
  const made = vi.spyOn(engine, 'exportOutput').mockResolvedValue(new Blob(['docx']));
  const saved = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved(this.download);
  });
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.keyboard('{Control>}3{/Control}');
  await user.click(await screen.findByRole('button', { name: /^Download/ }));
  await user.click(await screen.findByRole('menuitem', { name: /^One file for each group/ }));
  const dialog = await screen.findByRole('dialog', { name: 'One file for each group' });
  return { user, dialog, ran, made, saved };
}

describe('One file for each group', () => {
  it('ticks only the groups large enough to report on, in one press', async () => {
    GROUPS.push({ at: '4', label: 'West', n: 3 });
    try {
      const { user, dialog } = await opened();
      await user.selectOptions(within(dialog).getByRole('combobox', { name: 'A file for each group of' }), 'region');
      await user.click(await within(dialog).findByRole('button', { name: 'Those with 10 cases or more' }));
      expect(within(dialog).getAllByRole('checkbox').map((box) => (box as HTMLInputElement).checked)).toEqual([true, true, true, false]);
      expect(within(dialog).getByRole('button', { name: 'Make 3 files' })).toBeTruthy();
    } finally {
      GROUPS.pop();
    }
  });

  it('makes a file for each group ticked, zips them in a browser, and says what was left out', async () => {
    const { user, dialog, ran, made, saved } = await opened();
    const make = within(dialog).getByRole('button', { name: 'Make the files' });
    // Pressed too soon, it says what it is waiting for rather than nothing at all.
    await user.click(make);
    expect(within(dialog).getByRole('alert').textContent).toBe('Choose a variable first.');
    // Only variables with groups are offered: a measure would make a file for every value.
    const offered = [...within(dialog).getByRole('combobox', { name: 'A file for each group of' }).querySelectorAll('option')].map((o) => o.value);
    const scale = recording.file.variables.filter((v) => v.measure === 'scale').map((v) => v.name);
    expect(scale.length).toBeGreaterThan(0);
    expect(offered.filter((name) => scale.includes(name))).toEqual([]);

    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'A file for each group of' }), offered.at(-1)!);
    expect(await within(dialog).findByRole('checkbox', { name: 'East 12 cases' })).toHaveProperty('checked', true);
    expect(within(dialog).getByText(/fewer than 30 cases/)).toBeTruthy();
    await user.click(within(dialog).getByRole('button', { name: 'Make 3 files' }));

    const done = await screen.findByRole('dialog', { name: 'Made 2 files.' });
    expect(within(done).getByText('In “Sample survey by Region.zip”.')).toBeTruthy();
    expect(ran.mock.calls.map((c) => c[2])).toEqual(['1', '2', '3']);
    expect(made.mock.calls.map((c) => [c[1].format, c[1].made])).toEqual([['docx', 'made-1'], ['docx', 'made-2']]);
    expect(saved).toHaveBeenCalledWith('Sample survey by Region.zip');
    expect(within(done).getByText('Frequencies had nothing to compare for North, South: everyone there has the same answer to Region, or none.')).toBeTruthy();
    expect(within(done).getByText('Left out for South, East. One-way ANOVA: There is one group.')).toBeTruthy();
    await user.click(within(done).getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(document.activeElement?.textContent).toMatch(/^Download/));
  });

  it('stops where a file cannot be made, keeps the ones before it, and leaves out a group not ticked', async () => {
    const { user, dialog, ran, made } = await opened();
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'A file for each group of' }), 'gender');
    await user.click(await within(dialog).findByRole('checkbox', { name: /^North/ }));
    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Make them as' }), 'Web pages');
    made.mockRejectedValue(new Error('The disk is full.'));
    await user.click(within(dialog).getByRole('button', { name: 'Make 2 files' }));
    const done = await screen.findByRole('dialog', { name: 'No files were made.' });
    expect(ran.mock.calls.map((c) => c[2])).toEqual(['2']);
    expect(made.mock.calls[0]![1].format).toBe('html');
    expect(within(done).getByText('It stopped at South: The disk is full.')).toBeTruthy();
  });

  it('says which results already compare the groups, and still lets the files be made', async () => {
    const { user, dialog } = await opened();
    const by = within(dialog).getByRole('combobox', { name: 'A file for each group of' });
    await user.selectOptions(by, 'gender');
    const caution = await within(dialog).findByText(/^Everyone in a group has the same answer to/);
    expect(within(caution.parentElement!).getAllByRole('listitem').map((li) => li.textContent)).toContain('Crosstabs: worry, gender');
    expect(within(dialog).getByRole('button', { name: 'Make 3 files' }).getAttribute('aria-disabled')).toBeNull();
    await user.selectOptions(by, 'transport');
    await within(dialog).findByRole('checkbox', { name: /^North/ });
    expect(within(dialog).queryByText(/^Everyone in a group/)).toBeNull();
  });

  it('gives every file a name of its own', () => {
    const group = (label: string) => ({ at: label, label, n: 40 });
    expect(groupFileNames('Survey', [group('North/East'), group('north_east'), group('Côte d’Ivoire'), group('?')], 'docx')).toEqual(['Survey, North_East.docx', 'Survey, north_east (2).docx', 'Survey, Côte dIvoire.docx', 'Survey, _.docx']);
  });
});
