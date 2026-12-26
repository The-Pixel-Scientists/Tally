// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Basic goes from a long page of questions to the one that asks for
// variables. In a small window with large words, the next step used to open
// part of the way down, with its heading out of sight above.

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

test('each step of Basic begins at its heading, however far down the last was read', async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 600 });
  await page.addInitScript(() => {
    localStorage.setItem('tally.mode', 'basic');
    localStorage.setItem('tally.reading', '{"size":"largest"}');
  });
  await page.goto('/');
  await page.evaluate(
    async ({ token, text }) => {
      const r = await fetch('/engine/files/paste', { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ text, name: 'e2e steps' }) });
      if (!r.ok) throw new Error(await r.text());
    },
    { token: TOKEN, text: ['score,region', ...Array.from({ length: 40 }, (_, i) => `${50 + ((i * 7) % 13)},${['North', 'South', 'West'][i % 3]}`)].join('\n') },
  );
  await page.reload();
  await page.getByRole('button', { name: 'Workspaces and files' }).click();
  await page.getByRole('button', { name: /^e2e steps \d/ }).click();
  await expect(page.getByRole('heading', { name: 'e2e steps' })).toBeVisible();
  await page.keyboard.press('Control+2');

  await page.getByRole('button', { name: /^Compare groups/ }).click();
  await expect(page.getByRole('heading', { name: 'Compare groups', level: 1 })).toBeInViewport();
  const put: [string, string][] = [['What you measured', 'score'], ['The groups', 'region']];
  for (const [slot, name] of put) {
    await page.getByRole('button', { name: `Add a variable to ${slot}`, exact: true }).click();
    await page.keyboard.type(name);
    await page.keyboard.press('Enter');
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: 'Look at these variables' }).click();
  await expect(page.getByRole('heading', { name: 'Check these variables first', level: 1 })).toBeInViewport();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await expect(page.getByRole('heading', { name: 'The test that fits', level: 1 })).toBeInViewport();
});
