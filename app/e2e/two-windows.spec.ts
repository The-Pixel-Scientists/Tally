// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The same file in two windows, with the real engine. Each window catches up
// with the other when the person comes back to it, so a cell typed over, or a
// result moved, is the one they were looking at.

import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

const cases = Array.from({ length: 40 }, (_, i) => `${40 - i},${i % 3},${i}`).join('\n');

async function engine(page: Page, method: string, to: string, body?: unknown) {
  return page.evaluate(
    async ({ token, method, to, body }) => {
      const r = await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
      return r.json();
    },
    { token: TOKEN, method, to, body },
  );
}
/** What the system tells a window when the person comes to it. */
const comeTo = (page: Page) => page.evaluate(() => void window.dispatchEvent(new Event('focus')));

test('two windows on one file keep up with each other', async ({ page, context }) => {
  await context.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  for (const old of (await engine(page, 'GET', '/files')).files.filter((f: { name: string }) => f.name.startsWith('e2e shared'))) await engine(page, 'DELETE', `/files/${old.id}`);
  const { id } = (await engine(page, 'POST', '/files/paste', { text: `person,group,score\n${cases}`, name: 'e2e shared' })).file;
  for (const v of ['group', 'score']) await engine(page, 'POST', `/files/${id}/run`, { procedure: 'frequencies', spec: { slots: { vars: [v] } } });
  await page.reload();
  const other = await context.newPage();
  await other.goto('/');
  for (const p of [page, other]) {
    await p.getByRole('button', { name: /^e2e shared \d/ }).click();
    await expect(p.getByRole('gridcell', { name: '40', exact: true }).first()).toBeVisible();
  }

  // One window sorts the cases for good and adds a variable. The first case in the other is no longer the one it shows.
  await engine(page, 'POST', `/files/${id}/transform`, { op: 'sort', by: [{ var: 'person', desc: false }] });
  await engine(page, 'POST', `/files/${id}/transform`, { op: 'compute', target: 'twice', expr: 'score * 2' });
  await comeTo(other);
  await expect(other.getByText('e2e shared was changed outside this window. This is how it stands now.')).toBeVisible();
  await expect(other.getByRole('columnheader', { name: /twice/ })).toBeVisible();
  await expect(other.getByRole('row').nth(1).getByRole('gridcell').first()).toHaveText('1');

  // A result removed in one window has gone from the other, and what is left can still be moved.
  const results = (await engine(page, 'GET', `/files/${id}/output`)).results as { id: string }[];
  await engine(page, 'DELETE', `/files/${id}/output/${results[0]!.id}`);
  await engine(page, 'POST', `/files/${id}/output`, { kind: 'heading', text: 'Added in the first window' });
  await comeTo(other);
  await other.keyboard.press('Control+3');
  await expect(other.getByText('Added in the first window').first()).toBeVisible();

  // Removed in one window, it is not left on show in the other.
  await engine(page, 'DELETE', `/files/${id}`);
  await comeTo(other);
  await expect(other.getByText('e2e shared was removed in another window.')).toBeVisible();
  await expect(other.getByRole('button', { name: /^e2e shared \d/ })).toHaveCount(0);
});
