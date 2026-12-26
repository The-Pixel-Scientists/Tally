// SPDX-License-Identifier: AGPL-3.0-or-later

import { afterEach, describe, expect, it, vi } from 'vitest';

import { tablesToChoose, tooBig } from './client.ts';
import { httpEngine } from './http.ts';
import type { EngineInfo } from './http.ts';

const ready = { state: 'ready' as const, baseUrl: 'http://127.0.0.1:4000', token: 't0k' };

function stubFetch(answer: (url: string, init: RequestInit) => [number, unknown]) {
  const calls: { url: string; init: RequestInit }[] = [];
  vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    const [status, body] = answer(url, init);
    return new Response(JSON.stringify(body), { status });
  });
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe('httpEngine', () => {
  it('sends the token on every call and reads the latest one', async () => {
    let info = ready;
    const calls = stubFetch(() => [200, { files: [] }]);
    const engine = httpEngine(() => info);
    await engine.files();
    info = { ...ready, baseUrl: 'http://127.0.0.1:5000', token: 'new' };
    await engine.files();
    expect(calls.map((c) => [c.url, (c.init.headers as Record<string, string>)['Authorization']])).toEqual([
      ['http://127.0.0.1:4000/files', 'Bearer t0k'],
      ['http://127.0.0.1:5000/files', 'Bearer new'],
    ]);
  });

  it('asks once more for the test that fits when the engine stopped, and never repeats a change', async () => {
    let times = 0;
    vi.stubGlobal('fetch', async () => {
      times += 1;
      if (times === 1) throw new TypeError('Failed to fetch');
      return new Response(JSON.stringify({ suggestions: [] }), { status: 200 });
    });
    const engine = httpEngine(() => ready);
    expect(await engine.suggest('f', 'groups', {})).toEqual([]);
    expect(times).toBe(2);
    times = 0;
    await expect(engine.transform('f', { op: 'rename' })).rejects.toThrow(/stopped/);
    expect(times).toBe(1);
  });

  it('sends changes to one file one at a time, and goes on after one that is refused', async () => {
    const waiting: { url: string; answer: (status: number) => void }[] = [];
    vi.stubGlobal('fetch', (url: string) => new Promise((done) => {
      waiting.push({ url, answer: (status) => done(new Response(JSON.stringify(status === 200 ? { say: url } : { error: 'No.' }), { status })) });
    }));
    const engine = httpEngine(() => ready);
    const [first, second, other] = [engine.undo('a'), engine.redo('a'), engine.undo('b')];
    const sent = () => waiting.map((w) => w.url.replace(ready.baseUrl, ''));
    await vi.waitFor(() => expect(sent()).toEqual(['/files/a/undo', '/files/b/undo']));
    waiting[0]!.answer(400);
    await expect(first).rejects.toThrow('No.');
    await vi.waitFor(() => expect(sent()).toEqual(['/files/a/undo', '/files/b/undo', '/files/a/redo']));
    waiting[2]!.answer(200);
    waiting[1]!.answer(200);
    expect((await second).say).toContain('/files/a/redo');
    expect((await other).say).toContain('/files/b/undo');
    const third = engine.transform('a', { op: 'sort' });
    await vi.waitFor(() => expect(waiting.length).toBe(4));
    waiting[3]!.answer(200);
    expect((await third).say).toContain('/files/a/transform');
  });

  it('says the engine is starting rather than calling it', async () => {
    const engine = httpEngine(() => ({ ...ready, state: 'restarting' }));
    await expect(engine.files()).rejects.toThrow(/starting/);
  });

  it('waits for an engine that is on its way, and then asks it', async () => {
    let info: EngineInfo = { ...ready, state: 'restarting' };
    let change = () => {};
    const calls = stubFetch(() => [200, { files: [] }]);
    const engine = httpEngine(
      () => info,
      () => new Promise((tell) => (change = tell)),
    );
    const asked = engine.files();
    info = { ...ready, state: 'starting' };
    change();
    await Promise.resolve();
    expect(calls).toHaveLength(0);
    await vi.waitFor(() => {
      info = { ...ready, baseUrl: 'http://127.0.0.1:5000' };
      change();
      expect(calls.map((c) => c.url)).toEqual(['http://127.0.0.1:5000/files']);
    });
    await expect(asked).resolves.toEqual([]);
  });

  it('says so when the engine will not start again', async () => {
    let info: EngineInfo = { ...ready, state: 'restarting' };
    const engine = httpEngine(
      () => info,
      async () => {
        info = { ...ready, state: 'failed' };
      },
    );
    await expect(engine.files()).rejects.toThrow(/could not start again/);
  });

  it('says what became of a request the engine died on', async () => {
    const fetch = vi.fn((_url: string, _init: RequestInit) => Promise.reject(new TypeError('Failed to fetch')));
    vi.stubGlobal('fetch', fetch);
    await expect(httpEngine(() => ready).renameFile('x', 'New')).rejects.toThrow(/If what you asked for was not done, try once more/);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('asks a question again when the engine died on it, once the engine is back', async () => {
    let info: EngineInfo = ready;
    let change = () => {};
    let times = 0;
    vi.stubGlobal('fetch', async (url: string) => {
      if (times++ === 0) throw new TypeError('Failed to fetch');
      return new Response(JSON.stringify({ file: { id: 'x', name: url } }), { status: 200 });
    });
    const engine = httpEngine(
      () => info,
      () => new Promise((tell) => (change = tell)),
    );
    const asked = engine.file('x');
    await vi.waitFor(() => expect(times).toBe(1));
    info = { ...ready, state: 'restarting' };
    await vi.waitFor(() => {
      change();
      expect(times).toBe(1);
    });
    info = { ...ready, baseUrl: 'http://127.0.0.1:5000' };
    change();
    await vi.waitFor(() => {
      change();
      expect(times).toBe(2);
    });
    await expect(asked).resolves.toMatchObject({ name: 'http://127.0.0.1:5000/files/x' });
  });

  it('passes the engine’s own words on a refusal', async () => {
    stubFetch(() => [400, { error: 'Type a name for the file.' }]);
    await expect(httpEngine(() => ready).file('x')).rejects.toThrow('Type a name for the file.');
  });

  it('uploads in pieces with their byte ranges, then opens the kept file', async () => {
    const calls = stubFetch((url) => {
      if (url.endsWith('/uploads')) return [200, { id: 'abc' }];
      if (url.includes('/chunk')) return [308, {}];
      if (url.endsWith('/finish')) return [200, { file: { id: 'F1' } }];
      return [200, { file: { id: 'F1', name: 'big' } }];
    });
    const bytes = new Uint8Array(9 * 1024 * 1024 + 5);
    const file = await httpEngine(() => ready).upload(new File([bytes], 'big.csv'));
    expect(file.id).toBe('F1');
    const ranges = calls.filter((c) => c.url.includes('/chunk')).map((c) => (c.init.headers as Record<string, string>)['Content-Range']);
    expect(ranges).toEqual([`bytes 0-8388607/${bytes.length}`, `bytes 8388608-${bytes.length - 1}/${bytes.length}`]);
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ fileName: 'big.csv', size: bytes.length });
  });

  it('opens a file by its path', async () => {
    const calls = stubFetch((url) => [200, url.endsWith('/open') ? { file: { id: 'F2' } } : { file: { id: 'F2', name: 'survey' } }]);
    expect((await httpEngine(() => ready).openPath('/home/me/survey.sav')).name).toBe('survey');
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ path: '/home/me/survey.sav' });
  });

  it('says when the file opened is the copy already open', async () => {
    stubFetch((url) => [200, url.endsWith('/open') ? { file: { id: 'F2' }, already_open: true } : { file: { id: 'F2', name: 'survey' } }]);
    const engine = httpEngine(() => ready);
    expect(await engine.openPath('/home/me/survey.sav')).toMatchObject({ id: 'F2', alreadyOpen: true });
    stubFetch((url) => [200, url.endsWith('/open') ? { file: { id: 'F3' } } : { file: { id: 'F3', name: 'survey (2)' } }]);
    expect(await engine.openPath('/home/me/survey.sav')).not.toHaveProperty('alreadyOpen');
  });
});

