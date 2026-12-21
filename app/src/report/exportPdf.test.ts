// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The PDF export fills in the charts the engine leaves for the page (#96).

import { describe, expect, it, vi } from 'vitest';

import type { Chart } from '@tally/charts';
import type { ReportBlocks } from '../engine/client.ts';
import type { Result } from '../engine/types.ts';
import { chartReport, withCharts } from './exportPdf.ts';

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
});
