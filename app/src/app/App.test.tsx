// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The window as a person meets it, on the recorded answers.

import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { EngineError } from '../engine/client.ts';
import type { Engine, EngineState } from '../engine/client.ts';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { isResult } from '../engine/types.ts';
import { App } from './App.tsx';
import { reloadHints } from './hints.ts';
import { reloadReading } from './reading.ts';
import { reloadPresets } from '../analyse/presets.ts';

beforeAll(() => {
  // jsdom has neither; the grid and charts only need them to exist.
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia ??= vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
  Element.prototype.scrollIntoView ??= () => {};
  Element.prototype.scrollTo ??= () => {};
});

// Most tests start as someone who has already chosen Expert on first open.
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tally.mode', 'expert');
  reloadHints();
  reloadReading();
  reloadPresets();
});

const start = () => render(<App engine={recordedEngine(recording as unknown as Recording)} />);

describe('Tally', () => {
  it('opens the sample file in the Data workspace', async () => {
    start();
    expect(await screen.findByRole('heading', { name: 'Sample survey', level: 1 })).toBeTruthy();
    expect(screen.getByRole('grid', { name: 'Cases in Sample survey' })).toBeTruthy();
    expect(screen.getByText('Recorded answers')).toBeTruthy();
  });

  it('keeps the typing in the command palette when a dialog on its way out puts the keyboard elsewhere', async () => {
    const user = userEvent.setup();
    start();
    const change = await screen.findByRole('button', { name: 'Change' });
    await user.keyboard('{Control>}k{/Control}');
    const search = await screen.findByRole('combobox');
    expect(document.activeElement).toBe(search);
    act(() => change.focus());
    expect(document.activeElement).toBe(search);
  });

  it('finds an analysis from the command palette and draws its dialog', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>}k{/Control}');
    const palette = await screen.findByRole('dialog', { name: 'Find anything' });
    await user.keyboard('crosstabs');
    await user.keyboard('{Enter}');
    expect(await screen.findByRole('heading', { name: /differ between groups/ })).toBeTruthy();
    expect(palette.isConnected).toBe(false);
    // Opened again, it starts empty rather than adding to the last search.
    await user.keyboard('{Control>}k{/Control}');
    expect(((await screen.findByRole('combobox', { name: /Find a workspace/ })) as HTMLInputElement).value).toBe('');
    await user.keyboard('{Escape}');
    expect(screen.getByRole('group', { name: /Rows/ })).toBeTruthy();
    expect(screen.getByText('Add a variable to Rows.')).toBeTruthy();
  });

  it('finds an analysis by what else it is called, and opens a change to the data by its name (#416)', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>}k{/Control}');
    await screen.findByRole('dialog', { name: 'Find anything' });
    await user.keyboard('nps');
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual([expect.stringMatching(/^Net score/)]);
    await user.clear(screen.getByRole('combobox', { name: /Find a workspace/ }));
    await user.keyboard('weight cases{Enter}');
    expect(await screen.findByRole('dialog', { name: 'Weight cases' })).toBeTruthy();
    await user.keyboard('{Escape}');
    await user.keyboard('{Control>}2{/Control}{Control>}k{/Control}');
    await user.keyboard('spss syntax{Enter}');
    expect(await screen.findByRole('dialog', { name: 'Use SPSS syntax' })).toBeTruthy();
  });

  it('runs a recorded analysis and shows it in the Report', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}');
    await user.click(screen.getByRole('button', { name: 'Run Frequencies' }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(7));
    const last = screen.getAllByRole('article').at(-1)!;
    expect(within(last).getByText(/most common answer for Region/)).toBeTruthy();
    expect(within(last).getByRole('table', { name: 'Region' })).toBeTruthy();
    // The chart's words and figures sit behind a disclosure under it.
    await user.click(within(last).getByText('Description and data'));
    expect(within(last).getByText(/^Bar chart of /)).toBeTruthy();
    expect(within(last).getByRole('region', { name: /^Data for / })).toBeTruthy();
  });

  it('keeps an analysis set up as it was left, and a result opens its set-up again (#276)', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    const open = (name: RegExp) => user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name }));
    await open(/^Frequencies/);
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}');
    await user.click(screen.getByRole('button', { name: 'Run Frequencies' }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(7));

    // Off to the data, to another analysis, and back: region is still chosen.
    await user.click(screen.getByRole('button', { name: /^Data/ }));
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await open(/^Descriptives/);
    await open(/^Frequencies/);
    expect(await screen.findByRole('button', { name: 'Remove region' })).toBeTruthy();

    // Reset forgets it, for good.
    await user.click(screen.getByRole('button', { name: 'Reset' }));
    await open(/^Descriptives/);
    await open(/^Frequencies/);
    expect(screen.queryByRole('button', { name: 'Remove region' })).toBeNull();

    // The result itself still knows how it was made.
    await user.click(screen.getByRole('button', { name: /^Report/ }));
    const last = (await screen.findAllByRole('article')).at(-1)!;
    await user.click(within(last).getByRole('button', { name: /^Change and run again/ }));
    expect(await screen.findByRole('button', { name: 'Remove region' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Run Frequencies' })).toBeTruthy();
  });

  it('sets up a result again without a variable that has been renamed or deleted since', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const kept = await engine.output('SampleSurveyFile000001');
    const result = kept.filter(isResult).find((r) => r.procedure === 'frequencies')!;
    result.spec.slots = { vars: ['region', 'gone'] };
    vi.spyOn(engine, 'output').mockResolvedValue([result]);
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Report/ }));
    await user.click(await screen.findByRole('button', { name: /^Change and run again/ }));
    expect(await screen.findByRole('button', { name: 'Remove region' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Remove gone' })).toBeNull();
  });

  it('puts focus back where it was when Find anything closes without a choice (#278)', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    const analyse = screen.getByRole('button', { name: /^Analyse/ });
    analyse.focus();
    await user.keyboard('{Control>}k{/Control}');
    await screen.findByRole('dialog', { name: 'Find anything' });
    await user.keyboard('{Escape}');
    await waitFor(() => expect(document.activeElement).toBe(analyse));
  });

  it('opens the keyboard shortcuts with ?, as the side column shows, but not while typing (#279)', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByPlaceholderText(/^Find among/));
    await user.keyboard('?');
    expect(screen.queryByRole('dialog', { name: 'Keyboard shortcuts' })).toBeNull();
    await user.click(screen.getByRole('button', { name: /^Data/ }));
    await user.keyboard('?');
    expect(await screen.findByRole('dialog', { name: 'Keyboard shortcuts' })).toBeTruthy();
  });

  it('says where TURF, MaxDiff and conjoint are when somebody looks for them', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'expert');
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.type(screen.getByPlaceholderText(/^Find among/), 'MaxDiff');
    expect(screen.getAllByText(/market-research\.tallyplugin/)).toHaveLength(2);
    await user.clear(screen.getByPlaceholderText(/^Find among/));
    await user.type(screen.getByPlaceholderText(/^Find among/), 'zebra');
    expect(screen.getAllByText('No analysis matches “zebra”.').length).toBeGreaterThan(0);
    await user.keyboard('{Control>}k{/Control}');
    await user.keyboard('turf');
    expect(within(await screen.findByRole('dialog', { name: 'Find anything' })).getByText(/market-research\.tallyplugin/)).toBeTruthy();
  });

  it('previews the result as the choices change on a small file, and keeps nothing until it is run', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const run = vi.spyOn(engine, 'run');
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    const kept = (await engine.output('SampleSurveyFile000001')).length;
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
    expect(screen.queryByRole('heading', { name: 'Preview' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}');
    const preview = (await screen.findByRole('heading', { name: 'Preview' })).closest('section')!;
    expect(await within(preview).findByRole('table', { name: 'Region' })).toBeTruthy();
    expect(within(preview).getByText(/Nothing is kept until you run it/)).toBeTruthy();
    expect(run).toHaveBeenLastCalledWith('SampleSurveyFile000001', expect.objectContaining({ procedure: 'frequencies', keep: false }));
    expect(await engine.output('SampleSurveyFile000001')).toHaveLength(kept);
    // Running it keeps it, as ever.
    await user.click(screen.getByRole('button', { name: 'Run Frequencies' }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(kept + 1));
  });

  it('gives no preview while new variables would be saved', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>}2{/Control}');
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^K-means/ }));
    await user.click(screen.getByRole('checkbox', { name: /^Save/ }));
    expect(await screen.findByText(/No preview while new variables or a new file would be saved/)).toBeTruthy();
  });

  it('counts the data check on the file\'s bar, and counts again after a fix', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(await screen.findByRole('tab', { name: 'Data check 2 to look at' }));
    await user.click(await screen.findByRole('button', { name: 'Weight cases by wt' }));
    expect(await screen.findByRole('tab', { name: 'Data check 1 to look at' })).toBeTruthy();
  });

  it('cancels a long analysis where the engine can, and keeps the person in the dialog', async () => {
    const user = userEvent.setup();
    const base = recordedEngine(recording as unknown as Recording);
    let stop: (reason: Error) => void = () => {};
    const cancel = vi.fn(async () => stop(new Error('The engine restarted.')));
    const engine = { ...base, cancel, run: () => new Promise<never>((_, reject) => (stop = reject)) };
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}');
    await user.click(screen.getByRole('button', { name: 'Run Frequencies' }));
    expect(await screen.findByRole('button', { name: 'Running…' })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(cancel).toHaveBeenCalledOnce();
    expect(await screen.findByText(/Stopped the analysis/)).toBeTruthy();
    expect(screen.queryByText('The engine restarted.')).toBeNull();
    expect(screen.getByRole('button', { name: 'Run Frequencies' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull();
  });

  it('removes a result at once, in the engine too, and Undo puts it back where it was', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const remove = vi.spyOn(engine, 'deleteResult');
    const before = await engine.output((await engine.files())[0]!.id);
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(6));
    const title = within(screen.getAllByRole('article')[0]!).getByRole('heading').textContent!;

    await user.click(screen.getByRole('button', { name: `Remove ${title}` }));
    expect(screen.getAllByRole('article').length).toBe(5);
    expect(remove).toHaveBeenCalledOnce();
    await user.click(screen.getByRole('button', { name: 'Undo' }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(6));
    expect(await engine.output((await engine.files())[0]!.id)).toEqual(before);
    expect(within(screen.getAllByRole('article')[0]!).getByRole('heading').textContent).toBe(title);

    await user.click(screen.getByRole('button', { name: `Remove ${title}` }));
    await user.keyboard('{Control>}z{/Control}');
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(6));

    // With the toast still there, a move and a heading are made to the Report without it.
    await user.click(screen.getByRole('button', { name: `Remove ${title}` }));
    await user.click(screen.getAllByRole('button', { name: /^Move .* down$/ })[0]!);
    await waitFor(async () => expect((await engine.output((await engine.files())[0]!.id)).map((r) => r.id)).toEqual([before[2]!, before[1]!, ...before.slice(3)].map((r) => r.id)));
    expect(screen.queryByText(/Name every item/)).toBeNull();
    expect(screen.getAllByRole('article').length).toBe(5);
  });

  it('renames a file in place from the side column, and Escape leaves it as it was', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    const files = screen.getByRole('region', { name: 'Files' });
    const item = within(files).getByRole('button', { current: true });
    const before = item.querySelector('span')!.textContent!;

    item.focus();
    await user.keyboard('{F2}');
    const box = within(files).getByRole('textbox', { name: `New name for ${before}` });
    await user.clear(box);
    await user.type(box, 'Not this{Escape}');
    expect(within(files).getByRole('button', { current: true }).textContent).toContain(before);

    await user.click(within(files).getByRole('button', { name: `More for ${before}` }));
    await user.click(await screen.findByRole('menuitem', { name: /Rename/ }));
    const again = within(files).getByRole('textbox');
    await user.clear(again);
    await user.type(again, 'Survey, wave 2{Enter}');
    await waitFor(() => expect(within(files).getByRole('button', { current: true }).textContent).toContain('Survey, wave 2'));
  });

  it('removes a file with Undo, and only tells the engine once the toast closes', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const remove = vi.spyOn(engine, 'deleteFile');
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    const files = screen.getByRole('region', { name: 'Files' });
    const count = () => within(files).queryAllByRole('listitem').length;
    const n = count();

    within(files).getByRole('button', { current: true }).focus();
    await user.keyboard('{Delete}');
    expect(count()).toBe(n - 1);
    await user.click(screen.getByRole('button', { name: 'Undo' }));
    expect(count()).toBe(n);
    expect(remove).not.toHaveBeenCalled();
    await screen.findByRole('grid');

    within(files).getByRole('button', { current: true }).focus();
    await user.keyboard('{Delete}');
    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(remove).toHaveBeenCalledOnce();
    expect(count()).toBe(n - 1);
  });

  it('tells apart two files with the same name', async () => {
    const { distinguish } = await import('../shell/FileItem.tsx');
    const base = { rows: 1, variables: 1, weight: null } as never;
    const a = { ...(base as object), id: 'a', name: 'survey', created_at: '2026-12-20T09:00:00Z', source: { kind: 'upload', file_name: 'survey.csv', format: 'csv' } } as never;
    const b = { ...(base as object), id: 'b', name: 'survey', created_at: '2026-12-20T10:30:00Z', source: { kind: 'upload', file_name: 'survey.sav', format: 'sav' } } as never;
    const c = { ...(base as object), id: 'c', name: 'survey', created_at: '2026-12-20T11:45:00Z', source: { kind: 'upload', file_name: 'survey.sav', format: 'sav' } } as never;
    const other = { ...(base as object), id: 'd', name: 'other', created_at: '2026-12-20T11:45:00Z', source: { kind: 'upload', file_name: 'x.csv', format: 'csv' } } as never;
    expect(distinguish(a, [a, b])).toBe('from survey.csv');
    expect(distinguish(b, [a, b, c])).toMatch(/^opened 20 Dec/);
    expect(distinguish(other, [a, other])).toBeNull();
    // Opened in the same minute, they need the seconds; opened today, not the day.
    const at = (id: string, created_at: string) => ({ ...(c as object), id, created_at }) as never;
    const [x, y] = [at('x', '2026-12-20T10:30:05Z'), at('y', '2026-12-20T10:30:48Z')];
    expect([distinguish(x, [x, y]), distinguish(y, [x, y])]).toEqual([expect.stringMatching(/:05$/), expect.stringMatching(/:48$/)]);
    const now = at('now', new Date().toISOString());
    expect(distinguish(now, [now, x])).toMatch(/^opened \d\d:\d\d$/);
    const long = (type: string) => ({ ...(base as object), id: type, name: 'x', created_at: '', source: { kind: 'upload', file_name: `clinic_survey_of_patients_final_2026.${type}` } }) as never;
    expect(distinguish(long('csv'), [long('csv'), long('xlsx')])).toBe('from clinic_survey…2026.csv');
  });

  it('says what differs first beside files of the same name, where the narrow column shows it', async () => {
    const engine = recordedEngine(recording as unknown as Recording);
    const [one] = await engine.files();
    vi.spyOn(engine, 'files').mockResolvedValue([
      { ...one!, name: 'survey', source: { kind: 'upload', file_name: 'survey.csv', format: 'CSV' } },
      { ...one!, id: 'other', name: 'survey', source: { kind: 'upload', file_name: 'survey.xlsx', format: 'Excel' } },
    ]);
    render(<App engine={engine} />);
    const rows = await screen.findAllByRole('button', { name: /^survey/ });
    expect(rows.map((r) => r.lastElementChild!.textContent)).toEqual([expect.stringMatching(/^from survey\.csv · /), expect.stringMatching(/^from survey\.xlsx · /)]);
  });

  describe('in the desktop app', () => {
    const shell = globalThis as unknown as { __TAURI_INTERNALS__?: unknown; __TAURI_EVENT_PLUGIN_INTERNALS__?: unknown };
    const inShell = async (system: string, engine = recordedEngine(recording as unknown as Recording)) => {
      vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(`Mozilla/5.0 (${system}) AppleWebKit/537.36`);
      const asked: [string, unknown][] = [];
      shell.__TAURI_INTERNALS__ = {
        transformCallback: () => 1,
        metadata: { currentWindow: { label: 'main' }, currentWebview: { label: 'main' } },
        invoke: async (cmd: string, args: unknown) => (asked.push([cmd, args]), cmd === 'pick_data_files_command' ? ['/home/me/Clinic.tally'] : null),
      };
      shell.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener: () => undefined };
      localStorage.setItem('tally.mode', 'expert');
      render(<App engine={engine} />);
      await screen.findByRole('grid');
      return () => asked.filter(([cmd]) => cmd === 'choose_menu_item').map(([, args]) => (args as { id: string }).id);
    };
    afterEach(() => {
      cleanup(); // the page lets go of the shell's events before the shell goes
      delete shell.__TAURI_INTERNALS__;
      vi.restoreAllMocks();
    });

    it('opens a saved project with its Report and the record of its changes', async () => {
      const user = userEvent.setup();
      const engine = recordedEngine(recording as unknown as Recording);
      const [one] = await engine.files();
      const kept = (await engine.output(one!.id)).slice(0, 2);
      const whole = await engine.file(one!.id);
      vi.spyOn(engine, 'openPath').mockResolvedValue({
        ...whole,
        id: 'project',
        name: 'Clinic',
        source: { kind: 'project', file_name: 'Clinic.tally' },
        project: { path: '/home/me/Clinic.tally' },
        steps: [],
        earlier: [{ id: 's1', op: 'compute', say: 'Made twice from age * 2.', at: '2026-12-01T09:30:00Z' }],
      } as never);
      const output = engine.output.bind(engine);
      vi.spyOn(engine, 'output').mockImplementation((id) => (id === 'project' ? Promise.resolve(kept) : output(id)));
      await inShell('Windows NT 10.0; Win64; x64', engine);
      await user.click(screen.getByRole('button', { name: /^Open a file/ }));
      await screen.findByRole('heading', { name: 'Clinic' });
      expect(screen.getByRole('button', { name: /^Report ?2 results/ })).toBeTruthy();
      // A project has no file type of its own, and leaves no gap where one would be.
      expect(document.querySelector('header')!.textContent).not.toMatch(/·\s*·/);
      await user.click(screen.getByRole('tab', { name: 'Steps (1)' }));
      const step = await screen.findByText('Made twice from age * 2.');
      expect(within(step.closest('li')!).getByText(/1 Dec 2026/)).toBeTruthy();
      expect(within(step.closest('li')!).queryByRole('button')).toBeNull();
      expect(screen.getByText(/can no longer be undone/)).toBeTruthy();
    });

    it('passes the menu shortcuts on in Windows, where the menu never sees them (#324)', async () => {
      const chosen = await inShell('Windows NT 10.0; Win64; x64');
      const press = (key: string, more: KeyboardEventInit = {}) => {
        const e = new KeyboardEvent('keydown', { key, ctrlKey: true, bubbles: true, cancelable: true, ...more });
        document.activeElement!.dispatchEvent(e);
        return e.defaultPrevented;
      };
      const keys: [string, KeyboardEventInit?][] = [['o'], ['s'], ['S', { shiftKey: true }], ['N', { shiftKey: true }], ['w'], ['q'], [','], ['/']];
      expect(keys.map(([k, more]) => press(k, more))).toEqual(keys.map(() => true));
      await waitFor(() => expect(chosen()).toEqual(['open', 'save', 'save-as', 'new-window', 'close-window', 'quit', 'preferences', 'shortcuts']));
      // A key held down does its work once, and AltGr types a character.
      expect(press('o', { repeat: true })).toBe(true);
      expect(press('q', { altKey: true })).toBe(false);
      expect(press('n')).toBe(false);
      expect(chosen()).toHaveLength(8);
      // A keyboard with no Latin letters goes by the key's place, and one with them never does.
      expect([press('ы', { code: 'KeyS' }), press('Т', { code: 'KeyN', shiftKey: true }), press('б', { code: 'Comma' })]).toEqual([true, true, true]);
      expect([press("'", { code: 'KeyQ' }), press('é', { code: 'KeyW' })]).toEqual([false, false]);
      await waitFor(() => expect(chosen().slice(8)).toEqual(['save', 'new-window', 'preferences']));
    });

    it('leaves them to the menu on macOS and Linux, so that nothing happens twice', async () => {
      const chosen = await inShell('X11; Linux x86_64');
      const e = new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true, cancelable: true });
      document.activeElement!.dispatchEvent(e);
      expect(e.defaultPrevented).toBe(false);
      expect(chosen()).toEqual([]);
    });
  });

  it('makes a file from a table pasted from a spreadsheet, but leaves a paste into a text field alone', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    const paste = (target: EventTarget, text: string) => {
      const event = new Event('paste', { bubbles: true, cancelable: true }) as ClipboardEvent;
      Object.defineProperty(event, 'clipboardData', { value: { getData: () => text } });
      target.dispatchEvent(event);
      return event;
    };
    const table = 'name\tscore\nAda\t3\nGrace\t5\n';

    await user.click(screen.getByRole('button', { name: /Find anything/ }));
    const search = await screen.findByRole('combobox');
    expect(paste(search, table).defaultPrevented).toBe(false);
    await user.keyboard('{Escape}');

    expect(paste(document.body, 'just a sentence').defaultPrevented).toBe(false);
    expect(await screen.findByText(/does not look like a table/)).toBeTruthy();
    expect(paste(document.body, table).defaultPrevented).toBe(true);
    expect(await screen.findByRole('heading', { name: 'Pasted data', level: 1 })).toBeTruthy();
    expect(screen.getByText(/2 cases and 2 variables/)).toBeTruthy();
  });

  it('opens a file dropped on the window', async () => {
    start();
    await screen.findByRole('grid');
    const file = new File(['a,b\n1,2\n3,4\n'], 'dropped.csv', { type: 'text/csv' });
    const drag = (type: string) => {
      const event = new Event(type, { bubbles: true, cancelable: true }) as DragEvent;
      Object.defineProperty(event, 'dataTransfer', { value: { types: ['Files'], files: [file], dropEffect: 'none' } });
      window.dispatchEvent(event);
      return event;
    };
    expect(drag('dragenter').defaultPrevented).toBe(true);
    expect(await screen.findByText('Drop to open')).toBeTruthy();
    expect(drag('drop').defaultPrevented).toBe(true);
    await waitFor(() => expect(screen.queryByText('Drop to open')).toBeNull());
    expect(await screen.findByRole('heading', { name: 'dropped', level: 1 })).toBeTruthy();
  });

  it('asks before opening a file that may not fit in memory', async () => {
    const user = userEvent.setup();
    const base = recordedEngine(recording as unknown as Recording);
    const upload = vi.fn(async (file: File, options?: { anyway?: boolean }) => {
      if (!options?.anyway) throw new EngineError('This file needs about 6 GB and this computer has 3 GB free.', 409, { too_big: { needed_bytes: 6e9, available_bytes: 3e9 } });
      return base.upload(file);
    });
    const { container } = render(<App engine={{ ...base, upload }} />);
    await screen.findByRole('grid');
    const csv = new File(['a,b\n1,2\n'], 'huge.csv', { type: 'text/csv' });
    await user.upload(container.querySelector<HTMLInputElement>('input[type=file]')!, csv);
    const dialog = await screen.findByRole('dialog', { name: 'Open huge.csv?' });
    expect(within(dialog).getByText(/about 6 GB/)).toBeTruthy();
    await user.click(within(dialog).getByRole('button', { name: 'Open anyway' }));
    await waitFor(() => expect(upload).toHaveBeenLastCalledWith(csv, { anyway: true }));
    expect(await screen.findByRole('heading', { name: 'huge', level: 1 })).toBeTruthy();
  });

  it('says what the engine had to settle to read a file', async () => {
    const user = userEvent.setup();
    const base = recordedEngine(recording as unknown as Recording);
    let notes = ['Dates in “seen” have the month first, as American dates do, and were read that way.'];
    const upload = vi.fn(async (file: File) => {
      const got = await base.upload(file);
      return { ...got, source: { ...got.source, notes } };
    });
    const { container } = render(<App engine={{ ...base, upload }} />);
    await screen.findByRole('grid');
    const open = (name: string) => user.upload(container.querySelector<HTMLInputElement>('input[type=file]')!, new File(['a,b\n1,2\n'], name, { type: 'text/csv' }));
    await open('dates.csv');
    expect(await screen.findByText(/^Opened dates\.csv: 1 case and 2 variables\. Dates in “seen” have the month first, as American dates do, and were read that way\.$/)).toBeTruthy();
    notes = [...notes, '“31/02/2026” in “seen” is not a date, so it counts as missing.'];
    await open('more.csv');
    expect(await screen.findByText(/^Opened more\.csv: .* read that way\. There is more under Data check\.$/)).toBeTruthy();
  });

  it('asks which table of a Fairfold snapshot to open', async () => {
    const user = userEvent.setup();
    const base = recordedEngine(recording as unknown as Recording);
    const row = (name: string, label: string, rows: number, current: number, history = true) => ({ name, group: 'Grants', label, about: `One row for each of the ${label.toLowerCase()}.`, rows, current, history });
    const tables = [row('fct_commitment', 'Awards', 42, 38), row('fct_agreement', 'Agreements', 0, 0), row('dim_date', 'Dates', 183, 183, false)];
    const upload = vi.fn(async (_file: File, options?: { anyway?: boolean; table?: string }) => {
      if (!options?.table) throw new EngineError('Choose a table to open.', 409, { choose_table: { created: '2026-12-01T10:30:00.000Z', model_version: 10, tables } });
      return base.upload(new File(['a,b\n1,2\n'], 'Awards.csv', { type: 'text/csv' }));
    });
    const { container } = render(<App engine={{ ...base, upload }} />);
    await screen.findByRole('grid');
    const sql = new File(['-- Warehouse snapshot\n'], 'northfield.sql');
    await user.upload(container.querySelector<HTMLInputElement>('input[type=file]')!, sql);
    const dialog = await screen.findByRole('dialog', { name: 'Choose a table to open' });
    expect(within(dialog).getByText(/made on 1 December 2026/)).toBeTruthy();
    expect(within(dialog).getByText('One table is empty and is not listed.')).toBeTruthy();
    expect(within(dialog).queryByRole('radio', { name: /Agreements/ })).toBeNull();
    expect(within(dialog).getByRole<HTMLInputElement>('radio', { name: /Awards.*38 rows/ }).checked).toBe(true);
    // A table with no earlier versions has none to offer.
    const every = within(dialog).getByRole<HTMLInputElement>('checkbox', { name: 'Open every version' });
    await user.click(within(dialog).getByRole('radio', { name: /Dates/ }));
    expect(every.disabled).toBe(true);
    await user.click(within(dialog).getByRole('radio', { name: /Awards/ }));
    await user.click(every);
    expect(within(dialog).getByRole('radio', { name: /Awards.*42 rows/ })).toBeTruthy();
    await user.click(within(dialog).getByRole('button', { name: 'Open awards' }));
    await waitFor(() => expect(upload).toHaveBeenLastCalledWith(sql, { anyway: false, table: 'fct_commitment', history: true }));
    expect(await screen.findByRole('heading', { name: 'Awards', level: 1 })).toBeTruthy();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('asks which sheet of a workbook to open, and opens it', async () => {
    const user = userEvent.setup();
    const base = recordedEngine(recording as unknown as Recording);
    const sheet = (name: string, about: string) => ({ name, group: '', label: name, about, rows: null, current: null, history: false });
    const upload = vi.fn(async (_file: File, options?: { anyway?: boolean; table?: string }) => {
      if (!options?.table) throw new EngineError('Choose what to open.', 409, { choose_table: { kind: 'sheet', tables: [sheet('North', 'id, score'), sheet('South', 'id, score, town')] } });
      return base.upload(new File(['a,b\n1,2\n'], 'Survey (South).csv', { type: 'text/csv' }));
    });
    const { container } = render(<App engine={{ ...base, upload }} />);
    await screen.findByRole('grid');
    const book = new File(['PK'], 'Survey.xlsx');
    await user.upload(container.querySelector<HTMLInputElement>('input[type=file]')!, book);
    const dialog = await screen.findByRole('dialog', { name: 'Choose a sheet to open' });
    expect(within(dialog).getByText('Survey.xlsx has more than one sheet of data. A sheet opens as a file of its own. Open the workbook again for another.')).toBeTruthy();
    expect(within(dialog).getByRole('group', { name: 'Sheets' })).toBeTruthy();
    expect(within(dialog).queryByRole('checkbox')).toBeNull();
    expect(within(dialog).queryByText(/rows?$/)).toBeNull();
    expect(within(dialog).getByRole<HTMLInputElement>('radio', { name: /North/ }).checked).toBe(true);
    await user.click(within(dialog).getByRole('radio', { name: /South.*town/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Open sheet' }));
    await waitFor(() => expect(upload).toHaveBeenLastCalledWith(book, { anyway: false, table: 'South' }));
    expect(await screen.findByRole('heading', { name: 'Survey (South)', level: 1 })).toBeTruthy();
  });

  it('opens the sheets with the same headings together, unless another is chosen', async () => {
    const user = userEvent.setup();
    const base = recordedEngine(recording as unknown as Recording);
    const sheet = (name: string, label: string) => ({ name, group: '', label, about: 'Day, Sales', rows: null, current: null, history: false });
    const upload = vi.fn(async (_file: File, options?: { anyway?: boolean; table?: string }) => {
      if (!options?.table) throw new EngineError('Choose what to open.', 409, { choose_table: { kind: 'sheet', tables: [sheet('*', 'Both sheets together'), sheet('May', 'May'), sheet('June', 'June')] } });
      return base.upload(new File(['a,b\n1,2\n'], 'Shop.csv', { type: 'text/csv' }));
    });
    const { container } = render(<App engine={{ ...base, upload }} />);
    await screen.findByRole('grid');
    const book = new File(['PK'], 'Shop.xlsx');
    await user.upload(container.querySelector<HTMLInputElement>('input[type=file]')!, book);
    const dialog = await screen.findByRole('dialog', { name: 'Choose a sheet to open' });
    await user.click(within(dialog).getByRole('radio', { name: /June/ }));
    expect(within(dialog).getByRole('button', { name: 'Open sheet' })).toBeTruthy();
    await user.click(within(dialog).getByRole('radio', { name: /Both sheets together/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Open them together' }));
    await waitFor(() => expect(upload).toHaveBeenLastCalledWith(book, { anyway: false, table: '*' }));
  });

  it('walks from a question to the recommended test in Basic mode, and runs it', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.getByRole('heading', { name: 'What do you want to find out?', level: 1 })).toBeTruthy();

    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    expect(screen.getByRole('heading', { name: 'Compare groups', level: 1 })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));

    expect(screen.getByRole('heading', { name: 'Check these variables first', level: 1 })).toBeTruthy();
    const measure = screen.getByRole('combobox', { name: /^How it is measured: .*gender/i });
    // Basic names the measures in everyday words; Expert keeps nominal, ordinal and scale.
    expect([...measure.querySelectorAll('option')].map((o) => o.textContent).slice(0, 2)).toEqual(['Groups', 'Groups in order']);
    expect(measure.textContent).not.toMatch(/Nominal|Ordinal|Scale/);
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));

    const best = await screen.findByRole('region', { name: /t-test/i });
    expect(within(best).getByText('Recommended')).toBeTruthy();
    await user.click(within(best).getByRole('button', { name: /^Run / }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(7));
  });

  it('warns about variables no test can use together, offers the fix, and lets the person carry on', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = recordedEngine(recording as unknown as Recording);
    const cautions = vi.spyOn(engine, 'cautions').mockResolvedValue([
      { kind: 'long_ordered', variable: 'region', text: 'Region is marked as having answers in order.', fix: { op: 'variable', name: 'region', measure: 'nominal' }, fix_label: 'Treat Region as categories' },
      { kind: 'constant', variable: 'region', text: 'Among the 12 cases that answer all of these, Region is always “North”.' },
    ]);
    const transform = vi.spyOn(engine, 'transform');
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    expect(await screen.findByText('One of these does not vary here')).toBeTruthy();
    expect(cautions).toHaveBeenCalledWith(expect.any(String), 'groups', expect.objectContaining({ outcome: expect.any(Array) }));
    await user.click(screen.getByRole('button', { name: 'Treat Region as categories' }));
    await waitFor(() => expect(transform).toHaveBeenCalledWith(expect.any(String), { op: 'variable', name: 'region', measure: 'nominal' }));
    // A warning, never a block: the next step is still there.
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    expect(await screen.findByText('A long list marked as ordered')).toBeTruthy();
    expect(await screen.findByRole('region', { name: /t-test/i })).toBeTruthy();
  });

  it('counts the cases a filter leaves when it looks at the variables', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const held = structuredClone(recording) as unknown as Recording;
    held.file.filter = { expr: 'gender = 1' };
    const engine = recordedEngine(held);
    vi.spyOn(engine, 'inUse').mockImplementation(async (_id, vars) => ({ rows: 37, variables: Object.fromEntries(vars.map((n) => [n, { valid: 35, distinct: 21 }])) }));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Describe my data/ }));
    await user.click(screen.getByRole('button', { name: /^Add a variable to Variables/ }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    expect(await screen.findByText(/of the 37 cases it leaves/)).toBeTruthy();
    expect(screen.getByText('Answers').nextElementSibling?.textContent).toBe('35');
    expect(screen.getByText('Missing').nextElementSibling?.textContent).toBe('2');
  });

  it('goes on with another question when that is the one the variables fit', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = recordedEngine(recording as unknown as Recording);
    vi.spyOn(engine, 'cautions').mockImplementation(async (_file, goal) =>
      goal === 'repeated' ? [{ kind: 'rows_for_times', variable: 'gender', goal: 'groups', fills: { outcome: ['score1'], groups: ['gender'] }, text: 'Compare them as groups.', fix_label: 'Compare the groups of Gender' }] : [],
    );
    const transform = vi.spyOn(engine, 'transform');
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare the same people/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to Each time or condition, in order' }));
    await user.keyboard('score1{Enter}');
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    expect(await screen.findByText('A row for each time, not a column')).toBeTruthy();
    expect(screen.queryByText(/You can still go on/)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Compare the groups of Gender' }));
    expect(transform).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    expect(await screen.findByRole('region', { name: /t-test/i })).toBeTruthy();
  });

  it('never calls a test recommended when it will not run, and says why before it is pressed', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = recordedEngine(recording as unknown as Recording);
    const slots = { vars: ['score1'], by: ['gender'] };
    const tests = {
      means: { procedure: 'means', title: 'Compare means', why: 'Just the table of means by group.', slots, options: {}, best: true },
      anova: { procedure: 'anova_oneway', title: 'One-way ANOVA', why: 'Compares the averages.', slots, options: {}, best: false, refused: 'Gender has 86 groups, and this takes up to 50.' },
    };
    const suggest = vi.spyOn(engine, 'suggest').mockResolvedValue([tests.means, tests.anova]);
    vi.spyOn(engine, 'cautions').mockResolvedValue([{ kind: 'refused', text: 'One-way ANOVA is the usual choice for these.' }]);
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    expect(within(await screen.findByRole('region', { name: 'Compare means' })).getByText('Recommended')).toBeTruthy();
    expect(within(screen.getByRole('region', { name: 'Tests that will not run on these as they are' })).getByText(/86 groups/)).toBeTruthy();
    expect(screen.getByText('The usual test will not run on these')).toBeTruthy();

    // With nothing that runs, the first is offered with its reason, and nothing is called recommended.
    suggest.mockResolvedValue([tests.anova]);
    await user.click(screen.getByRole('button', { name: 'Back' }));
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    const nearest = await screen.findByRole('region', { name: 'One-way ANOVA' });
    expect(within(nearest).getByText('The nearest fit')).toBeTruthy();
    expect(within(nearest).getByText(/86 groups/)).toBeTruthy();
    expect(screen.queryByText('Recommended')).toBeNull();
    expect(screen.queryByText('The usual test will not run on these')).toBeNull();
    // Basic warns and never blocks: it can still be pressed.
    expect(within(nearest).getByRole('button', { name: 'Run One-way ANOVA' })).toBeTruthy();

    // An engine that did not answer is not the same as no test that fits.
    suggest.mockRejectedValue(new Error('The engine stopped before it could answer.'));
    await user.click(screen.getByRole('button', { name: 'Back' }));
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    const trouble = await screen.findByText('The test that fits could not be found');
    expect(screen.queryByText('No test fits these variables yet')).toBeNull();
    suggest.mockResolvedValue([tests.means]);
    await user.click(within(trouble.closest('[role=alert]') as HTMLElement).getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('region', { name: 'Compare means' })).toBeTruthy();
  });

  it('starts from Meta-analysis where the file holds studies, and offers to work their effects out first', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = recordedEngine(recording as unknown as Recording);
    const cautions = vi.spyOn(engine, 'cautions').mockResolvedValue([{ kind: 'studies', text: 'Each case looks like a study.', fix: { op: 'study_effects', gives: 'variance', estimate: 'score1', variance: 'score2' }, fix_label: "Work out each study's effect" }]);
    const suggest = vi.spyOn(engine, 'suggest').mockResolvedValue([{ procedure: 'power', title: 'Power and sample size', why: '', slots: {}, options: {}, best: true }]);
    const transform = vi.spyOn(engine, 'transform').mockImplementation(async (id) => {
      cautions.mockResolvedValue([]);
      suggest.mockResolvedValue([
        { procedure: 'meta_analysis', title: 'Meta-analysis', why: 'Pools the effects of the studies.', slots: { effect: ['score1'], se: ['score2'], study: [] }, options: {}, best: true },
        { procedure: 'propensity', title: 'Propensity score matching', why: '', slots: {}, options: {}, best: false, refused: 'Put a variable in it.' },
      ]);
      return { file: { ...(await engine.file(id)), changed_at: 'later' }, say: 'Effect and Effect_se made.' };
    });
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByText('More questions'));
    await user.click(screen.getByRole('button', { name: /^Plan or combine studies/ }));
    expect(await screen.findByRole('region', { name: 'Power and sample size' })).toBeTruthy();
    await user.click(await screen.findByRole('button', { name: "Work out each study's effect" }));
    expect(transform.mock.calls[0]![1]).toMatchObject({ op: 'study_effects' });
    const first = await screen.findByRole('region', { name: 'Meta-analysis' });
    expect(within(first).getByText('Recommended')).toBeTruthy();
    // The others are offered as they were, and none is said not to run for want of what nobody was asked for.
    expect(within(screen.getByRole('region', { name: 'Other tests that fit' })).getByText('Propensity score matching')).toBeTruthy();
    expect(screen.queryByText('Put a variable in it.')).toBeNull();
  });

  it('asks for the number only the person can decide on before it runs a test in Basic', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = { ...recordedEngine(recording as unknown as Recording), kind: 'engine' as const };
    const text = 'A gap no bigger than this counts as the same.';
    vi.spyOn(engine, 'suggest').mockResolvedValue([
      { procedure: 'equivalence_independent', title: 'Equivalence test, two groups', why: 'Checks whether they are close enough.', slots: { vars: ['score1'], by: ['gender'] }, options: { units: 'raw' }, best: true, ask: { option: 'margin', text, start: 4.2 } },
    ]);
    vi.spyOn(engine, 'cautions').mockResolvedValue([]);
    const run = vi.spyOn(engine, 'run').mockRejectedValue(new Error('stop here'));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    const margin = await screen.findByRole('spinbutton', { name: 'How big a difference still counts as the same' });
    expect((margin as HTMLInputElement).value).toBe('');
    expect(screen.getByText(text)).toBeTruthy();
    const go = screen.getByRole('button', { name: 'Run Equivalence test, two groups' });
    await user.click(go);
    expect(run).not.toHaveBeenCalled();
    expect(screen.getByText(/a number above zero/).getAttribute('role')).toBe('alert');
    expect(document.activeElement).toBe(margin);
    // The start is offered, and it is the person who takes it.
    await user.click(screen.getByRole('button', { name: 'Use 4.2' }));
    expect((margin as HTMLInputElement).value).toBe('4.2');
    await user.clear(margin);
    await user.type(margin, '3');
    expect(screen.getByRole('button', { name: 'Use 4.2' }), 'stays, so that Run keeps its place (#398)').toBeTruthy();
    await user.click(go);
    expect(run).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ procedure: 'equivalence_independent', options: expect.objectContaining({ margin: 3, units: 'raw' }) }));
  });

  it("asks for the figure a one-sample test is against, and never takes the test's own nought for the person's", async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = { ...recordedEngine(recording as unknown as Recording), kind: 'engine' as const };
    vi.spyOn(engine, 'suggest').mockResolvedValue([
      { procedure: 'ttest_one', title: 'One-sample t-test', why: 'Compares the average with a figure you name.', slots: { vars: ['score1'] }, options: {}, best: true, ask: { option: 'value', text: 'The figure to compare your average with.', needs: 'Give the figure to compare the average with.' } },
    ]);
    vi.spyOn(engine, 'cautions').mockResolvedValue([]);
    const run = vi.spyOn(engine, 'run').mockRejectedValue(new Error('stop here'));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare with a known value/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to The variable' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    const value = await screen.findByRole('spinbutton', { name: 'Compare with' });
    expect((value as HTMLInputElement).value).toBe('');
    const go = screen.getByRole('button', { name: 'Run One-sample t-test' });
    await user.click(go);
    expect(run).not.toHaveBeenCalled();
    expect(screen.getByText('Give the figure to compare the average with.').closest('[role=alert]')).toBeTruthy();
    expect(document.activeElement).toBe(value);
    // Nought is as good a figure as any, once it is the person's.
    await user.type(value, '0');
    await user.click(go);
    expect(run).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ procedure: 'ttest_one', options: expect.objectContaining({ value: 0 }) }));
  });

  it('says once, with one button, what is true of several of the variables picked', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = { ...recordedEngine(recording as unknown as Recording), kind: 'engine' as const };
    const note = 'Agree, Disagree';
    vi.spyOn(engine, 'check').mockResolvedValue({
      cases: 10,
      variables: 5,
      counts: { fix: 1, look: 1, note: 0 },
      findings: [
        { id: 'ratings_as_words', level: 'fix', title: 'Ratings held as words', detail: 'These are ratings typed as words.', vars: [{ name: 'score1', note }, { name: 'gender', note }], more: 0, fix: { label: 'Number them', op: 'number_words', args: { vars: ['score1', 'gender'] } } },
        { id: 'far_out', level: 'look', title: 'A few are far from the rest', detail: 'Check them.', vars: [{ name: 'score1', note: 'One is 900.' }, { name: 'elsewhere', note: '' }], more: 0 },
      ],
    });
    vi.spyOn(engine, 'cautions').mockResolvedValue([{ kind: 'refused', text: 'The t-test will not run on them as they are.' }]);
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    const once = await screen.findByText('These are ratings typed as words.');
    expect(screen.getAllByRole('button', { name: 'Number them' })).toHaveLength(1);
    // Mending it is often what lets the usual test run, so it comes before word that the test will not.
    const refused = await screen.findByText('The t-test will not run on them as they are.');
    expect(once.compareDocumentPosition(refused) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // What is true of one of them stays with it.
    expect(screen.getByText('One is 900.').closest('li')).toBeTruthy();
  });

  it("mends what stops a question in two ways, or in a dialog that is the person's to finish", async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const engine = { ...recordedEngine(recording as unknown as Recording), kind: 'engine' as const };
    const sum = { op: 'aggregate', by: ['age'], measures: [{ var: 'score1', fn: 'sum' }] };
    const mean = { ...sum, measures: [{ var: 'score1', fn: 'mean' }] };
    vi.spyOn(engine, 'cautions').mockResolvedValue([
      { kind: 'several_a_period', variable: 'age', text: 'One figure for each.', fix: sum, fix_label: 'Add up score1', fills: { series: 'score1_sum' }, or: { fix: mean, fix_label: 'Average score1', fills: { series: 'score1_mean' } } },
      { kind: 'needs_bands', variable: 'score1', text: 'Cut it first.', change: 'bins', values: { var: ['score1'], into: 'score1_band', method: 'cutpoints', cuts: '24, 34' }, fix_label: 'Cut score1 into bands' },
    ]);
    const file = await engine.file((await engine.files())[0]!.id);
    const transform = vi.spyOn(engine, 'transform').mockResolvedValue({ file: { ...file, variables: [...file.variables, { ...file.variables.find((v) => v.name === 'score1')!, name: 'score1_band', label: 'The bands' }] }, say: 'Made.' });
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    await user.click(await screen.findByRole('button', { name: 'Average score1' }));
    expect(transform).toHaveBeenLastCalledWith(expect.any(String), mean);
    await user.click(screen.getByRole('button', { name: 'Cut score1 into bands' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cut into bands' });
    expect((within(dialog).getByRole('textbox', { name: /^Cut points/ }) as HTMLInputElement).value).toBe('24, 34');
    await user.click(within(dialog).getByRole('button', { name: 'Make bands' }));
    expect(transform).toHaveBeenLastCalledWith(expect.any(String), { op: 'bins', var: 'score1', into: 'score1_band', method: 'cutpoints', cuts: [24, 34] });
    // The bands take the place of the number they were cut from.
    expect(await screen.findByText('The bands')).toBeTruthy();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('starts the guide again in another file (#390)', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    const base = recordedEngine(recording as unknown as Recording);
    const upload = vi.fn(async (file: File) => ({ ...(await base.upload(file)), id: 'OTHER' }));
    const { container } = render(<App engine={{ ...base, upload }} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    expect(screen.queryByRole('button', { name: /^Compare groups/ })).toBeNull();
    await user.upload(container.querySelector<HTMLInputElement>('input[type=file]')!, new File(['a\n1\n'], 'other.csv', { type: 'text/csv' }));
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.getByRole('button', { name: /^Compare groups/ })).toBeTruthy();
  });

  it("warns in Expert's dialog about variables that don't suit the analysis, and still runs it", async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const check = vi.spyOn(engine, 'checkSpec').mockResolvedValue([
      { kind: 'measure', slot: 'vars', variable: 'region', text: 'Region is nominal; this analysis expects scale variables.', fix: { op: 'variable', name: 'region', measure: 'scale' }, fix_label: 'Treat Region as scale' },
    ]);
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
    expect(check).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}');
    expect(await screen.findByText('Not the kind of variable this expects')).toBeTruthy();
    expect(check).toHaveBeenCalledWith(expect.any(String), 'frequencies', { vars: ['region'] });
    expect(screen.getByRole('button', { name: 'Treat Region as scale' })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Run Frequencies' }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(7));
  });

  it('puts what a change made in the place of the variable a warning in Expert was about', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const fix = { op: 'recode', vars: ['region'], into: ['region_grouped'], rules: [{ from: 'East', to: 'Other' }] };
    const check = vi.spyOn(engine, 'checkSpec').mockImplementation(async (_, __, slots) =>
      slots['vars']?.includes('region') ? [
        { kind: 'few_in_group', slot: 'vars', variable: 'region', text: 'Two groups are very small.', fix, fix_label: 'Put the 2 smaller ones together as Other', becomes: 'region_grouped' },
        { kind: 'measure', slot: 'vars', variable: 'score1', text: 'Score 1 is marked as scale.', change: 'bins', values: { var: ['score1'], into: 'score1_band', method: 'cutpoints', cuts: '24, 34' }, fix_label: 'Cut score1 into bands' },
      ] : [],
    );
    const real = await engine.file((await engine.files())[0]!.id);
    const region = real.variables.find((v) => v.name === 'region')!;
    let now = real;
    const made = (name: string) => (now = { ...now, variables: [...now.variables, { ...region, name, label: name }] });
    const transform = vi.spyOn(engine, 'transform').mockImplementation(async (_, body) => ({ file: made(body['op'] === 'bins' ? 'score1_band' : 'region_grouped'), say: 'Done.' }));
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}score1{Enter}{Escape}');
    await user.click(await screen.findByRole('button', { name: 'Cut score1 into bands' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cut into bands' });
    await user.click(within(dialog).getByRole('button', { name: 'Make bands' }));
    await waitFor(() => expect(check).toHaveBeenLastCalledWith(expect.any(String), 'frequencies', { vars: ['region', 'score1_band'] }));
    await user.click(await screen.findByRole('button', { name: 'Put the 2 smaller ones together as Other' }));
    expect(transform).toHaveBeenLastCalledWith(expect.any(String), fix);
    await waitFor(() => expect(check).toHaveBeenLastCalledWith(expect.any(String), 'frequencies', { vars: ['region_grouped', 'score1_band'] }));
  });

  it('says a series with no time order is taken in file order, and stops once one is given', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: 'More questions' }));
    await user.click(screen.getByRole('button', { name: /^A series over time/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to The series' }));
    await user.keyboard('score1{Enter}{Escape}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    expect(screen.getByText('Taken in file order')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Back' }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to Time order' }));
    await user.keyboard('id{Enter}{Escape}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    expect(screen.queryByText('Taken in file order')).toBeNull();
  });

  it('opens a recommendation’s full settings from Basic, and comes back to the guide', async () => {
    const user = userEvent.setup();
    localStorage.setItem('tally.mode', 'basic');
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));
    const best = await screen.findByRole('region', { name: /t-test/i });
    await user.click(within(best).getByRole('button', { name: 'Adjust its settings' }));

    expect(screen.getByText('Ready to run.')).toBeTruthy();
    expect(screen.queryByRole('navigation', { name: 'Analyses' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Back to the guide' }));
    expect(screen.getByRole('heading', { name: 'The test that fits', level: 1 })).toBeTruthy();
    expect(localStorage.getItem('tally.mode')).toBe('basic');
  });

  it('puts focus on the new workspace when a key switches to it', async () => {
    const user = userEvent.setup();
    start();
    const grid = await screen.findByRole('grid');
    grid.focus();
    await user.keyboard('{Control>}3{/Control}');
    await waitFor(() => expect(document.activeElement?.id).toBe('workspace'));
  });

  it('asks for a mode on first open and keeps the answer', async () => {
    const user = userEvent.setup();
    localStorage.clear();
    start();
    const welcome = await screen.findByRole('dialog', { name: 'Welcome to Tally' });
    await user.keyboard('{Escape}');
    expect(welcome.isConnected).toBe(true);
    await user.click(within(welcome).getByRole('radio', { name: /^Expert/ }));
    await user.click(within(welcome).getByRole('button', { name: 'Start in Expert' }));
    expect(screen.queryByRole('dialog', { name: 'Welcome to Tally' })).toBeNull();
    expect(localStorage.getItem('tally.mode')).toBe('expert');
    await waitFor(() => expect(document.activeElement?.id).toBe('workspace'));
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.getByRole('navigation', { name: 'Analyses' })).toBeTruthy();
  });

  it('changes the mode in Preferences', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>},{/Control}');
    const prefs = await screen.findByRole('dialog', { name: 'Preferences' });
    expect(within(prefs).getByRole('radio', { name: /^Expert/ }).getAttribute('aria-checked')).toBe('true');
    await user.click(within(prefs).getByRole('radio', { name: /^Basic/ }));
    await user.click(within(prefs).getByRole('button', { name: 'Done' }));
    expect(localStorage.getItem('tally.mode')).toBe('basic');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.getByRole('heading', { name: 'What do you want to find out?', level: 1 })).toBeTruthy();
  });

  it('sets the text size, reading font and reading page in Preferences', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>},{/Control}');
    const prefs = await screen.findByRole('dialog', { name: 'Preferences' });
    await user.click(within(prefs).getByRole('radio', { name: 'Largest' }));
    await user.click(within(prefs).getByRole('radio', { name: /^Serif/ }));
    await user.click(within(prefs).getByRole('checkbox', { name: /Keep results dark on light/ }));
    expect(document.documentElement.dataset.readingSize).toBe('largest');
    expect(document.documentElement.dataset.readingFont).toBe('serif');
    expect(document.documentElement.dataset.readingPage).toBe('follow');
    await user.click(within(prefs).getByRole('button', { name: 'Done' }));
    expect(screen.getByRole('grid').closest('.tally-reading')).toBeTruthy();
  });

  it('names the shortcut after a click, and stops once the shortcut is used', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.getByText(/goes to Analyse/)).toBeTruthy();
    await user.keyboard('{Control>}1{/Control}');
    await user.keyboard('{Control>}2{/Control}');
    expect(screen.queryByText(/goes to Analyse/)).toBeNull();
    await user.click(screen.getByRole('button', { name: /^Data/ }));
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.queryByText(/goes to Analyse/)).toBeNull();
    // Keyboard presses on the button itself are not the slower route.
    screen.getByRole('button', { name: /^Report/ }).focus();
    await user.keyboard('{Enter}');
    expect(screen.queryByText(/goes to Report/)).toBeNull();
  });

  it('shows no shortcut tips once they are turned off', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>},{/Control}');
    const prefs = await screen.findByRole('dialog', { name: 'Preferences' });
    await user.click(within(prefs).getByRole('checkbox', { name: /Show shortcut tips/ }));
    await user.click(within(prefs).getByRole('button', { name: 'Done' }));
    await user.click(screen.getByRole('button', { name: /^Report/ }));
    expect(screen.queryByText(/goes to Report/)).toBeNull();
  });

  it('saves an analysis\'s options as a preset, and opens with it once it is the starting point', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>}2{/Control}');
    const list = screen.getByRole('navigation', { name: 'Analyses' });
    await user.click(within(list).getAllByRole('button', { name: /^Frequencies/ })[0]!);
    await user.click(await screen.findByRole('checkbox', { name: /95% confidence intervals/ }));
    await user.click(screen.getByRole('button', { name: /^Presets/ }));
    await user.click(await screen.findByRole('menuitem', { name: 'Save these settings…' }));
    const dialog = await screen.findByRole('dialog', { name: 'Presets for Frequencies' });
    await user.type(within(dialog).getByRole('textbox', { name: /Save the options/ }), 'With intervals');
    await user.click(within(dialog).getByRole('checkbox', { name: /Open Frequencies with it/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    expect(within(dialog).getByRole('radio', { name: /With intervals, the starting point/ })).toBeTruthy();
    await user.click(within(dialog).getByRole('button', { name: 'Done' }));
    await waitFor(() => expect(document.activeElement?.textContent).toMatch(/^Presets/));

    await user.click(within(list).getAllByRole('button', { name: /^Descriptives/ })[0]!);
    await user.click(within(list).getAllByRole('button', { name: /^Frequencies/ })[0]!);
    expect(((await screen.findByRole('checkbox', { name: /95% confidence intervals/ })) as HTMLInputElement).checked).toBe(true);
    expect(JSON.parse(localStorage.getItem('tally.presets')!).frequencies[0]).toMatchObject({ name: 'With intervals', start: true, options: { ci: true } });
  });

  it('waits for the engine to start before loading, and loads the analyses once it is ready', async () => {
    const user = userEvent.setup();
    const listeners = new Set<(now: { state: EngineState }) => void>();
    let now: { state: EngineState } = { state: 'starting' };
    const recorded = recordedEngine(recording as unknown as Recording);
    const catalogue = vi.fn(() => (now.state === 'ready' ? recorded.catalogue() : Promise.reject(new Error('The engine is starting. Try again in a moment.'))));
    const engine: Engine = {
      ...recorded,
      kind: 'engine',
      catalogue,
      life: {
        current: () => now,
        watch: (listener) => {
          listeners.add(listener);
          return () => listeners.delete(listener);
        },
        restart: async () => undefined,
      },
    };
    render(<App engine={engine} />);
    expect(await screen.findByText('Starting Tally…')).toBeTruthy();
    expect(screen.getAllByText('Starting the engine').length).toBeGreaterThan(0);
    expect(catalogue).not.toHaveBeenCalled();
    now = { state: 'ready' };
    act(() => listeners.forEach((l) => l(now)));
    await screen.findByRole('grid');
    expect(screen.getByText('Engine ready')).toBeTruthy();
    await user.keyboard('{Control>}2{/Control}');
    expect(screen.getByRole('navigation', { name: 'Analyses' })).toBeTruthy();
  });

  it('offers to start the engine again when it gives up part way through the work', async () => {
    const listeners = new Set<(now: { state: EngineState }) => void>();
    const restart = vi.fn(async () => undefined);
    const engine: Engine = {
      ...recordedEngine(recording as unknown as Recording),
      life: {
        current: () => ({ state: 'ready' }),
        watch: (listener) => {
          listeners.add(listener);
          return () => listeners.delete(listener);
        },
        restart,
      },
    };
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    act(() => listeners.forEach((l) => l({ state: 'restarting' })));
    expect(screen.getByRole('grid')).toBeTruthy();
    // Half a heading, which is nowhere but in the box it is being written in.
    await userEvent.keyboard('{Control>}3{/Control}');
    await userEvent.click(await screen.findByRole('button', { name: 'Heading' }));
    await userEvent.type(screen.getByLabelText('New heading'), 'Half a thought');
    act(() => listeners.forEach((l) => l({ state: 'failed' })));
    expect(await screen.findByText('Your files and Reports are as they were.')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(restart).toHaveBeenCalled();
    act(() => listeners.forEach((l) => l({ state: 'ready' })));
    expect(screen.queryByText('The engine is not running')).toBeNull();
    expect(screen.getByLabelText<HTMLInputElement>('New heading').value).toBe('Half a thought');
  });

  it('shows what was done just before the engine stopped, once it is back', async () => {
    const listeners = new Set<(now: { state: EngineState }) => void>();
    const recorded = recordedEngine(recording as unknown as Recording);
    let name: string | null = null;
    const engine: Engine = {
      ...recorded,
      file: async (id) => ({ ...(await recorded.file(id)), ...(name ? { name, changed_at: '2026-12-25T11:00:00Z' } : {}) }),
      life: {
        current: () => ({ state: 'ready' }),
        watch: (listener) => {
          listeners.add(listener);
          return () => listeners.delete(listener);
        },
        restart: async () => undefined,
      },
    };
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    act(() => listeners.forEach((l) => l({ state: 'restarting' })));
    act(() => listeners.forEach((l) => l({ state: 'ready' })));
    await act(async () => new Promise((r) => setTimeout(r, 50)));
    expect(screen.queryByText(/before the engine stopped/)).toBeNull();
    act(() => listeners.forEach((l) => l({ state: 'restarting' })));
    name = 'Renamed just in time';
    act(() => listeners.forEach((l) => l({ state: 'ready' })));
    expect(await screen.findByText('The last change to Renamed just in time was made before the engine stopped. This is how it stands now.')).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Renamed just in time', level: 1 })).toBeTruthy();
  });

  it('says when the engine failed, and offers to try again', async () => {
    const restart = vi.fn(async () => undefined);
    const engine: Engine = {
      ...recordedEngine(recording as unknown as Recording),
      life: { current: () => ({ state: 'failed', message: 'The engine stopped four times in a minute.' }), watch: () => () => undefined, restart },
    };
    const user = userEvent.setup();
    render(<App engine={engine} />);
    expect(await screen.findByText('The engine stopped four times in a minute.')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(restart).toHaveBeenCalled();
  });

  it('shows a file as opening while the engine reads it', async () => {
    let finish: (() => void) | undefined;
    const recorded = recordedEngine(recording as unknown as Recording);
    const engine: Engine = {
      ...recorded,
      upload: (file, options) =>
        new Promise((done) => {
          finish = () => done(recorded.upload(file, options));
        }),
    };
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    const input = document.querySelector<HTMLInputElement>('input[type=file]')!;
    await userEvent.upload(input, new File(['a,b\n1,2\n'], 'wave.csv', { type: 'text/csv' }));
    expect(await screen.findByRole('progressbar', { name: 'Opening wave.csv' })).toBeTruthy();
    finish!();
    await waitFor(() => expect(screen.queryByRole('progressbar', { name: 'Opening wave.csv' })).toBeNull());
  });

  it('sorts the variables with a click on a heading', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('tab', { name: /^Variables/ }));
    const names = () => screen.getAllByRole('rowheader').map((c) => c.textContent?.replace(', change its description', ''));
    const before = names();
    await user.click(screen.getByRole('button', { name: /^Name: sort ascending/ }));
    await user.click(screen.getByRole('button', { name: /^Name: sorted ascending/ }));
    expect(names()).toEqual([...before].sort((a, b) => b!.localeCompare(a!, 'en-GB', { numeric: true, sensitivity: 'base' })));
    await user.click(screen.getByRole('button', { name: /^Name: sorted descending/ }));
    expect(names()).toEqual(before);
  });

  it('says that saving a project needs the desktop app, in a browser', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>}s{/Control}');
    expect(await screen.findByText(/Saving a project needs the desktop app/)).toBeTruthy();
  });
});

