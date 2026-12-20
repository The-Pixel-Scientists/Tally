// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The window as a person meets it, on the recorded answers.

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { EngineError } from '../engine/client.ts';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { App } from './App.tsx';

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

beforeEach(() => localStorage.clear());

const start = () => render(<App engine={recordedEngine(recording as unknown as Recording)} />);

describe('Tally', () => {
  it('opens the sample file in the Data workspace', async () => {
    start();
    expect(await screen.findByRole('heading', { name: 'Sample survey', level: 1 })).toBeTruthy();
    expect(screen.getByRole('grid', { name: 'Cases in Sample survey' })).toBeTruthy();
    expect(screen.getByText('Recorded answers')).toBeTruthy();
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
    expect(screen.getByRole('group', { name: /Rows/ })).toBeTruthy();
    expect(screen.getByText('Add a variable to Rows.')).toBeTruthy();
  });

  it('runs a recorded analysis and shows it in the Report', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    await user.click(screen.getByRole('radio', { name: 'Expert' }));
    await user.click(within(screen.getByRole('navigation', { name: 'Analyses' })).getByRole('button', { name: /^Frequencies/ }));
    await user.click(screen.getByRole('button', { name: 'Add a variable to Variables' }));
    await user.keyboard('region{Enter}');
    await user.click(screen.getByRole('button', { name: 'Run Frequencies' }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(7));
    const last = screen.getAllByRole('article').at(-1)!;
    expect(within(last).getByText(/most common answer for Region/)).toBeTruthy();
    expect(within(last).getByRole('table', { name: 'Region' })).toBeTruthy();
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
    await user.click(screen.getByRole('radio', { name: 'Expert' }));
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

  it('removes a result with Undo, and only tells the engine once the toast closes', async () => {
    const user = userEvent.setup();
    const engine = recordedEngine(recording as unknown as Recording);
    const remove = vi.spyOn(engine, 'deleteResult');
    render(<App engine={engine} />);
    await screen.findByRole('grid');
    await user.keyboard('{Control>}3{/Control}');
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(6));
    const title = within(screen.getAllByRole('article')[0]!).getByRole('heading').textContent!;

    await user.click(screen.getByRole('button', { name: `Remove ${title}` }));
    expect(screen.getAllByRole('article').length).toBe(5);
    expect(remove).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Undo' }));
    expect(screen.getAllByRole('article').length).toBe(6);
    expect(within(screen.getAllByRole('article')[0]!).getByRole('heading').textContent).toBe(title);

    await user.click(screen.getByRole('button', { name: `Remove ${title}` }));
    await user.keyboard('{Control>}z{/Control}');
    expect(screen.getAllByRole('article').length).toBe(6);

    await user.click(screen.getByRole('button', { name: `Remove ${title}` }));
    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(remove).toHaveBeenCalledOnce();
    expect(screen.getAllByRole('article').length).toBe(5);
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

  it('walks from a question to the recommended test in Basic mode, and runs it', async () => {
    const user = userEvent.setup();
    start();
    await screen.findByRole('grid');
    await user.click(screen.getByRole('button', { name: /^Analyse/ }));
    expect(screen.getByRole('radio', { name: 'Basic' }).getAttribute('aria-checked')).toBe('true');
    expect(screen.getByRole('heading', { name: 'What do you want to find out?', level: 1 })).toBeTruthy();

    await user.click(screen.getByRole('button', { name: /^Compare groups/ }));
    expect(screen.getByRole('heading', { name: 'Compare groups', level: 1 })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Add a variable to What you measured' }));
    await user.keyboard('score{Enter}');
    await user.click(screen.getByRole('button', { name: 'Add a variable to The groups' }));
    await user.keyboard('gender{Enter}');
    await user.click(screen.getByRole('button', { name: 'Look at these variables' }));

    expect(screen.getByRole('heading', { name: 'Check these variables first', level: 1 })).toBeTruthy();
    expect(screen.getByRole('combobox', { name: /How .*gender.* is measured/i })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Find the right test' }));

    const best = await screen.findByRole('region', { name: /t-test/i });
    expect(within(best).getByText('Recommended')).toBeTruthy();
    await user.click(within(best).getByRole('button', { name: /^Run / }));
    await waitFor(() => expect(screen.getAllByRole('article').length).toBe(7));
  });

  it('carries a Basic recommendation into Expert, and keeps Basic’s place on the way back', async () => {
    const user = userEvent.setup();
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
    await user.click(within(best).getByRole('button', { name: 'Adjust settings in Expert' }));

    expect(screen.getByRole('radio', { name: 'Expert' }).getAttribute('aria-checked')).toBe('true');
    expect(screen.getByText('Ready to run.')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /^Remove / }).length).toBeGreaterThanOrEqual(2);

    await user.click(screen.getByRole('radio', { name: 'Basic' }));
    expect(screen.getByRole('heading', { name: 'The test that fits', level: 1 })).toBeTruthy();
    expect(localStorage.getItem('tally.mode')).toBe('basic');
  });
});
