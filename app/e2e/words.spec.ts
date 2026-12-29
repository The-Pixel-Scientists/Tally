// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Words the person gives: what the numbers in the data stand for, asked for by
// the data check and the guide, and a note in the Report closed by mistake.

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

  // Somebody who never looked there is asked on the way to a test.
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await page.getByRole('button', { name: /^Add a variable to What you measured/ }).click();
  await page.getByRole('option', { name: 'Age' }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Add a variable to The groups/ }).click();
  await page.getByRole('option', { name: 'Region' }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await expect(page.getByText('Nothing here says what 1, 2, 3 and 4 mean, so the result can only show the numbers.')).toBeVisible();
  await page.getByRole('button', { name: 'Say what the numbers in Region mean' }).click();
  await expect(page.getByLabel('Label for value 1')).toBeFocused();
  await page.keyboard.type('North');
  for (const name of ['South', 'East', 'West']) {
    await page.keyboard.press('Enter');
    await page.keyboard.press('Enter');
    await page.keyboard.type(name);
  }
  await page.keyboard.press('Control+Enter');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByText('Numbers that stand for something')).toHaveCount(0);
});

test('a note closed by a slip of the Escape key can be had back', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const rows = Array.from({ length: 40 }, (_, i) => `${20 + ((i * 7) % 50)}`);
  await page.locator('input[type=file]').first().setInputFiles({ name: 'ages.csv', mimeType: 'text/csv', buffer: Buffer.from(['Age', ...rows].join('\n')) });
  await expect(page.getByRole('heading', { name: 'ages', exact: false }).first()).toBeVisible();
  await page.keyboard.press('Control+3');
  await page.getByRole('button', { name: /^Template/ }).click();
  await page.getByRole('menuitem', { name: /^Methods note/ }).click();
  await page.getByRole('button', { name: 'Note', exact: true }).click();
  const box = page.getByRole('textbox', { name: 'New note' });
  await expect(box).toBeFocused();
  await page.keyboard.type('Ask Sam who the oldest is.');
  await page.keyboard.press('Escape');
  await expect(box).toHaveCount(0);
  await page.getByRole('button', { name: 'Put it back' }).click();
  await expect(box).toHaveText('Ask Sam who the oldest is.');
  await expect(box).toBeFocused();
  await page.keyboard.type(' Then write it up.');
  await page.keyboard.press('Control+Enter');
  await expect(page.getByText('Ask Sam who the oldest is. Then write it up.')).toBeVisible();
});
