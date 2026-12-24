// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A table with several questions across the top, made in its dialog with the
// real engine and read on the page (#400).

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const NAME = 'e2e banner';

test('several questions stand side by side over the answers to others', async ({ page }) => {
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
  for (const old of (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files.filter((f) => f.name === NAME)) await engine('DELETE', `/files/${old.id}`);
  const { file } = await engine<{ file: { id: string } }>('POST', '/files/open', { path: resolve('../engine/tests/data/study.csv'), name: NAME });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'gender', label: 'Gender', values: { 1: 'Women', 2: 'Men' }, measure: 'nominal' });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'region', label: 'Region of the country', values: { 1: 'North', 2: 'South', 3: 'East', 4: 'West' }, measure: 'nominal' });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'worry', label: 'How worried are you about the weather where you live?', measure: 'nominal' });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'tables', spec: { slots: { rows: ['worry', 'q1'], cols: ['region', 'gender', 'q2'] }, options: { letters: 'bonferroni' } } });
  await page.reload();
  const own = page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Control+3');
  const result = page.getByRole('article', { name: 'Tables' });
  const table = result.getByRole('table');
  await expect(table.getByRole('columnheader', { name: 'Region of the country', exact: true })).toHaveAttribute('colspan', '4');
  await expect(table.getByRole('columnheader', { name: 'Gender', exact: true })).toHaveAttribute('colspan', '2');
  await expect(table.getByRole('columnheader', { name: /^How worried are you/ })).toBeVisible();
  await expect(table.getByRole('columnheader', { name: 'Women (A)' })).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/banner.png` });
  // Scrolled sideways, the answer and which figure it is both stay beside the figures (#417).
  const kind = table.getByRole('rowheader', { name: /^Column %/ }).first();
  const before = (await kind.boundingBox())!;
  const far = await table.evaluate((el) => {
    const box = el.parentElement!;
    box.scrollLeft = 200;
    return box.scrollLeft;
  });
  expect(far).toBeGreaterThan(50);
  await expect.poll(async () => Math.abs((await kind.boundingBox())!.x - before.x)).toBeLessThan(2);
  await settled(page);
  expect((await new AxeBuilder({ page }).include('article').analyze()).violations.map((v) => v.id)).toEqual([]);
});
