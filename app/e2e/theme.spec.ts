// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A report's theme, from the file a person adds to the deck they download,
// and in a project opened on a computer that has never seen it (#98, #335).

import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

test('a theme reaches the slides and stays with the project', async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const engine = <T>(method: string, path: string, body?: unknown) =>
    page.evaluate(
      async ({ method, path, body, token }) => {
        const r = await fetch(`/engine${path}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${await r.text()}`);
        return r.json();
      },
      { method, path, body, token: TOKEN },
    ) as Promise<T>;
  const show = async (name: string) => {
    await page.reload();
    // The pattern is made from this test's own names, never from anyone's input.
    // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
    const file = page.getByRole('button', { name: new RegExp(`^${name} \\d`) });
    await file.click();
    await expect(file).toHaveAttribute('aria-current', 'true');
    await page.keyboard.press('Control+3');
  };

  for (const old of (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files.filter((f) => f.name.startsWith('e2e theme'))) await engine('DELETE', `/files/${old.id}`);
  const { file } = await engine<{ file: { id: string } }>('POST', '/files/open', { path: resolve('../engine/tests/data/study.csv'), name: 'e2e theme' });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['region'] }, options: {} } });
  await show('e2e theme');

  await page.locator('input[type=file][accept^=".json"]').setInputFiles(resolve('../docs/themes/example.json'));
  await expect(page.getByRole('button', { name: 'Theme: Harbour' })).toBeVisible();
  await page.getByRole('button', { name: /^Download/ }).first().click();
  const saved = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: /^Slides/ }).click();
  const deck = info.outputPath('deck.pptx');
  await (await saved).saveAs(deck);
  const part = (name: string) => execFileSync('python3', ['-I', '-c', 'import sys, zipfile; sys.stdout.write(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]).decode())', deck, name], { encoding: 'utf-8' });
  expect(part('ppt/theme/theme1.xml')).toMatch(/<a:accent1>\s*<a:srgbClr val="0B5D6B"\/>/);
  expect(part('ppt/theme/theme1.xml')).toContain('Source Serif 4');
  expect(part('ppt/slides/slide1.xml')).toContain('descr="Harbour"');

  // Saved, closed, and opened where no theme was ever added.
  const path = info.outputPath('themed.tally');
  await engine('POST', `/files/${file.id}/save`, { path });
  await engine('DELETE', `/files/${file.id}`);
  await engine('POST', '/files/open', { path });
  await page.evaluate(() => localStorage.removeItem('tally.themes'));
  await show('e2e theme');
  await expect(page.getByRole('button', { name: 'Theme: Harbour' })).toBeVisible();
  // Another choice leaves it on the list, and is the report's own from then on.
  await page.getByRole('button', { name: 'Theme: Harbour' }).click();
  await page.getByRole('menuitemradio', { name: 'Fairfold' }).click();
  await expect(page.getByRole('button', { name: 'Theme: Fairfold' })).toBeVisible();
  await page.getByRole('button', { name: 'Theme: Fairfold' }).click();
  await expect(page.getByRole('menuitemradio', { name: 'Harbour' })).toBeVisible();
});
