// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Puts what the page held when a case failed into the log itself, so a
// failure that does not repeat can be understood from the log alone (#203).

import { readFileSync } from 'node:fs';

import type { Reporter, TestCase, TestResult } from '@playwright/test/reporter';

const MOST = 30_000;

export default class SayWhatWasThere implements Reporter {
  onTestEnd(test: TestCase, result: TestResult) {
    if (result.status === test.expectedStatus) return;
    const page = result.attachments.find((a) => a.name === 'error-context');
    const said = page?.body?.toString() ?? (page?.path ? readFileSync(page.path, 'utf8') : '');
    if (said) console.log(`\nWhat the page held when “${test.title}” failed:\n${said.slice(Math.max(0, said.indexOf('# Page snapshot'))).slice(0, MOST)}\n`);
  }
}
