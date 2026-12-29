// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The answers to a form, downloaded and dropped on Tally: the question where
// people could choose several is put right from the data check, and compared
// between groups in Basic, with the real engine.

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

const USED = ['Bus', 'Train', 'Walking'];
// As Google Forms writes it. Women take the bus far more often than men.
const people = Array.from({ length: 80 }, (_, i) => {
  const woman = i % 2 === 0;
  return { sex: woman ? 'Woman' : 'Man', used: USED.filter((_, k) => (k === 0 ? woman || i % 5 === 0 : Math.floor(i / 2) % (k + 2) !== 0)) };
});
const csv = ['Timestamp,Are you a man or a woman?,Which of these do you use? (Tick all that apply)', ...people.map((p, i) => `2025/11/${String(1 + (i % 28)).padStart(2, '0')} 9:00:${10 + (i % 50)} am GMT,${p.sex},"${p.used.join(', ')}"`)].join('\n');

test('a form with a tick-all-that-apply question goes from its download to a table by group', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const clean = async () => {
    await settled(page);
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  };
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e form.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
  await expect(page.getByRole('heading', { name: 'e2e form', level: 1 })).toBeVisible();

  await page.getByRole('tab', { name: /^Data check/ }).click();
  await page.getByRole('button', { name: 'Make a tick for each answer' }).click();
  await expect(page.getByText(/now has a tick for each of 3 answers/)).toBeVisible();
  await clean();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await page.getByRole('button', { name: 'Add a variable to What you measured' }).click();
  await page.getByRole('option', { name: 'Which of these do you use? (Tick all that apply) Add all 3' }).click();
  await page.keyboard.press('Tab');
  // The whole question is one thing on the page, and comes last where the groups are chosen.
  await expect(page.getByRole('button', { name: 'Remove Which of these do you use? (Tick all that apply)' })).toBeVisible();
  await page.getByRole('button', { name: 'Add a variable to The groups' }).click();
  await expect(page.getByRole('listbox').getByRole('group').first()).toHaveAccessibleName('Everything else');
  await clean();
  await page.getByRole('option', { name: /Are you a man or a woman/ }).click();
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await expect(page.getByRole('heading', { name: 'Multiple response' })).toBeVisible();
  await page.getByRole('button', { name: 'Run Multiple response' }).click();

  const result = page.getByRole('article', { name: 'Multiple response' });
  await expect(result.getByText(/^For “Which of these do you use\?.*furthest apart on “Bus”: .*a gap wider than chance would explain\.$/)).toBeVisible();
  await expect(result.getByRole('columnheader', { name: /^Woman/ })).toBeVisible();
  await clean();
});

const WANTED = ['More parking at', 'Later buses from', 'Cheaper fares to'];
const PLACES = ['the station', 'the hospital', 'the old town', 'the college', 'the market', 'the depot', 'the harbour'];

test('a question answered in writing is sorted into categories on the way to its table', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const said = WANTED.flatMap((w) => PLACES.map((p) => `${w} ${p}`));
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e wishes.csv', mimeType: 'text/csv', buffer: Buffer.from(['Age,What would make your journey better?', ...said.map((s, i) => `${20 + ((i * 7) % 50)},${s}`)].join('\n')) });
  await expect(page.getByRole('heading', { name: 'e2e wishes', level: 1 })).toBeVisible();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe/ }).click();
  await page.getByRole('button', { name: /^Add a variable to/ }).first().click();
  await page.getByRole('option', { name: /What would make/ }).click();
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Sort the answers' }).click();

  await expect(page.getByText('21 answers left to sort, from 21 cases.')).toBeVisible();
  for (const [word, category] of [['parking', 'Parking'], ['buses', 'Buses'], ['fares', 'Fares']]) {
    await page.getByRole('textbox', { name: 'New category' }).fill(category!);
    await page.keyboard.press('Enter');
    await page.getByRole('searchbox', { name: 'Find' }).fill(word!);
    await page.getByRole('checkbox', { name: /^All 7 answers shown/ }).check();
    await page.getByRole('button', { name: `Put 7 answers in ${category}` }).click();
  }
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText(/sorted into 3 categories/)).toBeVisible();

  // Back where the person was, with the categories a press away.
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: 'Use the categories instead' }).click();
  await expect(page.getByRole('button', { name: 'Use the categories instead' })).toBeHidden();
  await settled(page);
  expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Frequencies' }).click();
  await expect(page.getByRole('article', { name: 'Frequencies' }).getByRole('row', { name: /^Parking 7 33/ })).toBeVisible();
});

