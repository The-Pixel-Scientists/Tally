// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the plugin specs share: a plugin's folder as a file, and the steps a
// person takes to install one and fill in its boxes.

import { execFileSync } from 'node:child_process';
import { mkdtempSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

import { expect } from '@playwright/test';
import type { APIRequestContext, Page } from '@playwright/test';

import { TOKEN } from '../../playwright.config.ts';

/** The data folder outlasts a run on a developer's machine: start with none of these plugins installed. */
export async function clear(request: APIRequestContext) {
  for (const id of ['gini', 'hostile', 'libraries', 'market-research']) await request.delete(`/engine/plugins/${id}`, { headers: { Authorization: `Bearer ${TOKEN}` } });
}

/** A plugin's folder as the file a person would be sent. */
function packed(folder: string): string {
  const file = join(mkdtempSync(join(tmpdir(), 'tally-plugin-')), `${folder.split('/').at(-1)}.tallyplugin`);
  const inside = readdirSync(folder).filter((name) => /\.(json|py)$/.test(name));
  execFileSync('python3', ['-m', 'zipfile', '-c', file, ...inside.map((name) => resolve(folder, name))]);
  return file;
}

export const shot = async (page: Page, name: string) => {
  if (process.env['TALLY_SHOTS']) await page.screenshot({ path: resolve(process.env['TALLY_SHOTS'], `${name}.png`) });
};

export async function start(page: Page) {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles(resolve('../engine/tests/data/study.csv'));
  await expect(page.getByRole('heading', { name: 'study', level: 1 })).toBeVisible();
}

export async function install(page: Page, folder: string, name: string) {
  await page.locator('input[type=file]').first().setInputFiles(packed(folder));
  // The pattern is made from this test's own names, never from anyone's input.
  // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
  const dialog = page.getByRole('dialog', { name: new RegExp(`${name}\\?$`) });
  await expect(dialog).toBeVisible();
  return dialog;
}

export async function choose(page: Page, analysis: string, box: string, variable: string) {
  await page.getByRole('button', { name: /^Analyse/ }).first().click();
  await page.getByRole('navigation', { name: 'Analyses' }).getByRole('button', { name: analysis, exact: true }).click();
  await page.getByRole('button', { name: `Add a variable to ${box}` }).click();
  // The pattern is made from this test's own names, never from anyone's input.
  // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
  await page.getByRole('listbox', { name: `Variables for ${box}` }).getByRole('option', { name: new RegExp(`^\\S+ ${variable}( |$)`) }).click();
}
