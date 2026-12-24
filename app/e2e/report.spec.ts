// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The web page a person downloads and passes on (#99): a report holding a
// result from every analysis of the made-up survey, checked with axe-core in
// both colour schemes, on a wide window and on a phone's.

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

interface Case {
  procedure: string;
  file: string | null;
  known: boolean;
  weight: string | null;
  slots: Record<string, string[]>;
  options: Record<string, unknown>;
}

const CASES = (JSON.parse(readFileSync(resolve('e2e/cases.json'), 'utf-8')) as Case[]).filter((c) => c.file === 'study.csv' && c.known);
const NAME = 'e2e report';

test('a downloaded web page of every analysis meets WCAG 2.2 AA', async ({ page, browser }, info) => {
  test.setTimeout(240_000);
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
  const listed = async () => (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files;

  // A file of its own, opened afresh, so the report holds these runs and no others.
  for (const old of (await listed()).filter((f) => f.name === NAME)) await engine('DELETE', `/files/${old.id}`);
  const before = new Set((await listed()).map((f) => f.id));
  await page.locator('input[type=file]').first().setInputFiles(resolve('../engine/tests/data/study.csv'));
  let id = '';
  await expect.poll(async () => (id = (await listed()).find((f) => !before.has(f.id))?.id ?? '')).not.toBe('');
  await engine('POST', `/files/${id}/transform`, { op: 'variable', name: 'region', values: { '1': 'North', '2': 'South', '3': 'East', '4': 'West' }, measure: 'nominal', label: 'Region' });
  await engine('POST', `/files/${id}/transform`, { op: 'variable', name: 'gender', values: { '1': 'Women', '2': 'Men' }, measure: 'nominal', label: 'Gender' });
  await engine('PATCH', `/files/${id}`, { name: NAME });
  for (const c of CASES) {
    await engine('POST', `/files/${id}/transform`, { op: 'weight', var: c.weight });
    await engine('POST', `/files/${id}/run`, { procedure: c.procedure, spec: { slots: c.slots, options: c.options } });
  }

  await page.reload();
  const file = page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) });
  await file.click();
  await expect(file).toHaveAttribute('aria-current', 'true');
  await page.keyboard.press('Control+3');
  await page.getByRole('button', { name: /^Download/ }).first().click();
  const saved = page.waitForEvent('download', { timeout: 120_000 });
  await page.getByRole('menuitem', { name: /^More kinds/ }).click();
  await page.getByRole('menuitem', { name: /^Web page/ }).click();
  const path = info.outputPath('report.html');
  await (await saved).saveAs(path);

  for (const colorScheme of ['light', 'dark'] as const) {
    for (const width of [1280, 320]) {
      const context = await browser.newContext({ colorScheme, viewport: { width, height: 800 } });
      const report = await context.newPage();
      await report.goto(`file://${path}`);
      expect(await report.getByRole('heading', { level: 2 }).count()).toBeGreaterThanOrEqual(CASES.length);
      await settled(report);
      const { violations } = await new AxeBuilder({ page: report }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']).analyze();
      const found = violations.map((v) => `${v.id} (${v.impact}): ${v.help}\n${v.nodes.slice(0, 5).map((n) => `  ${n.target.join(' ')}: ${n.html.slice(0, 160)}`).join('\n')}`);
      expect(found, `${colorScheme}, ${width} wide\n${found.join('\n')}`).toEqual([]);
      await context.close();
    }
  }
});
