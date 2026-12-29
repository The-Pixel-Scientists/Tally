// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The checks of an audit, each a yes or a no: the guide puts them in one
// table, asks for the standard they should come up to and can do without one.

import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

const CHECKS = ['Allergies recorded', 'Weight recorded', 'Letter sent in two days'];
const TEXT = [['Ward', ...CHECKS].join(','), ...Array.from({ length: 60 }, (_, i) => [`Ward ${'ABC'[i % 3]}`, i < 2 ? 'No' : 'Yes', i % 10 < 7 ? 'Yes' : 'No', i < 5 ? 'N/A' : i < 15 ? 'No' : 'Yes'].join(','))].join('\n');

test('the checks of an audit share a table and are held against a standard', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e audit.csv', mimeType: 'text/csv', buffer: Buffer.from(TEXT) });
  await expect(page.getByRole('heading', { name: 'e2e audit', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  for (const check of CHECKS) {
    if ((await page.getByRole('option').count()) === 0) await page.getByRole('button', { name: /^Add (a variable|another)/ }).first().click();
    await page.getByRole('option', { name: check }).click();
  }
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();

  // A standard there need not be: nothing is asked for twice.
  const run = page.getByRole('button', { name: 'Run Share saying yes' });
  await expect(page.getByRole('spinbutton', { name: 'Standard to come up to (%)' })).toHaveValue('');
  await run.click();
  await expect(page.getByText('“Yes” was most common for Allergies recorded (97%) and least for Weight recorded (70%).')).toBeVisible();

  await page.keyboard.press('Control+2');
  await page.getByRole('spinbutton', { name: 'Standard to come up to (%)' }).fill('85');
  await run.click();
  await expect(page.getByText(/^1 of 3 comes up to the standard of 85%\. Furthest below it: Weight recorded \(70%\)/)).toBeVisible();
  await expect(page.getByRole('row', { name: /^Weight recorded 42 60 70\.0% .* Below$/ })).toBeVisible();
  await settled(page);
});
