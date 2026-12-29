// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Who did not attend is one answer of three. One press makes it a yes or a
// no, and the guide carries on with that.

import { expect, test } from '@playwright/test';

test('one answer of several becomes a yes or a no, and is compared', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const clinics = ['Physio', 'Podiatry', 'Diabetes'];
  const rows = Array.from({ length: 180 }, (_, i) => `${i % 5 === 0 || (i % 3 === 0 && i % 2 === 0) ? 'Did not attend' : i % 7 === 0 ? 'Cancelled' : 'Attended'},${clinics[i % 3]}`);
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e appointments.csv', mimeType: 'text/csv', buffer: Buffer.from(['Outcome,Clinic', ...rows].join('\n')) });
  await expect(page.getByRole('button', { name: /^e2e appointments/ }).first()).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  for (const name of [/Outcome/, /Clinic/]) {
    await page.getByRole('button', { name: /^Add a variable/ }).first().click();
    await page.getByRole('option', { name }).first().click();
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: /^Look at these/ }).click();
  await expect(page.getByText('Is it one answer you are asking about?')).toBeVisible();
  await page.getByRole('button', { name: '“Did not attend”, yes or no' }).click();
  await expect(page.getByText('Outcome: Did not attend', { exact: true })).toBeVisible();
  await expect(page.getByText('Is it one answer you are asking about?')).toBeHidden();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Crosstabs' }).click();
  await expect(page.getByRole('article', { name: 'Crosstabs' }).getByText(/For Outcome: Did not attend, the share answering “Yes”/)).toBeVisible();
});
