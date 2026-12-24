// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Six questions that share their answers, described in one step from the
// Variables view, with the real engine (#402).

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

test('several variables take one variable’s labels and missing codes, and one Undo takes them back', async ({ page }) => {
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
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name === 'e2e several')) await engine('DELETE', `/files/${old.id}`);
      const file = (await engine('POST', '/files/paste', { text, name: 'e2e several' })).file;
      await engine('POST', `/files/${file.id}/transform`, { op: 'syntax', text: "VALUE LABELS q1 1 'Strongly disagree' 2 'Disagree' 3 'Neither' 4 'Agree' 5 'Strongly agree' 9 'Refused'.\nMISSING VALUES q1 (9)." });
    },
    { token: TOKEN, text: ['town,q1,q2,q3,q4,q5,q6', ...Array.from({ length: 40 }, (_, i) => `${i % 3 ? 'Leeds' : 'York'},${[0, 1, 2, 3, 4, 5].map((q) => [1, 2, 3, 4, 5, 9][(i + q) % 6]).join(',')}`)].join('\n') },
  );
  await page.reload();
  await page.getByRole('button', { name: /^e2e several \d/ }).click();
  await expect(page.getByRole('heading', { name: 'e2e several' })).toBeVisible();
  await page.getByRole('tab', { name: 'Variables' }).click();

  // All of them, less the one that is words, by keyboard.
  await page.getByRole('checkbox', { name: 'Tick every variable' }).focus();
  await page.keyboard.press('Space');
  await expect(page.getByText('7 variables ticked')).toBeVisible();
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/several-bar.png` });
  await page.getByRole('button', { name: 'Use the labels of…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Describe 7 variables' });
  await expect(dialog.getByRole('combobox', { name: 'Use the labels of' })).toHaveValue('q1');
  await expect(dialog.getByText('1 Strongly disagree, 2 Disagree, 3 Neither, 4 Agree, 5 Strongly agree, 9 Refused. Missing codes: 9.')).toBeVisible();
  await dialog.getByRole('combobox', { name: 'Measure' }).selectOption('ordinal');
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: `${process.env['TALLY_SHOTS']}/several.png` });
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('The measure, value labels and missing codes of 5 variables are now set, with q1\'s labels. town was left as it was: only a variable of numbers can take what q1 has.')).toBeVisible();
  const row = (name: string) => page.getByRole('row').filter({ has: page.getByRole('checkbox', { name: `Tick ${name}` }) });
  await expect(row('q6')).toContainText('1 Strongly disagree, 2 Disagree');
  await expect(row('q6')).toContainText('1 to 5');
  await expect(row('town')).not.toContainText('Strongly');
  await expect(page.getByRole('button', { name: 'Use the labels of…' })).toBeFocused();
  await settled(page);
  const bar = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(bar.violations.map((v) => `${v.id} ${v.nodes[0]?.html}`)).toEqual([]);

  await page.keyboard.press('Control+z');
  await expect(row('q6')).toContainText('1 to 9');
  await expect(row('q1')).toContainText('1 to 5');
});
