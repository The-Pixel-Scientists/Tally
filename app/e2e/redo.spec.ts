// SPDX-License-Identifier: AGPL-3.0-or-later
//
// An Undo too many costs nothing: the message says what went and offers it
// back, the keys go both ways, and Steps shows what is waiting.

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

test('what was undone comes back, by its message, its keys and in Steps', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const text = ['age,site', ...Array.from({ length: 30 }, (_, i) => `${20 + i},${'ab'[i % 2]}`)].join('\n');
  await page.locator('input[type="file"]').first().setInputFiles({ name: 'e2e redo.csv', mimeType: 'text/csv', buffer: Buffer.from(text) });
  await expect(page.getByRole('heading', { name: 'e2e redo' })).toBeVisible();

  const steps = page.getByRole('tab', { name: /^Steps/ });
  for (const name of ['one', 'two', 'three']) {
    await page.keyboard.press('Control+k');
    await page.keyboard.type('Compute a variable');
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Compute a variable' });
    await dialog.getByLabel('Into').fill(name);
    await dialog.getByLabel('Formula').fill('age + 1');
    await dialog.getByRole('button', { name: 'Compute' }).click();
    await expect(dialog).toHaveCount(0);
  }
  await expect(steps).toHaveText('Steps (3)');

  // By its keys, and never past the last.
  await steps.click();
  await page.keyboard.press('Control+z');
  await expect(steps).toHaveText('Steps (2)');
  await page.keyboard.press('Control+z');
  await expect(steps).toHaveText('Steps (1)');
  await page.keyboard.press('Control+Shift+z');
  await expect(steps).toHaveText('Steps (2)');
  await page.keyboard.press('Control+y');
  await expect(steps).toHaveText('Steps (3)');
  await page.keyboard.press('Control+y');
  await expect(page.getByText('There is nothing to redo.')).toBeVisible();
  await expect(steps).toHaveText('Steps (3)');

  // Several undone at once come back at once from the message.
  await page.getByRole('button', { name: /^Go back to before this/ }).first().click();
  await expect(steps).toHaveText('Steps');
  await expect(page.getByText('No changes yet')).toBeVisible();
  await page.getByRole('status').filter({ hasText: 'The last 3 changes were undone.' }).getByRole('button', { name: 'Redo' }).click();
  await expect(steps).toHaveText('Steps (3)');

  // And one at a time in Steps, until something else is changed.
  await page.getByRole('button', { name: 'Undo', exact: true }).last().click();
  await expect(steps).toHaveText('Steps (2)');
  await expect(page.getByRole('tabpanel').getByText(/^Undone: .*three/)).toBeVisible();
  await page.getByRole('tabpanel').getByRole('button', { name: 'Redo' }).click();
  await expect(steps).toHaveText('Steps (3)');
  await expect(page.getByRole('tabpanel').getByRole('button', { name: 'Redo' })).toHaveCount(0);

  // By keyboard alone, the place stays on what can be pressed next.
  const undo = page.getByRole('tabpanel').getByRole('button', { name: 'Undo', exact: true });
  const redo = page.getByRole('tabpanel').getByRole('button', { name: 'Redo' });
  for (const [press, next] of [[undo, undo], [undo, undo], [undo, redo], [redo, redo], [redo, redo], [redo, undo]] as const) {
    await press.press('Enter');
    await expect(next).toBeFocused();
    await page.waitForTimeout(150);
  }
  await expect(steps).toHaveText('Steps (3)');

  // A file that is removed takes the offer of its last change with it.
  await undo.press('Enter');
  const offer = page.getByRole('status').getByRole('button', { name: 'Redo' });
  await expect(offer).toBeVisible();
  const listed = page.getByRole('complementary').getByRole('button', { name: /^e2e redo/ });
  await listed.focus();
  await page.keyboard.press('Delete');
  await expect(page.getByText(/^Removed e2e redo and its results/)).toBeVisible();
  await expect(offer).toHaveCount(0);
});

