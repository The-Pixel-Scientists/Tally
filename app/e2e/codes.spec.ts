// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Numbers that stand for something: the data check asks what each means, and
// the words go in from there with the keyboard alone.

import { expect, test } from '@playwright/test';

test('codes are given their words from the data check', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const rows = Array.from({ length: 40 }, (_, i) => `${i % 3 ? 2 : 1},${1 + (i % 4)},${20 + ((i * 7) % 50)}`);
  await page.locator('input[type=file]').first().setInputFiles({ name: 'club.csv', mimeType: 'text/csv', buffer: Buffer.from(['Gender,Region,Age', ...rows].join('\n')) });
  await expect(page.getByRole('heading', { name: 'club', exact: false }).first()).toBeVisible();
  await page.getByRole('tab', { name: /^Data check/ }).click();
  await expect(page.getByRole('heading', { name: 'Numbers that stand for something' })).toBeVisible();

  await page.getByRole('button', { name: 'Say what the numbers in Gender mean' }).click();
  await expect(page.getByLabel('Label for value 1')).toBeFocused();
  await page.keyboard.type('Man');
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  await page.keyboard.type('Woman');
  await page.keyboard.press('Control+Enter');
  await expect(page.getByRole('dialog')).toHaveCount(0);

  // Region is still to be named, and Gender is not.
  await expect(page.getByRole('button', { name: 'Say what the numbers in Gender mean' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Say what the numbers in Region mean' })).toBeVisible();
  // The button went with its finding, and the keyboard's place moved to the line that says what is left.
  await expect.poll(() => page.evaluate(() => document.activeElement?.tagName)).not.toBe('BODY');
  await page.getByRole('tab', { name: 'Cases' }).click();
  await expect(page.getByRole('gridcell', { name: 'Woman' }).first()).toBeVisible();
});
