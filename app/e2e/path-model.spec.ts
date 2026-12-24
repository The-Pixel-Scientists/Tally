// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A path model put together in the dialog: factors from questions, variables
// as they are, what leads to what, and the diagram of the result.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const shot = async (page: Page, name: string) => {
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/${name}.png` });
};
const axe = async (page: Page) => {
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
};

async function choose(page: Page, slot: string, names: string[]) {
  await page.getByRole('button', { name: `Add a variable to ${slot}` }).click();
  for (const name of names) {
    await page.getByRole('combobox', { name: `Find a variable for ${slot}` }).fill(name);
    await page.keyboard.press('Enter');
  }
  await page.keyboard.press('Escape');
}

test('a path model is put together, run and drawn', async ({ page }) => {
  test.setTimeout(90_000);
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles(resolve('../engine/tests/data/study.csv'));
  await expect(page.getByRole('heading', { name: /^study/, level: 1 })).toBeVisible();
  // One question's answers as scale questions, whatever was guessed for them.
  await page.evaluate(async (token) => {
    const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
    const files = (await (await fetch('/engine/files', { headers })).json()).files as { id: string; name: string; changed_at: string }[];
    const file = files.toSorted((a, b) => (a.changed_at < b.changed_at ? 1 : -1))[0]!;
    await fetch(`/engine/files/${file.id}/transform`, { method: 'POST', headers, body: JSON.stringify({ op: 'variables', names: ['q1', 'q2', 'q3', 'q4', 'q5', 'q6'], measure: 'ordinal' }) });
  }, TOKEN);

  await page.keyboard.press('Control+2');
  await page.getByRole('navigation', { name: 'Analyses' }).getByRole('button', { name: /^Path model/ }).click();
  const needs = page.locator('footer p').first();
  await expect(needs).toHaveText('Add the variables of the model.');
  await choose(page, 'Questions that measure a factor', ['q1', 'q2', 'q3', 'q4', 'q5', 'q6']);
  await choose(page, 'Variables used as they are', ['age', 'score1', 'score2']);
  await page.getByLabel('Name of factor 1').fill('Trust');
  await page.getByRole('button', { name: 'Add a factor' }).click();
  for (const q of ['q4', 'q5', 'q6']) await page.getByLabel(`${q} measures Factor 2`).check();
  await expect(needs).toHaveText('Say what leads to what.');

  const outcome = async (name: string, by: string[]) => {
    await page.getByLabel(/^Something (also )?leads to$/).selectOption({ label: name });
    await page.getByRole('button', { name: `Add what leads to ${name}` }).click();
    await expect(needs).toHaveText(`Say what leads to ${name}.`);
    for (const n of by) await page.getByRole('group', { name: `What leads to ${name}` }).getByRole('checkbox', { name: n }).check();
  };
  await outcome('Factor 2', ['Trust', 'age']);
  await outcome('score1', ['Factor 2', 'age']);
  await outcome('score2', ['Factor 2']);
  // A new name for a factor goes to its paths too.
  await page.getByLabel('Name of factor 2').fill('Worry');
  await expect(page.getByRole('group', { name: 'What leads to Worry' }).getByRole('checkbox', { name: 'Trust' })).toBeChecked();
  // A circle is named, and not run.
  await page.getByRole('group', { name: 'What leads to Worry' }).getByRole('checkbox', { name: 'score2' }).check();
  await expect(needs).toHaveText(/that goes round in a circle\. Take one of those paths out\.$/);
  await page.getByRole('group', { name: 'What leads to Worry' }).getByRole('checkbox', { name: 'score2' }).uncheck();
  await expect(needs).toHaveText('Ready to run.');
  await axe(page);
  await page.getByRole('heading', { name: 'Options' }).scrollIntoViewIfNeeded();
  await shot(page, 'path-dialog');

  await page.keyboard.press('Control+Enter');
  const result = page.getByRole('article', { name: /^Path model/ });
  await expect(result).toBeFocused();
  await expect(result).toContainText('The strongest ran from Trust to Worry');
  await result.locator('.tally-chart').first().scrollIntoViewIfNeeded();
  const drawing = result.locator('.tally-chart svg').first();
  await expect(drawing.locator('ellipse')).toHaveCount(2);
  await expect(drawing.locator('path[marker-end]')).toHaveCount(5);
  await axe(page);
  await shot(page, 'path-result');
});
