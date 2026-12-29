// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Which cases to use, chosen from lists and never typed as a formula: the
// answers ticked, from and to, how many that leaves, the ones set aside in
// the table, and the words a report has for it.

import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

const rows = Array.from({ length: 60 }, (_, i) => `R${100 + i},${['Leeds', 'York', 'Hull'][i % 3]},${i % 10 === 0 ? '' : 20 + i},2026-0${1 + (i % 6)}-15,${i % 7}`);
// As long as a question often is, which a dialog must not grow wider for
const LONG = 'Thinking about your visit as a whole how likely are you to recommend it to a friend or to a member of your family';

async function fits(page: Page) {
  expect(await page.getByRole('dialog').evaluate((d) => [d, ...d.querySelectorAll('form, fieldset')].filter((x) => x.scrollWidth > x.clientWidth + 1).length)).toBe(0);
}

async function open(page: Page) {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e visits to towns.csv', mimeType: 'text/csv', buffer: Buffer.from([`Ref,Town,Age,Visited,${LONG}`, ...rows].join('\n')) });
  await page.keyboard.press('Control+1');
  await expect(page.getByRole('gridcell', { name: 'R100' })).toBeVisible();
}

test('cases are chosen by ticking answers and saying from where to where', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: /^Change/ }).click();
  await page.getByRole('menuitem', { name: 'Weights and filters' }).click();
  await page.getByRole('menuitem', { name: 'Select cases' }).click();
  const dialog = page.getByRole('dialog', { name: 'Select cases' });
  await dialog.getByRole('button', { name: 'Select', exact: true }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Choose the variable to go by.');
  await dialog.getByLabel('Variable for condition 1').selectOption('Town');
  await dialog.getByRole('checkbox', { name: 'Leeds 20' }).check();
  await expect(dialog.getByRole('status')).toHaveText('20 of 60 cases: Town is “Leeds”');
  await fits(page);
  // All but one: ticked, and one taken off
  await dialog.getByRole('button', { name: 'Tick all', exact: true }).click();
  await dialog.getByRole('checkbox', { name: 'Hull 20' }).uncheck();
  await expect(dialog.getByRole('status')).toHaveText('40 of 60 cases: Town is not “Hull”');
  await dialog.getByRole('button', { name: 'And another condition' }).click();
  await dialog.getByLabel('Variable for condition 2').selectOption('Age');
  await dialog.getByLabel('From', { exact: true }).fill('30');
  await dialog.getByLabel('To', { exact: true }).fill('39');
  await expect(dialog.getByRole('status')).toHaveText('6 of 60 cases: Town is not “Hull” and Age is from 30 to 39');
  await dialog.getByRole('checkbox', { name: 'And the 6 cases with nothing there' }).check();
  await expect(dialog.getByRole('status')).toHaveText('10 of 60 cases: Town is not “Hull”, and Age is from 30 to 39, or missing');
  await dialog.getByRole('button', { name: 'Select', exact: true }).click();
  await expect(page.getByText('10 of 60 cases are in use.').first()).toBeVisible();

  // The table: case 2 is set aside, and those in use can come first
  await expect(page.getByRole('rowheader', { name: '2 set aside by the filter', exact: true })).toBeVisible();
  await page.getByRole('checkbox', { name: 'Those in use first' }).check();
  await expect(page.getByRole('row').nth(2).getByRole('rowheader')).toHaveText('11');

  // The words beside the file open it again as it was left, and as a formula
  await page.getByRole('button', { name: /^Filter: Town is not “Hull”/ }).click();
  await expect(dialog.getByRole('checkbox', { name: 'Hull 20' })).not.toBeChecked();
  await expect(dialog.getByRole('checkbox', { name: 'York 20' })).toBeChecked();
  await expect(dialog.getByLabel('From', { exact: true })).toHaveValue('30');
  await dialog.getByRole('button', { name: 'Type a formula instead' }).click();
  await expect(dialog.getByLabel('Condition', { exact: true })).toHaveValue('not any(Town, "Hull") and ((Age >= 30 and Age <= 39) or missing(Age))');
  await dialog.getByLabel('Condition', { exact: true }).fill('Age >');
  await expect(dialog.getByRole('status')).toContainText('could not be read');
  await dialog.getByRole('button', { name: 'Cancel' }).click();
});

