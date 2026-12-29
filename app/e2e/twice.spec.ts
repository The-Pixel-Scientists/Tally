// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A form filled in before a course and again after it, in two files: Tally
// says that they are the same people, puts each one's answers side by side
// and shows how they changed, with the real engine.

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';

import { settled } from './settled.ts';

const SURE = ['Not at all sure', 'Slightly sure', 'Fairly sure', 'Very sure', 'Completely sure'];
const NAMES = Array.from({ length: 40 }, (_, i) => `${['Ann', 'Ben', 'Cat', 'Dev'][i % 4]} ${['Lee', 'Khan', 'Roy', 'Bell', 'Shah', 'Cole', 'Ward', 'Hale', 'Nash', 'Pugh'][Math.floor(i / 4)]}`);
const form = (gain: number) =>
  [
    'Your name,How sure are you of using a spreadsheet?,How sure are you of writing a report?',
    ...NAMES.slice(gain * 3, 36 + gain * 2).map((name, i) => `${gain && i % 5 === 0 ? name.toLowerCase() : name},${SURE[Math.min(4, (NAMES.indexOf(name) % 3) + gain * (i % 4 ? 1 : 2))]},${SURE[(NAMES.indexOf(name) * 7) % 5]}`),
  ].join('\n');

async function add(page: Page) {
  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Combine and reshape files/ }).click();
  await page.getByRole('menuitem', { name: /^Add cases or variables from another file/ }).click();
}

test('the same people before and after a course are compared person by person', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  for (const [name, gain] of [['e2e course three months later', 1], ['e2e course after', 1], ['e2e course before', 0]] as const) {
    await page.locator('input[type=file]').first().setInputFiles({ name: `${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(form(gain)) });
    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible();
  }
  await add(page);
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'From' }).selectOption({ label: 'e2e course after (35 cases, 3 variables)' });
  await expect(dialog.getByText(/^33 of the 35 people there are in this file too, by “Your name”\./)).toBeVisible();
  await settled(page);
  expect((await new AxeBuilder({ page }).include('[role=dialog]').analyze()).violations).toEqual([]);
  await dialog.getByRole('button', { name: 'Put their answers side by side' }).click();
  await expect(dialog.getByText('Ann Pugh and Ben Pugh have no match here, so they are left out.')).toBeVisible();
  await dialog.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(dialog).toBeHidden();

  // A third time goes in beside the two, with its own name.
  await add(page);
  await dialog.getByRole('combobox', { name: 'From' }).selectOption({ label: 'e2e course three months later (35 cases, 3 variables)' });
  await dialog.getByRole('button', { name: 'Put their answers side by side' }).click();
  await dialog.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(dialog).toBeHidden();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^See how each person changed, from before to three months later/ }).click();
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Change for each person' }).click();
  await expect(page.getByText(/^For the same people, “How sure are you of using a spreadsheet\?” went up by more than chance would easily give, both from Before to After and from Before to Three months later\./)).toBeVisible();
  await expect(page.getByRole('row', { name: /^How sure are you of writing a report\? Three months later .* 0 33 0 33$/ })).toBeVisible();
});
