// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A file removed by mistake is not lost: it waits a week with its results,
// and comes back with them, also after Tally has been closed.

import { expect, test } from '@playwright/test';

test('a removed file comes back with its steps, also after a restart, by keyboard', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const text = ['age,site', ...Array.from({ length: 30 }, (_, i) => `${20 + i},${'ab'[i % 2]}`)].join('\n');
  await page.locator('input[type="file"]').first().setInputFiles({ name: 'e2e removed.csv', mimeType: 'text/csv', buffer: Buffer.from(text) });
  await expect(page.getByRole('heading', { name: 'e2e removed' })).toBeVisible();
  await page.keyboard.press('Control+k');
  await page.keyboard.type('Compute a variable');
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Compute a variable' });
  await dialog.getByLabel('Into').fill('older');
  await dialog.getByLabel('Formula').fill('age + 1');
  await dialog.getByRole('button', { name: 'Compute' }).click();
  await expect(page.getByRole('tab', { name: /^Steps/ })).toHaveText('Steps (1)');

  const listed = page.getByRole('complementary').getByRole('button', { name: /^e2e removed/ });
  await listed.focus();
  await page.keyboard.press('Delete');
  const said = page.getByText('Removed e2e removed and its results. You can bring them back for 7 days.');
  await expect(said).toBeVisible();
  await expect(listed).toHaveCount(0);
  await expect(said).toHaveCount(0, { timeout: 15_000 });
  await expect(page.getByRole('button', { name: /^Removed files/ })).toBeVisible();

  await page.reload();
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.getByRole('button', { name: /^Removed files/ }).focus();
  await page.keyboard.press('Enter');
  const back = page.getByRole('dialog', { name: 'Removed files' }).getByRole('button', { name: 'Bring back e2e removed' }).first();
  await back.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'e2e removed' })).toBeVisible();
  await expect(page.getByRole('tab', { name: /^Steps/ })).toHaveText('Steps (1)');
});
