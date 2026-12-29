// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Sales by month and product: both groupings are chosen at once, the days are
// put together by month, and one table has the totals of each.

import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

const day = (at: number) => new Date(Date.UTC(2026, 0, 3 + at)).toISOString().slice(0, 10);
const TEXT = ['Date,Product,Total', ...Array.from({ length: 120 }, (_, i) => `${day(i)},${['Mugs', 'Cards', 'Prints'][i % 3]},£${[9.5, 2.75, 18][i % 3]!.toFixed(2)}`)].join('\n');

test('an amount is added up by month and product in one table', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e sales.csv', mimeType: 'text/csv', buffer: Buffer.from(TEXT) });
  await expect(page.getByRole('heading', { name: 'e2e sales', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  const add = async (slot: number, name: RegExp) => {
    await page.getByRole('button', { name: /^Add (a variable|another)/ }).nth(slot).click();
    await page.getByRole('option', { name }).click();
    await page.keyboard.press('Escape');
  };
  await add(0, /Total/);
  await add(1, /Product/);
  await add(1, /Date/);
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: /^Group Date by month/ }).first().click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Totals and means' }).click();
  await expect(page.getByRole('row', { name: /^Total 110\.00 380\.00 720\.00 1,210\.00$/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /^Jan 2026 / }).first()).toBeVisible();
  await settled(page);
});

test('this year is set beside last over the months both have', async ({ page }) => {
  const sales = ['Date,Total', ...Array.from({ length: 400 }, (_, i) => `${new Date(Date.UTC(2025, 0, 1 + i)).toISOString().slice(0, 10)},£${i < 365 ? 10 + (i % 2) : 12 + (i % 2)}.00`), ...Array.from({ length: 40 }, () => '2025-02-02,£5.50')].join('\n');
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e years.csv', mimeType: 'text/csv', buffer: Buffer.from(sales) });
  await expect(page.getByRole('heading', { name: 'e2e years', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  for (const [slot, name] of [[0, /Total/], [1, /Date/]] as const) {
    await page.getByRole('button', { name: /^Add (a variable|another)/ }).nth(slot).click();
    await page.getByRole('option', { name }).click();
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Set 2025 beside 2026' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Totals and means' }).click();
  await expect(page.getByText(/^Over the 2 months that both years have, 2026 came to £/)).toBeVisible();
  await expect(page.getByRole('columnheader', { name: '2026 less 2025' })).toBeVisible();
  await settled(page);
});
