// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The real engine, over HTTP on this machine. The Tauri shell starts it, picks
// a port and a one-time token, and reports both through `engine_info` and the
// `engine://status` event (src-tauri/). Both change on every restart, so each
// call reads the latest.

import { EngineError } from './client.ts';
import type { Engine } from './client.ts';
import type { Catalogue, Check, DataFile, FileSummary, Result, RowWindow, RunRequest, Suggestion } from './types.ts';

export type EngineState = 'starting' | 'ready' | 'restarting' | 'failed' | 'stopped';

export interface EngineInfo {
  state: EngineState;
  baseUrl: string;
  token: string;
}

export function httpEngine(info: () => EngineInfo): Engine {
  async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
    const { state, baseUrl, token } = info();
    if (state !== 'ready') throw new EngineError('The engine is starting. Try again in a moment.', 503);
    const init: RequestInit = { method, headers: { Authorization: `Bearer ${token}` } };
    if (body instanceof FormData) init.body = body;
    else if (body !== undefined) {
      init.body = JSON.stringify(body);
      init.headers = { ...init.headers, 'Content-Type': 'application/json' };
    }
    let response: Response;
    try {
      response = await fetch(baseUrl + path, init);
    } catch {
      throw new EngineError('The engine stopped before it answered. It restarts by itself.', 0);
    }
    const data = (await response.json().catch(() => ({}))) as { error?: string };
    if (!response.ok) throw new EngineError(data.error ?? `The engine answered ${response.status}.`, response.status);
    return data as T;
  }
  const f = (id: string) => `/files/${encodeURIComponent(id)}`;

  return {
    kind: 'engine',
    catalogue: () => call<Catalogue>('GET', '/catalogue'),
    files: async () => (await call<{ files: FileSummary[] }>('GET', '/files')).files,
    file: async (id) => (await call<{ file: DataFile }>('GET', f(id))).file,
    rows: (id, w) => {
      const q = new URLSearchParams({ offset: String(w.offset), limit: String(w.limit), first: String(w.first ?? 0), count: String(w.count ?? 200) });
      return call<RowWindow>('GET', `${f(id)}/rows?${q}`);
    },
    check: async (id) => (await call<{ check: Check }>('GET', `${f(id)}/check`)).check,
    results: async (id) => (await call<{ results: Result[] }>('GET', `${f(id)}/output`)).results,
    run: async (id, request: RunRequest) => (await call<{ result: Result }>('POST', `${f(id)}/run`, request)).result,
    suggest: async (id, goal, slots) => (await call<{ suggestions: Suggestion[] }>('POST', `${f(id)}/suggest`, { goal, slots })).suggestions,
    transform: (id, body) => call<{ file: DataFile; say: string }>('POST', `${f(id)}/transform`, body),
    deleteResult: async (id, resultId) => {
      await call('DELETE', `${f(id)}/output/${resultId}`);
    },
    openPath: async (path) => (await call<{ file: DataFile }>('POST', '/files/open', { path })).file,
    upload: async (file) => {
      const form = new FormData();
      form.append('file', file);
      return (await call<{ file: DataFile }>('POST', '/uploads', form)).file;
    },
  };
}
