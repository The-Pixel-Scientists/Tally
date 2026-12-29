// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Arranging the Report (#20): headings and notes of the person's own, a note
// under a result, moving items, and running another file's Report again.

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { isResult } from '../engine/types.ts';
import type { OutputItem } from '../engine/types.ts';
import { chooseUnder } from '../ui/menu.testing.ts';

const FILE = 'SampleSurveyFile000001';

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
// The note editor loads on first use. Load it here, so that the time it takes
// to load on a slow machine is not spent inside one test's wait (#237).
beforeAll(() => import('./RichEditor.tsx'), 30_000);
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tally.mode', 'expert');
});

const names = (items: OutputItem[]) => items.map((r) => (isResult(r) ? r.title : `${r.kind}: ${r.text}`));

async function openReport(before?: (engine: ReturnType<typeof recordedEngine>) => Promise<void>) {
  const user = userEvent.setup();
  const engine = recordedEngine(recording as unknown as Recording);
  await before?.(engine);
  render(<App engine={engine} />);
  await screen.findByRole('grid');
  await user.keyboard('{Control>}3{/Control}');
  await screen.findByRole('heading', { name: 'Frequencies' });
  return { user, engine };
}

describe('The Report', () => {
  it('adds a heading after the result being read, and keeps it in the engine', async () => {
    const { user, engine } = await openReport();
    await user.click(screen.getByRole('button', { name: 'Heading' }));
    await user.type(screen.getByLabelText('New heading'), 'Who worries{Enter}');
    expect(await screen.findByRole('heading', { name: 'Who worries' })).toBeTruthy();
    const kept = names(await engine.output(FILE));
    expect(kept).toContain('heading: Who worries');
    expect(kept).toHaveLength(7);
    // The outline lists it over the results.
    expect(within(screen.getByRole('navigation', { name: 'Results' })).getByRole('link', { name: 'Who worries' })).toBeTruthy();
    // Each result says what it was run on, so two of one kind tell apart (#282).
    const links = within(screen.getByRole('navigation', { name: 'Results' })).getAllByRole('link').map((a) => a.textContent ?? '');
    expect(links.find((t) => t.includes('Crosstabs'))).toMatch(/Crosstabs.+,/);
  });

  it('draws all of a long Report, and goes from its outline to a part not drawn yet', async () => {
    const { user } = await openReport(async (engine) => {
      for (let i = 1; i <= 30; i++) await engine.addToOutput(FILE, { kind: 'heading', text: `Part ${i}` });
    });
    const outline = screen.getByRole('navigation', { name: 'Results' });
    fireEvent.click(within(outline).getByRole('link', { name: 'Part 30' }));
    expect(document.activeElement).toBe(screen.getByRole('region', { name: 'Part 30' }));
    expect(screen.getAllByRole('region', { name: /^Part / })).toHaveLength(30);
    await user.keyboard('{Alt>}{ArrowUp}{/Alt}');
    await waitFor(() => expect(within(outline).getAllByRole('link').map((a) => a.textContent).slice(-2)).toEqual(['Part 30', 'Part 29']));
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('region', { name: 'Part 30' })));
  });

  it('offers what an answer calls for next, under the answer', async () => {
    let id = '';
    const { user, engine } = await openReport(async (engine) => {
      const items = await engine.output(FILE);
      const first = items.find(isResult)!;
      id = first.id;
      const numbers = recording.file.variables.filter((v) => v.type === 'number').slice(0, 2).map((v) => v.name);
      first.next = [
        { label: 'Reverse it and look again', options: { reverse: 'q2' } },
        { label: 'Make the score', change: 'scale', values: { vars: numbers, reverse: [] } },
        { label: 'Leave them out', apply: { op: 'select', mode: 'filter', expr: 'Careless = 0' } },
      ];
      vi.spyOn(engine, 'output').mockResolvedValue(items);
    });
    const items = await engine.output(FILE);
    const again = vi.spyOn(engine, 'runAgain').mockResolvedValue({ results: items, skipped: [], ran: 1 });
    const change = vi.spyOn(engine, 'transform').mockImplementation(async (of) => ({ file: await engine.file(of), say: 'Done.' }));
    const card = document.getElementById(`result-${id}`)!;
    const steps = within(card).getByRole('group', { name: 'What to do next' });
    await user.click(within(steps).getByRole('button', { name: 'Reverse it and look again' }));
    expect(again).toHaveBeenLastCalledWith(FILE, [id], 0);
    await waitFor(() => expect(document.activeElement).toBe(card));
    await user.click(within(steps).getByRole('button', { name: 'Leave them out' }));
    expect(change).toHaveBeenLastCalledWith(FILE, { op: 'select', mode: 'filter', expr: 'Careless = 0' });

    await user.click(within(steps).getByRole('button', { name: 'Make the score' }));
    const dialog = await screen.findByRole('dialog', { name: 'Make a scale' });
    await user.type(within(dialog).getByRole('textbox', { name: /^New variable/ }), 'mood');
    await user.click(within(dialog).getByRole('button', { name: 'Make the scale' }));
    await waitFor(() => expect(change).toHaveBeenLastCalledWith(FILE, expect.objectContaining({ op: 'scale', into: 'mood', score: 'mean' })));
  });

  it('gives back what was being written when Escape closed it', async () => {
    const { user } = await openReport();
    await user.click(screen.getByRole('button', { name: 'Heading' }));
    await user.type(await screen.findByRole('textbox', { name: 'New heading' }), 'What we found');
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('textbox', { name: 'New heading' })).toBeNull();
    expect(screen.getByText('What you wrote was not kept.')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Put it back' }));
    const again = await screen.findByRole<HTMLInputElement>('textbox', { name: 'New heading' });
    expect(again.value).toBe('What we found');
    await waitFor(() => expect(document.activeElement).toBe(again));
    // Nothing written is nothing to lose, and nothing is said.
    await user.clear(again);
    await user.keyboard('{Escape}');
    expect(screen.queryByText('What you wrote was not kept.')).toBeNull();
  });

  it('says which results are out of date, and runs them again in their places (#399)', async () => {
    const SINCE = 'The file has changed since this was run: the filter is now age > 30.';
    let old: Record<string, string> = {};
    const { user, engine } = await openReport(async (engine) => {
      const [first, second] = (await engine.output(FILE)).filter(isResult);
      old = { [first!.id]: SINCE, [second!.id]: SINCE };
      vi.spyOn(engine, 'changedSince').mockImplementation(async () => old);
    });
    const kept = (await engine.output(FILE)).filter(isResult);
    const again = vi.spyOn(engine, 'runAgain').mockImplementation(async (_id, ids) => {
      old = ids === 'undo' ? { [kept[0]!.id]: SINCE } : Object.fromEntries(Object.entries(old).filter(([id]) => !ids.includes(id)));
      return { results: await engine.output(FILE), skipped: ids === 'undo' || ids.length === 1 ? [] : [{ id: 'x', title: 'Means', reason: 'There is no gender.' }], ran: 1 };
    });
    expect(await screen.findByText('2 results are out of date, because the file has changed since they were run.')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Download' }));
    expect(await screen.findByText(/^2 results here are out of date\./)).toBeTruthy();
    await user.keyboard('{Escape}');

    const card = document.getElementById(`result-${kept[0]!.id}`)!;
    expect(within(card).getByText(SINCE)).toBeTruthy();
    await user.click(within(card).getByRole('button', { name: `Run again: ${kept[0]!.title}` }));
    expect(again).toHaveBeenLastCalledWith(FILE, [kept[0]!.id]);
    await waitFor(() => expect(within(card).queryByText(SINCE)).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(card));
    expect(screen.getByText('Ran 1 analysis again.')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Undo' }));
    expect(await within(card).findByText(SINCE)).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Run all again' }));
    expect(again).toHaveBeenLastCalledWith(FILE, [kept[0]!.id]);
    await waitFor(() => expect(screen.queryByText(/out of date/)).toBeNull());
  });

  it('adds a template\'s headings and guiding notes at the end, in order (#103)', async () => {
    const { user, engine } = await openReport();
    await chooseUnder(user, 'Layout', /^Template/, /^Methods note/);
    expect(await screen.findByText(/Added the methods note headings at the end/)).toBeTruthy();
    const kept = names(await engine.output(FILE));
    expect(kept.slice(-8)).toEqual([
      'heading: Data',
      expect.stringMatching(/^note: \*Where the data came from/),
      'heading: Measures',
      expect.stringMatching(/^note: \*Each variable used/),
      'heading: Analysis',
      expect.stringMatching(/^note: \*Each test/),
      'heading: Limitations',
      expect.stringMatching(/^note: \*What the data/),
    ]);
    expect(screen.getByRole('heading', { name: 'Limitations' })).toBeTruthy();
  });

  it('writes, edits and takes away a note under a result', async () => {
    const { user, engine } = await openReport();
    await user.click(screen.getByRole('button', { name: 'Add a note on Crosstabs' }));
    await user.type(await screen.findByRole('textbox', { name: 'Note on Crosstabs' }), 'Men worry less.');
    await user.click(screen.getByRole('button', { name: 'Add the note' }));
    const note = await screen.findByRole('complementary', { name: 'Your note on Crosstabs' });
    expect(note.textContent).toContain('Men worry less.');
    expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).toMatchObject({ note: 'Men worry less.' });

    await user.click(screen.getByRole('button', { name: 'Edit the note on Crosstabs' }));
    const field = await screen.findByRole('textbox', { name: 'Note on Crosstabs' });
    await user.clear(field);
    await user.type(field, 'Men worry a little less.{Control>}{Enter}{/Control}');
    await waitFor(() => expect(screen.getByRole('complementary', { name: 'Your note on Crosstabs' }).textContent).toContain('a little less'));

    await user.click(screen.getByRole('button', { name: 'Remove the note on Crosstabs' }));
    await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Your note on Crosstabs' })).toBeNull());
    expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).not.toHaveProperty('note');
  });

  it("shows a note's bold words, lists and links, and keeps its Markdown through an edit (#93)", async () => {
    const text = 'Men worry **less**.\n\n- North\n- [South](https://example.org)';
    let id = '';
    const { user, engine } = await openReport(async (e) => {
      id = (await e.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')!.id;
      await e.editOutputItem(FILE, id, { note: text });
    });
    const note = await screen.findByRole('complementary', { name: 'Your note on Crosstabs' });
    expect(within(note).getByText('less').tagName).toBe('STRONG');
    expect(within(note).getAllByRole('listitem')).toHaveLength(2);
    expect(within(note).getByRole('link', { name: 'South' }).getAttribute('href')).toBe('https://example.org');

    await user.click(screen.getByRole('button', { name: 'Edit the note on Crosstabs' }));
    expect(await screen.findByRole('toolbar', { name: 'Formatting' })).toBeTruthy();
    // The editor loads on first use; Ctrl+Enter goes to it once it has the caret.
    await user.click(await screen.findByRole('textbox', { name: 'Note on Crosstabs' }));
    await user.keyboard('{Control>}{Enter}{/Control}');
    await waitFor(() => expect(screen.queryByRole('toolbar', { name: 'Formatting' })).toBeNull());
    expect((await engine.output(FILE)).find((r) => r.id === id)).toMatchObject({ note: text });
  });

  it('quotes a figure from a result in a note, keeping its place and showing its value (#94)', async () => {
    const { user, engine } = await openReport();
    await user.click(screen.getByRole('button', { name: 'Add a note on Crosstabs' }));
    await user.click(await screen.findByRole('button', { name: 'Quote a figure' }));
    const picker = screen.getByRole('group', { name: 'Quote a figure' });
    // The note's own result comes first.
    expect((within(picker).getByRole('combobox', { name: 'Result' }) as HTMLSelectElement).selectedOptions[0]!.textContent).toMatch(/Crosstabs$/);
    const shown = within(picker).getByText(/^Figure:/).querySelector('span')!.textContent!;
    await user.click(within(picker).getByRole('button', { name: 'Put the figure in' }));
    await user.click(screen.getByRole('button', { name: 'Add the note' }));
    const note = await screen.findByRole('complementary', { name: 'Your note on Crosstabs' });
    expect(note.textContent).toContain(shown);
    const kept = (await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')!;
    expect(isResult(kept) && kept.note).toMatch(new RegExp(`^\\{\\{figure:${kept.id}/\\d+/0/[^}]+\\}\\}$`));
  });

  it('leaves a result out of downloads and puts it back, keeping it in the Report (#93)', async () => {
    const { user, engine } = await openReport();
    const leave = screen.getByRole('button', { name: 'Leave out of downloads: Crosstabs' });
    expect(leave.getAttribute('aria-pressed')).toBe('false');
    await user.click(leave);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Leave out of downloads: Crosstabs' }).getAttribute('aria-pressed')).toBe('true'));
    expect(screen.getByText(/1 left out of downloads/)).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Crosstabs' })).toBeTruthy();
    expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).toMatchObject({ left_out: true });
    await user.click(screen.getByRole('button', { name: 'Leave out of downloads: Crosstabs' }));
    await waitFor(() => expect(screen.queryByText(/left out of downloads/)).toBeNull());
    expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).not.toHaveProperty('left_out');
  });

  it('moves a heading with everything under it (#93)', async () => {
    const { user, engine } = await openReport(async (e) => {
      const items = await e.output(FILE);
      await e.addToOutput(FILE, { kind: 'heading', text: 'Second part', after: items[2]!.id });
    });
    const before = (await engine.output(FILE)).map((r) => r.id);
    const at = before.findIndex((_, i) => i === 3);
    await user.click(screen.getByRole('button', { name: 'Move the section “Second part” up' }));
    await waitFor(async () => {
      const now = (await engine.output(FILE)).map((r) => r.id);
      expect(now).toEqual([...before.slice(at), ...before.slice(0, at)]);
    });
    expect(screen.getByRole('button', { name: 'Move the section “Second part” up' }).hasAttribute('disabled')).toBe(true);
  });

  it('moves a result with its buttons and with Alt+Up, in the page and in the engine', async () => {
    const { user, engine } = await openReport();
    expect(screen.getByRole('button', { name: 'Move Frequencies up' }).hasAttribute('disabled')).toBe(true);
    await user.click(screen.getByRole('button', { name: 'Move Frequencies down' }));
    await waitFor(async () => expect(names(await engine.output(FILE)).slice(0, 2)).toEqual(['Independent-samples t-test', 'Frequencies']));
    const articles = () => screen.getAllByRole('article').map((a) => a.getAttribute('aria-labelledby'));
    expect(articles()[1]).toBe(screen.getByRole('heading', { name: 'Frequencies' }).id);

    const explore = screen.getByRole('heading', { name: 'Explore' }).closest('article')!;
    explore.focus();
    await user.keyboard('{Alt>}{ArrowUp}{/Alt}');
    await waitFor(async () => expect(names(await engine.output(FILE)).slice(2, 4)).toEqual(['Explore', 'Crosstabs']));
  });

  it('moves an item once for every Alt+Up, however fast they come', async () => {
    const { engine } = await openReport();
    // The engine takes the moves in the opposite order, as a busy one may.
    const reorder = engine.reorderOutput.bind(engine);
    const held: (() => void)[] = [];
    let settled = 0;
    vi.spyOn(engine, 'reorderOutput').mockImplementation(async (...args) => {
      await new Promise<void>((go) => held.push(go));
      return reorder(...args).finally(() => settled++);
    });
    const before = names(await engine.output(FILE));
    const last = screen.getByRole('heading', { name: before.at(-1) }).closest('article')!;
    last.focus();
    for (let i = 0; i < 3; i++) fireEvent.keyDown(last, { key: 'ArrowUp', altKey: true });
    const moved = [...before];
    moved.splice(before.length - 4, 0, ...moved.splice(-1, 1));
    await waitFor(() => expect(held.length).toBeGreaterThan(0));
    // Let each move through, newest first, until all three have been heard.
    while (settled < 3) {
      held.splice(-1, 1).forEach((go) => go());
      await new Promise((tick) => setTimeout(tick, 10));
    }
    expect(names(await engine.output(FILE))).toEqual(moved);
    await waitFor(() => expect(screen.getAllByRole('article').map((a) => a.querySelector('h2,h3')?.textContent)).toEqual(moved));
  });

  it('lets a heading be retyped and removed, with Undo', async () => {
    const { user, engine } = await openReport();
    await user.click(screen.getByRole('button', { name: 'Heading' }));
    await user.type(screen.getByLabelText('New heading'), 'Worry{Enter}');
    await user.click(await screen.findByRole('button', { name: 'Edit the heading “Worry”' }));
    const field = screen.getByLabelText('Heading');
    await user.clear(field);
    await user.type(field, 'Worry about crime{Enter}');
    expect(await screen.findByRole('heading', { name: 'Worry about crime' })).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Remove the heading “Worry about crime”' }));
    expect(screen.queryByRole('heading', { name: 'Worry about crime' })).toBeNull();
    await user.click(await screen.findByRole('button', { name: 'Undo' }));
    expect(await screen.findByRole('heading', { name: 'Worry about crime' })).toBeTruthy();
    expect(names(await engine.output(FILE))).toContain('heading: Worry about crime');
  });

  it("runs another file's Report on this one and says what it could not run", async () => {
    // A second file to run the sample's analyses on, and a note of the person's own in the sample's Report.
    let other = '';
    const { user, engine } = await openReport(async (e) => {
      other = (await e.paste('a,b\n1,2\n3,4', 'Wave two')).id;
      await e.addToOutput(FILE, { kind: 'note', text: 'From the sample.' });
    });
    const replay = vi.spyOn(engine, 'replayOutput');
    await user.click(within(screen.getByRole('region', { name: 'Files' })).getByRole('button', { name: /^Wave two/ }));
    await user.keyboard('{Control>}3{/Control}');
    expect(await screen.findByRole('heading', { name: 'No results yet' })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: /^Repeat from/ }));
    await user.click(await screen.findByRole('menuitem', { name: /^Sample survey/ }));
    await waitFor(() => expect(replay).toHaveBeenCalledWith(other, FILE));
    // The recorded engine runs analyses on its sample only, so nothing ran and nothing was kept.
    expect(await screen.findByText(/None of Sample survey's analyses could run on Wave two/)).toBeTruthy();
    expect(await engine.output(other)).toEqual([]);
  });
});
