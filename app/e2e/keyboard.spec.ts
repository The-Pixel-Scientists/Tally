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
  // Only so that it ends: each file the other tests leave in the sidebar is two of these.
  for (let i = 0; i < 300; i++) {
    const now = await place(page);
    if (what.test(now)) return;
    passed.push(now.slice(0, 40));
    await page.keyboard.press(key);
  }
  throw new Error(`${key} never reached ${what}, only: ${passed.join(' | ')}`);
}

/** under: the heading in the menu whose list it is in, by the words it starts with. */
async function fromMenu(page: Page, menu: RegExp, item: string, under?: string) {
  await tabTo(page, menu);
  await page.keyboard.press('Enter');
  await on(page, /^menuitem/);
  if (under) {
    await page.keyboard.type(under, { delay: 20 });
    await expect.poll(async () => (await place(page)).startsWith(`menuitem ${under}`)).toBe(true);
    await page.keyboard.press('ArrowRight');
    await expect(page.getByRole('menu')).toHaveCount(2);
    await expect.poll(async () => (await place(page)).startsWith(`menuitem ${under}`)).toBe(false);
  }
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
  await fromMenu(page, /^button Change/, 'Add cases or', 'Combine');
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
  await fromMenu(page, /^button Change/, 'Sort open', 'Values');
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
  // It stands above the list. Forwards is by way of every file in the sidebar.
  await tabTo(page, /^button Save/, 'Shift+Tab');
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

test('finding, filling in and running an analysis, and working on its result, by keyboard and by ear', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (method: string, to: string, body?: unknown) =>
        (await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })).json();
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name.startsWith('e2e keys'))) await engine('DELETE', `/files/${old.id}`);
      await engine('POST', '/files/paste', { text, name: 'e2e keys C' });
    },
    { token: TOKEN, text: ['site,sat,age', ...Array.from({ length: 60 }, (_, i) => [1 + (i % 3), 1 + ((i * 7) % 4), 20 + (i % 40)].join(','))].join('\n') },
  );
  await page.reload();
  await expect(page.getByRole('heading', { name: 'e2e keys C' })).toBeVisible();

  // The workspace says which it is when the keyboard lands on it.
  await page.keyboard.press('Control+2');
  await on(page, /^main Analyse/);

  // The search says how many match and what Enter does, and the list is one stop for Tab.
  await tabTo(page, /^input Find an analysis/);
  await page.keyboard.type('crossta');
  await expect(page.getByRole('status').filter({ hasText: 'Enter opens Crosstabs.' })).toHaveCount(1);
  await page.keyboard.press('Control+A');
  await page.keyboard.press('Delete');
  await page.keyboard.press('ArrowDown');
  const first = await place(page);
  await page.keyboard.press('End');
  await expect.poll(() => place(page)).not.toBe(first);
  await page.keyboard.press('Home');
  await expect.poll(() => place(page)).toBe(first);
  await page.keyboard.press('ArrowUp');
  await on(page, /^input Find an analysis/);
  await page.keyboard.type('crossta');
  await page.keyboard.press('Enter');
  await expect.poll(() => page.evaluate(() => document.activeElement?.tagName)).toBe('H1');

  // Run with nothing chosen says what is missing and goes to it.
  await page.keyboard.press('Control+Enter');
  await expect(page.getByRole('alert').filter({ hasText: 'Add a variable to Rows.' })).toBeVisible();
  await on(page, /^button Add a variable to Rows/);
  await page.keyboard.press('Enter');
  await on(page, /^combobox Find a variable for Rows/);
  await page.keyboard.type('site');
  await page.keyboard.press('Enter');
  await page.keyboard.press('Escape');
  await on(page, /^button Add another to Rows/);
  await page.keyboard.press('Control+Enter');
  await on(page, /^button Add a variable to Columns/);
  await page.keyboard.press('Enter');
  await on(page, /^combobox Find a variable for Columns/);
  await page.keyboard.type('sat');
  await page.keyboard.press('Enter');
  await page.keyboard.press('Escape');
  await on(page, /^button Add another to Columns/);
  await page.keyboard.press('Control+Enter');

  // The result takes the keyboard and says what was found, and every row of its table has a name.
  const result = page.getByRole('article', { name: /^Crosstab/ });
  await expect(result).toBeFocused();
  await expect(result).toHaveAccessibleDescription(/\w+ \w+ \w+/);
  for (const row of await result.getByRole('table').first().locator('tbody tr').all()) await expect(row.getByRole('rowheader').first()).not.toHaveText('');

  // A note, written, changed and taken off, gives the keyboard back each time.
  await tabTo(page, /^button Add a note on Crosstab/);
  await page.keyboard.press('Enter');
  await on(page, /^textbox/);
  await page.keyboard.press('Escape');
  await on(page, /^button Add a note on Crosstab/);
  await page.keyboard.press('Enter');
  await on(page, /^textbox/);
  await page.keyboard.type('Look at site 2');
  await page.keyboard.press('Control+Enter');
  await on(page, /^button Edit the note on Crosstab/);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await on(page, /^button Add a note on Crosstab/);

  // Leaving a new heading unwritten goes back to its button, and removing the last result to what the page says then.
  await tabTo(page, /^button Heading/, 'Shift+Tab');
  await page.keyboard.press('Enter');
  await on(page, /^input New heading/);
  await page.keyboard.press('Escape');
  await on(page, /^button Heading/);
  await tabTo(page, /^button Remove Crosstab/);
  await page.keyboard.press('Enter');
  await on(page, /^h1 No results yet/);
});

