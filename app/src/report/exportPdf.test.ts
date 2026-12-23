// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The PDF export fills in the charts the engine leaves for the page (#96).

import { describe, expect, it, vi } from 'vitest';

import type { Chart } from '@tally/charts';
import type { ReportBlocks } from '../engine/client.ts';
import type { Result } from '../engine/types.ts';
import type { Engine } from '../engine/client.ts';
import { chartReport, exportPdf, withCharts } from './exportPdf.ts';
import { exportLook } from './theme.ts';
import type { ReportTheme, ThemeScheme } from './theme.ts';

const invoke = vi.hoisted(() => vi.fn());
vi.mock('@tauri-apps/api/core', () => ({ invoke }));

const bar: Chart = { kind: 'bar', title: 'Counts', x_label: '', y_label: '', categories: ['a'], series: [{ name: 'n', values: [1] }], suffix: '', decimals: 0 } as Chart;
const result = { id: 'r1', blocks: [{ type: 'text', text: 'x' }, { type: 'chart', chart: bar }] } as unknown as Result;

describe('PDF export', () => {
  it('puts each chart in by its key, drops the key, and marks a chart it cannot draw', () => {
    const report: ReportBlocks = {
      title: 'Output',
      blocks: [
        { kind: 'heading', level: 1, text: 'Counts' },
        { kind: 'chart', key: 'r1/1', svg: '', description: 'A bar chart.' },
        { kind: 'chart', key: 'r9/0', svg: '', description: 'Gone.', caption: 'Lost chart' },
      ],
    };
    const draw = vi.fn(() => ({ svg: '<svg/>', width: 1, height: 1 }));
    const out = withCharts(report, [result], draw);
    expect(draw).toHaveBeenCalledWith(bar, expect.anything(), undefined, '#ffffff');
    expect(out.blocks).toEqual([
      { kind: 'heading', level: 1, text: 'Counts' },
      { kind: 'chart', svg: '<svg/>', description: 'A bar chart.' },
      { kind: 'note', text: '[Chart: Lost chart]' },
    ]);
  });

  it('marks a chart whose drawing fails rather than failing the export', () => {
    const report: ReportBlocks = { title: 'Output', blocks: [{ kind: 'chart', key: 'r1/1', svg: '', description: 'A bar chart.' }] };
    const out = withCharts(report, [result], () => {
      throw new Error('no');
    });
    expect(out.blocks).toEqual([{ kind: 'note', text: '[Chart: A bar chart.]' }]);
  });

  it('makes one chart a page of its own, titled by its headline, with its description and source (#25)', () => {
    const chart = { ...bar, headline: 'Most said a', footer: { source: 'Survey', n: 12 } } as Chart;
    const report = chartReport(chart, '<svg/>');
    expect(report.title).toBe('Most said a');
    expect(report.subtitle).toBe('Counts');
    expect(report.blocks).toEqual([{ kind: 'chart', svg: '<svg/>', description: expect.stringMatching(/./), source: 'Source: Survey · N = 12' }]);
  });

  it('sends the theme to the shell, and says which of its typefaces could not be used (#335)', async () => {
    const scheme = { ink: '#14213d', muted: '#4a5568', grid: '#e2e8f0', paper: '#ffffff', accent: '#0b5d6b', mark: '#14213d', series: Array(8).fill('#1f5fa8'), diverge: ['#b8430b', '#e8e6e1', '#1f5fa8'] } as ThemeScheme;
    const theme: ReportTheme = { name: 'Harbour', light: scheme, dark: scheme, type: { body: 'Source Sans 3', headings: 'Locked Serif' } };
    const engine = { reportBlocks: async () => ({ title: 'Output', blocks: [] }) } as unknown as Engine;
    invoke.mockImplementation(async (command: string) => (command === 'check_fonts' ? [{ name: 'Source Sans 3', problem: 'missing' }, { name: 'Locked Serif', problem: 'locked' }] : '/a/out.pdf'));
    const made = await exportPdf(engine, 'f', [], '/a/out.pdf', exportLook(theme));
    expect(invoke).toHaveBeenCalledWith('export_pdf', { path: '/a/out.pdf', standard: 'tagged', report: { title: 'Output', blocks: [], theme: { ink: '#14213d', muted: '#4a5568', grid: '#e2e8f0', paper: '#ffffff', accent: '#0b5d6b', body: 'Source Sans 3', headings: 'Locked Serif' } } });
    expect(invoke).toHaveBeenCalledWith('check_fonts', { names: ['Source Sans 3', 'Locked Serif'] });
    expect(made.path).toBe('/a/out.pdf');
    expect(made.notes).toEqual([expect.stringMatching(/^Source Sans 3 is not on this computer/), expect.stringMatching(/^Locked Serif does not allow itself/)]);
    // Fairfold sends no theme and asks about no fonts.
    invoke.mockClear();
    expect((await exportPdf(engine, 'f', [], '/a/out.pdf', exportLook(undefined))).notes).toEqual([]);
    expect(invoke).toHaveBeenCalledTimes(1);
    expect(invoke.mock.calls[0]![1].report).not.toHaveProperty('theme');
  });
});
