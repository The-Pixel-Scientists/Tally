// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every analysis, run from its dialog against the real engine (#21).
//
// Each case in cases.json is one run from the engine's own tests, which hold
// that run's figures to R's (engine/tests/reference). Here the same run is
// made the way a person makes it: the file opened, the analysis picked from
// the list, each variable added to its slot and each option set. The test
// then checks two things: the page asked the engine for exactly that run, so
// the figures are the ones the engine test holds to R; and every table the
// engine sent is on the page cell for cell, and every chart is drawn.
//
// cases.json is written by scripts/e2e-cases.py from the engine's tests.

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { Page, Request } from '@playwright/test';

import { downThePage, tableCells } from '../src/report/format.ts';
import type { Catalogue, Procedure, ProcedureOption, Result, TableBlock, Targets, VariableGroup, VariablePaths } from '../src/engine/types.ts';
import { TOKEN } from '../playwright.config.ts';
import { settled } from './settled.ts';

interface Case {
  procedure: string;
  file: string | null;
  known: boolean;
  weight: string | null;
  slots: Record<string, string[]>;
  options: Record<string, unknown>;
  checked_by: string;
}

const CASES = JSON.parse(readFileSync(resolve('e2e/cases.json'), 'utf-8')) as Case[];
const DATA = resolve('../engine/tests/data');

// As the engine tests describe the made-up survey's variables (engine/tests/test_compare.py).
const KNOWN = {
  region: { values: { '1': 'North', '2': 'South', '3': 'East', '4': 'West' }, measure: 'nominal', label: 'Region' },
  gender: { values: { '1': 'Women', '2': 'Men' }, measure: 'nominal', label: 'Gender' },
};

const H = { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' };

/** Calls the engine from the page, through the same proxy the interface uses. */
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

let catalogue: Catalogue;

test.describe.configure({ mode: 'default' });

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('tally.mode', 'expert'));
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  catalogue ??= await engine<Catalogue>(page, 'GET', '/catalogue');
});

/** The name a case's file goes by, so a file opened for one case serves the next like it. */
const fileName = (c: Case) => ['e2e', c.file!.replace(/\.\w+$/, ''), c.known ? 'known' : '', c.weight ? `weighted-${c.weight}` : ''].filter(Boolean).join(' ');

type Files = { files: { id: string; name: string }[] };

/** Opens the case's file the way a person does, described as the engine tests describe it. */
async function openFile(page: Page, c: Case) {
  const name = fileName(c);
  let found = (await engine<Files>(page, 'GET', '/files')).files.find((f) => f.name === name);
  if (!found) {
    const before = new Set((await engine<Files>(page, 'GET', '/files')).files.map((f) => f.id));
    await page.locator('input[type=file]').first().setInputFiles(resolve(DATA, c.file!));
    let added: Files['files'][number] | undefined;
    await expect.poll(async () => (added = (await engine<Files>(page, 'GET', '/files')).files.find((f) => !before.has(f.id)))).toBeTruthy();
    const id = added!.id;
    if (c.known) for (const [variable, about] of Object.entries(KNOWN)) await engine(page, 'POST', `/files/${id}/transform`, { op: 'variable', name: variable, ...about });
    if (c.weight) await engine(page, 'POST', `/files/${id}/transform`, { op: 'weight', var: c.weight });
    await engine(page, 'PATCH', `/files/${id}`, { name });
    found = { id, name };
    await page.reload();
    await expect(page.getByText('Engine ready')).toBeVisible();
  }
  // Open it from the side column, and wait until it is the open file: the page's own start-up opens
  // the most recent file too, and an analysis chosen before either has finished has no variables yet (#203).
  // The pattern is made from this test's own names, never from anyone's input.
  // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
  const button = page.getByRole('button', { name: new RegExp(`^${escape(name)} \\d`) });
  await button.click();
  await expect(button).toHaveAttribute('aria-current', 'true');
  return found.id;
}

