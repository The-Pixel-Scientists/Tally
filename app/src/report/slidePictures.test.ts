// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every chart in the Report as a slide-sized picture (#101).

import { describe, expect, it, vi } from 'vitest';

import type { Chart } from '@tally/charts';
import type { Result } from '../engine/types.ts';
import { slidePictures } from './slidePictures.ts';

const bar = (title: string): Chart => ({ kind: 'bar', title, x_label: '', y_label: '', categories: ['a'], series: [{ name: 'n', values: [1] }], suffix: '', decimals: 0 }) as Chart;
const result = (id: string, charts: Chart[], extra: Partial<Result> = {}) =>
  ({ id, blocks: [{ type: 'text', text: 'x' }, ...charts.map((chart) => ({ type: 'chart', chart }))], ...extra }) as unknown as Result;

function names(zip: Uint8Array): string[] {
  const view = new DataView(zip.buffer);
  const end = zip.length - 22;
  let at = view.getUint32(end + 16, true);
  const out: string[] = [];
  for (let i = 0; i < view.getUint16(end + 10, true); i++) {
    const length = view.getUint16(at + 28, true);
    out.push(new TextDecoder().decode(zip.subarray(at + 46, at + 46 + length)));
    at += 46 + length;
  }
  return out;
}

describe('slide pictures', () => {
  it('numbers the charts in Report order, skips those left out, and adds their descriptions', async () => {
    const draw = vi.fn(async () => new Uint8Array([1, 2, 3]));
    const results = [result('r1', [bar('Ages: who/answered?')]), result('r2', [bar('Hidden')], { left_out: true }), result('r3', [bar('Regions')])];
    const made = await slidePictures(results, undefined, draw);
    expect(draw).toHaveBeenCalledTimes(2);
    expect(made.count).toBe(2);
    expect(made.missed).toEqual([]);
    expect(names(made.zip)).toEqual(['01 Ages_ who_answered_.png', '02 Regions.png', 'Descriptions.txt']);
  });

  it('says which charts it could not draw and makes the rest', async () => {
    const draw = vi.fn(async (chart: Chart) => {
      if (chart.title === 'Broken') throw new Error('no');
      return new Uint8Array([1]);
    });
    const made = await slidePictures([result('r1', [bar('Broken'), bar('Fine')])], undefined, draw);
    expect(made.missed).toEqual(['Broken']);
    expect(names(made.zip)).toEqual(['02 Fine.png', 'Descriptions.txt']);
  });

  it('refuses a Report with no charts', async () => {
    await expect(slidePictures([result('r1', [])], undefined, async () => new Uint8Array())).rejects.toThrow('no charts');
  });
});
