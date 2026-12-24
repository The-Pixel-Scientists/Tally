// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The dialogs and views that bring data in, sort it and send it out, worked
// with the real engine and no pointer at all: everything is reached with
// Tab, and what had the keyboard's place never drops it on the page when it
// goes. Text left on the page (BODY) after a press is how that shows.

import { expect, test, type Page } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

const SAID = ['Cost', 'cost', 'Too dear', 'No time', 'Busy', 'Far away', 'Other'];
const table = (n: number, sites: string[]) => ['person,site,sat,why,said', ...Array.from({ length: n }, (_, i) => [i + 1, sites[i % sites.length], 1 + (i % 4), 1 + (i % 3), SAID[i % SAID.length]].join(','))].join('\n');

/** What has the keyboard: its element and its name, or BODY when nothing has. */
const place = (page: Page) =>
  page.evaluate(() => {
    const e = document.activeElement as HTMLInputElement | null;
    if (!e || e === document.body) return 'BODY';
    return `${e.getAttribute('role') ?? e.tagName.toLowerCase()} ${(e.getAttribute('aria-label') || e.labels?.[0]?.textContent || e.textContent || '').trim()}`;
  });
const on = (page: Page, what: RegExp) => expect.poll(() => place(page)).toMatch(what);

/** Press Tab until this has the keyboard, as a person would. */
async function tabTo(page: Page, what: RegExp, key = 'Tab') {
  const passed: string[] = [];
  for (let i = 0; i < 120; i++) {
    const now = await place(page);
    if (what.test(now)) return;
    passed.push(now.slice(0, 40));
    await page.keyboard.press(key);
  }
  throw new Error(`${key} never reached ${what}, only: ${passed.join(' | ')}`);
}

async function fromMenu(page: Page, menu: RegExp, item: string) {
  await tabTo(page, menu);
  await page.keyboard.press('Enter');
  await on(page, /^menuitem/);
  await page.keyboard.type(item, { delay: 20 });
  // The pattern is made from this test's own names, never from anyone's input.
  // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
  await on(page, new RegExp(`^menuitem ${item}`));
  await page.keyboard.press('Enter');
}

test('bringing data in, sorting it and sending it out, by keyboard alone', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, one, two }) => {
      const engine = async (method: string, to: string, body?: unknown) => {
        const r = await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(await r.text());
        return r.json();
      };
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name.startsWith('e2e keys'))) await engine('DELETE', `/files/${old.id}`);
      const second = (await engine('POST', '/files/paste', { text: two, name: 'e2e keys B' })).file;
      await engine('POST', `/files/${second.id}/transform`, { op: 'syntax', text: "VALUE LABELS why 1 'Cost' 2 'Time' 3 'Rather not say'." });
      const first = (await engine('POST', '/files/paste', { text: one, name: 'e2e keys A' })).file;
      await engine('POST', `/files/${first.id}/transform`, { op: 'syntax', text: "VALUE LABELS why 1 'Cost' 2 'Time' 3 'Other'." });
      await engine('POST', `/files/${first.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['why'] }, options: {} } });
    },
    { token: TOKEN, one: table(140, ['North', 'South', 'East']), two: table(60, ['North', 'South']) },
  );
  await page.reload();
  await expect(page.getByRole('button', { name: /^e2e keys A \d/ })).toBeVisible();
  await tabTo(page, /^button e2e keys A/);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'e2e keys A' })).toBeVisible();

  // SPSS syntax: the box to paste into has the keyboard at once.
  await fromMenu(page, /^button Change/, 'Use SPSS');
  await on(page, /^textarea Syntax/);
  await page.keyboard.type("VARIABLE LABELS sat 'Satisfied'.");
  await expect(page.getByRole('region', { name: '1 command Tally will use' })).toBeVisible();
  await tabTo(page, /^button Use the syntax/);
  await page.keyboard.press('Enter');
  await on(page, /^button Change/);

  // Another file, with the one thing it asks.
  await fromMenu(page, /^button Change/, 'Add cases or');
  await on(page, /^select From/);
  await page.keyboard.type('e2e keys B');
  await expect(page.getByRole('combobox', { name: 'What why is' })).toBeVisible();
  await tabTo(page, /^select What why is/);
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('button', { name: 'Add', exact: true })).not.toHaveAttribute('aria-disabled', 'true');
  await tabTo(page, /^button Add$/);
  await page.keyboard.press('Enter');
  await expect(page.getByText('60 cases added from e2e keys B')).toBeVisible();
  await on(page, /^button Change/);

  // Sorting answers. The view opens from the menu with the keyboard in it.
  await fromMenu(page, /^button Change/, 'Sort open');
  await on(page, /^select Answers to/);
  await page.keyboard.type('said');
  await expect(page.getByRole('heading', { name: 'Categories' })).toBeVisible();
  for (const name of ['Money', 'Time']) {
    await tabTo(page, /^input New category/);
    await page.keyboard.type(name);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('button', { name: `Rename ${name}` })).toBeVisible();
    await on(page, /^input New category/);
  }
  await tabTo(page, /^input Other\s*\d+ cases/, 'Shift+Tab');
  await page.keyboard.press('1');
  await on(page, /^input Far away/);
  await tabTo(page, /^select Show/, 'Shift+Tab');
  await page.keyboard.type('Every');
  // Each of these goes with the button that was pressed.
  await tabTo(page, /^button Take “Other” out of Money/);
  await page.keyboard.press('Enter');
  await on(page, /^input Other/);
  await tabTo(page, /^button Rename Time/);
  await page.keyboard.press('Enter');
  await page.keyboard.type('Hours');
  await page.keyboard.press('Enter');
  await on(page, /^button Rename .*Hours/);
  await page.keyboard.press('Enter');
  await on(page, /^input New name/);
  await page.keyboard.press('Escape');
  await on(page, /^button Rename .*Hours/);
  await tabTo(page, /^button Remove .*Hours/);
  await page.keyboard.press('Enter');
  await on(page, /^button Money/);
  await tabTo(page, /^button Save/);
  await page.keyboard.press('Enter');
  await expect(page.getByText('Not saved yet')).toBeHidden();
  await tabTo(page, /^button Close/, 'Shift+Tab');
  await page.keyboard.press('Enter');
  await on(page, /^tab Cases/);

  // The codebook.
  const [codebook] = await Promise.all([page.waitForEvent('download'), fromMenu(page, /^button Download/, 'Web page')]);
  expect(codebook.suggestedFilename()).toBe('e2e keys A codebook.html');
  await on(page, /^button Download/);

  // A report for each group.
  await page.keyboard.press('Control+3');
  await expect(page.getByRole('heading', { name: 'Frequencies' }).first()).toBeVisible();
  await fromMenu(page, /^button Download/, 'One file');
  await on(page, /^select A file for each group of/);
  await page.keyboard.type('site');
  await tabTo(page, /^button None/);
  await page.keyboard.press('Enter');
  await tabTo(page, /^input North/);
  await page.keyboard.press('Space');
  await tabTo(page, /^input South/);
  await page.keyboard.press('Space');
  await tabTo(page, /^button Make 2 files/);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog', { name: /^Made 2 files/ })).toBeVisible();
  await on(page, /^button Close/);
  await page.keyboard.press('Enter');
  await on(page, /^button Download/);
});