describe('Tally in a narrow window', () => {
  let width: number;
  beforeEach(() => {
    width = window.innerWidth;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 600 });
  });
  afterEach(() => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: width });
  });

  it('folds the side column behind a button and closes it once a workspace is chosen', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    expect(screen.queryByRole('navigation', { name: 'Workspaces' })).toBeNull();
    const fold = screen.getByRole('button', { name: 'Workspaces and files' });
    expect(fold.getAttribute('aria-expanded')).toBe('false');
    await user.click(fold);
    const drawer = await screen.findByRole('dialog', { name: 'Workspaces and files' });
    expect(within(drawer).getByRole('region', { name: 'Files' })).toBeTruthy();
    await user.click(within(drawer).getByRole('button', { name: /^Analyse/ }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByRole('navigation', { name: 'Analyses' })).toBeTruthy();
  });

  it('closes the side column when the file or the workspace chosen is the one already open', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    const choices: [string, RegExp][] = [['Files', /\d cases/], ['Workspaces', /^Data/]];
    for (const [part, name] of choices) {
      await user.click(screen.getByRole('button', { name: 'Workspaces and files' }));
      const drawer = await screen.findByRole('dialog', { name: 'Workspaces and files' });
      await user.click(within(within(drawer).getByRole(part === 'Files' ? 'region' : 'navigation', { name: part })).getByRole('button', { name }));
      await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    }
  });

  it('shows the list of analyses or one analysis, and goes back to the list with focus on it', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.keyboard('{Control>}2{/Control}');
    await user.click(await screen.findByRole('button', { name: /^Crosstabs/ }));
    expect(await screen.findByRole('heading', { name: /differ between groups/ })).toBeTruthy();
    expect(screen.queryByRole('navigation', { name: 'Analyses' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'All analyses' }));
    await waitFor(() => expect(document.activeElement?.textContent).toMatch(/^Crosstabs/));
  });
});

