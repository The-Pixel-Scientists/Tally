// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A dialog half filled in belongs to the file it was opened on. No key takes
// the page from under it, and a file opened meanwhile does not take its place.

import { expect, test, type Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

const table = (from: number) => ['age,site', ...Array.from({ length: 30 }, (_, i) => `${from + i},${'ab'[i % 2]}`)].join('\n');
const open = (page: Page, name: string, from: number) =>
  page.locator('input[type="file"]').first().setInputFiles({ name: `${name}.csv`, mimeType: 'text/csv', buffer: Buffer.from(table(from)) });

test('a dialog keeps its file and its page while keys are pressed and another file opens', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await open(page, 'e2e first', 20);
  await expect(page.getByRole('heading', { name: 'e2e first' })).toBeVisible();

  await page.keyboard.press('Control+k');
  await page.keyboard.type('Compute a variable');
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Compute a variable' });
  await dialog.getByLabel('Into').fill('older');
  await dialog.getByLabel('Formula').fill('age + 1');

  for (const key of ['Control+k', 'Control+2', 'Control+3', 'Control+,', 'Control+/']) {
    await page.keyboard.press(key);
    await expect(page.getByRole('dialog')).toHaveCount(1);
    await expect(dialog.getByLabel('Formula')).toHaveValue('age + 1');
  }

  await open(page, 'e2e second', 50);
  await expect(page.getByText('e2e second is open too. It is in the list of files.')).toBeVisible();
  await expect(dialog.getByLabel('Formula')).toHaveValue('age + 1');
  await dialog.getByRole('button', { name: 'Compute' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'e2e first' })).toBeVisible();

  const names = await page.evaluate(async (token) => {
    const ask = async (path: string) => (await fetch(`/engine${path}`, { headers: { Authorization: `Bearer ${token}` } })).json();
    const { files } = (await ask('/files')) as { files: { id: string; name: string }[] };
    return Object.fromEntries(await Promise.all(files.map(async (f) => [f.name, ((await ask(`/files/${f.id}`)) as { file: { variables: { name: string }[] } }).file.variables.map((v) => v.name)])));
  }, TOKEN);
  expect(names['e2e first']).toEqual(['age', 'site', 'older']);
  expect(names['e2e second']).toEqual(['age', 'site']);

  // With no dialog open the keys work as they did.
  await page.keyboard.press('Control+2');
  await expect(page.getByRole('button', { name: /^Analyse/, disabled: false }).first()).toHaveAttribute('aria-current', 'page');
});
