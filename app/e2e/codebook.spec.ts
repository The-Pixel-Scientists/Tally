// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Downloads from the Data workspace with the real engine: the codebook as a
// web page, with every variable, its labels, missing codes and counts, and the
// data as an SPSS file, opened again in Tally.

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

test('the codebook has every variable, its labels and its missing codes', async ({ page }, info) => {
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

  for (const old of (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files.filter((f) => f.name.startsWith('e2e codebook'))) await engine('DELETE', `/files/${old.id}`);
  const { file } = await engine<{ file: { id: string } }>('POST', '/files/open', { path: resolve('../engine/tests/data/study.csv'), name: 'e2e codebook' });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'region', label: 'Region', measure: 'nominal', values: { 1: 'North', 2: 'South', 3: 'East', 4: 'West' }, missing: [4] });
  await page.reload();
  const own = page.getByRole('button', { name: /^e2e codebook \d/ });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');

  await page.getByRole('button', { name: 'Download', exact: true }).click();
  await expect(page.getByRole('menu')).toBeVisible();
  await settled(page);
  expect((await new AxeBuilder({ page }).include('[role=menu]').analyze()).violations).toEqual([]);
  const saved = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: /^Web page/ }).click();
  const book = await saved;
  expect(book.suggestedFilename()).toBe('e2e codebook codebook.html');
  const path = info.outputPath('codebook.html');
  await book.saveAs(path);

  // An SPSS name cannot be "to", so the file is made with another and says so.
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'gender', rename: 'to' });
  await page.reload();
  await own.click();
  await page.getByRole('button', { name: 'Download', exact: true }).click();
  const data = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: /^SPSS file/ }).click();
  const sav = await data;
  expect(sav.suggestedFilename()).toBe('e2e codebook.sav');
  await expect(page.getByText('Downloaded e2e codebook.sav. SPSS does not take some of the names, so “to” is now “to_”.')).toBeVisible();
  const savPath = info.outputPath('data.sav');
  await sav.saveAs(savPath);
  const opened = await engine<{ file: { id: string } }>('POST', '/files/open', { path: savPath, name: 'e2e codebook from SPSS' });
  const { file: again } = await engine<{ file: { variables: { name: string }[] } }>('GET', `/files/${opened.file.id}`);
  expect(again.variables.find((v) => v.name === 'region')).toMatchObject({ label: 'Region', values: { 1: 'North', 2: 'South', 3: 'East', 4: 'West' }, missing: [4] });

  await page.setContent(readFileSync(path, 'utf-8'));
  await expect(page.getByRole('heading', { level: 1, name: 'Codebook' })).toBeVisible();
  await expect(page.getByText('File: e2e codebook. 600 cases, 22 variables.')).toBeVisible();
  await expect(page.getByRole('row', { name: /^region Region Number Nominal 482 118 0 4$/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /^1 North 173 / })).toBeVisible();
  await expect(page.getByRole('row', { name: /^4 West \(missing\) 118/ })).toBeVisible();
  await settled(page);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});
