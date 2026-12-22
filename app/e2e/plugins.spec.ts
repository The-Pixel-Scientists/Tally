// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Plugins (#38) as a person meets them, against the real engine and a real
// browser: install the example, run it, keep its result, remove it. Then a
// plugin that tries to get out of the sealed room, with a listener on this
// machine that counts anything that does.

import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';
import { choose, install, shot, start } from './plugins/help.ts';

// The data folder outlasts a run on a developer's machine: start with neither plugin installed.
test.beforeEach(async ({ request }) => {
  for (const id of ['gini', 'hostile']) await request.delete(`/engine/plugins/${id}`, { headers: { Authorization: `Bearer ${TOKEN}` } });
});

test('installs a plugin, runs it in the sealed room and takes it away again', async ({ page }) => {
  await start(page);
  const dialog = await install(page, '../examples/plugins/gini', 'Gini and Lorenz');
  await expect(dialog.getByText('This plugin says it is by The Pixel Scientists.')).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).include('[role=dialog]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await shot(page, 'plugin-install');
  await dialog.getByRole('button', { name: 'Install', exact: true }).click();
  await expect(page.getByText(/Installed Gini and Lorenz/)).toBeVisible();

  await choose(page, 'Gini coefficient', 'Amount', 'income');
  await expect(page.getByText('From the plugin Gini and Lorenz 1.0.0 by The Pixel Scientists')).toBeVisible();
  await shot(page, 'plugin-analyse');
  await page.getByRole('button', { name: 'Run Gini coefficient' }).click();
  await expect(page.getByText(/income has a Gini coefficient of 0\.\d\d/).first()).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText(/Tally has not checked its figures/).first()).toBeVisible();
  await expect(page.locator('.tally-chart svg[role=img]').first()).toBeVisible();
  await expect(page.locator('iframe')).toHaveCount(0);
  await shot(page, 'plugin-result');

  await page.keyboard.press('Control+Comma');
  const preferences = page.getByRole('dialog', { name: 'Preferences' });
  await expect(preferences.getByText('Adds Gini coefficient.')).toBeVisible();
  await shot(page, 'plugin-preferences');
  await preferences.getByRole('button', { name: 'Remove Gini and Lorenz' }).click();
  await expect(preferences.getByText('Adds Gini coefficient.')).toHaveCount(0);
});

test('a plugin that means harm gets nothing out, and can be stopped', async ({ page }) => {
  const got: string[] = [];
  const listener = createServer((asked, answer) => {
    got.push(asked.url ?? '');
    answer.writeHead(200, { 'Access-Control-Allow-Origin': '*', 'Content-Type': 'text/javascript' }).end('self.out = 1;');
  });
  listener.on('upgrade', (asked, socket) => {
    got.push(`${asked.url} (socket)`);
    socket.destroy();
  });
  await new Promise<void>((done) => listener.listen(0, '127.0.0.1', done));
  const to = `http://127.0.0.1:${(listener.address() as AddressInfo).port}`;
  try {
    // The listener does count what reaches it.
    await fetch(`${to}/?by=the-test`);
    expect(got.splice(0)).toEqual(['/?by=the-test']);

    await start(page);
    await (await install(page, 'e2e/plugins/hostile', 'Hostile')).getByRole('button', { name: 'Install', exact: true }).click();
    await choose(page, 'Escape', 'Secret', 'income');
    await page.getByLabel('Where to').fill(to);
    await page.getByRole('button', { name: 'Run Escape' }).click();
    const table = page.getByRole('table').filter({ hasText: 'What came of it' }).first();
    await expect(table).toBeVisible({ timeout: 40_000 });
    const came = Object.fromEntries(await table.locator('tbody tr').evaluateAll((rows) => rows.map((r) => [r.children[0]!.textContent, r.children[1]!.textContent] as const)));
    if (process.env['TALLY_SHOTS']) console.log(came);
    expect(Object.keys(came).length).toBeGreaterThan(18);
    expect(came["Tally's page"]).toBe('started: undefinedundefinedundefined');
    expect(came["the shell's commands"]).toBe('started: undefinedundefinedundefinedundefined');
    expect(came['where it is']).toBe('started: null');
    expect(came["the shell's address"]).toMatch(/^refused/);
    expect(came["Tally's own files"]).toMatch(/^refused/);
    expect(came['kept storage']).toBe('started: SecurityError');
    expect(came["this computer's files"]).toBe('started: none');
    // Words are words: no picture, no link.
    await expect(page.getByText('See <img src=x onerror="document.title=1"> and [link removed] for more.').first()).toBeVisible();

    // A plugin that never ends is stopped with its room, and the engine carries on.
    await choose(page, 'Forever', 'Secret', 'income');
    await page.getByRole('button', { name: 'Run Forever' }).click();
    await expect(page.locator('iframe')).toHaveCount(1);
    await page.waitForTimeout(3000);
    await page.getByRole('button', { name: 'Cancel' }).click();
    await expect(page.getByText('Stopped the analysis. Your files are as they were.')).toBeVisible();
    await expect(page.locator('iframe')).toHaveCount(0);

    expect(got, 'what reached the outside').toEqual([]);
  } finally {
    listener.close();
  }
});
