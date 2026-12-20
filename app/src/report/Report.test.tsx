// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Arranging the Report (#20): headings and notes of the person's own, a note
// under a result, moving items, and running another file's Report again.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { App } from '../app/App.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { isResult } from '../engine/types.ts';
import type { OutputItem } from '../engine/types.ts';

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
  });

  it('writes, edits and takes away a note under a result', async () => {
    const { user, engine } = await openReport();
    await user.click(screen.getByRole('button', { name: 'Add a note on Crosstabs' }));
    await user.type(screen.getByLabelText('Note on Crosstabs'), 'Men worry less.');
    await user.click(screen.getByRole('button', { name: 'Add the note' }));
    const note = await screen.findByRole('complementary', { name: 'Your note on Crosstabs' });
    expect(note.textContent).toContain('Men worry less.');
    expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).toMatchObject({ note: 'Men worry less.' });

    await user.click(screen.getByRole('button', { name: 'Edit the note on Crosstabs' }));
    const field = screen.getByLabelText('Note on Crosstabs');
    await user.clear(field);
    await user.type(field, 'Men worry a little less.{Control>}{Enter}{/Control}');
    await waitFor(() => expect(screen.getByRole('complementary', { name: 'Your note on Crosstabs' }).textContent).toContain('a little less'));

    await user.click(screen.getByRole('button', { name: 'Remove the note on Crosstabs' }));
    await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Your note on Crosstabs' })).toBeNull());
    expect((await engine.output(FILE)).find((r) => isResult(r) && r.title === 'Crosstabs')).not.toHaveProperty('note');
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