test('the keyboard keeps its place when it is quicker than the engine', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const text = ['age,site', ...Array.from({ length: 30 }, (_, i) => `${20 + i},${'ab'[i % 2]}`)].join('\n');
  const id = await page.evaluate(
    async ({ token, text }) => {
      const engine = async (to: string, body: unknown) => (await fetch(`/engine${to}`, { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
      const { file } = await engine('/files/paste', { text, name: 'e2e quick keys' });
      for (const target of ['one', 'two']) await engine(`/files/${file.id}/transform`, { op: 'compute', target, expr: 'age + 1' });
      return file.id as string;
    },
    { token: TOKEN, text },
  );
  await page.reload();
  await page.getByRole('button', { name: /^e2e quick keys \d/ }).click();
  await page.getByRole('tab', { name: /^Steps/ }).click();
  // Both presses are made before the first is answered, which is held back until the second has been made. It is held
  // in the page itself, which also writes down each part in its turn: a press with no answer then says how far it got.
  await page.evaluate((id) => {
    const seen = window as unknown as { went: string[]; release: () => void };
    seen.went = [];
    let held: Promise<void> | null = new Promise((done) => (seen.release = done));
    for (const kind of ['keydown', 'click']) document.addEventListener(kind, (e) => seen.went.push(`${kind} on ${(e.target as HTMLElement).textContent!.slice(0, 20)}`), true);
    const asks = window.fetch.bind(window);
    window.fetch = async (to, how) => {
      if (!String(to).endsWith(`/files/${id}/undo`)) return asks(to, how);
      const wait = held;
      held = null;
      seen.went.push('asked');
      const answer = await asks(to, how);
      seen.went.push(`engine ${answer.status}`);
      await wait;
      seen.went.push('answered');
      return answer;
    };
  }, id);
  const went = () => page.evaluate(() => (window as unknown as { went: string[] }).went.join(', '));
  const undo = page.getByRole('tabpanel').getByRole('button', { name: 'Undo', exact: true });
  // Whenever the list changes, the place is on a button already: a press made in between would be lost.
  await page.evaluate(() => {
    const seen = ((window as unknown as { lostAt: string[] }).lostAt = []) as string[];
    new MutationObserver(() => {
      if (document.activeElement === document.body) seen.push(document.querySelector('[role="tab"][aria-selected="true"]')?.textContent ?? '');
    }).observe(document.body, { childList: true, subtree: true });
  });
  await undo.press('Enter');
  await page.keyboard.press('Enter');
  await page.evaluate(() => (window as unknown as { release: () => void }).release());
  await expect.poll(went).toMatch(/asked.*engine 200.*answered.*asked.*engine 200.*answered/);
  await page.waitForTimeout(150);
  await expect(page.getByRole('tab', { name: /^Steps/ })).toHaveText('Steps');
  await expect(page.getByRole('tabpanel').getByRole('button', { name: 'Redo' })).toBeFocused();
  expect(await page.evaluate(() => (window as unknown as { lostAt: string[] }).lostAt)).toEqual([]);
});

test('a result taken out of the Report comes back with the key after its message has gone', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  const text = ['age,site', ...Array.from({ length: 30 }, (_, i) => `${20 + i},${'ab'[i % 2]}`)].join('\n');
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (to: string, body: unknown) => (await fetch(`/engine${to}`, { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
      const { file } = await engine('/files/paste', { text, name: 'e2e put back' });
      for (const vars of [['site'], ['age']]) await engine(`/files/${file.id}/run`, { procedure: vars[0] === 'site' ? 'frequencies' : 'descriptives', spec: { slots: { vars }, options: {} } });
    },
    { token: TOKEN, text },
  );
  await page.reload();
  await page.getByRole('button', { name: /^e2e put back \d/ }).click();
  await page.keyboard.press('Control+3');
  const results = page.getByRole('article');
  await expect(results).toHaveCount(2);
  const titles = await results.evaluateAll((all) => all.map((a) => a.getAttribute('aria-label') ?? a.getAttribute('aria-labelledby')));
  for (let left = 1; left >= 0; left--) {
    await results.first().getByRole('button', { name: /^Remove / }).click();
    await expect(results).toHaveCount(left);
    await page.getByRole('button', { name: 'Dismiss' }).last().click();
  }
  await expect(page.getByText(/^Removed “/)).toHaveCount(0);
  await page.keyboard.press('Control+z');
  await expect(page.getByText(/^Put back “/)).toBeVisible();
  await expect(results).toHaveCount(1);
  await page.keyboard.press('Control+z');
  await expect(results).toHaveCount(2);
  expect(await results.evaluateAll((all) => all.map((a) => a.getAttribute('aria-label') ?? a.getAttribute('aria-labelledby')))).toEqual(titles);
  await page.keyboard.press('Control+z');
  await expect(page.getByText('There is nothing to undo.')).toBeVisible();
});
