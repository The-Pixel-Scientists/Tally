// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A file that holds several tables asks which to open, by keyboard, and each
// opens as a file of its own.

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { settled } from './settled.ts';

test('a workspace R saved offers its data frames, and opens the one chosen', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles('../engine/tests/data/workspace.RData');
  const dialog = page.getByRole('dialog', { name: 'Choose a data frame to open' });
  await expect(dialog.getByRole('radio', { name: /^towns.*3 rows/ })).toBeFocused();
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).include('[role=dialog]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await expect(dialog.getByRole('radio', { name: /^counts.*n, as_words/ })).toBeChecked();
  await dialog.getByRole('button', { name: 'Open data frame' }).press('Enter');
  await expect(page.getByRole('heading', { name: 'workspace (counts)', level: 1 })).toBeVisible();
  await expect(page.getByText('5 cases', { exact: true })).toBeVisible();
});

test('a database offers its tables and saved queries, and opens the one chosen', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles('../engine/tests/data/clinic.db');
  const dialog = page.getByRole('dialog', { name: 'Choose a table to open' });
  await expect(dialog.getByText('clinic.db is a database. Each of its tables opens as a file of its own. Open it again for another.')).toBeVisible();
  await expect(dialog.getByRole('radio', { name: /^patients.*12 rows/ })).toBeFocused();
  await expect(dialog.getByRole('radio', { name: /^long_visits.*A saved query/ })).toBeVisible();
  await dialog.getByRole('radio', { name: /^visits.*30 rows/ }).check();
  await dialog.getByRole('button', { name: 'Open table' }).click();
  await expect(page.getByRole('heading', { name: 'clinic (visits)', level: 1 })).toBeVisible();
  await expect(page.getByText('30 cases', { exact: true })).toBeVisible();
});