test('a filter begins at the heading of the variable it goes by', async ({ page }) => {
  await open(page);
  await page.getByRole('columnheader', { name: /Visited/ }).click({ button: 'right' });
  await page.getByRole('menuitem', { name: 'Filter by this…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Select cases' });
  await expect(dialog.getByLabel('Variable for condition 1')).toHaveValue('Visited');
  await expect(dialog.getByText(/In the file, 15 Jan 2026 to 15 Jun 2026/)).toBeVisible();
  await dialog.getByLabel('To', { exact: true }).fill('2026-02-15');
  await expect(dialog.getByRole('status')).toHaveText('20 of 60 cases: Visited is 15 Feb 2026 or earlier');
  await dialog.getByRole('button', { name: 'Select', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Filter: Visited is 15 Feb 2026 or earlier' })).toBeVisible();
  await page.getByRole('button', { name: 'Clear filter' }).click();
  await expect(page.getByRole('checkbox', { name: 'Those in use first' })).toHaveCount(0);
});

test('groups of a person’s own, made by ticking, and compared', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: /^Change/ }).click();
  await page.getByRole('menuitem', { name: /^Variables/ }).click();
  await page.getByRole('menuitem', { name: 'Make your own groups' }).click();
  const dialog = page.getByRole('dialog', { name: 'Make your own groups' });
  await dialog.getByLabel('What the groups are').fill('Kind of visitor');
  await dialog.getByLabel('Name of group 1').fill('Younger, from Leeds');
  await dialog.getByLabel('Variable for condition 1 of group 1').selectOption('Town');
  await dialog.getByRole('checkbox', { name: 'Leeds 20' }).check();
  await dialog.getByRole('button', { name: 'And another condition' }).click();
  await dialog.getByLabel('Variable for condition 2 of group 1').selectOption('Age');
  await dialog.getByLabel('To', { exact: true }).fill('49');
  await expect(dialog.getByRole('status')).toHaveText('9 of 60 cases: Town is “Leeds”, and Age is 49 or less');
  await fits(page);
  await dialog.getByRole('button', { name: 'Add a group' }).click();
  await dialog.getByRole('button', { name: 'Make the groups' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Group 2: Choose the variable to go by.');
  await dialog.getByLabel('Variable for condition 1 of group 2').selectOption('Town');
  await dialog.getByRole('region', { name: 'Group 2' }).getByRole('checkbox', { name: 'York 20' }).check();
  await dialog.getByRole('button', { name: 'Make the groups' }).click();
  await expect(page.getByText(/kind_of_visitor made: 9 in “Younger, from Leeds”, 20 in “Town is York”, 29 in “The rest”\. 2 cases are in no group, for want of an answer\./).first()).toBeVisible();
});

test('one thing worked out from others, with no formula', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: /^Change/ }).click();
  await page.getByRole('menuitem', { name: /^Variables/ }).click();
  await page.getByRole('menuitem', { name: 'Add, take away or divide' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add, take away or divide' });
  await dialog.getByLabel('Start from').selectOption('Age');
  await dialog.getByLabel('What to do, step 1').selectOption('less');
  await dialog.getByLabel('With what, step 1').selectOption({ label: 'A number I type' });
  await dialog.getByLabel('The number, step 1').fill('20');
  await expect(dialog.getByRole('status')).toHaveText('From 1 to 59, 30 on average. 6 cases have no figure for it.');
  await fits(page);
  await dialog.getByRole('button', { name: 'And then' }).click();
  await fits(page);
  await dialog.getByRole('button', { name: 'Work it out' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Choose what goes with it.');
  await dialog.getByLabel('What to do, step 2').selectOption('percent');
  await dialog.getByLabel('With what, step 2').selectOption('Age');
  await dialog.getByRole('button', { name: 'Work it out' }).click();
  await expect(page.getByText('age_less_20_as_a_percentage_of_age made.').first()).toBeVisible();
  await page.getByRole('tab', { name: 'Variables' }).click();
  await expect(page.getByText('Age less 20, as a percentage of Age').first()).toBeVisible();
});

test('answers put together by ticking them, and the new variable is in sight', async ({ page }) => {
  await open(page);
  await page.setViewportSize({ width: 820, height: 700 });
  await page.getByRole('button', { name: /^Change/ }).click();
  await page.getByRole('menuitem', { name: /^Values/ }).click();
  await page.getByRole('menuitem', { name: 'Put answers together' }).click();
  const dialog = page.getByRole('dialog', { name: 'Put answers together' });
  await expect(dialog.getByText('Its answers are listed here once it is chosen.')).toBeVisible();
  await dialog.getByRole('button', { name: /^Add a variable/ }).click();
  await page.getByRole('option', { name: /^(?!Every variable).*Town/ }).click();
  await page.keyboard.press('Escape');
  await dialog.getByRole('button', { name: 'Put them together' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Tick the answers that belong together, and say what to call them.');
  await dialog.getByRole('checkbox', { name: 'Leeds 20' }).check();
  await dialog.getByRole('checkbox', { name: 'York 20' }).check();
  await dialog.getByLabel('Call the ticked ones').fill('Yorkshire inland');
  await dialog.getByRole('button', { name: 'Put together', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Leave York as it was' })).toBeVisible();
  await fits(page);
  await dialog.getByRole('button', { name: 'Put them together' }).click();
  await expect(page.getByText('Town_grouped made: “Yorkshire inland” is 2 answers together.').first()).toBeVisible();
  await expect(page.getByRole('columnheader', { name: /Town \(grouped\)/ })).toBeInViewport({ ratio: 0.9 });
  await expect(page.getByRole('gridcell', { name: 'Yorkshire inland' }).first()).toBeInViewport();
});

test('answers are ticked to count them and to mark them as missing, and bands are shown before they are made', async ({ page }) => {
  await open(page);
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e three answers.csv', mimeType: 'text/csv', buffer: Buffer.from(['Age,Q1,Q2', ...Array.from({ length: 40 }, (_, i) => `${20 + i},${[1, 2, 9][i % 3]},${[2, 2, 1, 9][i % 4]}`)].join('\n')) });
  await expect(page.getByRole('columnheader', { name: /Q2/ })).toBeVisible();
  const change = async (group: RegExp, name: string) => {
    await page.getByRole('button', { name: /^Change/ }).click();
    await page.getByRole('menuitem', { name: group }).click();
    await page.getByRole('menuitem', { name }).click();
    return page.getByRole('dialog', { name });
  };
  const choose = async (...names: string[]) => {
    await page.getByRole('dialog').getByRole('button', { name: /^Add a variable/ }).click();
    for (const n of names) await page.getByRole('option', { name: new RegExp(`^(?!Every variable).*${n}`) }).click();
  };

  let dialog = await change(/^Values/, 'Mark values as missing');
  await choose('Q1', 'Q2');
  await page.keyboard.press('Escape');
  await dialog.getByRole('button', { name: 'Mark as missing' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Choose at least one for Those that stand for no answer.');
  await dialog.getByRole('checkbox', { name: '9 23' }).check();
  await fits(page);
  await dialog.getByRole('button', { name: 'Mark as missing' }).click();
  await expect(page.getByText('Missing values marked in 2 variables.').first()).toBeVisible();

  dialog = await change(/^Variables/, 'Count values across variables');
  await choose('Q1', 'Q2');
  await page.keyboard.press('Escape');
  await expect(dialog.getByRole('checkbox', { name: /^9/ })).toHaveCount(0);
  await dialog.getByRole('checkbox', { name: '2 33' }).check();
  await dialog.getByLabel('New variable').fill('Times said yes');
  await fits(page);
  await dialog.getByRole('button', { name: 'Count', exact: true }).click();
  await expect(page.getByRole('columnheader', { name: /Times said yes/ })).toBeVisible();

  dialog = await change(/^Values/, 'Cut into bands');
  await choose('Age');
  await dialog.getByRole('radio', { name: 'At cut points I choose' }).check();
  await dialog.getByRole('textbox', { name: /^Cut points/ }).fill('29, 49');
  await expect(dialog.getByRole('status')).toHaveText('29 or less (10); 30 to 49 (20); 50 or more (10)');
  await fits(page);
  await dialog.getByRole('button', { name: 'Make bands' }).click();
  await expect(page.getByRole('columnheader', { name: /age_band/ })).toBeVisible();
});
