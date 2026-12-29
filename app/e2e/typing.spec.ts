// SPDX-License-Identifier: AGPL-3.0-or-later
//
// An empty file started, typed and pasted into with the keyboard alone, with
// the real engine (#401).

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';
import { settled } from './settled.ts';

/** Pastes as a spreadsheet's copy does, where the keyboard is. */
const paste = (page: Page, text: string) =>
  page.evaluate((words) => {
    const data = new DataTransfer();
    data.setData('text/plain', words);
    document.activeElement!.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
  }, text);

test('answers typed into an empty file make its cases and variables', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  // Another try may have left files of the same name, and the last one opens at the start.
  const files = page.getByRole('region', { name: 'Files' }).getByRole('button', { name: /^New file\b.*\b1 case · 1 variable/ });
  await page.waitForLoadState('networkidle');
  const before = await files.count();
  await page.keyboard.press('Control+k');
  await page.getByRole('combobox').fill('empty file');
  await page.keyboard.press('Enter');
  const grid = page.getByRole('grid', { name: 'Cases in New file' });
  await expect(grid).toBeVisible();
  await expect(files).toHaveCount(before + 1);
  await expect(page.getByText('1 case', { exact: true })).toBeVisible();

  // Across with Tab and down with Enter, back under where the row began, as fast as keys can go.
  await expect(grid).toBeFocused();
  await page.keyboard.type('34');
  await page.keyboard.press('Tab');
  await page.keyboard.type('North');
  await page.keyboard.press('Tab');
  await page.keyboard.type('7');
  await page.keyboard.press('Enter');
  await expect(page.getByText('3 variables', { exact: true })).toBeVisible();
  for (const row of [['51', 'South', '9'], ['28', 'North', '4']]) {
    for (const [i, value] of row.entries()) {
      await page.keyboard.type(value);
      await page.keyboard.press(i < 2 ? 'Tab' : 'Enter');
    }
  }
  await expect(page.getByText('3 cases', { exact: true })).toBeVisible();
  const line = (n: number) => grid.getByRole('row').nth(n).getByRole('gridcell');
  await expect(line(1).nth(0)).toHaveText('34');
  await expect(line(2)).toHaveText(['51', 'South', '9', '', '', '', '', '']);
  await expect(line(3).nth(1)).toHaveText('North');
  await expect(grid).toBeFocused();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'typing.png') });
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);

  // Tab out of the last column with nothing typed goes to the next case; Escape and Tab leave the grid.
  await page.keyboard.press('Enter');
  await expect(grid.getByRole('textbox', { name: 'var1, case 4' })).toBeFocused();
  await page.keyboard.press('Escape');

  // A block from a spreadsheet at the empty case, and one Undo for all of it.
  await paste(page, '40\tEast\t1\n41\tWest\t2\n');
  await expect(page.getByText('Pasted 2 rows of 3 columns. 2 cases added.')).toBeVisible();
  await expect(line(5).nth(1)).toHaveText('West');
  await page.keyboard.press('Control+z');
  await expect(page.getByText('3 cases', { exact: true })).toBeVisible();
  await expect(line(4).nth(1)).toHaveText('');

  // Words will not go in a column of numbers: the cell stays open with them, and nothing is lost.
  await page.keyboard.type('many');
  await page.keyboard.press('Enter');
  await expect(page.getByText('var1 holds numbers; “many” is not one.')).toBeVisible();
  await expect(grid.getByRole('textbox')).toHaveValue('many');
  await page.keyboard.press('Escape');
  await page.keyboard.press('Tab');
  await expect(grid).not.toBeFocused();
});

