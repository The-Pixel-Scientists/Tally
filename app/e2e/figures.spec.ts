// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A saved project holds the Report's figures for a document to take, its
// charts drawn, and the same analysis run again keeps its place (#407).

import { execFileSync } from 'node:child_process';
import { copyFileSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

const NAME = 'e2e figures';

interface Figures {
  format: string;
  results: Record<string, { title: string; tables: Record<string, { cells: Record<string, Record<string, string>> }>; charts: Record<string, { svg: string | null; description: string }>; made: { in_words: string } }>;
}

test('saving a project writes its figures, and running again changes them in place', async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const engine = <T>(method: string, path: string, body?: unknown) =>
    page.evaluate(
      async ({ method, path, body, token }) => {
        const r = await fetch(`/engine${path}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${await r.text()}`);
        return r.json();
      },
      { method, path, body, token: TOKEN },
    ) as Promise<T>;
  for (const old of (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files.filter((f) => f.name === NAME)) await engine('DELETE', `/files/${old.id}`);
  const { file } = await engine<{ file: { id: string } }>('POST', '/files/open', { path: resolve('../engine/tests/data/study.csv'), name: NAME });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'gender', label: 'Gender', values: { 1: 'Women', 2: 'Men' }, measure: 'nominal' });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['gender'] }, options: {} } });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'means', spec: { slots: { vars: ['score1'], by: ['gender'] }, options: {} } });
  // The window has no dialog to choose a place in, so the engine gives the project one first.
  const path = info.outputPath('figures.tally');
  await engine('POST', `/files/${file.id}/save`, { path });
  await page.reload();
  const own = page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Control+3');
  await expect(page.getByRole('article', { name: 'Frequencies' }).getByRole('cell', { name: '600' }).first()).toBeVisible();

  const save = async (kept: string) => {
    // The message of the save before may still be up, so it is this one's own answer that says it is done.
    const saved = page.waitForResponse((r) => r.url().endsWith('/save') && r.request().method() === 'POST');
    await page.keyboard.press('Control+s');
    expect((await saved).ok()).toBe(true);
    await expect(page.getByText('Saved figures.tally.').last()).toBeVisible();
    // For trying them in Quoin.
    if (process.env['TALLY_SHOTS']) copyFileSync(path, resolve(process.env['TALLY_SHOTS'], kept));
    return JSON.parse(execFileSync('python3', ['-I', '-c', 'import sys, zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read("figures.json"))', path], { encoding: 'utf-8' })) as Figures;
  };
  const before = await save('before.tally');
  expect(before.format).toBe('tally-figures');
  const counts = Object.values(before.results).find((r) => r.title === 'Frequencies')!;
  expect(counts.tables['Gender']!.cells['Women']!['Count']).toBe('287');
  const [chart] = Object.values(counts.charts);
  expect(chart!.svg).toMatch(/^<svg /);
  expect(chart!.description).not.toBe('');

  await engine('POST', `/files/${file.id}/transform`, { op: 'select', expr: 'age >= 30' });
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await page.getByRole('button', { name: 'Run all again' }).click();
  await expect(page.getByText('Ran 2 analyses again.')).toBeVisible();
  const after = await save('after.tally');
  expect(Object.keys(after.results)).toEqual(Object.keys(before.results));
  const id = Object.keys(before.results).find((k) => before.results[k] === counts)!;
  expect(after.results[id]!.tables['Gender']!.cells['Women']!['Count']).not.toBe('287');
  expect(after.results[id]!.made.in_words).toContain('age is 30 or more');
  expect(Object.values(after.results[id]!.charts)[0]!.svg).not.toBe(chart!.svg);
});

test('a chart is copied and saved with the words round it', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const post = <T>(path: string, body: unknown) =>
    page.evaluate(
      async ({ path, body, token }) => (await fetch(`/engine${path}`, { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json(),
      { path, body, token: TOKEN },
    ) as Promise<T>;
  const name = 'e2e copied chart';
  const { file } = await post<{ file: { id: string } }>('/files/open', { path: resolve('../engine/tests/data/study.csv'), name });
  await post(`/files/${file.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['gender'] }, options: { chart: true } } });
  await page.reload();
  const own = page.getByRole('button', { name: new RegExp(`^${name} \\d`) }).last();
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Control+3');
  const chart = page.getByRole('article', { name: 'Frequencies' }).locator('figure').first();
  await chart.getByRole('button', { name: 'Copy chart' }).click();
  await expect(chart.getByRole('button', { name: 'Copied' })).toBeVisible();
  const wide = await page.evaluate(async () => (await createImageBitmap(await (await navigator.clipboard.read())[0]!.getType('image/png'))).width);
  expect(wide).toBeGreaterThan(900);

  await chart.getByRole('button', { name: 'Save chart' }).click();
  const saved = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: /SVG picture/ }).click();
  const svg = readFileSync((await (await saved).path())!, 'utf8');
  expect(svg).toContain(`Source: ${name}`);
  for (const word of (await chart.locator('figcaption > span').first().innerText()).split(/\s+/)) expect(svg).toContain(word);
});
