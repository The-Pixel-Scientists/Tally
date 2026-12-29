// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A row for each member with the day they joined and the day they left: the
// guide offers to count how many there were at a time.

import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

const day = (at: number) => new Date(Date.UTC(2022, 0, 10 + at)).toISOString().slice(0, 10);
// Forty join, one every ten days; every fourth leaves 100 days after.
const TEXT = ['Name,Date joined,Date left,Kind', ...Array.from({ length: 40 }, (_, i) => `Member ${i + 1},${day(i * 10)},${i % 4 ? '' : day(i * 10 + 100)},${i % 2 ? 'Adult' : 'Child'}`)].join('\n');

test('two dates give how many members there were at a time', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e club.csv', mimeType: 'text/csv', buffer: Buffer.from(TEXT) });
  await expect(page.getByRole('heading', { name: 'e2e club', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^See how many there were at a time/ }).click();
  await page.getByRole('button', { name: 'Look at these variables' }).click();

  // The other thing two dates can say is offered once, not twice.
  await expect(page.getByText('How long each one lasted')).toBeVisible();
  await expect(page.getByRole('button', { name: /^Work out the days/ })).toHaveCount(1);
  await settled(page);

  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run How many at a time' }).click();
  await expect(page.getByText(/In all, 40 began and 10 ended\./)).toBeVisible();
  await expect(page.getByRole('row', { name: /^Jan 2022 0 3 0 3$/ })).toBeVisible();
  await settled(page);
});
