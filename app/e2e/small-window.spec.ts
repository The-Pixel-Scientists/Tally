// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Tally in its smallest window with its largest words. Basic goes from a
// long page of questions to the one that asks for variables, which used to
// open part of the way down with its heading out of sight above; and a long
// dialog used to have its buttons out of sight below.

import { expect, test, type Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

async function open(page: Page, mode: 'basic' | 'expert') {
  await page.setViewportSize({ width: 960, height: 600 });
  await page.addInitScript((mode) => {
    localStorage.setItem('tally.mode', mode);
    localStorage.setItem('tally.reading', '{"size":"largest"}');
  }, mode);
  await page.goto('/');
  await page.evaluate(
    async ({ token, text, name }) => {
      const r = await fetch('/engine/files/paste', { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ text, name }) });
      if (!r.ok) throw new Error(await r.text());
    },
    { token: TOKEN, name: `e2e small ${mode}`, text: ['score,region', ...Array.from({ length: 40 }, (_, i) => `${50 + ((i * 7) % 13)},${['North', 'South', 'West'][i % 3]}`)].join('\n') },
  );
  await page.reload();
  await page.getByRole('button', { name: 'Workspaces and files' }).click();
  await page.getByRole('button', { name: mode === 'basic' ? /^e2e small basic \d/ : /^e2e small expert \d/ }).click();
  await expect(page.getByRole('heading', { name: `e2e small ${mode}` })).toBeVisible();
}

test('each step of Basic begins at its heading, however far down the last was read', async ({ page }) => {
  await open(page, 'basic');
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

test('a dialog longer than the window keeps its buttons in sight, and nothing the keyboard goes to is under them', async ({ page }) => {
  await open(page, 'expert');
  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Values/ }).focus();
  await page.keyboard.press('ArrowRight');
  await page.getByRole('menuitem', { name: 'Recode values…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Recode values' });
  const go = dialog.getByRole('button', { name: 'Recode', exact: true });
  await expect(go).toBeInViewport({ ratio: 1 });
  expect(await dialog.evaluate((d) => d.scrollHeight > d.clientHeight)).toBe(true);

  let passed = 0;
  for (let i = 0; i < 40; i++) {
    const where = await go.evaluate((button) => {
      const e = document.activeElement!;
      const foot = button.parentElement!;
      if (foot.contains(e)) return 'buttons';
      return e.getBoundingClientRect().bottom <= foot.getBoundingClientRect().top ? 'above' : `under: ${e.outerHTML.slice(0, 120)}`;
    });
    if (where === 'buttons') break;
    expect(where).toBe('above');
    passed += 1;
    await page.keyboard.press('Tab');
  }
  expect(passed).toBeGreaterThan(4);
  await expect(go).toBeInViewport({ ratio: 1 });
});
