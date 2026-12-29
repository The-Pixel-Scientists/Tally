// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A form's answers downloaded again a week later: only the new people come
// into the file already worked on, that work is done to them too, and the
// Report runs again on them all, with the real engine.

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

const USED = ['Bus', 'Train', 'Walking'];
const row = (i: number) => `2025/11/${String(1 + Math.floor(i / 6)).padStart(2, '0')} 9:00:${10 + (i % 50)} am GMT,${['North', 'South'][i % 2]},"${(i >= 45 ? ['Scooter', 'Bus'] : USED.filter((_, k) => (i + k) % (k + 2) !== 0)).join(', ')}"`;
const csv = (people: number, region = 'Region') => [`Timestamp,${region},Which of these do you use?`, ...Array.from({ length: people }, (_, i) => row(i))].join('\n');

const month = (day: string, people: number) => ['Timestamp,Region,Which of these do you use?', ...Array.from({ length: people }, (_, i) => row(i).replace('2025/11', day))].join('\n');

test('what was done to one month is done to the next, and its Report run again', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const open = async (name: string, day: string, people: number) => {
    await page.locator('input[type=file]').first().setInputFiles({ name: `${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(month(day, people)) });
    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible();
  };
  await open('e2e buses in June', '2025/06', 42);
  await page.getByRole('tab', { name: /^Data check/ }).click();
  await page.getByRole('button', { name: 'Make a tick for each answer' }).click();
  await expect(page.getByText(/now has a tick for each of 3 answers/)).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe/ }).click();
  await page.getByRole('button', { name: /^Add a variable to/ }).first().click();
  await page.getByRole('option', { name: /Add all 3/ }).click();
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Multiple response' }).click();
  await expect(page.getByRole('article', { name: 'Multiple response' })).toBeVisible();

  await open('e2e buses in July', '2025/07', 36);
  await expect(page.getByText('This has the same questions as e2e buses in June')).toBeVisible();
  await settled(page);
  expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/same-work.png` });
  await page.getByRole('button', { name: 'Do the same here' }).click();
  await expect(page.getByText(/^The change made to e2e buses in June is made here too\./)).toBeVisible();
  await expect(page.getByText('Ran 1 analysis from e2e buses in June on e2e buses in July.')).toBeVisible();
  await expect(page.getByRole('article', { name: 'Multiple response' }).getByRole('row', { name: /^Bus / })).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/same-work-done.png` });
});

test('two months put together have the same done to both, and the first question is what changed', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const open = async (name: string, day: string, people: number) => {
    await page.locator('input[type=file]').first().setInputFiles({ name: `${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(month(day, people)) });
    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible();
  };
  await open('e2e trains in March', '2025/03', 42);
  await page.getByRole('tab', { name: /^Data check/ }).click();
  await page.getByRole('button', { name: 'Make a tick for each answer' }).click();
  await expect(page.getByText(/now has a tick for each of 3 answers/)).toBeVisible();
  // Another test's file has these headings too, so this one is chosen by its name.
  await open('e2e trains in April', '2025/04', 36);
  await page.getByRole('button', { name: /^e2e trains in March/ }).click();
  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Combine and reshape files/ }).click();
  await page.getByRole('menuitem', { name: /^Add cases or variables from another file/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'From' }).selectOption({ label: 'e2e trains in April (36 cases, 3 variables)' });
  await expect(dialog.getByText('The change you made here is made to the added cases too.')).toBeVisible();
  await dialog.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(dialog).toBeHidden();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^See what changed from e2e trains in March to e2e trains in April/ }).click();
  await expect(page.getByRole('button', { name: 'Remove wave' })).toBeVisible();
  await page.getByRole('button', { name: 'Add a variable to Variables to describe' }).click();
  await page.getByRole('option', { name: /Add all 3/ }).click();
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await expect(page.getByRole('button', { name: /^Run / }).first()).toBeVisible();
  await settled(page);
  expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  await page.getByRole('button', { name: 'Run Change between waves' }).click();
  await expect(page.getByRole('article', { name: 'Change between waves' }).getByRole('row', { name: /Walking/ }).first()).toBeVisible();
});

test('a later download brings only what is new into the file already worked on', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const clean = async () => {
    await settled(page);
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  };
  const open = (name: string, people: number, region?: string) => page.locator('input[type=file]').first().setInputFiles({ name, mimeType: 'text/csv', buffer: Buffer.from(csv(people, region)) });

  await open('e2e weekly.csv', 40);
  await expect(page.getByRole('heading', { name: 'e2e weekly', level: 1 })).toBeVisible();
  await page.getByRole('tab', { name: /^Data check/ }).click();
  await page.getByRole('button', { name: 'Make a tick for each answer' }).click();
  await expect(page.getByText(/now has a tick for each of 3 answers/)).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe/ }).click();
  await page.getByRole('button', { name: /^Add a variable to/ }).first().click();
  await page.getByRole('option', { name: /Add all 3/ }).click();
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Multiple response' }).click();
  await expect(page.getByRole('article', { name: 'Multiple response' })).toBeVisible();

  await open('e2e weekly later.csv', 60, 'Which region are you in?');
  await expect(page.getByText('This looks like e2e weekly, downloaded again later')).toBeVisible();
  await clean();
  await page.getByRole('button', { name: 'Bring in what is new' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('radio', { name: /^Only what is new in it/ })).toBeChecked();
  await expect(dialog.getByText('20 new cases are added below the 40 that are here already, and the file will have 60.')).toBeVisible();
  await expect(dialog.getByText('Nobody here had given this answer before: “Scooter”.')).toBeVisible();
  await expect(dialog.getByText('“Which region are you in?” has the answers of Region from the people who were here, so it is taken as that question in other words.')).toBeVisible();
  await clean();
  await dialog.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('heading', { name: 'e2e weekly', level: 1 })).toBeVisible();
  await expect(page.getByText(/20 new cases brought in/)).toBeVisible();

  await page.keyboard.press('Control+3');
  await page.getByRole('button', { name: /^Run again/ }).first().click();
  await expect(page.getByRole('article', { name: 'Multiple response' }).getByRole('row', { name: /^Scooter 15/ })).toBeVisible();
});
