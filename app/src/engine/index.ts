// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Picks the engine. Inside the Tauri shell the real engine answers; in a plain
// browser (pnpm dev on its own, or a test) the recorded answers do, unless
// pnpm dev:engine points the page at an engine started by hand.

import type { Engine } from './client.ts';
import { httpEngine } from './http.ts';
import type { EngineInfo } from './http.ts';
import { recordedEngine } from './recorded.ts';
import type { Recording } from './recorded.ts';

export async function connectEngine(): Promise<Engine> {
  if ('__TAURI_INTERNALS__' in globalThis) {
    const [{ invoke }, { listen }] = await Promise.all([import('@tauri-apps/api/core'), import('@tauri-apps/api/event')]);
    let info: EngineInfo | null = null;
    const listeners = new Set<(now: EngineInfo) => void>();
    // The shell sends engine://status on every change of state, port or token.
    // Listen first, so a change while asking for the state now is not lost.
    await listen<EngineInfo>('engine://status', (event) => {
      info = event.payload;
      for (const listener of listeners) listener(event.payload);
    });
    const asked = await invoke<EngineInfo>('engine_info');
    info ??= asked;
    const now = () => info ?? asked;
    return {
      ...httpEngine(now, () => new Promise((change) => {
        const once = () => {
          listeners.delete(once);
          change();
        };
        listeners.add(once);
      })),
      cancel: () => invoke<void>('engine_cancel'),
      life: {
        current: now,
        watch(listener) {
          listeners.add(listener);
          return () => listeners.delete(listener);
        },
        restart: () => invoke<void>('engine_restart'),
      },
    };
  }
  // pnpm dev:engine: a real engine started by hand, reached through Vite's proxy.
  const token = import.meta.env['VITE_ENGINE_TOKEN'] as string | undefined;
  if (token) return httpEngine(() => ({ state: 'ready', baseUrl: '/engine', token }));
  const recording = (await import('../../fixtures/recorded-engine.json')).default as unknown as Recording;
  return recordedEngine(recording);
}

export type { Engine } from './client.ts';
export { EngineError } from './client.ts';
