// SPDX-License-Identifier: AGPL-3.0-or-later
//
// pnpm dev:engine: starts Tally's engine from ../engine with a fresh token
// and port, then the interface on http://localhost:5173 talking to it, as
// the shell would. Needs uv. Data goes in a throwaway folder unless
// TALLY_DATA_DIR is set.

import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const here = resolve(import.meta.dirname, '..');
const port = String(41000 + Math.floor(Math.random() * 2000));
const token = randomBytes(24).toString('hex');
const data = process.env.TALLY_DATA_DIR ?? mkdtempSync(join(tmpdir(), 'tally-dev-'));

const engine = spawn('uv', ['run', '--project', '../engine', 'python', '-m', 'tally_engine'], {
  cwd: here,
  stdio: ['pipe', 'inherit', 'inherit'],
  env: { ...process.env, TALLY_ENGINE_HOST: '127.0.0.1', TALLY_ENGINE_PORT: port, TALLY_ENGINE_TOKEN: token, TALLY_DATA_DIR: data },
});
const vite = spawn('pnpm', ['exec', 'vite'], {
  cwd: here,
  stdio: 'inherit',
  env: { ...process.env, TALLY_ENGINE_URL: `http://127.0.0.1:${port}`, VITE_ENGINE_TOKEN: token },
});
console.log(`Engine on 127.0.0.1:${port}, data in ${data}`);
const stop = () => {
  vite.kill();
  engine.stdin.end(); // the engine exits when its stdin closes
};
process.on('SIGINT', stop);
process.on('SIGTERM', stop);
vite.on('exit', stop);