test('things put in order in one cell are given their places on the way to a result', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  // As Microsoft Forms writes a Ranking question. Parking is first for most.
  const orders = ['Parking;Hours;Prices;', 'Parking;Prices;Hours;', 'Hours;Parking;Prices;', 'Parking;Hours;Prices;', 'Prices;Parking;Hours;'];
  const rows = Array.from({ length: 60 }, (_, i) => `${i + 1},${orders[i % 5]},${['North', 'South', 'East'][i % 3]}`);
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e ranked.csv', mimeType: 'text/csv', buffer: Buffer.from(['ID,Rank what matters to you,Area', ...rows].join('\n')) });
  await expect(page.getByRole('heading', { name: 'e2e ranked', level: 1 })).toBeVisible();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe/ }).click();
  await page.getByRole('button', { name: /^Add a variable to/ }).first().click();
  // A number for each case is nothing to count, and is left out of all of them.
  await expect(page.getByRole('option', { name: 'Every variable here without ID: nothing there to count Add all 2' })).toBeVisible();
  await page.getByRole('option', { name: /Rank what matters/ }).click();
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Give each thing its place' }).click();
  await expect(page.getByText(/now has the place that each of 3 things was given/)).toBeVisible();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Question grid' }).click();
  await expect(page.getByRole('article', { name: 'Question grid' }).getByText(/Parking was placed highest, 1\.4 on average where 1 is first/)).toBeVisible();
});

test('what a survey tool writes for itself is left out, and a question with several answers is one part of the table', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const kobo = ['start,village,water/source,water/source/well,water/source/tap,Do you farm?,_uuid,_submission_time'];
  for (let i = 0; i < 24; i += 1) {
    const [well, tap] = [i % 2, i % 3 ? 1 : 0];
    kobo.push([`2026-10-${10 + (i % 9)}T09:00:00`, ['North', 'Other', 'West'][i % 3], [well && 'well', tap && 'tap'].filter(Boolean).join(' '), well, tap, i % 4 ? 1 : 0, `u-${1000 + i}`, `2026-10-20T10:0${i % 10}:00`].join(','));
  }
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e kobo.csv', mimeType: 'text/csv', buffer: Buffer.from(kobo.join('\n')) });
  await expect(page.getByRole('heading', { name: 'e2e kobo', level: 1 })).toBeVisible();
  await page.getByRole('tab', { name: /^Data check/ }).click();
  await page.getByRole('button', { name: 'Call them Yes and No' }).click();
  await page.getByRole('button', { name: 'Keep it together' }).click();
  await expect(page.getByRole('button', { name: 'Keep it together' })).toBeHidden();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await page.getByRole('button', { name: 'Add a variable to Variables to describe' }).click();
  await page.getByRole('option', { name: /^Every variable here/ }).click();
  await page.keyboard.press('Escape');
  await expect(page.locator('button[data-remove]')).toHaveCount(3); // the village, the farm and the water, once
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Summary table' }).click();
  const lines = page.getByRole('article', { name: 'Summary table' }).getByRole('row');
  await expect(lines.filter({ hasText: 'well' })).toContainText('12 (50.0%)');
  await expect(lines.filter({ hasText: 'Not chosen' })).toHaveCount(0);
  await expect(lines.nth(3)).toContainText('Other'); // after North and West
});
