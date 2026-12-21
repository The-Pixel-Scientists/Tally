// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Moving through a chart by keyboard (#89).

import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, expect, it, vi } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import type { Chart } from '@tally/charts';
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