async function addVariables(page: Page, label: string, names: string[]) {
  const dialog = page.locator('main');
  for (const name of names) {
    // The pattern is made from this test's own names, never from anyone's input.
    // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
    await dialog.getByRole('button', { name: new RegExp(`^(Add a variable|Add another) to ${escape(label)}$`) }).click();
    await page.keyboard.type(name);
    // An option reads as its measure, any label and its name, such as "Nominal Survey weight wt", or "Nominal Region" where the name says no more.
    // The slot's own list: the one before may still be closing, which a slow machine shows for a moment.
    // The pattern is made from this test's own names, never from anyone's input.
    // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
    await page.getByRole('listbox', { name: `Variables for ${label}`, exact: true }).getByRole('option', { name: new RegExp(`(?:^| )${escape(name)}$`, 'i') }).click();
    // A slot that takes more than one stays open after a pick: close it, and wait until it has, before the next.
    const list = page.getByRole('listbox', { name: `Variables for ${label}`, exact: true });
    if (await list.isVisible()) await page.keyboard.press('Escape');
    await expect(page.getByRole('listbox')).toHaveCount(0);
  }
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

async function setOption(page: Page, option: ProcedureOption, value: unknown) {
  const form = page.locator('main');
  switch (option.type) {
    case 'check':
      await form.getByRole('checkbox', { name: option.label, exact: true }).setChecked(value === true);
      return;
    case 'checks': {
      const group = form.getByRole('group', { name: option.label });
      for (const c of option.choices) await group.getByRole('checkbox', { name: c.label, exact: true }).setChecked((value as string[]).includes(c.value));
      return;
    }
    case 'select': {
      const choice = option.choices.find((c) => c.value === value);
      if (!choice) throw new Error(`${option.id} has no choice ${String(value)}`);
      const radio = form.getByRole('group', { name: option.label }).getByRole('radio', { name: choice.label, exact: true });
      if (await radio.count()) await radio.check({ force: true });
      else await form.getByLabel(option.label, { exact: true }).selectOption(choice.value);
      return;
    }
    case 'targets': {
      // One box for each category, variable by variable, in the engine's order.
      const figures = (value as Targets[]).flatMap((t) => t.cells.map((c) => c.share));
      const boxes = form.getByRole('group', { name: option.label }).getByRole('spinbutton');
      await expect(boxes).toHaveCount(figures.length);
      for (const [i, share] of figures.entries()) await boxes.nth(i).fill(String(share));
      return;
    }
    case 'groups': {
      const groups = value as VariableGroup[];
      const field = form.getByRole('group', { name: option.label });
      for (const [i, g] of groups.entries()) {
        if (i > 0) await field.getByRole('button', { name: 'Add a factor' }).click();
        await field.getByRole('textbox', { name: `Name of factor ${i + 1}`, exact: true }).fill(g.name);
      }
      if (groups.length === 1) return;
      // Each item into its first factor, and then into any others.
      const ticks = groups.flatMap((g) => g.items.map((item) => ({ item, name: g.name })));
      const first = ticks.filter((t, i) => ticks.findIndex((u) => u.item === t.item) === i);
      const more = ticks.filter((t) => !first.includes(t));
      for (const t of first) await field.getByLabel(`${t.item} measures ${t.name}`, { exact: true }).check();
      if (more.length) await field.getByRole('checkbox', { name: 'An item may measure more than one factor' }).check();
      for (const t of more) await field.getByLabel(`${t.item} measures ${t.name}`, { exact: true }).check();
      return;
    }
    case 'paths': {
      // A box for each thing led to, ticked with what leads to it.
      const field = form.getByRole('group', { name: option.label, exact: true });
      for (const { to, from } of value as VariablePaths[]) {
        await field.getByLabel(/^Something (also )?leads to$/).selectOption(to);
        await field.getByRole('button', { name: `Add what leads to ${to}`, exact: true }).click();
        for (const name of from) await field.getByRole('group', { name: `What leads to ${to}`, exact: true }).getByRole('checkbox', { name, exact: true }).check();
      }
      return;
    }
    default:
      await form.getByLabel(option.label, { exact: true }).fill(String(value));
  }
}

/** Options in the order the dialog shows them, so one that shows another is set first. */
function ordered(p: Procedure, options: Record<string, unknown>) {
  return p.options.filter((o) => o.id in options);
}

for (const c of CASES) {
  test(`${c.procedure}, as ${c.checked_by.split('::')[1]} runs it`, async ({ page }) => {
    const procedure = catalogue.procedures.find((p) => p.id === c.procedure);
    expect(procedure, `${c.procedure} is in the catalogue`).toBeTruthy();
    const p = procedure!;
    if (c.file) await openFile(page, c);

    await page.keyboard.press('Control+2');
    // The pattern is made from this test's own names, never from anyone's input.
    // nosemgrep: javascript.lang.security.audit.detect-non-literal-regexp.detect-non-literal-regexp
    await page.getByRole('navigation', { name: 'Analyses' }).getByRole('button', { name: new RegExp(`^${escape(p.title)}`) }).first().click();

    for (const slot of p.slots) if (c.slots[slot.id]?.length) await addVariables(page, slot.label, c.slots[slot.id]!);
    for (const option of ordered(p, c.options)) await setOption(page, option, c.options[option.id]);

    // The run the button makes, not the dialog's preview, which keeps nothing.
    const isRun = (r: Request) => r.method() === 'POST' && /\/engine\/(files\/[^/]+\/)?run$/.test(r.url()) && (r.postDataJSON() as { keep?: boolean }).keep !== false;
    const sent = page.waitForRequest(isRun);
    const answered = page.waitForResponse((r) => isRun(r.request()));
    await page.getByRole('button', { name: `Run ${p.title}` }).click();

    // The page asked for the run the engine test holds to R.
    const body = (await sent).postDataJSON() as { procedure: string; spec: { slots: Record<string, string[]>; options: Record<string, unknown> } };
    expect(body.procedure).toBe(c.procedure);
    for (const [slot, names] of Object.entries(c.slots)) expect(body.spec.slots[slot], `slot ${slot}`).toEqual(names);
    for (const [id, value] of Object.entries(c.options)) expect(body.spec.options[id], `option ${id}`).toEqual(value);

    const response = await answered;
    expect(response.status(), await response.text()).toBe(200);
    const { result } = (await response.json()) as { result: Result };

    // Every table on the page, cell for cell, but for the words only a screen reader gets (a group's name said again on
    // each of its rows); every chart drawn.
    const card = page.locator(`#result-${result.id}`);
    await expect(card).toBeVisible();
    const tables = result.blocks.filter((b): b is TableBlock => b.type === 'table');
    const shown = card.locator('table:not(details table)'); // a chart's own table sits under it, folded away
    await expect(shown).toHaveCount(tables.length);
    for (const [i, block] of tables.entries()) {
      const down = downThePage(block);
      const want = down ? down.map((name, c) => [name, tableCells(block)[0]![c]!]) : tableCells(block);
      const got = await shown.nth(i).locator('tbody tr').evaluateAll((rows) => rows.map((r) => [...r.querySelectorAll('th, td')].map((cell) => (cell.querySelector('.sr-only') ? '' : (cell.textContent ?? '').trim()))));
      // The name of a part of the table is one cell right across.
      expect(got.map((row) => want[0]!.map((_, j) => row[j] ?? '')), `table "${block.title}"`).toEqual(want.map((row) => row.map((x) => x.trim())));
    }
    const charts = result.blocks.filter((b) => b.type === 'chart').length;
    // Charts are drawn as they come near the window, so bring each one there, as reading down would.
    for (const holder of await card.locator('.tally-chart').all()) await holder.scrollIntoViewIfNeeded();
    await expect(card.locator('svg[role=img]')).toHaveCount(charts);
    // With something in it: the axes are lines and ticks, and a chart of them alone tells nobody anything.
    for (const svg of await card.locator('svg[role=img]').all()) expect(await svg.locator('rect, circle, ellipse, polygon, path:not([transform]), path[transform][d*="A"], path[transform][d*="Z"]').count()).toBeGreaterThan(0);

    // Every result, charts included, meets WCAG 2.2 AA (#91).
    await settled(page);
    const { violations } = await new AxeBuilder({ page }).include(`#result-${result.id}`).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    const found = violations.map((v) => `${v.id} (${v.impact}): ${v.help}\n${v.nodes.map((n) => `  ${n.target.join(' ')}: ${n.failureSummary?.split('\n').slice(1, 2).join(' ').trim()}`).join('\n')}`);
    expect(found, found.join('\n')).toEqual([]);
  });
}
