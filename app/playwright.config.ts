// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The end-to-end gate (#21): the interface against a real engine, in
// Chromium. It starts the engine from ../engine with uv and the interface
// with Vite, both on ports of their own. Run: pnpm e2e

import { resolve } from 'node:path';

import { defineConfig } from '@playwright/test';

export const TOKEN = 'e2e-token-0123456789abcdef0123456789abcdef';
// Below Linux's ephemeral range (32768 to 60999), so an outgoing connection
// on the runner can't already hold it (it did once, on 21 Dec 2026).
const ENGINE = 21_666;
const PAGE = 5_166;

export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: process.env['CI'] ? [['github'], ['list'], ['./e2e/say-what-was-there.ts']] : 'list',
  use: {
    actionTimeout: 15_000,
    baseURL: `http://127.0.0.1:${PAGE}`,
    viewport: { width: 1440, height: 900 },
    trace: 'off',
    screenshot: 'only-on-failure',
    ...(process.env['PW_CHROMIUM'] ? { launchOptions: { executablePath: process.env['PW_CHROMIUM'] } } : {}),
  },
  webServer: [
    {
      // The engine leaves when its standard input closes, as the shell runs it; sleep holds it open.
      command: 'sh -c "sleep 86400 | uv run --project ../engine python -m tally_engine"',
      url: `http://127.0.0.1:${ENGINE}/health`,
      timeout: 180_000,
      reuseExistingServer: false,
      env: {
        TALLY_ENGINE_HOST: '127.0.0.1',
        TALLY_ENGINE_PORT: String(ENGINE),
        TALLY_ENGINE_TOKEN: TOKEN,
        TALLY_DATA_DIR: resolve('e2e/.data'),
        // Python for plugins: the pyodide package, unless the add-on itself is being tested.
        TALLY_ADDONS_PATH: process.env['TALLY_ADDONS_PATH'] ?? resolve('node_modules'),
      },
    },
    {
      command: `pnpm exec vite --port ${PAGE} --strictPort --host 127.0.0.1`,
      url: `http://127.0.0.1:${PAGE}`,
      timeout: 60_000,
      reuseExistingServer: false,
      env: { TALLY_ENGINE_URL: `http://127.0.0.1:${ENGINE}`, VITE_ENGINE_TOKEN: TOKEN },
    },
  ],
});
