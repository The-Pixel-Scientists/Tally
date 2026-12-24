// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Answers in people's own words sorted by hand with the real engine: sorted,
// saved, counted, undone, and taken up again.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const SAID = ['Too expensive', 'too  expensive', 'Miles away from the bus', 'Rude staff', '', 'Costs too much and is miles away', 'No parking'];
const csv = ['person,why', ...Array.from({ length: 70 }, (_, i) => `${i + 1},${SAID[i % 7]}`)].join('\n');

test('open-text answers are sorted into categories, saved and taken up again', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (method: string, to: string, body?: unknown) => {
        const r = await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(await r.text());
        return r.json();
      };
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name === 'e2e own words')) await engine('DELETE', `/files/${old.id}`);
      await engine('POST', '/files/paste', { text, name: 'e2e own words' });
    },
    { token: TOKEN, text: csv },
  );
  await page.reload();
  const own = page.getByRole('button', { name: /^e2e own words \d/ });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');

  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Values/ }).click();
  await page.getByRole('menuitem', { name: 'Sort open-text answers…' }).click();
  const box = (name: RegExp) => page.getByRole('checkbox', { name });
  // The two spellings are one answer, from 20 people.
  await expect(box(/^Too expensive/)).toBeVisible();
  await expect(page.getByText('5 answers left to sort, from 60 cases.')).toBeVisible();
  for (const c of ['Cost', 'Distance', 'Staff']) {
    await page.getByRole('textbox', { name: 'New category' }).fill(c);
    await page.keyboard.press('Enter');
  }
  await page.getByRole('combobox', { name: 'Each answer goes in' }).selectOption('many');
  await box(/^Too expensive/).focus();
  await page.keyboard.press('1');
  await page.getByRole('combobox', { name: 'Show' }).selectOption('all');
  await box(/^Costs too much/).check();
  await page.getByRole('button', { name: 'Put 1 answer in Cost' }).click();
  await page.getByRole('searchbox', { name: 'Find' }).fill('miles');
  await box(/^All 2 answers shown/).check();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'sort-ticked.png') });
  await page.getByRole('button', { name: 'Put 2 answers in Distance' }).click();
  await page.getByRole('searchbox', { name: 'Find' }).fill('');
  await expect(page.getByText('2 answers left to sort, from 20 cases.')).toBeVisible();
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'sort-all.png') });

  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('why sorted into 3 categories, in why_sorted_1 and so on. 20 of 60 cases with an answer are not sorted yet and count as missing.')).toBeVisible();
  await expect(page.getByText('Not saved yet')).toBeHidden();
  await expect(own).toContainText('5 variables');

  // Undone, the work is still here to save again.
  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(own).toContainText('2 variables');
  await expect(page.getByText('Not saved yet')).toBeVisible();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(own).toContainText('5 variables');

  // Taken up again after a restart of the page, from the file alone.
  await page.reload();
  await own.click();
  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Values/ }).click();
  await page.getByRole('menuitem', { name: 'Sort open-text answers…' }).click();
  await expect(page.getByText('2 answers left to sort, from 20 cases.')).toBeVisible();
  await page.getByRole('combobox', { name: 'Show' }).selectOption({ label: 'Distance' });
  await expect(box(/miles away/i)).toHaveCount(2);
  await page.setViewportSize({ width: 960, height: 600 });
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole('textbox', { name: 'New category' })).toBeInViewport({ ratio: 1 });
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'sort-small.png') });
  // At the largest text size too, an answer can be read, and the last move taken back (#389).
  await page.keyboard.press('Control+,');
  await page.getByRole('dialog', { name: 'Preferences' }).getByRole('radio', { name: 'Largest' }).check({ force: true });
  await page.keyboard.press('Escape');
  await page.getByRole('combobox', { name: 'Show' }).selectOption('all');
  await box(/^Rude staff/).focus();
  await page.keyboard.press('3');
  await expect(page.getByRole('button', { name: 'Take back the last move' })).toBeInViewport({ ratio: 1 });
  await box(/^No parking/).scrollIntoViewIfNeeded();
  await expect(box(/^No parking/)).toBeInViewport({ ratio: 1 });
  await page.getByRole('button', { name: 'Take back the last move' }).click();
  await page.keyboard.press('Control+,');
  await page.getByRole('dialog', { name: 'Preferences' }).getByRole('radio', { name: 'Standard' }).check({ force: true });
  await page.keyboard.press('Escape');
  // As narrow as a phone, or a small window with the text very large, nothing is pushed off the side.
  await page.setViewportSize({ width: 320, height: 640 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.getByRole('button', { name: 'Rename Cost' }).scrollIntoViewIfNeeded();
  await expect(page.getByRole('button', { name: 'Remove Cost' })).toBeInViewport({ ratio: 1 });
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'sort-320.png') });
});
