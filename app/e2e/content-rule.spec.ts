// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The interface as it is built for the window, under the content rule the
// window holds it to (src-tauri/tauri.conf.json). The development server has
// no such rule, so what it forbids passed every other test and failed in the
// installed app: copying a chart did (#507).

import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';

import { expect, test } from '@playwright/test';

import { TOKEN } from '../playwright.config.ts';

const NAME = 'e2e content rule';
const BUILT = resolve('e2e/.data/built');
const TYPES: Record<string, string> = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.json': 'application/json', '.png': 'image/png' };

test.beforeAll(() => {
  test.setTimeout(180_000);
  execFileSync('pnpm', ['exec', 'vite', 'build', '--outDir', BUILT, '--emptyOutDir', '--logLevel', 'error'], { env: { ...process.env, VITE_ENGINE_TOKEN: TOKEN } });
});

test('charts, tables and the Report leave the window under its own content rule', async ({ page, context }) => {
  const { csp } = (JSON.parse(readFileSync(resolve('../src-tauri/tauri.conf.json'), 'utf-8')) as { app: { security: { csp: Record<string, string> } } }).app.security;
  const rule = Object.entries(csp).map(([what, from]) => `${what} ${from}`).join('; ');
  expect(rule).toContain("script-src 'self'");
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  // The built page in place of the development server's; calls to the engine go on to it.
  await page.route((url) => !url.pathname.startsWith('/engine/'), async (route) => {
    const asked = decodeURIComponent(new URL(route.request().url()).pathname);
    const path = join(BUILT, asked === '/' ? 'index.html' : asked);
    if (!path.startsWith(BUILT) || !existsSync(path)) return route.fulfill({ status: 404, body: '' });
    return route.fulfill({ body: readFileSync(path), headers: { 'Content-Type': TYPES[extname(path)] ?? 'application/octet-stream', 'Content-Security-Policy': rule } });
  });
  const refused: string[] = [];
  await page.exposeFunction('ruleBroken', (what: string) => refused.push(what));
  await page.addInitScript(() => {
    localStorage.setItem('tally.mode', 'basic');
    document.addEventListener('securitypolicyviolation', (e) => void (window as unknown as { ruleBroken: (what: string) => void }).ruleBroken(`${e.violatedDirective}: ${e.blockedURI.slice(0, 80)}`));
  });
  await page.goto('/');
  await expect(page.getByText('Engine ready')).toBeVisible();
  // The rule holds here: what copying a chart used to do is refused.
  expect(await page.evaluate(() => fetch('data:text/plain,x').then(() => 'let through', () => 'refused'))).toBe('refused');
  await expect.poll(() => refused.length).toBe(1);
  refused.length = 0;

  const engine = <T>(method: string, path: string, body?: unknown) =>
    page.evaluate(
      async ({ method, path, body, token }) => {
        const r = await fetch(`/engine${path}`, { method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
        if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${await r.text()}`);
        return r.json();
      },
      { method, path, body, token: TOKEN },
    ) as Promise<T>;
  for (const old of (await engine<{ files: { id: string; name: string }[] }>('GET', '/files')).files.filter((f) => f.name === NAME)) await engine('DELETE', `/files/${old.id}`);
  const { file } = await engine<{ file: { id: string } }>('POST', '/files/open', { path: resolve('../engine/tests/data/study.csv'), name: NAME });
  await engine('POST', `/files/${file.id}/run`, { procedure: 'frequencies', spec: { slots: { vars: ['gender'] }, options: {} } });
  await page.reload();
  await page.getByRole('button', { name: new RegExp(`^${NAME} \\d`) }).click();
  await page.keyboard.press('Control+3');
  const result = page.getByRole('article', { name: 'Frequencies' });

  await result.getByRole('button', { name: 'Copy chart' }).click();
  await expect(result.getByRole('button', { name: 'Copied' })).toBeVisible();
  const [type, size] = await page.evaluate(async () => {
    const [item] = await navigator.clipboard.read();
    const picture = await item!.getType('image/png');
    return [picture.type, picture.size] as const;
  });
  expect(type).toBe('image/png');
  expect(size).toBeGreaterThan(5000);

  for (const [kind, begins] of [['PNG picture', '\x89PNG'], ['SVG picture', '<?xml']] as const) {
    await result.getByRole('button', { name: 'Save chart' }).click();
    const saved = page.waitForEvent('download');
    await page.getByRole('menuitem', { name: new RegExp(`^${kind}`) }).click();
    expect(readFileSync(await (await saved).path()).toString('latin1').startsWith(begins)).toBe(true);
  }
  await result.getByRole('button', { name: 'Copy table' }).first().click();
  await expect(result.getByRole('button', { name: 'Copied' }).last()).toBeVisible();

  for (const kind of [/^Word/, /^PowerPoint|^Slides/]) {
    await page.getByRole('button', { name: 'Download', exact: true }).click();
    const saved = page.waitForEvent('download');
    await page.getByRole('menuitem', { name: kind }).click();
    expect(readFileSync(await (await saved).path()).toString('latin1').startsWith('PK')).toBe(true);
  }
  // The other pages, each once.
  for (const key of ['1', '2']) {
    await page.keyboard.press(`Control+${key}`);
    await page.waitForTimeout(500);
  }
  expect(refused).toEqual([]);
});
