// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The package knows nothing about the app: its source imports only its own
// files and Observable Plot. Anything else that wants Tally's charts can then
// use it unchanged.

import { readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// Tests run from app/.
const here = resolve('packages/charts/src');

describe('@tally/charts', () => {
  it('imports nothing from the app, React or the engine client', () => {
    const outside: string[] = [];
    for (const name of readdirSync(here).filter((f) => f.endsWith('.ts') && !f.endsWith('.test.ts'))) {
      const text = readFileSync(join(here, name), 'utf8');
      for (const [, from] of text.matchAll(/from '([^']+)'/g)) {
        if (!from!.startsWith('./') && from !== '@observablehq/plot') outside.push(`${name}: ${from}`);
      }
    }
    expect(outside).toEqual([]);
  });
});
