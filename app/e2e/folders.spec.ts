// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Variables put in a folder, and the whole folder added to an analysis, by
// keyboard and with the real engine.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const NAME = 'e2e folders';

test('a folder of questions is made in Variables and added whole to an analysis', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ name, path, token }) => {
      const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
      const { files } = (await (await fetch('/engine/files', { headers })).json()) as { files: { id: string; name: string }[] };
      for (const old of files.filter((f) => f.name === name)) await fetch(`/engine/files/${old.id}`, { method: 'DELETE', headers });
      const made = await fetch('/engine/files/open', { method: 'POST', headers, body: JSON.stringify({ path, name }) });
      if (!made.ok) throw new Error(await made.text());
    },
    { name: NAME, path: resolve('../engine/tests/data/study.csv'), token: TOKEN },
  );
  await page.reload();
  const own = page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');
  await page.getByRole('tab', { name: 'Variables' }).click();
  for (const name of ['q1', 'q2', 'q3']) {
    await page.getByRole('checkbox', { name: `Tick ${name}`, exact: true }).focus();
    await page.keyboard.press('Space');
  }
  await page.getByRole('button', { name: 'Put in a folder…' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('combobox', { name: 'Folder' })).toBeFocused();
  await page.keyboard.type('Views on the area');
  await page.keyboard.press('Enter');
  await expect(page.getByText('3 variables are now in the folder Views on the area.')).toBeVisible();
  const folder = page.getByRole('button', { name: 'Views on the area 3' });
  await expect(folder).toHaveAttribute('aria-expanded', 'true');
  const clean = async () => {
    await settled(page);
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze()).violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  };
  await clean();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/folders-variables.png` });

  await page.keyboard.press('Control+2');
  await page.getByRole('searchbox').or(page.getByRole('main').getByRole('textbox')).first().fill('Frequencies');
  await page.getByRole('main').getByRole('button', { name: /^Frequencies/ }).first().click();
  await page.getByRole('button', { name: 'Add a variable to Variables' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('listbox', { name: 'Variables for Variables' })).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/folders-list.png` });
  await clean();
  await page.keyboard.press('ArrowUp');
  await expect(page.getByRole('option', { name: 'Views on the area Add all 3' })).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('Enter');
  for (const name of ['q1', 'q2', 'q3']) await expect(page.getByRole('button', { name: `Remove ${name}`, exact: true })).toBeAttached();
  // A long list goes along with the arrows.
  for (let i = 0; i < 12; i += 1) await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('listbox').getByRole('option', { selected: true })).toBeInViewport({ ratio: 0.9 });
});
