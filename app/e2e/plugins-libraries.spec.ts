// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The add-on plugins run in (#38), as scripts/build_plugin_room.py makes it:
// every library a plugin may ask for loads in the sealed room and works. It
// needs that add-on, named in TALLY_ADDONS_PATH, so it runs where one is
// built (.github/workflows/plugin-room.yml) and not with the other specs,
// which have only Pyodide's own files.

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
