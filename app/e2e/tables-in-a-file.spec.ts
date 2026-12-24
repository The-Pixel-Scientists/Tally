// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A file that holds several tables asks which to open, by keyboard, and each
// opens as a file of its own.

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('a workspace R saved offers its data frames, and opens the one chosen', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles('../engine/tests/data/workspace.RData');
  const dialog = page.getByRole('dialog', { name: 'Choose a data frame to open' });
  await expect(dialog.getByRole('radio', { name: /^towns.*3 rows/ })).toBeFocused();
  const { violations } = await new AxeBuilder({ page }).include('[role=dialog]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await expect(dialog.getByRole('radio', { name: /^counts.*n, as_words/ })).toBeChecked();
  await dialog.getByRole('button', { name: 'Open data frame' }).press('Enter');
  await expect(page.getByRole('heading', { name: 'workspace (counts)', level: 1 })).toBeVisible();
  await expect(page.getByText('5 cases', { exact: true })).toBeVisible();
});
