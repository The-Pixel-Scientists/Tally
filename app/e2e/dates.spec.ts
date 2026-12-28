// SPDX-License-Identifier: AGPL-3.0-or-later
//
// "How does it change month by month?" in Basic: a date picked for the groups
// to compare, put together by month where the page offers it, and the test run
// on the months, with the real engine.

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

/** 120 visits in six months, and two in the month before: their mean could be nearly anything. */
const csv = ['Date of visit,Amount given', '2024-12-30,2', '2024-12-31,80', ...Array.from({ length: 120 }, (_, i) => `2025-0${1 + (i % 6)}-${String(1 + (i % 28)).padStart(2, '0')},${20 + ((i * 7) % 11)}`)].join('\n');

test('a date is put together by month, where it is picked as the groups to compare', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const clean = async () => {
    await settled(page);
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  };

  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e visits.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
  await expect(page.getByRole('heading', { name: 'e2e visits', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await page.getByRole('button', { name: /^Add a variable to What you measured/ }).click();
  await page.getByRole('option', { name: /Amount given/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Add a variable to The groups/ }).click();
  await page.getByRole('option', { name: /Date of visit/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await expect(page.getByText('Dates, such as the day someone answered.')).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'How it is measured: Date of visit' })).toHaveCount(0);
  await expect(page.getByText('A date, day by day')).toBeVisible();
  await clean();
  await page.getByRole('button', { name: 'Group Date of visit by month' }).click();
  await expect(page.getByText('A date, day by day')).toHaveCount(0);
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run One-way ANOVA' }).click();
  const result = page.getByRole('article', { name: 'One-way ANOVA' });
  await expect(result.getByText('Jan 2025').first()).toBeVisible();
  // Two visits in October: their interval would shrink the other bars to stubs, so it is cut short.
  await expect(result.getByText('Confidence interval, cut short where an arrow says how far it goes')).toBeVisible();
  await clean();
});

/** Sixty cases opened a day apart, each closed between one and four weeks later, but for the last six. */
const day = (n: number) => new Date(Date.UTC(2025, 0, 1 + n)).toISOString().slice(0, 10);
const open = ['Date opened,Date closed,Team', ...Array.from({ length: 60 }, (_, i) => `${day(i)},${i < 54 ? day(i + 7 + ((i * 5) % 21)) : ''},${i % 2 ? 'North' : 'South'}`)].join('\n');

test('how long something took is worked out from two dates, where a length of time is needed', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e open cases.csv', mimeType: 'text/csv', buffer: Buffer.from(open) });
  await expect(page.getByRole('heading', { name: 'e2e open cases', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByText('More questions').click();
  await page.getByRole('button', { name: /^Time until something happens/ }).click();
  for (const [place, name] of [['Time', /Date opened/], ['Whether it happened', /Date closed/], ['Compared or predicted by', /Team/]] as const) {
    await page.getByRole('button', { name: `Add a variable to ${place}` }).click();
    await page.getByRole('option', { name }).click();
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await expect(page.getByText('A date where a length of time is needed')).toBeVisible();
  await page.getByRole('button', { name: 'Work out the days from Date opened to Date closed' }).click();
  await expect(page.getByText('A date where a length of time is needed')).toHaveCount(0);
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Kaplan-Meier survival' }).click();
  await expect(page.getByRole('article', { name: 'Kaplan-Meier survival' }).getByText(/^After \d+ days, half of “(North|South)” had had the event/)).toBeVisible();
});

test('a measure beside its date is offered as a series, or by month as the groups that were asked about', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e gifts.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
  await expect(page.getByRole('heading', { name: 'e2e gifts', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^See whether/ }).click();
  await page.getByRole('button', { name: /^Add a/ }).first().click();
  await page.getByRole('option', { name: /Date of visit/ }).click();
  await page.getByRole('option', { name: /Amount given/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await expect(page.getByText('No test fits these variables yet').last()).toBeVisible();
  await expect(page.getByText(/You can still go on/)).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Look at Amount given over time' })).toBeVisible();
  await page.getByRole('button', { name: 'Group Date of visit by month' }).click();
  await expect(page.getByRole('button', { name: 'Run Means' })).toBeVisible();
});

/** One line for each leaver: who, and the day. Nothing to add up. */
const leavers = ['Staff number,Leaving date', ...Array.from({ length: 180 }, (_, i) => `E${1000 + i},${new Date(Date.UTC(2024, 0, 3 + ((i * 37) % 700))).toISOString().slice(0, 10)}`)].join('\n');

test('a list of leavers is counted by month, with only the date chosen, and another question follows', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e leavers.csv', mimeType: 'text/csv', buffer: Buffer.from(leavers) });
  await expect(page.getByRole('heading', { name: 'e2e leavers', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /More questions/ }).click();
  await page.getByRole('button', { name: /^A series over time/ }).click();
  await page.getByRole('button', { name: /^Add a variable to Time order/ }).click();
  await page.getByRole('option', { name: /Leaving date/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Count the rows for each month' }).click();
  await expect(page.getByText('Number of cases', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Exponential smoothing' }).click();
  await expect(page.getByRole('article', { name: 'Exponential smoothing' })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: 'Ask another question' }).click();
  await expect(page.getByRole('button', { name: /^Compare groups/ })).toBeVisible();
});
