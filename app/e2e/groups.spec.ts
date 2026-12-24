// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One file for each group, with the real engine: the finished Report made
// again for each region, each in a file with that region's own figures.

import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

test('the Report is made again for each group, with its own figures', async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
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

  for (const old of (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files.filter((f) => f.name.startsWith('e2e groups'))) await engine('DELETE', `/files/${old.id}`);
  const { file } = await engine<{ file: { id: string } }>('POST', '/files/open', { path: resolve('../engine/tests/data/study.csv'), name: 'e2e groups' });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'region', label: 'Region', measure: 'nominal', values: { 1: 'North', 2: 'South', 3: 'East', 4: 'West' } });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['transport'] }, options: {} } });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'anova_oneway', spec: { slots: { vars: ['score1'], by: ['region'] }, options: {} } });
  await page.reload();
  const own = page.getByRole('button', { name: /^e2e groups \d/ });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Control+3');

  await page.getByRole('button', { name: /^Download/ }).first().click();
  await page.getByRole('menuitem', { name: /^One file for each group/ }).click();
  const dialog = page.getByRole('dialog', { name: 'One file for each group' });
  await dialog.getByRole('combobox', { name: 'A file for each group of' }).selectOption('region');
  await dialog.getByRole('checkbox', { name: 'West 118 cases' }).uncheck();
  await dialog.getByRole('combobox', { name: 'Make them as' }).selectOption('html');
  await settled(page);
  expect((await new AxeBuilder({ page }).include('[role=dialog]').analyze()).violations).toEqual([]);
  const saved = page.waitForEvent('download');
  await dialog.getByRole('button', { name: 'Make 3 files' }).click();
  const zip = info.outputPath('groups.zip');
  await (await saved).saveAs(zip);

  // The ANOVA compares the regions, so a report on one region goes without it, and says so.
  const done = page.getByRole('dialog', { name: 'Made 3 files.' });
  await expect(done.getByText('In “e2e groups by Region.zip”.')).toBeVisible();
  await expect(done.getByText(/^Left out for North, South, East\. One-way ANOVA/)).toBeVisible();
  await done.getByRole('button', { name: 'Close' }).click();
  const read = (script: string, ...args: string[]) => execFileSync('python3', ['-I', '-c', `import sys, zipfile\nz = zipfile.ZipFile(sys.argv[1])\n${script}`, zip, ...args], { encoding: 'utf-8' });
  expect(read('print(*z.namelist(), sep="\\n")').trim().split('\n')).toEqual(['e2e groups, North.html', 'e2e groups, South.html', 'e2e groups, East.html']);
  const south = read('sys.stdout.write(z.read(sys.argv[2]).decode())', 'e2e groups, South.html');
  // The Report itself is as it was.
  expect((await engine<{ results: unknown[] }>('GET', `/files/${file.id}/output`)).results).toHaveLength(2);
  // 80 of the South's 152 drive; everyone's figure is 303.
  await page.setContent(south);
  await expect(page.getByRole('heading', { level: 1, name: 'Region: South' })).toBeVisible();
  await expect(page.getByRole('row', { name: /^Car 80 / }).first()).toBeVisible();
  await expect(page.getByRole('img', { name: /^A bar chart of transport.*152 cases/ })).toBeVisible();
});
