// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A result says when its file has moved on, and is run again in its place
// with the real engine (#399).

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const NAME = 'e2e moved on';

test('a filter turned on is said beside each result, and both are run again and put back', async ({ page }) => {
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
  await page.reload();
  const own = page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Control+3');
  const counts = page.getByRole('article', { name: 'Frequencies' });
  await expect(counts.getByRole('cell', { name: '600' }).first()).toBeVisible();
  await expect(page.getByText(/ (is|are) out of date,/)).toBeHidden();

  await engine('POST', `/files/${file.id}/transform`, { op: 'select', expr: 'age >= 30' });
  // The window reads its file again when it gets the focus.
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(counts.getByText('The file has changed since this was run: the filter is now: age is 30 or more.')).toBeVisible();
  await expect(page.getByText('2 results are out of date, because the file has changed since they were run.')).toBeVisible();
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'out-of-date.png') });

  await page.getByRole('button', { name: 'Run all again' }).click();
  await expect(page.getByText('Ran 2 analyses again.')).toBeVisible();
  await expect(page.getByText(/ (is|are) out of date,/)).toBeHidden();
  await expect(counts.getByText('cases selected: age is 30 or more').first()).toBeVisible();
  await expect(counts.getByRole('cell', { name: '600' })).toHaveCount(0);
  await expect(counts).toBeFocused();
  await page.getByRole('button', { name: 'Undo', exact: true }).last().click();
  await expect(counts.getByRole('cell', { name: '600' }).first()).toBeVisible();
  await expect(page.getByText(/^2 results are out of date/)).toBeVisible();

  // The same once its message has gone, by the key.
  await page.getByRole('button', { name: 'Run all again' }).click();
  await expect(counts.getByRole('cell', { name: '600' })).toHaveCount(0);
  while (await page.getByRole('button', { name: 'Dismiss' }).count()) await page.getByRole('button', { name: 'Dismiss' }).last().click();
  await page.keyboard.press('Control+z');
  await expect(page.getByText('Put back the results from before they were run again.')).toBeVisible();
  await expect(counts.getByRole('cell', { name: '600' }).first()).toBeVisible();

  // A variable with another name is still the one a result is about.
  await page.getByRole('button', { name: 'Run all again' }).click();
  await expect(page.getByText(/ (is|are) out of date,/)).toBeHidden();
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'gender', rename: 'sex' });
  await engine('POST', `/files/${file.id}/transform`, { op: 'variable', name: 'score1', rename: 'wellbeing' });
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByText('The file has changed since this was run: score1 is now called wellbeing.')).toBeVisible();
  await expect(page.getByText(/^1 result is out of date/)).toBeVisible();
  await page.getByRole('button', { name: /^Run (it )?again/ }).first().click();
  await expect(page.getByText('Ran 1 analysis again.')).toBeVisible();
  await expect(page.getByText(/ (is|are) out of date,/)).toBeHidden();
  await expect(page.getByRole('article', { name: /means/i }).getByText('wellbeing').first()).toBeVisible();
});