describe('Tally with no file open', () => {
  it('offers to open a file or the sample survey, and opens the sample through the engine', async () => {
    const user = userEvent.setup();
    const recorded = recordedEngine(recording as unknown as Recording);
    const sample = await recorded.file((await recorded.files())[0]!.id);
    let opened = false;
    const upload = vi.fn(async (_file: File) => {
      opened = true;
      return sample;
    });
    const engine: Engine = { ...recorded, files: async () => (opened ? recorded.files() : []), upload };
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, blob: async () => new Blob(['sav']) })));
    try {
      render(<App engine={engine} />);
      expect(await screen.findByRole('heading', { name: 'Open a file to begin' })).toBeTruthy();
      expect(screen.getByRole('button', { name: 'Open a file…' })).toBeTruthy();
      await user.click(screen.getByRole('button', { name: 'Try the sample survey' }));
      await waitFor(() => expect(upload).toHaveBeenCalledTimes(1));
      expect(upload.mock.calls[0]![0].name).toBe('Sample survey.sav');
      expect(await screen.findByRole('grid')).toBeTruthy();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('keeps a file started while the first list of files is still on its way', async () => {
    const user = userEvent.setup();
    const recorded = recordedEngine(recording as unknown as Recording);
    let answer = () => {};
    let asked = 0;
    const files = async () => {
      const list = await recorded.files();
      if (++asked === 1) await new Promise<void>((resolve) => (answer = resolve));
      return list;
    };
    render(<App engine={{ ...recorded, files, startEmpty: () => recorded.paste('var1\n1\n', 'New file') }} />);
    await waitFor(() => expect(asked).toBe(1));
    await user.keyboard('{Control>}k{/Control}');
    await user.type(await screen.findByRole('combobox'), 'empty file');
    await user.keyboard('{Enter}');
    const side = screen.getByRole('region', { name: 'Files' });
    expect(await within(side).findByRole('button', { name: /^New file/ })).toBeTruthy();
    await act(async () => answer());
    await act(async () => new Promise((resolve) => setTimeout(resolve, 20)));
    expect(within(side).getByRole('button', { name: /^New file/ })).toBeTruthy();
  });
});
