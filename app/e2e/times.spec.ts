// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Before and after, in a file with a row for each time: Basic lays it out with
// a column for each and carries on to the paired test, with the real engine.

import { expect, test } from '@playwright/test';

test('a row for each time becomes a column for each, and the guide carries on', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const rows = Array.from({ length: 24 }, (_, i) => [`${501 + i},Before,${40 + (i % 9)}`, `${501 + i},After,${43 + (i % 7) + (i % 9)}`]).flat();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e pupils.csv', mimeType: 'text/csv', buffer: Buffer.from(['Pupil ID,When,Mark', ...rows].join('\n')) });
  await expect(page.getByRole('heading', { name: 'e2e pupils', level: 1 })).toBeVisible();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Compare the same people/ }).click();
  await page.getByRole('button', { name: 'Add a variable to Each time or condition, in order' }).click();
  await page.getByRole('option', { name: /Mark/ }).click();
  await page.getByRole('option', { name: /When/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Make a column for each time' }).click();
  await expect(page.getByRole('combobox', { name: /Mark: Before/ })).toBeVisible();
  await expect(page.getByRole('combobox', { name: /Mark: After/ })).toBeVisible();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Paired-samples t-test' }).click();
  await expect(page.getByRole('article', { name: 'Paired-samples t-test' }).getByText(/^For the same 24 cases, the average went from .* \(Mark: Before\) to .* \(Mark: After\): 24 went up, none went down and none stayed the same\./)).toBeVisible();
});
