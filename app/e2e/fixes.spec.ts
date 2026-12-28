// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The data check's fixes made by one press, and taken back by one.

import { expect, test } from '@playwright/test';

test('every fix the data check offers is made by one button, and one Undo takes them all back', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const rows = Array.from({ length: 40 }, (_, i) => `${(i % 28) + 1}/3 ${String((i % 12) + 6).padStart(2, '0')}:15,${36 + (i % 9) / 10}°,${100 + i}/${60 + (i % 20)},${50 + i} kg`);
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e fixes.csv', mimeType: 'text/csv', buffer: Buffer.from(['When,Temp,BP,Weight', ...rows].join('\n')) });
  await expect(page.getByRole('heading', { name: 'e2e fixes' })).toBeVisible();
  await page.getByRole('tab', { name: /^Data check/ }).click();
  const all = page.getByRole('button', { name: /^Make (both|all \d) fixes$/ });
  await all.focus();
  await page.keyboard.press('Enter');
  const said = page.getByRole('status').filter({ hasText: /\d fixes made\./ });
  await expect(said).toBeVisible();
  await expect(all).toHaveCount(0);
  await expect(page.getByText(/^Nothing to raise|to look at across/)).toBeFocused();
  const steps = page.getByRole('tab', { name: /^Steps/ });
  await expect(steps).toHaveText('Steps (3)');
  await said.getByRole('button', { name: 'Undo' }).click();
  await expect(steps).toHaveText('Steps');
  await expect(all).toBeVisible();
  await page.getByRole('status').getByRole('button', { name: 'Redo' }).click();
  await expect(steps).toHaveText('Steps (3)');
  await expect(all).toHaveCount(0);
});
