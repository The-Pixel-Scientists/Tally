// SPDX-License-Identifier: AGPL-3.0-or-later
//
// SPSS syntax with the real engine: chosen as a file, looked at, used on the
// open data, and taken back in one step.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const SYNTAX = `* Labels for the clinic study.
GET DATA /TYPE=TXT /FILE='study.csv'.
VARIABLE LABELS region 'Region of the clinic'.
VALUE LABELS region 1 'North' 2 'South' 3 'East' 4 'West' /gender 1 'Women' 2 'Men'.
MISSING VALUES region (4).
RECODE age (LO THRU 39=1) (40 THRU 59=2) (60 THRU HI=3) INTO age_band.
VALUE LABELS age_band 1 'Under 40' 2 '40 to 59' 3 '60 and over'.
FREQUENCIES VARIABLES=age_band.
`;

test('SPSS syntax labels the open file, and one Undo takes it all back', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, path }) => {
      const engine = (method: string, to: string, body?: unknown) =>
        fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) }).then((r) => r.json());
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name === 'e2e syntax')) await engine('DELETE', `/files/${old.id}`);
      await engine('POST', '/files/open', { path, name: 'e2e syntax' });
    },
    { token: TOKEN, path: resolve('../engine/tests/data/study.csv') },
  );
  await page.reload();
  const own = page.getByRole('button', { name: /^e2e syntax \d/ });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');

  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Use SPSS syntax…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Use SPSS syntax' });
  await dialog.getByLabel('SPSS syntax file').setInputFiles({ name: 'labels.sps', mimeType: 'text/plain', buffer: Buffer.from(SYNTAX) });
  await expect(dialog.getByRole('region', { name: '5 commands Tally will use' })).toContainText('Values of 2 variables labelled.');
  await expect(dialog.getByRole('region', { name: '1 thing left out' })).toContainText('Line 8');
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).include('[role=dialog]').analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'syntax.png') });

  await dialog.getByRole('button', { name: 'Use the syntax' }).click();
  await expect(page.getByText('SPSS syntax used: 5 commands. 1 left out.')).toBeVisible();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('gridcell', { name: 'South' }).first()).toBeVisible();
  await expect(own).toContainText('23 variables');
  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(own).toContainText('22 variables');
});
