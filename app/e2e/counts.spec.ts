// SPDX-License-Identifier: AGPL-3.0-or-later
//
// An A/B result with only its totals: opened in Basic, laid out in one press
// where the page offers it, and tested, with the real engine.

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { settled } from './settled.ts';

test('a table that is already counted up is laid out and tested', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e versions.csv', mimeType: 'text/csv', buffer: Buffer.from('Version,Visitors,Buyers\nA,1000,120\nB,1000,156') });
  await expect(page.getByRole('heading', { name: 'e2e versions', level: 1 })).toBeVisible();
  await page.getByRole('tab', { name: /^Data check/ }).click();
  await expect(page.getByRole('heading', { name: 'A table that is already counted up' })).toBeVisible();
  await settled(page);
  expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  await page.getByRole('button', { name: 'Lay it out as Buyers, yes or no' }).click();
  await expect(page.getByRole('heading', { name: 'e2e versions (counts)', level: 1 })).toBeVisible();

  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Compare groups/ }).click();
  for (const [place, name] of [['What you measured', /Buyers/], ['The groups', /Version/]] as const) {
    await page.getByRole('button', { name: `Add a variable to ${place}` }).click();
    await page.getByRole('option', { name }).click();
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Crosstabs' }).click();
  await expect(page.getByRole('article', { name: 'Crosstabs' }).getByText('For Buyers, the share answering “Yes” differs: 16% among “B” against 12% among “A”. This difference is unlikely to be chance alone.')).toBeVisible();
});

test('a number beside how often it came up is counted in the guide, which says so', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e children.csv', mimeType: 'text/csv', buffer: Buffer.from('Children,Frequency\n0,12\n1,30\n2,25\n3,9\n4,2') });
  await expect(page.getByRole('heading', { name: 'e2e children', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await page.getByRole('button', { name: 'Add a variable to Variables to describe' }).click();
  await page.getByRole('option', { name: /Children/ }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await page.getByRole('button', { name: 'Count each row Frequency times' }).click();
  await expect(page.getByText(/^Each row is counted as many times as Frequency says/)).toBeVisible();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Descriptives' }).click();
  await expect(page.getByRole('article', { name: 'Descriptives' }).getByText('On average, Children was 1.47, over 78 cases with an answer.')).toBeVisible();
});

test('a list closed as soon as it is open is gone at once, and is no second list beside the next', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e lists.csv', mimeType: 'text/csv', buffer: Buffer.from('Children,Town\n0,Leeds\n1,York\n2,Leeds\n3,York') });
  await expect(page.getByRole('heading', { name: 'e2e lists', level: 1 })).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await expect(page.getByRole('button', { name: 'Add a variable to Variables to describe' })).toBeVisible();
  // Within a frame of its opening, while it is still coming into view: no person is as quick, but a slow computer is as slow.
  const lists = await page.evaluate(async () => {
    const frame = () => new Promise((done) => requestAnimationFrame(done));
    document.querySelector<HTMLButtonElement>('button[data-add-to]')!.click();
    await frame();
    const open = document.querySelectorAll('[role=listbox]').length;
    document.activeElement!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await frame();
    return [open, document.querySelectorAll('[role=listbox]').length];
  });
  expect(lists).toEqual([1, 0]);
});
