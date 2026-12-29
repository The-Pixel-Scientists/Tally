// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What a change to a file says once it is done (#376). A recode that moves
// labels, or has a rule that no case meets, is right by the rules it was
// given, and only the message tells the person so.

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

test('turning a scale round takes its labels along and says what the rules did', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (method: string, to: string, body?: unknown) => {
        const r = await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(await r.text());
        return r.json();
      };
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name === 'e2e changes')) await engine('DELETE', `/files/${old.id}`);
      const file = (await engine('POST', '/files/paste', { text, name: 'e2e changes' })).file;
      await engine('POST', `/files/${file.id}/transform`, { op: 'syntax', text: "VALUE LABELS sat 1 'Very unhappy' 5 'Very happy' 9 'Refused'.\nMISSING VALUES sat (9)." });
    },
    { token: TOKEN, text: ['person,sat', ...Array.from({ length: 40 }, (_, i) => `${i + 1},${[1, 2, 3, 5, 9][i % 5]}`)].join('\n') },
  );
  await page.reload();
  await page.getByRole('button', { name: /^e2e changes \d/ }).click();
  await expect(page.getByRole('heading', { name: 'e2e changes' })).toBeVisible();

  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Values/ }).click();
  await page.getByRole('menuitem', { name: 'Recode values' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Add a variable to Variables' }).click();
  const list = page.getByRole('listbox', { name: 'Variables for Variables', exact: true });
  await list.getByRole('option', { name: / sat$/ }).click();
  await page.keyboard.press('Escape');
  await expect(list).toHaveCount(0);
  await expect(dialog.getByText(/^Answers now 1 Very unhappy \(8\); 2 \(8\); 3 \(8\); 5 Very happy \(8\); 9 Refused \(8\)$/)).toBeVisible();
  await dialog.getByLabel('Into the same variables').check();
  for (const [n, [from, to]] of [['1', '5'], ['5', '1'], ['7', '1']].entries()) {
    if (n) await dialog.getByRole('button', { name: /Add a rule/ }).click();
    await dialog.getByLabel(`Old value, rule ${n + 1}`).fill(from!);
    await dialog.getByLabel(`New value, rule ${n + 1}`).fill(to!);
  }
  await dialog.getByRole('button', { name: 'Recode', exact: true }).click();

  const said = page.getByText('1 variable recoded.');
  await expect(said).toContainText('No case has 7, so that rule changed nothing.');
  await expect(said).toContainText('The labels of sat went with their codes: 5 is now “Very unhappy”, 1 is now “Very happy”.');
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/recode-said.png` });
});
