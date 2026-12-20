// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Picks the engine. Inside the Tauri shell the real engine answers; in a plain
// browser (pnpm dev on its own, or a test) the recorded answers do.

import type { Engine } from './client.ts';
import { httpEngine } from './http.ts';
import type { EngineInfo } from './http.ts';
import { recordedEngine } from './recorded.ts';
import type { Recording } from './recorded.ts';

export async function connectEngine(): Promise<Engine> {
  if ('__TAURI_INTERNALS__' in globalThis) {
    const [{ invoke }, { listen }] = await Promise.all([import('@tauri-apps/api/core'), import('@tauri-apps/api/event')]);
    let info = await invoke<EngineInfo>('engine_info');
    // The shell sends engine://status on every change of state, port or token.
    await listen<EngineInfo>('engine://status', (event) => {
      info = event.payload;
    });
    return httpEngine(() => info);
  }
  const recording = (await import('../../fixtures/recorded-engine.json')).default as unknown as Recording;
  return recordedEngine(recording);
}

export type { Engine } from './client.ts';
export { EngineError } from './client.ts';
