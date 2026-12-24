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