test("Basic's guide, from a question to its answer, by keyboard and by ear", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'basic'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (method: string, to: string, body?: unknown) =>
        (await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })).json();
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name.startsWith('e2e keys'))) await engine('DELETE', `/files/${old.id}`);
      await engine('POST', '/files/paste', { text, name: 'e2e keys D' });
    },
    { token: TOKEN, text: ['region,sat,age', ...Array.from({ length: 60 }, (_, i) => [['North', 'South', 'East'][i % 3], 1 + ((i * 7) % 4), 20 + ((i * 13) % 47)].join(','))].join('\n') },
  );
  await page.reload();
  await expect(page.getByRole('heading', { name: 'e2e keys D' })).toBeVisible();
  await page.keyboard.press('Control+2');
  await tabTo(page, /^button Compare groups/);
  await page.keyboard.press('Enter');
  await on(page, /^h1 Compare groups/);

  // Going on too soon says what is missing and goes to it.
  await tabTo(page, /^button Look at these variables/);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('alert').filter({ hasText: 'add a variable.' })).toBeVisible();
  await on(page, /^button Add a variable to/);
  for (const name of ['age', 'region']) {
    await tabTo(page, /^button Add a variable to/);
    await page.keyboard.press('Enter');
    await on(page, /^combobox/);
    await page.keyboard.type(name);
    await page.keyboard.press('Enter');
    await page.keyboard.press('Escape');
    await on(page, /^button (Add another|Remove)/);
  }
  await tabTo(page, /^button Look at these variables/);
  await page.keyboard.press('Enter');
  await on(page, /^h1 Check these variables first/);
  await tabTo(page, /^button Find the right test/);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status').filter({ hasText: 'Recommended: One-way ANOVA.' })).toHaveCount(1);

  // Another test instead takes the keyboard up to it, and running it goes to what was found.
  await tabTo(page, /^button Use this instead: Kruskal/);
  await page.keyboard.press('Enter');
  await on(page, /^h2 Kruskal/);
  await tabTo(page, /^button Run Kruskal/);
  await page.keyboard.press('Enter');
  const result = page.getByRole('article', { name: /^Kruskal/ });
  await expect(result).toBeFocused();
  await expect(result).toHaveAccessibleDescription(/\w+ \w+ \w+/);
});

test('a press that cannot be done yet is answered, and an open dialog does not silence what is said', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  await page.evaluate(
    async ({ token, text }) => {
      const engine = async (method: string, to: string, body?: unknown) =>
        (await fetch(`/engine${to}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })).json();
      for (const old of (await engine('GET', '/files')).files.filter((f: { name: string }) => f.name.startsWith('e2e keys'))) await engine('DELETE', `/files/${old.id}`);
      const { file } = await engine('POST', '/files/paste', { text, name: 'e2e keys E' });
      await engine('POST', `/files/${file.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['region'] }, options: {} } });
    },
    { token: TOKEN, text: ['region,age', ...Array.from({ length: 30 }, (_, i) => [['North', 'South', 'East'][i % 3], 20 + i].join(','))].join('\n') },
  );
  await page.reload();
  await expect(page.getByRole('heading', { name: 'e2e keys E' })).toBeVisible();
  const dialog = page.getByRole('dialog');

  await fromMenu(page, /^button Change$/, 'Use SPSS syntax');
  await tabTo(page, /^button Use the syntax/);
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('alert')).toHaveText('Type or paste some syntax first.');
  await page.keyboard.press('Escape');
  await on(page, /^button Change$/);

  await fromMenu(page, /^button Change$/, 'Add cases or variables', 'Combine');
  await tabTo(page, /^button Add$/);
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('alert')).toHaveText(/^(Choose the file to add from|Open the other file first)\.$/);
  await page.keyboard.press('Escape');
  await on(page, /^button Change$/);

  // What failed is said behind an open dialog too. getByRole leaves out what a dialog hides from a screen reader.
  await fromMenu(page, /^button Change$/, 'Delete copies', 'Cases');
  await tabTo(page, /^button Delete copies$/);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('alert').filter({ hasText: 'There is nothing to delete.' })).toBeVisible();
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');

  await page.keyboard.press('Control+3');
  await fromMenu(page, /^button Download$/, 'One file for each group');
  await tabTo(page, /^button Make the files$/);
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('alert')).toHaveText('Choose a variable first.');
});
