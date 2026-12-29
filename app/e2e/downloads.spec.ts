// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A report with a chart in it, downloaded as Word, slides and Excel the way a
// person does it: the page draws each chart's picture and sends it. There are
// two questions, so that more comes after the first one's chart (#520).

import { execFileSync } from 'node:child_process';

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

test('a report with a chart downloads as Word, slides and Excel', async ({ page }, info) => {
  test.setTimeout(120_000);
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const lines = ['Team,Happy', ...Array.from({ length: 60 }, (_, i) => `${['North', 'South', 'West'][i % 3]},${i % 4 === 0 ? 'No' : 'Yes'}`)];
  await page.locator('input[type=file]').first().setInputFiles({ name: 'e2e downloads.csv', mimeType: 'text/csv', buffer: Buffer.from(lines.join('\n')) });
  await expect(page.getByText('Opened e2e downloads.csv:')).toBeVisible();
  await page.keyboard.press('Control+2');
  await page.getByRole('button', { name: /^Describe my data/ }).click();
  await page.getByRole('button', { name: /^Add (a variable|another)/ }).first().click();
  await page.getByRole('option', { name: /Team/ }).first().click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Add (a variable|another)/ }).first().click();
  await page.getByRole('option', { name: /Happy/ }).first().click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Look at/ }).click();
  await page.getByRole('button', { name: 'Find the right test' }).click();
  await page.getByRole('button', { name: 'Run Frequencies' }).click();
  await expect(page.getByRole('img', { name: /Team/ }).first()).toBeVisible();

  await page.keyboard.press('Control+3');
  for (const [item, ext, pictures] of [[/^Word/, 'docx', 'word/media/'], [/^Slides/, 'pptx', 'ppt/media/'], [/^Excel/, 'xlsx', '']] as const) {
    await page.getByRole('button', { name: /^Download/ }).first().click();
    if (ext === 'xlsx') await page.getByRole('menuitem', { name: /^More kinds/ }).click();
    const saved = page.waitForEvent('download', { timeout: 30_000 });
    await page.getByRole('menuitem', { name: item }).click();
    const path = info.outputPath(`report.${ext}`);
    await (await saved).saveAs(path);
    const names = execFileSync('python3', ['-I', '-c', 'import sys, zipfile; print("\\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))', path], { encoding: 'utf-8' }).split('\n');
    expect(names).toContain('[Content_Types].xml');
    if (pictures) expect(names.some((n) => n.startsWith(pictures)), `the chart's picture in the ${ext}`).toBe(true);
  }
  await page.evaluate(async (token) => {
    const headers = { Authorization: `Bearer ${token}` };
    const { files } = (await (await fetch('/engine/files', { headers })).json()) as { files: { id: string; name: string }[] };
    for (const f of files.filter((x) => x.name === 'e2e downloads')) await fetch(`/engine/files/${f.id}`, { method: 'DELETE', headers });
  }, TOKEN);
});