describe('httpEngine run', () => {
  it('sends the dialog’s answers as the engine’s spec', async () => {
    const calls = stubFetch(() => [200, { result: { id: 'r1' } }]);
    await httpEngine(() => ready).run('F', { procedure: 'frequencies', slots: { vars: ['region'] }, options: { chart: 'bar' } });
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ procedure: 'frequencies', spec: { slots: { vars: ['region'] }, options: { chart: 'bar' } }, keep: true });
  });

  it('passes on the file when the analysis saved variables', async () => {
    stubFetch(() => [200, { result: { id: 'r1' }, file: { id: 'F', name: 'survey', changed_at: 'later' } }]);
    const out = await httpEngine(() => ready).run('F', { procedure: 'hierarchical', slots: { vars: ['q1'] }, options: { save: true } });
    expect(out.result.id).toBe('r1');
    expect(out.file?.changed_at).toBe('later');
  });

  it('sends anyway only when asked, and keeps the engine’s too_big answer', async () => {
    const calls = stubFetch((url) =>
      url.endsWith('/open') && calls.length === 1
        ? [409, { error: 'This file may not fit.', too_big: { needed_bytes: 9, available_bytes: 4 } }]
        : [200, { file: { id: 'F2', name: 'big' } }],
    );
    const engine = httpEngine(() => ready);
    const error = await engine.openPath('/data/big.sav').catch((e: unknown) => e);
    expect(tooBig(error)).toEqual({ message: 'This file may not fit.', neededBytes: 9, availableBytes: 4 });
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ path: '/data/big.sav' });
    await engine.openPath('/data/big.sav', { anyway: true });
    expect(JSON.parse(String(calls[1]!.init.body))).toEqual({ path: '/data/big.sav', anyway: true });
  });

  it('keeps the tables of a Fairfold snapshot, and names the one chosen', async () => {
    const tables = [{ name: 'fct_commitment', group: 'Grants', label: 'Awards', about: '', rows: 42, current: 38, history: true }];
    const calls = stubFetch((url) =>
      url.endsWith('/open') && calls.length === 1
        ? [409, { error: 'Choose a table to open.', choose_table: { created: '2026-12-01T10:30:00.000Z', model_version: 10, tables } }]
        : [200, { file: { id: 'F2', name: 'Awards (northfield)' } }],
    );
    const engine = httpEngine(() => ready);
    const error = await engine.openPath('/data/northfield.sql').catch((e: unknown) => e);
    expect(tablesToChoose(error)?.tables).toEqual(tables);
    expect(tooBig(error)).toBeNull();
    await engine.openPath('/data/northfield.sql', { table: 'fct_commitment', history: true });
    expect(JSON.parse(String(calls[1]!.init.body))).toEqual({ path: '/data/northfield.sql', table: 'fct_commitment', history: true });
  });
});
