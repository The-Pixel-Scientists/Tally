// SPDX-License-Identifier: AGPL-3.0-or-later
//
// An export for each month, opened at once, is one table in parts: one press
// puts them together, with a variable that says which each case is from.

import { expect, test } from '@playwright/test';

const month = (name: string, rows: string[]) => ({ name: `till ${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(['Day,Shop,Sales', ...rows].join('\n')) });

test('files opened at once with the same headings are put together in one press', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles([
    month('February', ['2025-02-01,Leeds,12.5', '2025-02-02,York,9']),
    month('January', ['2025-01-01,Leeds,10', '2025-01-02,York,11.5', '2025-01-03,York,8']),
  ]);
  await expect(page.getByText('These 2 files have the same headings, so they can be one file.')).toBeVisible();
  await page.getByRole('button', { name: 'Put them together' }).click();
  await expect(page.getByRole('heading', { name: 'till', level: 1 })).toBeVisible();
  await expect(page.getByText('5 cases', { exact: true })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: /Month/ })).toBeVisible();
  await expect(page.getByRole('gridcell', { name: 'January' }).first()).toBeVisible();
});

test('files that hold different things are only opened', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles([
    month('May', ['2025-05-01,Leeds,12.5']),
    { name: 'people.csv', mimeType: 'text/csv', buffer: Buffer.from('Name,Age\nAnn,41\nBo,38') },
  ]);
  await expect(page.getByRole('heading', { name: 'people', level: 1 })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Put them together' })).toHaveCount(0);
});
