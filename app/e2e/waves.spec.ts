// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A second wave added to the first with the real engine: the dialog says how
// the two line up and asks about the one thing only a person can say, the
// waves are compared, and one Undo takes the cases away again.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

const row = (i: number, wave: 1 | 2) =>
  wave === 1 ? [i, 1 + (i % 2), 1 + (i % 4), i % 9 === 0 ? 3 : 1 + (i % 2)] : [i, i % 2 ? 'Women' : 'Men', 4 - (i % 3), i % 9 === 0 ? 3 : 1 + (i % 2)];
const csv = (head: string[], wave: 1 | 2, n: number) => [head.join(','), ...Array.from({ length: n }, (_, i) => row(i + 1, wave).join(','))].join('\n');
const LABELS = `VARIABLE LABELS sat 'How good is the service?'.
VALUE LABELS sat 1 'Very bad' 2 'Bad' 3 'Good' 4 'Very good'`;

test('a new wave is added, asked about where it differs, and compared', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, one, two, labels }) => {
      const engine = async (method: string, to: string, body?: unknown) => {
        const r = await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(await r.text());
        return r.json();
      };
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name.startsWith('e2e wave'))) await engine('DELETE', `/files/${old.id}`);
      const second = (await engine('POST', '/files/paste', { text: two, name: 'e2e wave 2026' })).file;
      await engine('POST', `/files/${second.id}/transform`, { op: 'syntax', text: `${labels} /why 1 'Cost' 2 'Time' 3 'Rather not say'.` });
      const first = (await engine('POST', '/files/paste', { text: one, name: 'e2e wave 2025' })).file;
      await engine('POST', `/files/${first.id}/transform`, { op: 'syntax', text: `${labels} /sex 1 'Men' 2 'Women' /why 1 'Cost' 2 'Time' 3 'Other'.` });
    },
    { token: TOKEN, one: csv(['person', 'sex', 'sat', 'why'], 1, 120), two: csv(['person', 'sex', 'sat', 'why'], 2, 90), labels: LABELS },
  );
  await page.reload();
  const own = page.getByRole('button', { name: /^e2e wave 2025 \d/ });
  await own.click();
  await expect(own).toHaveAttribute('aria-current', 'true');

  await page.getByRole('button', { name: 'Change', exact: true }).click();
  await page.getByRole('menuitem', { name: /^Combine and reshape files/ }).click();
  await page.getByRole('menuitem', { name: 'Add cases or variables from another file…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add cases or variables from another file' });
  await dialog.getByRole('combobox', { name: 'From' }).selectOption({ label: 'e2e wave 2026 (90 cases, 4 variables)' });
  await expect(dialog.getByText('matched by their labels: sex')).toBeVisible();
  await expect(dialog.getByRole('region', { name: 'The same code, another label' })).toContainText('3 = Rather not say');
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'waves-ask.png') });
  await dialog.getByRole('combobox', { name: 'What why is' }).selectOption('different');
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).include('[role=dialog]').analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await dialog.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByText('90 cases added from e2e wave 2026; the file now has 210.')).toBeVisible();
  await expect(dialog).toBeHidden();
  await expect(own).toContainText('210 cases');
  await expect(own).toContainText('5 variables');
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'waves-done.png') });

  // Compared straight after, from the menu of everything.
  await page.keyboard.press('Control+k');
  await page.keyboard.type('Change between waves');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'What has changed since the last wave of a survey?' })).toBeVisible();
  for (const [slot, names] of [['Questions to follow', ['sat', 'sex', 'why']], ['Waves', ['wave']]] as const)
    for (const name of names) {
      await page.getByRole('button', { name: new RegExp(`^(Add a variable|Add another) to ${slot}$`) }).click();
      await page.keyboard.type(name);
      const list = page.getByRole('listbox', { name: `Variables for ${slot}`, exact: true });
      await list.getByRole('option', { name: new RegExp(`(?:^| )${name}$`, 'i') }).click();
      if (await list.isVisible()) await page.keyboard.press('Escape');
      await expect(page.getByRole('listbox')).toHaveCount(0);
    }
  await page.getByRole('button', { name: 'Run Change between waves' }).click();
  await expect(page.getByRole('row', { name: /^why Rather not say 0\.0% 11\.1% 11\.1 / }).first()).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], 'waves-result.png'), fullPage: true });
  await page.keyboard.press('Control+1');

  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(own).toContainText('120 cases');
});
