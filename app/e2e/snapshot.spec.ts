// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A Fairfold warehouse snapshot, opened as a person would (#39): choose the
// file, choose a table, and the awards are there with the names of their
// programmes and amounts in pounds.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { settled } from './settled.ts';

test('opens a table of a Fairfold snapshot', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles(resolve('../engine/tests/data/northfield-warehouse-snapshot.sql'));

  const dialog = page.getByRole('dialog', { name: 'Choose a table to open' });
  await expect(dialog.getByRole('radio', { name: /^Awards One/ })).toBeChecked();
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).include('[role=dialog]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'snapshot-choose.png') });

  await dialog.getByRole('button', { name: 'Open awards' }).click();
  await expect(page.getByRole('heading', { name: 'Awards (northfield)', level: 1 })).toBeVisible();
  await expect(page.getByRole('gridcell', { name: 'Youth work' }).first()).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'snapshot-awards.png') });
});
