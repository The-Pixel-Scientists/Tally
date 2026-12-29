// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Two buildings' meter readings, one below the other, and a journey's mileage
// at both ends: added together they mean nothing, and what is between them does.
// Then a holiday let's bookings, some of them cancelled and all of them added up.

import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

async function lookAt(page: Page, name: string, lines: string[], adds: [number, RegExp][]) {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: `${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(lines.join('\n')) });
  await expect(page.getByText(`Opened ${name}.csv:`)).toBeVisible(); // and not a file of that name left by another test
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  for (const [slot, option] of adds) {
    await page.getByRole('button', { name: /^Add (a variable|another)/ }).nth(slot).click();
    await page.getByRole('option', { name: option }).first().click();
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: /^Look at/ }).click();
}

const run = async (page: Page) => {
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Totals and means' }).click();
};

test('readings of two meters become what each building used', async ({ page }) => {
  const months = Array.from({ length: 12 }, (_, i) => `2025-${String(i + 1).padStart(2, '0')}-28`);
  const rows = months.flatMap((day, i) => [`Library,${day},${5000 + 100 * i}`, `Town Hall,${day},${90000 + 300 * i}`]);
  await lookAt(page, 'e2e meters', ['Building,Read on,Meter reading (kWh)', ...rows], [[0, /Meter reading/], [1, /Building/]]);
  await expect(page.getByText(/only ever goes up for each Building, as a meter does/)).toBeVisible();
  await page.getByRole('button', { name: 'Work out what was used' }).click();
  await expect(page.getByText('Used between readings (kWh)', { exact: true })).toBeVisible();
  await run(page);
  await expect(page.getByText(/Used between readings comes to 4,400\skWh over 22 cases\. The most is from “Town Hall” \(3,300\skWh, 75%\)/)).toBeVisible();
});

test('the mileage at the start and the end becomes the distance driven', async ({ page }) => {
  const rows = Array.from({ length: 24 }, (_, i) => `${['Ann', 'Bob'][i % 2]},${20000 + 150 * i},${20000 + 150 * i + (i % 2 ? 40 : 10) + i}`);
  await lookAt(page, 'e2e mileage', ['Driver,Start mileage,End mileage', ...rows], [[0, /Start mileage/], [0, /End mileage/], [1, /Driver/]]);
  await page.getByRole('button', { name: 'Work out the distance' }).click();
  await expect(page.getByText('Distance driven', { exact: true })).toBeVisible();
  await expect(page.getByText('Start mileage', { exact: true })).toBeHidden();
  await run(page);
  await expect(page.getByText(/Distance driven comes to 876 over 24 cases\. The most is from “Bob” \(624, 71%\)/)).toBeVisible();
});

test('the cancelled bookings are left out of the takings at one press', async ({ page }) => {
  const rows = Array.from({ length: 40 }, (_, i) => `${['Barn', 'Cottage'][i % 2]},£${200 + 10 * i}.00,${i % 5 === 4 ? 'Cancelled' : 'Confirmed'}`);
  await lookAt(page, 'e2e bookings', ['Property,Total,Status', ...rows], [[0, /Total/], [1, /Property/]]);
  await expect(page.getByText('8 of the 40 rows are “Cancelled” under Status, and their Total (£3,320 in all) would be counted with the rest.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Leave out the 8 that are “Cancelled”' }).click();
  await run(page);
  await expect(page.getByText(/Total comes to £12,480 over 32 cases/)).toBeVisible();
});

test('what an application asked for is counted once, however many marked it', async ({ page }) => {
  const rows = Array.from({ length: 36 }, (_, i) => `APP${Math.floor(i / 3)},${['North', 'South'][Math.floor(i / 3) % 2]},Panel ${'ABC'[i % 3]},£${5000 + 500 * Math.floor(i / 3)}`);
  await lookAt(page, 'e2e grants', ['Application,Region,Reviewer,Amount asked for', ...rows], [[0, /Amount asked for/], [1, /Region/]]);
  await expect(page.getByText(/£279,000 over 36 rows, where the 12 of them come to £93,000/)).toBeVisible();
  await page.getByRole('button', { name: 'Count it once for each Application' }).click();
  await run(page);
  await expect(page.getByText(/once for each Application comes to £93,000 over 12 cases/)).toBeVisible();
});

test('marks from three judges become a list of who came top', async ({ page }) => {
  const rows = Array.from({ length: 24 }, (_, i) => `Bake ${i + 1},${['Cake', 'Bread'][i % 2]},${3 + (i % 6)},${4 + (i % 5)},${3 + ((i * 5) % 7)}`);
  await lookAt(page, 'e2e bakes', ['Entry,Class,Judge 1,Judge 2,Judge 3', ...rows], [[0, /Judge 1/], [0, /Judge 2/], [0, /Judge 3/]]);
  await page.getByRole('button', { name: 'Work out the average for each entry' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Means' }).click();
  await expect(page.getByText(/Average of the 3 marks is highest for “Bake \d+” \(.*, and lowest for “Bake \d+”/).first()).toBeVisible();
  await expect(page.getByText(/looks like a name or a case number/)).toHaveCount(0);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/judges.png` });
});
