// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The method in R beside the Python under a result: chosen by keyboard, kept
// for the next visit, and clear in both colour schemes.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const NAME = 'e2e method';

test('the method under a result can be read in R', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ name, path, token }) => {
      const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
      const ask = async (method: string, to: string, body?: unknown) => {
        const r = await fetch(`/engine${to}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(await r.text());
        return r.json();
      };
      const listed = async () => ((await ask('GET', '/files')) as { files: { id: string; name: string }[] }).files.filter((f) => f.name === name);
      for (const old of await listed()) await ask('DELETE', `/files/${old.id}`);
      await ask('POST', '/files/open', { path, name });
      const id = (await listed())[0]!.id;
      await ask('POST', `/files/${id}/transform`, { op: 'weight', var: 'wt' });
      await ask('POST', `/files/${id}/run`, { procedure: 'means', spec: { slots: { vars: ['score1'], by: ['region'] }, options: {} } });
    },
    { name: NAME, path: resolve('../engine/tests/data/study.csv'), token: TOKEN },
  );
  const show = async () => {
    await page.reload();
    const own = page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) });
    await own.click();
    await expect(own).toHaveAttribute('aria-current', 'true');
    await page.keyboard.press('Control+3');
    await page.getByText('The method in Python or R').click();
  };
  await show();
  await expect(page.getByText('import pandas as pd')).toBeVisible();
  await page.getByRole('button', { name: 'R', exact: true }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'R', exact: true })).toBeFocused();
  await expect(page.getByText('svydesign(ids = ~1, weights = ~wt, data = df)')).toBeVisible();
  await show();
  await expect(page.getByText('library(survey)')).toBeVisible();
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    await settled(page);
    const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
    if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/method-${colorScheme}.png` });
  }
});
