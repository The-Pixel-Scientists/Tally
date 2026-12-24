// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The add-on plugins run in (#38), as scripts/build_plugin_room.py makes it:
// every library a plugin may ask for loads in the sealed room and works. It
// needs that add-on, named in TALLY_ADDONS_PATH, so it runs where one is
// built (.github/workflows/plugin-room.yml) and not with the other specs,
// which have only Pyodide's own files.

import { resolve } from 'node:path';

import { expect, test } from '@playwright/test';

import { choose, clear, install, start } from './plugins/help.ts';

test.skip(!process.env['TALLY_ADDONS_PATH'], 'needs the add-on scripts/build_plugin_room.py makes');

test.beforeEach(({ request }) => clear(request));

test('every library a plugin may ask for works in the sealed room', async ({ page }) => {
  await start(page);
  await (await install(page, 'e2e/plugins/libraries', 'Libraries')).getByRole('button', { name: 'Install', exact: true }).click();
  await choose(page, 'Slopes', 'Outcome', 'income');
  await choose(page, 'Slopes', 'Predictor', 'age');
  await page.getByRole('button', { name: 'Run Slopes' }).click();
  await expect(page.getByText('5 libraries agree on the slope.').first()).toBeVisible({ timeout: 80_000 });
  await expect(page.getByRole('table').filter({ hasText: 'statsmodels' }).first()).toBeVisible();
});

test('the market research plugin works in the sealed room', async ({ page }) => {
  await start(page);
  await (await install(page, '../examples/plugins/market-research', 'Market research')).getByRole('button', { name: 'Install', exact: true }).click();
  await expect(page.getByText(/Installed Market research/)).toBeVisible();
  await page.locator('input[type=file]').first().setInputFiles(resolve('../engine/tests/data/conjoint.csv'));
  await expect(page.getByRole('heading', { name: 'conjoint', level: 1 })).toBeVisible();
  const what = 'Conjoint: what drives a choice';
  for (const [box, variable] of [['Who answered', 'id'], ['Which question', 'question'], ['Whether it was chosen', 'chosen'], ['Features', 'brand'], ['Price', 'price']] as const) await choose(page, what, box, variable);
  await page.getByRole('button', { name: `Run ${what}` }).click();
  await expect(page.getByText(/^price counts most in what people choose, with \d\d% of the importance/).first()).toBeVisible({ timeout: 80_000 });
  await expect(page.getByRole('table').filter({ hasText: 'None of these' }).first()).toBeVisible();
});