test('a first file typed in from the first screen, by mouse, and its variables named in place (#414)', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  // The first screen is the one with no file open.
  await page.route('**/files', async (route) => {
    if (route.request().method() !== 'GET' || started) return route.continue();
    await route.fulfill({ json: { files: [] } });
  });
  let started = false;
  await page.goto('/');
  const button = page.getByRole('button', { name: 'Start an empty file' });
  await expect(button).toBeVisible();
  started = true;
  await button.click();
  const grid = page.getByRole('grid', { name: 'Cases in New file' });
  await expect(grid).toBeFocused();
  await page.keyboard.type('34');
  await page.keyboard.press('Tab');
  await page.keyboard.type('2');
  await page.keyboard.press('Enter');
  await expect(page.getByText('2 variables', { exact: true })).toBeVisible();

  const heads = grid.getByRole('columnheader');
  await heads.nth(1).dblclick();
  await expect(grid.getByRole('textbox', { name: 'New name for var1' })).toBeFocused();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'naming.png') });
  // Fast fingers: each name with Tab, the last for a variable there is not yet, then straight on to typing under it.
  await page.keyboard.type('age');
  await page.keyboard.press('Tab');
  await page.keyboard.type('How often do you go out?');
  await page.keyboard.press('Tab');
  await page.keyboard.type('region');
  await page.keyboard.press('Enter');
  await page.keyboard.type('North');
  await page.keyboard.press('Enter');
  await expect(page.getByText('3 variables', { exact: true })).toBeVisible();
  await expect(heads.nth(1)).toContainText('age');
  await expect(heads.nth(2)).toHaveAttribute('title', 'How often do you go out? (How_often_do_you_go_out). Double-click to rename.');
  await expect(heads.nth(3)).toContainText('region');
  await expect(grid.getByRole('row').nth(2).getByRole('gridcell').nth(2)).toHaveText('North');
  await expect(heads.nth(1)).not.toHaveAttribute('aria-sort', /.+/);

  // The menu of a right-click, and a click into a cell while a name is being typed: the name is kept, the cell chosen.
  await heads.nth(3).click({ button: 'right' });
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'naming-menu.png') });
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).include('[role=menu]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  await page.getByRole('menuitem', { name: 'Rename' }).click();
  await expect(grid.getByRole('textbox', { name: 'New name for region' })).toBeFocused();
  await page.keyboard.type('area');
  await grid.getByRole('row').nth(1).getByRole('gridcell').first().click();
  await expect(heads.nth(3)).toContainText('area');
  await page.keyboard.type('35');
  await page.keyboard.press('Enter');
  await expect(grid.getByRole('row').nth(1).getByRole('gridcell').first()).toHaveText('35');
});

test('headings typed into the first row become the names, and the data check goes to a slip', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.route('**/files', async (route) => {
    if (route.request().method() !== 'GET' || started) return route.continue();
    await route.fulfill({ json: { files: [] } });
  });
  let started = false;
  await page.goto('/');
  const button = page.getByRole('button', { name: 'Start an empty file' });
  await expect(button).toBeVisible();
  started = true;
  await button.click();
  const grid = page.getByRole('grid', { name: 'Cases in New file' });
  await expect(grid).toBeFocused();
  const heights = ['12.5', '13', '15.5', '16', '11.5', '17', '12', '16.5', '13.5', '15', '12.2', '170'];
  for (const [feed, height] of [['Feed', 'Height'], ...heights.map((h, i) => [i % 2 ? 'New' : 'Old', h])]) {
    await page.keyboard.type(feed!);
    await page.keyboard.press('Tab');
    await page.keyboard.type(height!);
    await page.keyboard.press('Enter');
  }
  await expect(page.getByText('13 cases', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Use it as the names' }).click();
  await expect(page.getByText('12 cases', { exact: true })).toBeVisible();
  await expect(grid.getByRole('columnheader').nth(2)).toContainText('Height');

  await page.getByRole('tab', { name: /Data check/ }).click();
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  await page.getByRole('button', { name: 'Show Height in case 12' }).click();
  await expect(grid).toBeFocused();
  const cell = grid.getByRole('row').nth(12).getByRole('gridcell').nth(1);
  await expect(cell).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.type('£17');
  await page.keyboard.press('Enter');
  await expect(cell).toHaveText('17.0');

  // A word stops there, and goes in once the person says so.
  await page.keyboard.type('died');
  await page.keyboard.press('Enter');
  await page.getByRole('button', { name: 'Let it hold words' }).click();
  await expect(page.getByText('Height now holds words.', { exact: false })).toBeVisible();
  await expect(page.getByText('Height holds numbers', { exact: false })).toHaveCount(0);
});
