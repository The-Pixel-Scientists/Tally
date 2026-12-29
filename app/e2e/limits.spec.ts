// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A stock list beside its reorder levels, and unpaid bills beside how many
// days late each is: what is wanted of either is one press away.

import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

async function open(page: Page, name: string, lines: string[]) {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: `${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(lines.join('\n')) });
  await expect(page.getByText(`Opened ${name}.csv:`)).toBeVisible(); // and not a file of that name left by another test
  await page.keyboard.press('Control+2');
}

async function add(page: Page, slot: number, option: RegExp) {
  await page.getByRole('button', { name: /^Add (a variable|another)/ }).nth(slot).click();
  await page.getByRole('option', { name: option }).first().click();
  await page.keyboard.press('Escape');
}

test('which of the stock is at its reorder level', async ({ page }) => {
  const rows = Array.from({ length: 60 }, (_, i) => `Item ${i},${['Paper', 'Ink', 'Pens'][i % 3]},${(i * 7) % 90},${[20, 10, 40, 5][i % 4]}`);
  const low = rows.filter((r) => Number(r.split(',')[2]) <= Number(r.split(',')[3])).length;
  await open(page, 'e2e shelves', ['Item,Category,In stock,Reorder level', ...rows]);
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await add(page, 0, /In stock/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await expect(page.getByText(`In stock has Reorder level beside it, and ${low} of these 60 are at or below it.`)).toBeVisible();
  await page.getByRole('button', { name: 'See which are at or below it' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Frequencies' }).click();
  await expect(page.getByText(/% of the 60 cases with an answer have “Yes” for In stock at or below Reorder level/)).toBeVisible();
  // ... and then which ones, a line for each.
  await page.getByRole('button', { name: 'List which ones they are' }).click();
  await expect(page.getByText(/of the 60 cases \(.*%\) say “Yes” to In stock at or below Reorder level/)).toBeVisible();
});

test('what is owed, added up by how late it is', async ({ page }) => {
  const rows = Array.from({ length: 80 }, (_, i) => `${'ABCDEFGH'[i % 8]} Ltd,${Math.max(0, ((i * 11) % 150) - 30)},${100 + i * 3.5}`);
  await open(page, 'e2e debtors', ['Customer,Days overdue,Amount outstanding (£)', ...rows]);
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await add(page, 0, /Amount outstanding/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await page.getByRole('button', { name: 'Add it up by how late it is' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: /^Run / }).first().click();
  await expect(page.getByText(/Added together, Amount outstanding comes to £19,060/)).toBeVisible();
  await expect(page.getByRole('cell', { name: '31 to 60' }).or(page.getByRole('rowheader', { name: '31 to 60' })).first()).toBeVisible();
});

test('which tasks are overdue today, by who has them', async ({ page }) => {
  const day = (away: number) => new Date(Date.now() + away * 86_400_000).toISOString().slice(0, 10);
  const rows = Array.from({ length: 60 }, (_, i) => `Task ${i},${['Ana', 'Ben', 'Cat'][i % 3]},${day((i - 30) * 3 - 1)},${['Complete', 'In progress', 'Not started', 'Cancelled'][i % 4]}`);
  await open(page, 'e2e todo', ['Task,Owner,Due date,Status', ...rows]);
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await add(page, 0, /Due date/);
  await add(page, 1, /Owner/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await expect(page.getByText(/of these 60 have a day before today under Due date, and do not say “Complete” or “Cancelled” under Status/)).toBeVisible();
  await page.getByRole('button', { name: 'See which are overdue' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Crosstabs' }).click();
  await expect(page.getByText(/For Overdue on .*, the share answering “Yes”/).first()).toBeVisible();
});

test('what each event made, once its costs are taken off', async ({ page }) => {
  const rows = Array.from({ length: 30 }, (_, i) => `Event ${i},${['Quiz', 'Run'][i % 2]},${500 + 31 * i},${900 - 11 * i}`);
  await open(page, 'e2e events', ['Event,Kind,Income (£),Costs (£)', ...rows]);
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await add(page, 0, /Income/);
  await add(page, 1, /Kind/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await expect(page.getByText(/Income less Costs is £6,270 over these 30, and 10 of them cost more than they took/)).toBeVisible();
  await page.getByRole('button', { name: 'Work out what was left' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: /^Run / }).first().click();
  await expect(page.getByText(/Added together, Income less costs comes to £6,270/)).toBeVisible();
});
