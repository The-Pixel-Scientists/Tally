// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Moving through a chart by keyboard (#89).

import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import type { Chart } from '@tally/charts';
import { setReading } from '../app/reading.ts';
import { StoreProvider } from '../app/store.tsx';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import { ResultChart } from './ResultChart.tsx';

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia ??= vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} });
});

const bar = {
  kind: 'bar',
  title: 'worry by gender',
  x_label: 'worry',
  y_label: '%',
  categories: ['Yes', 'No', 'Unsure'],
  series: [
    { name: 'Women', values: [60, 30, 10] },
    { name: 'Men', values: [50, 35, 15] },
  ],
  stacked: false,
  horizontal: false,
  suffix: '%',
  decimals: 0,
} as Chart;

it('steps through the values with the arrow keys and says each one', async () => {
  const user = userEvent.setup();
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <ResultChart chart={bar} />
    </StoreProvider>,
  );
  const chart = screen.getByRole('group', { name: /worry by gender\. Use the arrow keys/ });
  await user.tab();
  expect(document.activeElement).toBe(chart);
  expect(screen.getByText('Yes, Women: 60%. 1 of 3.')).toBeTruthy();
  await user.keyboard('{ArrowRight}');
  expect(screen.getByText('No, Women: 30%. 2 of 3.')).toBeTruthy();
  await user.keyboard('{ArrowDown}');
  expect(screen.getByText('No, Men: 35%. 2 of 3.')).toBeTruthy();
  await user.keyboard('{End}');
  expect(screen.getByText('Unsure, Men: 15%. 3 of 3.')).toBeTruthy();
  await user.keyboard('{ArrowRight}{Home}');
  expect(screen.getByText('Yes, Men: 50%. 1 of 3.')).toBeTruthy();
});

it('says under the chart what the letters over its bars mean', () => {
  const said = 'Groups that share a letter did not differ in the Tukey HSD comparisons.';
  const means = { ...bar, series: [{ name: 'Mean', values: [6, 3, 1] }], letters: ['a', 'b', 'b'], letters_note: said } as Chart;
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <ResultChart chart={means} />
    </StoreProvider>,
  );
  expect(screen.getAllByText(said).some((x) => !x.closest('details'))).toBe(true);
});

it('draws a chart only once it comes near the window', async () => {
  let seen: ((entries: { isIntersecting: boolean }[]) => void) | undefined;
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(private report: (entries: { contentRect: { width: number } }[]) => void) {}
      observe() {
        this.report([{ contentRect: { width: 600 } }]);
      }
      disconnect() {}
    },
  );
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      constructor(report: (entries: { isIntersecting: boolean }[]) => void) {
        seen = report;
      }
      observe() {}
      disconnect() {}
    },
  );
  try {
    const { container } = render(
      <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
        <ResultChart chart={bar} />
      </StoreProvider>,
    );
    expect(container.querySelector('.tally-chart svg')).toBeNull();
    act(() => seen?.([{ isIntersecting: true }]));
    expect(container.querySelector('.tally-chart svg')).not.toBeNull();
  } finally {
    vi.unstubAllGlobals();
  }
});

it('grows the words of a chart with the text size', () => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(private report: (entries: { contentRect: { width: number } }[]) => void) {}
      observe() {
        this.report([{ contentRect: { width: 660 } }]);
      }
      disconnect() {}
    },
  );
  try {
    const { container } = render(
      <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
        <ResultChart chart={bar} />
      </StoreProvider>,
    );
    const drawn = () => {
      const svg = container.querySelector('.tally-chart svg')!;
      return [Number(svg.getAttribute('width')), Number(svg.getAttribute('viewBox')!.split(' ')[2])];
    };
    const [shown, wide] = drawn();
    expect(shown).toBe(wide);
    act(() => setReading({ size: 'largest' }));
    const [now, drawnFor] = drawn();
    expect(now! / drawnFor!).toBeCloseTo(1.375);
    expect(now).toBeLessThanOrEqual(660);
  } finally {
    act(() => setReading({ size: 'standard' }));
    vi.unstubAllGlobals();
  }
});

it('edits a chart: new words, a new order and a highlight, kept beside the chart the analysis drew (#87)', async () => {
  const user = userEvent.setup();
  const save = vi.fn(async () => true);
  const { rerender } = render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <ResultChart chart={bar} editing={{ edits: undefined, save }} />
    </StoreProvider>,
  );
  await user.click(screen.getByRole('button', { name: 'Edit chart' }));
  const dialog = screen.getByRole('dialog', { name: 'Edit chart' });
  expect(dialog).toBeTruthy();
  await user.type(screen.getByRole('textbox', { name: /Headline/ }), 'Most women worry');
  await user.click(screen.getByRole('button', { name: 'Move Unsure up' }));
  await user.click(screen.getByRole('checkbox', { name: 'Yes' }));
  await user.click(screen.getByRole('radio', { name: /Slide/ }));
  await user.click(screen.getByRole('button', { name: 'Save changes' }));
  expect(save).toHaveBeenCalledWith({ headline: 'Most women worry', order: ['Yes', 'Unsure', 'No'], highlight: ['Yes'], size: 'slide' });
  expect(screen.queryByRole('dialog')).toBeNull();

  // Edits naming a category the chart no longer has say so under it.
  rerender(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <ResultChart chart={bar} editing={{ edits: { headline: 'Most women worry', highlight: ['Maybe'] }, save }} />
    </StoreProvider>,
  );
  expect(screen.getByText('Most women worry')).toBeTruthy();
  expect(screen.getByText(/the highlight on “Maybe”, which this chart no longer has/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Edit chart (changed)' })).toBeTruthy();
});

it('takes every change back at once', async () => {
  const user = userEvent.setup();
  const save = vi.fn(async () => true);
  render(
    <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
      <ResultChart chart={bar} editing={{ edits: { title: 'Worry' }, save }} />
    </StoreProvider>,
  );
  await user.click(screen.getByRole('button', { name: 'Edit chart (changed)' }));
  await user.click(screen.getByRole('button', { name: 'Undo all changes' }));
  expect(save).toHaveBeenCalledWith(null);
});
