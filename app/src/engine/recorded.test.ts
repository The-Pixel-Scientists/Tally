// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import recording from '../../fixtures/recorded-engine.json';
import { parseCsv } from './csv.ts';
import { recordedEngine } from './recorded.ts';
import type { Recording } from './recorded.ts';

const sample = recording as unknown as Recording;
const engine = () => recordedEngine(sample);
const FILE = sample.file.id;

describe('recorded engine', () => {
  it('lists the sample file and its 55 analyses', async () => {
    const e = engine();
    expect((await e.files()).map((f) => f.name)).toEqual(['Sample survey']);
    expect((await e.catalogue()).procedures).toHaveLength(55);
  });

  it('pages through cases, repeating the hundred it recorded', async () => {
    const w = await engine().rows(FILE, { offset: 150, limit: 10, first: 1, count: 2 });
    expect(w.cols).toEqual(['region', 'gender']);
    expect(w.rows).toHaveLength(10);
    expect(w.rows[0]).toEqual(sample.rows.rows[50]!.slice(1, 3));
    expect(w.total).toBe(600);
  });

  it('replays a recorded analysis and keeps it', async () => {
    const e = engine();
    const before = (await e.results(FILE)).length;
    const { result } = await e.run(FILE, { procedure: 'crosstabs', slots: { rows: ['worry'], cols: ['gender'] }, options: {} });
    expect(result.title).toBe('Crosstabs');
    expect(await e.results(FILE)).toHaveLength(before + 1);
  });

  it('says plainly when an analysis has no recording', async () => {
    await expect(engine().run(FILE, { procedure: 'anova_oneway', slots: {}, options: {} })).rejects.toThrow(/replaying recorded answers/);
  });

  it('drops the weight finding once a weight is set', async () => {
    const e = engine();
    expect((await e.check(FILE)).findings.map((f) => f.id)).toContain('weight_not_set');
    await e.transform(FILE, { op: 'weight', var: 'wt' });
    expect((await e.check(FILE)).findings.map((f) => f.id)).not.toContain('weight_not_set');
  });

  it('opens a CSV the person chooses and pages through it', async () => {
    const e = engine();
    const file = await e.upload(new File(['a,b,when\n1,x,2026-01-02\n2,,2026-02-03\n'], 'tiny.csv', { type: 'text/csv' }));
    expect(file.name).toBe('tiny');
    expect(file.variables.map((v) => [v.name, v.type])).toEqual([
      ['a', 'number'],
      ['b', 'text'],
      ['when', 'date'],
    ]);
    const w = await e.rows(file.id, { offset: 0, limit: 100 });
    expect(w.rows).toEqual([
      [1, 'x', '2026-01-02'],
      [2, null, '2026-02-03'],
    ]);
    expect((await e.files()).map((f) => f.name)).toEqual(['Sample survey', 'tiny']);
  });
});

describe('parseCsv', () => {
  it('guesses measures as a first look would', () => {
    const { file } = parseCsv('id,sex,score,rating\n1,1,10.5,3\n2,2,11.25,5\n3,1,9,1\n4,2,12,4\n', 'x.csv', 'X');
    expect(file.variables.map((v) => v.measure)).toEqual(['ordinal', 'nominal', 'scale', 'ordinal']);
    expect(file.variables[2]!.decimals).toBe(2);
  });

  it('keeps a column with any text in it as text', () => {
    const { file, rows } = parseCsv('code\n1\nA2\n', 'x.csv', 'X');
    expect(file.variables[0]!.type).toBe('text');
    expect(rows).toEqual([['1'], ['A2']]);
  });

  it('refuses a file with no header row', () => {
    expect(() => parseCsv('', 'x.csv', 'X')).toThrow(/no header row/);
  });
});
