// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Ctrl+F in the Data workspace: a value, a label, a case and a variable, in a
// file far longer than the page holds, with the real engine (#403).

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const axe = async (page: Page) => {
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
};

test('Ctrl+F finds a value, a label, a case and a variable by keyboard', async ({ page }) => {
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
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name === 'e2e find')) await engine('DELETE', `/files/${old.id}`);
      const file = (await engine('POST', '/files/paste', { text, name: 'e2e find' })).file;
      await engine('POST', `/files/${file.id}/transform`, { op: 'syntax', text: "VARIABLE LABELS sat 'How satisfied are you?'.\nVALUE LABELS sat 1 'Unhappy' 2 'Neither' 3 'Happy'." });
    },
    { token: TOKEN, text: ['person,town,sat', ...Array.from({ length: 3000 }, (_, i) => `${80000 + i},${i % 1000 === 700 ? 'Whitby' : i % 2 ? 'Leeds' : 'York'},${(i % 3) + 1}`)].join('\n') },
  );
  await page.reload();
  await page.getByRole('button', { name: /^e2e find \d/ }).click();
  await expect(page.getByRole('heading', { name: 'e2e find' })).toBeVisible();
  const grid = page.getByRole('grid');
  const said = page.getByRole('search').getByRole('status');
  const at = (row: number, column: number) => expect(grid).toHaveAttribute('aria-activedescendant', `cell-${row}-${column}`);
  await expect(grid.getByText('80003')).toBeVisible();

  // Found as it is typed, then on, round and back.
  await grid.focus();
  await page.keyboard.press('Control+f');
  const box = page.getByRole('textbox', { name: 'Find a value or label, or # and a case number' });
  await expect(box).toBeFocused();
  await page.keyboard.type('whit');
  await expect(said).toHaveText('1 of 3: town, case 701');
  await at(700, 1);
  await expect(page.locator('#cell-700-1')).toBeInViewport();
  await page.keyboard.press('Enter');
  await expect(said).toHaveText('2 of 3: town, case 1,701');
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  await expect(said).toHaveText('1 of 3: town, case 701. Round again from the start');
  await page.keyboard.press('Shift+Enter');
  await expect(said).toHaveText('3 of 3: town, case 2,701. Round again from the end');
  await at(2700, 1);
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/find.png` });
  await axe(page);

  // A label stands for its code, a number for itself and not a part of another, and # for a case.
  await page.keyboard.press('Control+f');
  await page.keyboard.type('unhappy');
  await expect(said).toContainText('of 1,000: sat');
  await page.keyboard.press('Control+f');
  await page.keyboard.type('82999');
  await expect(said).toHaveText('1 of 1: person, case 3,000');
  await page.keyboard.press('Control+f');
  await page.keyboard.type('#412');
  await expect(box).toHaveValue('#412');
  await expect(said).toHaveText('Case 412');
  await at(411, 1);
  await page.keyboard.press('Control+f');
  await page.keyboard.type('3001');
  await expect(said).toHaveText('Nowhere in the data');

  // Escape puts the keyboard back in the grid, at what was found.
  await page.keyboard.press('Escape');
  await expect(page.getByRole('search')).toHaveCount(0);
  await expect(grid).toBeFocused();
  await at(411, 1);

  // In Variables the same key narrows the list, by name or label, and what is ticked is of the list shown.
  await page.getByRole('tab', { name: 'Variables' }).click();
  await page.keyboard.press('Control+f');
  await page.keyboard.type('satisf');
  await expect(said).toHaveText('1 of 3 variables');
  await expect(page.getByRole('checkbox', { name: /^Tick / })).toHaveCount(2);
  await page.getByRole('checkbox', { name: 'Tick every variable listed' }).check();
  await expect(page.getByText('1 variable ticked')).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/find-variables.png` });
  await axe(page);
  await page.keyboard.press('Control+f');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('checkbox', { name: /^Tick / })).toHaveCount(4);
});
