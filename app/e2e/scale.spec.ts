// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One score from several questions (#380), with the keyboard alone: the
// question worded the other way round is offered only from those chosen, and
// the message says what was done.

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

test('makes a scale with no pointer, and says which question runs against the rest', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const rows = Array.from({ length: 40 }, (_, i) => [i + 1, 1 + (i % 5), 1 + ((i + (i % 3 ? 0 : 1)) % 5), 5 - (i % 5)].join(','));
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (method: string, to: string, body?: unknown) => {
        const r = await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(await r.text());
        return r.json();
      };
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name === 'e2e scale')) await engine('DELETE', `/files/${old.id}`);
      await engine('POST', '/files/paste', { text, name: 'e2e scale' });
    },
    { token: TOKEN, text: ['person,calm,content,worried', ...rows].join('\n') },
  );
  await page.reload();
  await page.getByRole('button', { name: /^e2e scale \d/ }).click();
  await expect(page.getByRole('heading', { name: 'e2e scale' })).toBeVisible();

  const make = async (into: string, turn: boolean) => {
    await page.getByRole('button', { name: 'Change', exact: true }).focus();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('menu')).toBeVisible();
    await expect(page.getByRole('menuitem', { name: /^Variables/ })).toBeFocused();
    await page.keyboard.press('ArrowRight');
    await expect(page.getByRole('menuitem', { name: 'Compute a variable…' })).toBeFocused();
    await page.keyboard.type('Make a scale');
    await expect(page.getByRole('menuitem', { name: 'Make a scale…' })).toBeFocused();
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Make a scale' });
    await expect(dialog).toBeVisible();
    const pick = async (box: string, names: string[]) => {
      await dialog.getByRole('button', { name: `Add a variable to ${box}` }).focus();
      await page.keyboard.press('Enter');
      const list = page.getByRole('listbox', { name: `Variables for ${box}`, exact: true });
      await expect(list).toBeVisible();
      if (box !== 'Questions') await expect(list.getByRole('option')).toHaveCount(3);
      for (const name of names) {
        await page.keyboard.type(name);
        await page.keyboard.press('Enter');
      }
      await page.keyboard.press('Escape');
      await expect(list).toHaveCount(0);
      // The list hands the focus back a moment after it has gone, and would take it from the next box.
      await expect(dialog.getByRole('button', { name: `Add another to ${box}` })).toBeFocused();
    };
    await pick('Questions', ['calm', 'content', 'worried']);
    if (turn) await pick('Worded the other way round', ['worried']);
    await dialog.getByRole('textbox', { name: 'New variable' }).focus();
    await page.keyboard.type(into);
    if (process.env.TALLY_SHOTS) await page.screenshot({ path: `${process.env.TALLY_SHOTS}/${into}.png` });
    await page.keyboard.press('Enter');
    await expect(dialog).toHaveCount(0);
  };

  await make('ease', true);
  await expect(page.getByText(/ease made from 3 questions for 40 cases\. worried was turned round, on answers from 1 to 5\./).first()).toBeVisible();
  await make('raw', false);
  await expect(page.getByText(/worried runs against the rest\. Is it worded the other way round\?/).first()).toBeVisible();
});
