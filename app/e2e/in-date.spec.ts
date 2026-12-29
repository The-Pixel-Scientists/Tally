// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A training matrix, with the day each certificate runs out, and a job's
// candidates by the stage each reached: what is asked of them is a yes or a no.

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

test('who is in date for three courses, at one press', async ({ page }) => {
  const day = (away: number) => new Date(Date.now() + away * 86_400_000).toISOString().slice(0, 10);
  const rows = Array.from({ length: 40 }, (_, i) => `Staff ${i},${['Days', 'Nights'][i % 2]},${day(i % 4 === 0 ? -40 - i : 40 + i)},${i % 5 === 0 ? '' : day(i % 2 === 0 ? -40 - i : 40 + i)},${day(i % 10 === 0 ? -40 - i : 40 + i)}`);
  await open(page, 'e2e training', ['Name,Team,Fire safety expires,First aid expires,Lifting expires', ...rows]);
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await add(page, 0, /Fire safety/);
  await add(page, 0, /First aid/);
  await add(page, 0, /Lifting/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await expect(page.getByText(/are the days things run out\..* 8 have no date/)).toBeVisible();
  await page.getByRole('button', { name: 'Work out which are in date, with no date as a no' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Share saying yes' }).click();
  await expect(page.getByText(/“Yes” was most common for Lifting in date on .* \(90%\) and least for First aid in date on .* \(40%\)/)).toBeVisible();
});

test('everybody who got as far as being shortlisted, and not only those who stopped there', async ({ page }) => {
  const rows = Array.from({ length: 80 }, (_, i) => `C${i},${['Female', 'Male'][i % 2]},${['Applied', 'Shortlisted', 'Appointed', 'Applied', 'Interviewed'][i % 5]}`);
  await open(page, 'e2e recruitment', ['Candidate,Gender,Stage reached', ...rows]);
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await add(page, 0, /Stage reached/);
  await add(page, 1, /Gender/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await page.getByRole('button', { name: 'Got to “Shortlisted” or further' }).click();
  await expect(page.getByText('Stage reached: Shortlisted or further', { exact: true })).toBeVisible();
});

test('repairs done by their target date, a yes or a no', async ({ page }) => {
  const day = (n: number) => new Date(Date.UTC(2025, 0, 1 + n)).toISOString().slice(0, 10);
  const rows = Array.from({ length: 40 }, (_, i) => `J${i},${['Plumbing', 'Roofing'][i % 2]},${day(i + 7)},${day(i + 7 + (i % 4 === 0 ? 3 : -2))}`);
  await open(page, 'e2e repairs', ['Job,Trade,Target date,Completed', ...rows]);
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await add(page, 0, /Completed/);
  await add(page, 1, /Trade/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await page.getByRole('button', { name: 'On time, yes or no' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: /^Run / }).first().click();
  await expect(page.getByText(/For Completed by Target date, .*100% among “Roofing”.* 50% among “Plumbing”/)).toBeVisible();
});

test('the contracts that end in the next three months, and which they are', async ({ page }) => {
  const day = (away: number) => new Date(Date.now() + away * 86_400_000).toISOString().slice(0, 10);
  const rows = Array.from({ length: 40 }, (_, i) => `C${100 + i},Firm ${'ABCDE'[i % 5]},${day(i * 15 - 295)},${1000 * (i + 1)}`);
  await open(page, 'e2e contracts', ['Contract ref,Supplier,End date,Annual value (£)', ...rows]);
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await add(page, 0, /^(?!Every variable).*End date/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await expect(page.getByText(/End date is the day each comes to an end/)).toBeVisible();
  await page.getByRole('button', { name: /^See the 6 that run out in the next 3 months/ }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Frequencies' }).click();
  await page.getByRole('button', { name: 'List which ones they are' }).click();
  await expect(page.getByText(/6 of the 40 cases \(15%\) say “Yes” to Ends from /)).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Supplier' })).toBeVisible();
});

test('who was done lately enough from the day it was last done, by one press and by the Change menu', async ({ page }) => {
  const day = (away: number) => new Date(Date.now() + away * 86_400_000).toISOString().slice(0, 10);
  const rows = Array.from({ length: 40 }, (_, i) => `${i + 1} Mill Lane,${['North', 'South'][i % 2]},${i % 10 === 9 ? '' : day(-20 * i - 1)}`);
  await open(page, 'e2e boilers', ['Address,Area,Last service', ...rows]);
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await add(page, 0, /^(?!Every variable).*Last service/);
  await page.getByRole('button', { name: /^Look at/ }).click();
  await expect(page.getByText(/Last service is the day something was last done\..* 4 have no date, and are counted as not done/)).toBeVisible();
  await page.getByRole('button', { name: 'See which were in the last 12 months' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Frequencies' }).click();
  await expect(page.getByText(/45\.0% of the 40 cases with an answer have “Yes” for Last service in the 12 months to/)).toBeVisible();

  await page.keyboard.press('Control+1');
  await page.getByRole('button', { name: /^Change/ }).click();
  await page.getByRole('menuitem', { name: /^Dates and times/ }).click();
  await page.getByRole('menuitem', { name: 'What is in date, or was done lately' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: /^Add/ }).first().click();
  await page.getByRole('option', { name: /Last service/ }).first().click();
  await page.keyboard.press('Escape');
  await dialog.getByRole('radio', { name: 'The day it was last done' }).check();
  await dialog.getByRole('radio', { name: '6 months' }).check();
  await dialog.getByRole('button', { name: 'Make a yes or no' }).click();
  await expect(page.getByText(/made: whether each was done in the 6 months to .* 4 cases with no date are left out/)).toBeVisible();
});
