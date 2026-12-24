// SPDX-License-Identifier: AGPL-3.0-or-later
//
// An accessibility pass over every workspace and dialog, in the light and
// dark schemes, with axe-core against WCAG 2.2 AA. It runs against the real
// engine with the study file open and one result in the Report, at full
// width and in a narrow window.

import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

const H = { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' };

async function engine<T>(page: Page, method: string, path: string, body?: unknown): Promise<T> {
  return page.evaluate(
    async ({ method, path, body, headers }) => {
      const r = await fetch(`/engine${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
      if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${await r.text()}`);
      return r.json();
    },
    { method, path, body, headers: H },
  ) as Promise<T>;
}

/** Fails with every rule broken, where it was broken, and why. */
async function check(page: Page, where: string) {
  // Colours are judged as they end up, not part way through a dialog's fade.
  // One cut short, as when the window changes size, has ended too, though its promise fails.
  await page.evaluate(() => Promise.allSettled(document.getAnimations().filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  const found = violations.map((v) => `${v.id} (${v.impact}): ${v.help}\n${v.nodes.map((n) => `  ${n.target.join(' ')}: ${n.failureSummary?.split('\n').slice(1, 2).join(' ').trim()}`).join('\n')}`);
  expect(found, `${where}:\n${found.join('\n')}`).toEqual([]);
}

let fileId: string | undefined;

for (const scheme of ['light', 'dark'] as const) {
  test.describe(`${scheme} scheme`, () => {
    test.beforeEach(async ({ page }) => {
      await page.addInitScript((scheme) => {
        localStorage.setItem('tally.mode', 'expert');
        localStorage.setItem('colour-scheme', scheme);
      }, scheme);
      await page.goto('/');
      await expect(page.getByText('Engine ready')).toBeVisible();
      const files = (await engine<{ files: { id: string; name: string }[] }>(page, 'GET', '/files')).files;
      fileId = files.find((f) => f.name === 'a11y study')?.id;
      if (!fileId) {
        await page.locator('input[type=file]').first().setInputFiles(resolve('../engine/tests/data/study.csv'));
        await expect.poll(async () => (await engine<{ files: { id: string; name: string }[] }>(page, 'GET', '/files')).files.length).toBeGreaterThan(files.length);
        const now = (await engine<{ files: { id: string; name: string }[] }>(page, 'GET', '/files')).files;
        fileId = now.find((f) => !files.some((g) => g.id === f.id))!.id;
        await engine(page, 'PATCH', `/files/${fileId}`, { name: 'a11y study' });
        await engine(page, 'POST', `/files/${fileId}/run`, { procedure: 'crosstabs', spec: { slots: { rows: ['region'], cols: ['gender'] }, options: {} } });
        await page.reload();
        await expect(page.getByText('Engine ready')).toBeVisible();
      }
      await page.getByRole('button', { name: /^a11y study \d/ }).click();
      await expect(page.getByRole('heading', { name: 'a11y study', level: 1 })).toBeVisible();
    });

    test('Data: cases, variables, data check and steps', async ({ page }) => {
      await page.getByRole('grid').getByRole('gridcell').first().waitFor();
      await check(page, 'Cases');
      for (const tab of ['Variables', 'Data check', 'Steps']) {
        await page.getByRole('tab', { name: new RegExp(`^${tab}`) }).click();
        await check(page, tab);
      }
    });

    test('Analyse: the list and a dialog with its preview', async ({ page }) => {
      await page.keyboard.press('Control+2');
      await check(page, 'Analyse overview');
      await page.getByRole('navigation', { name: 'Analyses' }).getByRole('button', { name: /^Crosstabs/ }).click();
      await check(page, 'Crosstabs dialog');
    });

    test('Report with a result', async ({ page }) => {
      await page.keyboard.press('Control+3');
      // Charts draw as they come near the window, so scroll to the first, as reading down would.
      await page.locator('article .tally-chart').first().scrollIntoViewIfNeeded();
      await page.locator('article .tally-chart svg').first().waitFor();
      await check(page, 'Report');
    });

    test('Preferences, shortcuts and the command palette', async ({ page }) => {
      await page.keyboard.press('Control+,');
      await page.getByRole('dialog', { name: 'Preferences' }).waitFor();
      await check(page, 'Preferences');
      await page.keyboard.press('Escape');
      await page.keyboard.press('Control+/');
      await page.getByRole('dialog').waitFor();
      await check(page, 'Keyboard shortcuts');
      await page.keyboard.press('Escape');
      await page.keyboard.press('Control+k');
      await page.getByRole('dialog', { name: 'Find anything' }).waitFor();
      await check(page, 'Command palette');
    });

    test('A narrow window: the folded side column, one analysis and the Report', async ({ page }) => {
      // 1280 pixels at 200% zoom.
      await page.setViewportSize({ width: 640, height: 430 });
      await check(page, 'Narrow Data');
      await page.getByRole('button', { name: 'Workspaces and files' }).click();
      await page.getByRole('dialog', { name: 'Workspaces and files' }).waitFor();
      await check(page, 'Folded side column');
      await page.getByRole('dialog').getByRole('button', { name: /^Analyse/ }).click();
      await page.getByRole('navigation', { name: 'Analyses' }).getByRole('button', { name: /^Crosstabs/ }).click();
      await page.getByRole('button', { name: 'All analyses' }).waitFor();
      await check(page, 'Narrow Crosstabs dialog');
      await page.keyboard.press('Control+3');
      // Charts draw as they come near the window, so scroll to the first, as reading down would.
      await page.locator('article .tally-chart').first().scrollIntoViewIfNeeded();
      await page.locator('article .tally-chart svg').first().waitFor();
      await check(page, 'Narrow Report');
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    });

    test('Every menu stays inside the smallest window, at the largest text size', async ({ page }) => {
      await page.setViewportSize({ width: 960, height: 600 });
      await page.keyboard.press('Control+,');
      await page.getByRole('dialog', { name: 'Preferences' }).getByRole('radio', { name: 'Largest' }).check({ force: true });
      await page.keyboard.press('Escape');
      const fits = async (where: string) => {
        const triggers = page.locator('main button[aria-haspopup="menu"]');
        const n = await triggers.count();
        expect(n, where).toBeGreaterThan(0);
        for (let i = 0; i < n; i++) {
          const name = `${where}: ${await triggers.nth(i).innerText()}`;
          await triggers.nth(i).scrollIntoViewIfNeeded();
          await triggers.nth(i).click();
          const last = page.getByRole('menu').locator('[role^=menuitem]').last();
          await page.getByRole('menu').waitFor();
          const box = (await page.getByRole('menu').boundingBox())!;
          expect(box.y, name).toBeGreaterThanOrEqual(0);
          expect(box.y + box.height, name).toBeLessThanOrEqual(600);
          // Its last entry can be reached, and nothing lies over it (a message in the corner did, #353).
          await page.keyboard.press('End');
          expect(await last.evaluate((e) => { const b = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)); }), name).toBe(true);
          await page.keyboard.press('Escape');
        }
      };
      await fits('Data');
      await page.keyboard.press('Control+3');
      await page.locator('article').first().waitFor();
      await fits('Report');
    });

    test('At 320 pixels wide, every view of the file and the palette fit', async ({ page }) => {
      // 1280 pixels at 400% zoom: content reflows rather than scrolling sideways (WCAG 1.4.10).
      await page.setViewportSize({ width: 320, height: 640 });
      const tabs = page.getByRole('tablist', { name: 'Views of the file' }).getByRole('tab');
      await expect(tabs).toHaveCount(4);
      for (const tab of await tabs.all()) {
        const box = (await tab.boundingBox())!;
        expect(box.x + box.width).toBeLessThanOrEqual(320);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
      // The command palette's search box gives way rather than pushing its Esc hint out.
      await page.keyboard.press('Control+k');
      const palette = page.getByRole('dialog', { name: 'Find anything' });
      await palette.waitFor();
      expect(await palette.evaluate((d) => d.scrollWidth - d.clientWidth)).toBeLessThanOrEqual(0);
    });
  });
}
