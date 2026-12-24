// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A result says how it was worked out: the weight, base, selection and split
// it used (#18), and every notice, heading and text the engine sent with it.

import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { StoreProvider } from '../app/store.tsx';
import recording from '../../fixtures/recorded-engine.json';
import { recordedEngine } from '../engine/recorded.ts';
import type { Recording } from '../engine/recorded.ts';
import type { Result } from '../engine/types.ts';
import { ResultCard, contextWords } from './ResultCard.tsx';

const base: Result = {
  id: 'r1',
  at: '2026-12-20T20:00:00Z',
  title: 'Frequencies',
  procedure: 'frequencies',
  blocks: [],
  code: '',
  script: '',
  spec: { slots: { vars: ['region'] }, options: {} },
  seconds: 0.2,
};

describe('How a result was worked out', () => {
  it('puts the weight, its design, the base, the selection and the split in words', () => {
    expect(contextWords({ weight: 'w', strata: 'region', cluster: 'school', base: 'asked', filter: 'age >= 18', split: ['gender'] })).toEqual([
      'weighted by w (strata region, clusters school)',
      'percentages of everyone asked',
      'cases selected: age >= 18',
      'split by gender',
    ]);
    expect(contextWords({ weight: 'n', kind: 'frequency', filter: null, split: [] })).toEqual(['cases counted by n']);
    expect(contextWords({ weight: null, filter: null, split: [] })).toEqual([]);
    expect(contextWords(undefined)).toEqual([]);
  });

  it('shows them under the title, with the notices, headings and text the engine sent', () => {
    const result: Result = {
      ...base,
      context: { weight: 'w', filter: 'age >= 18', split: [] },
      blocks: [
        { type: 'notice', level: 'warn', text: 'This analysis has no weighted form, so the weight (w) was not used here.' },
        { type: 'heading', text: 'By region' },
        { type: 'text', text: 'Each region in turn.' },
        { type: 'notice', level: 'info', text: 'Cases with no answer are left out.' },
      ],
    };
    render(
      <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
        <ResultCard result={result} highlight={false} onDelete={() => {}} />
      </StoreProvider>,
    );
    expect(screen.getByText('weighted by w · cases selected: age >= 18')).toBeTruthy();
    expect(screen.getByText('This analysis has no weighted form, so the weight (w) was not used here.')).toBeTruthy();
    expect(screen.getByRole('heading', { level: 3, name: 'By region' })).toBeTruthy();
    expect(screen.getByText('Each region in turn.')).toBeTruthy();
    expect(screen.getByText('Cases with no answer are left out.')).toBeTruthy();
  });

  it('gives the method in R beside the Python, and keeps to the language chosen', () => {
    const show = (id: string, r?: string) => (
      <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
        <ResultCard result={{ ...base, id, code: `python_${id}`, r, blocks: [] }} highlight={false} onDelete={() => {}} />
      </StoreProvider>
    );
    render(
      <>
        {show('one', 'r_one')}
        {show('two', 'r_two')}
        {show('three')}
      </>,
    );
    expect(screen.getByText('python_one')).toBeTruthy();
    expect(screen.getAllByText('The method in Python or R')).toHaveLength(2);
    expect(screen.getAllByText('The method in Python')).toHaveLength(1);
    const r = screen.getAllByRole('button', { name: 'R', hidden: true });
    expect(r).toHaveLength(2);
    fireEvent.click(r[0]!);
    expect(r[1]!.getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByText('r_one')).toBeTruthy();
    expect(screen.getByText('r_two')).toBeTruthy();
    expect(screen.getByText('python_three')).toBeTruthy(); // no R for this one yet
    fireEvent.click(screen.getAllByRole('button', { name: 'Python', hidden: true })[1]!);
    expect(screen.getByText('python_one')).toBeTruthy();
  });

  it('puts a version 2 chart under its headline and subtitle, with its source under it', () => {
    globalThis.ResizeObserver ??= class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
    const result: Result = {
      ...base,
      blocks: [
        {
          type: 'chart',
          chart: {
            kind: 'bar', title: 'region', x_label: 'region', y_label: '%', categories: ['North', 'South'], series: [{ name: 'Valid percent', values: [55, 45] }], stacked: false, horizontal: false, suffix: '%', decimals: 1,
            version: 2, headline: 'More people live in the North', subtitle: 'study; weighted by wt', footer: { source: 'study', n: 600 },
          },
        },
      ],
    };
    render(
      <StoreProvider engine={recordedEngine(recording as unknown as Recording)}>
        <ResultCard result={result} highlight={false} onDelete={() => {}} />
      </StoreProvider>,
    );
    const figure = screen.getByRole('figure');
    expect(figure.querySelector('figcaption')!.textContent).toMatch(/^More people live in the Northstudy; weighted by wtregion/);
    expect(screen.getByText('Source: study · N = 600')).toBeTruthy();
  });
});
