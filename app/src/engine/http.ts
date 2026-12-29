// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The real engine, over HTTP on this machine. The Tauri shell starts it, picks
// a port and a one-time token, and reports both through `engine_info` and the
// `engine://status` event (src-tauri/). Both change on every restart, so each
// call reads the latest.

import { EngineError, isPlugin } from './client.ts';
import { runInRoom } from '../plugins/room.ts';
import type { RoomWork } from '../plugins/room.ts';
import type { Engine, Found, PluginFile, ReportBlocks } from './client.ts';
import type { Assistant, AssistantCall, Catalogue, Check, DataFile, FileSummary, Group, GroupOutput, Margin, OutputItem, OwnItem, Result, RowWindow, Skipped, RunRequest, Suggestion, Caution, Choosing, InUse, SpecWarning, LineUp, LaterOf, OpenAnswers, SyntaxLook, Removed, Plugin, Plugins, WorkedOn } from './types.ts';

import type { EngineState } from './client.ts';
import { t } from '../i18n/index.ts';

export type { EngineState } from './client.ts';

export interface EngineInfo {
  state: EngineState;
  baseUrl: string;
  token: string;
  /** Why the engine failed or stopped, when it did. */
  message?: string | null;
}

const CHUNK = 8 * 1024 * 1024;

/** How long a request waits for an engine that is on its way before it says so. */
const PATIENCE = 20_000;
/** And how long the shell may take to notice that the engine has gone. */
const NOTICE = 700;

// It may have been done, or not: the file is read again once the engine is back (store.tsx), and shows which.
const stopped = () => new EngineError(t('The engine stopped before it could answer. It starts again by itself, and your file is then shown as it stands. If what you asked for was not done, try once more.'), 0);

/** settled: resolves at the engine's next change of state, where the shell tells of them. */
export function httpEngine(info: () => EngineInfo, settled?: () => Promise<void>): Engine {
  /**
   * The engine, once it is there to answer. It starts again by itself after an
   * analysis is stopped or it falls over, which takes a second or two, and what
   * is asked meanwhile waits for it: nobody has to ask twice.
   */
  async function answering(): Promise<EngineInfo> {
    const until = performance.now() + PATIENCE;
    const coming = () => ['starting', 'restarting'].includes(info().state);
    while (settled && coming() && performance.now() < until) {
      let timer: ReturnType<typeof setTimeout>;
      await Promise.race([settled(), new Promise<void>((late) => (timer = setTimeout(late, until - performance.now())))]).finally(() => clearTimeout(timer));
    }
    const now = info();
    if (now.state === 'ready') return now;
    throw new EngineError(coming() ? t('The engine is starting. Try again in a moment.') : t('The engine has stopped and could not start again. Your files are as they were. Choose Try again to start it.'), 503);
  }

  async function call<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
    const { baseUrl, token } = await answering();
    const init: RequestInit = { method, headers: { Authorization: `Bearer ${token}`, ...headers } };
    if (body instanceof Blob) init.body = body;
    else if (body !== undefined) {
      init.body = JSON.stringify(body);
      init.headers = { ...init.headers, 'Content-Type': 'application/json' };
    }
    let response: Response;
    try {
      response = await fetch(baseUrl + path, init);
    } catch {
      throw stopped();
    }
    const data = (await response.json().catch(() => ({}))) as { error?: string } & Record<string, unknown>;
    // 308 is the engine's "send the rest" during an upload.
    if (!response.ok && response.status !== 308) throw new EngineError(data.error ?? t('The engine answered {status}.', { status: String(response.status) }), response.status, data);
    return data as T;
  }

  /** A question that changes nothing, so when the engine stopped before it could answer it is asked once more. */
  const twice = <T,>(question: () => Promise<T>): Promise<T> =>
    question().catch(async (error: unknown) => {
      if (!(error instanceof EngineError) || error.status !== 0) throw error;
      let timer: ReturnType<typeof setTimeout>;
      await Promise.race([settled?.(), new Promise<void>((late) => (timer = setTimeout(late, NOTICE)))].filter(Boolean)).finally(() => clearTimeout(timer));
      return question();
    });
  const ask = <T,>(path: string, body: unknown): Promise<T> => twice(() => call<T>('POST', path, body));
  const get = <T,>(path: string): Promise<T> => twice(() => call<T>('GET', path));
  const f = (id: string) => `/files/${encodeURIComponent(id)}`;

  // Changes to one file go one at a time. Two at once (Undo pressed twice) are done in order, but may be answered
  // the other way round, and the page would be left showing the file as it was after the first.
  const underWay = new Map<string, Promise<unknown>>();
  function change<T>(id: string, what: string, body?: unknown): Promise<T> {
    const ask = () => call<T>('POST', `${f(id)}/${what}`, body);
    const before = underWay.get(id);
    const mine = before ? before.then(ask, ask) : ask();
    underWay.set(id, mine);
    const over = () => void (underWay.get(id) === mine && underWay.delete(id));
    mine.then(over, over);
    return mine;
  }

  /** A route that answers with a file rather than JSON. */
  const download = async (path: string, body: unknown): Promise<Blob> => (await sent(path, { method: 'POST', body: JSON.stringify(body) })).blob();

  async function sent(path: string, request: { method: string; body?: string }): Promise<Response> {
    const { baseUrl, token } = await answering();
    let response: Response;
    try {
      response = await fetch(baseUrl + path, { ...request, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' } });
    } catch {
      throw stopped();
    }
    if (!response.ok) {
      const data = (await response.json().catch(() => ({}))) as { error?: string };
      throw new EngineError(data.error ?? t('The engine answered {status}.', { status: String(response.status) }), response.status, data);
    }
    return response;
  }

  async function part(name: string): Promise<ArrayBuffer> {
    const { baseUrl, token } = info();
    const response = await fetch(`${baseUrl}/plugins/room/${encodeURIComponent(name)}`, { headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok) throw new EngineError('Part of Python for plugins is missing. Download it again under Preferences.', response.status);
    return response.arrayBuffer();
  }

  async function pluginFile(from: PluginFile): Promise<{ path: string } | { data: string }> {
    if (!(from instanceof File)) return from;
    const bytes = new Uint8Array(await from.arrayBuffer());
    let text = '';
    for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return { data: btoa(text) };
  }

  /** The plugin in the sealed room, if one is running. */
  let inTheRoom: AbortController | null = null;

  /** A plugin's analysis: the engine checks the choices, the room runs it, the engine checks the answer. */
  async function runPlugin(id: string, { procedure, slots, options, keep }: RunRequest): Promise<{ result: Result }> {
    const stop = new AbortController();
    inTheRoom?.abort(new Error('Another plugin was started.'));
    inTheRoom = stop;
    try {
      const { run, room } = await call<{ run: string; room: RoomWork }>('POST', `${f(id)}/plugin/prepare`, { procedure, spec: { slots, options } });
      const started = performance.now();
      const answer = await runInRoom(`${info().baseUrl}/plugins/room`, part, room, stop.signal);
      return await call<{ result: Result }>('POST', `${f(id)}/plugin/finish`, { run, answer, seconds: (performance.now() - started) / 1000, keep: keep ?? true });
    } finally {
      if (inTheRoom === stop) inTheRoom = null;
    }
  }

  return {
    kind: 'engine',
    // A plugin's analyses sit beside Tally's own, in a family that says where they came from.
    catalogue: async () => {
      const [own, { plugins }] = await Promise.all([get<Catalogue>('/catalogue'), get<Plugins>('/plugins')]);
      if (plugins.length === 0) return own;
      const theirs = plugins.flatMap(({ id, name, version, author, analyses }) => analyses.map((a) => ({ ...a, plugin: { id, name, version, author } })));
      return { ...own, families: [...own.families, { id: 'plugins', label: 'From plugins' }], procedures: [...own.procedures, ...theirs] };
    },
    plugins: () => get<Plugins>('/plugins'),
    lookAtPlugin: async (from) => call<{ plugin: Plugin; replaces: { version: string; author: string } | null }>('POST', '/plugins/look', await pluginFile(from)),
    installPlugin: async (from, sha256) => call<Plugins>('POST', '/plugins', { ...(await pluginFile(from)), sha256 }),
    removePlugin: (id) => call<Plugins>('DELETE', `/plugins/${encodeURIComponent(id)}`),
    stopPlugin: () => {
      if (!inTheRoom) return false;
      inTheRoom.abort(new Error('Stopped.'));
      return true;
    },
    files: async () => (await get<{ files: FileSummary[] }>('/files')).files,
    file: async (id) => (await get<{ file: DataFile }>(f(id))).file,
    rows: (id, w) => {
      const q = new URLSearchParams({ offset: String(w.offset), limit: String(w.limit), first: String(w.first ?? 0), count: String(w.count ?? 200) });
      if (w.sort) {
        q.set('sort', String(w.sort.by));
        if (w.sort.desc) q.set('desc', '1');
      }
      return get<RowWindow>(`${f(id)}/rows?${q}`);
    },
    find: (id, ask) => call<Found>('POST', `${f(id)}/find`, ask),
    check: async (id) => (await get<{ check: Check }>(`${f(id)}/check`)).check,
    output: async (id) => (await get<{ results: OutputItem[] }>(`${f(id)}/output`)).results,
    addToOutput: (id, item) => call<{ item: OwnItem; results: OutputItem[] }>('POST', `${f(id)}/output`, item),
    reorderOutput: async (id, order) => (await call<{ results: OutputItem[] }>('PATCH', `${f(id)}/output`, { order })).results,
    editOutputItem: async (id, itemId, change) => (await call<{ item: OutputItem }>('PATCH', `${f(id)}/output/${itemId}`, change)).item,
    replayOutput: (id, from, ids) => call<{ results: OutputItem[]; skipped: Skipped[]; say?: string; file?: DataFile }>('POST', `${f(id)}/output/replay`, ids ? { from, ids } : { from }),
    changedSince: async (id) => (await get<{ changed: Record<string, string> }>(`${f(id)}/output/changed`)).changed,
    runAgain: (id, ids, step) => call<{ results: OutputItem[]; skipped: Skipped[]; ran?: number; file?: DataFile }>('POST', `${f(id)}/output/again`, ids === 'undo' ? { undo: true } : { ids, ...(step === undefined ? {} : { step }) }),
    groups: (id, variable) => call<{ title: string; groups: Group[] }>('POST', `${f(id)}/groups`, { var: variable }),
    groupOutput: (id, variable, at) => call<GroupOutput>('POST', `${f(id)}/output/group`, { var: variable, at }),
    // The engine takes the dialog's answers as a spec: { slots, options }.
    run: async (id, request: RunRequest) => {
      if (isPlugin(request.procedure)) return runPlugin(id, request);
      const { procedure, slots, options, keep } = request;
      return call<{ result: Result; file?: DataFile }>('POST', `${f(id)}/run`, { procedure, spec: { slots, options }, keep: keep ?? true });
    },
    suggest: async (id, goal, slots) => (await ask<{ suggestions: Suggestion[] }>(`${f(id)}/suggest`, { goal, slots })).suggestions,
    cautions: async (id, goal, slots) => (await ask<{ cautions: Caution[] }>(`${f(id)}/cautions`, { goal, slots })).cautions,
    choosing: (id, about) => ask<Choosing>(`${f(id)}/choosing`, about),
    inUse: async (id, vars) => (await ask<{ in_use: InUse | null }>(`${f(id)}/in-use`, { vars })).in_use,
    // The engine's warnings are about its own analyses; what a plugin needs, only its author knows.
    checkSpec: async (id, procedure, slots) => isPlugin(procedure) ? [] : (await call<{ warnings: SpecWarning[] }>('POST', `${f(id)}/check-spec`, { procedure, slots })).warnings,
    renameFile: async (id, name) => (await call<{ file: DataFile }>('PATCH', f(id), { name })).file,
    assistant: () => get<Assistant>('/assistant'),
    setAssistant: async (change) => {
      await call<unknown>('PUT', '/assistant', change);
      return get<Assistant>('/assistant');
    },
    assistantActivity: async () => {
      // The engine lists them oldest first; the newest come first here.
      const { activity } = await get<{ activity: AssistantCall[] }>('/assistant/activity');
      return [...activity].reverse();
    },
    saveProject: async (id, path, over, drawn) => (await call<{ file: DataFile }>('POST', `${f(id)}/save`, { ...(path ? { path } : {}), ...(over ? { over } : {}), ...drawn })).file,
    setReportTheme: async (id, theme) => (await call<{ file: DataFile }>('PUT', `${f(id)}/report`, { theme })).file,
    duplicateFile: async (id) => (await call<{ file: FileSummary }>('POST', `${f(id)}/duplicate`)).file,
    filesAlike: async (files) => (await call<{ alike: boolean }>('POST', '/files/together', { files, look: true })).alike,
    putTogether: async (files) => (await call<{ file: FileSummary }>('POST', '/files/together', { files })).file,
    deleteFile: async (id) => (await call<{ kept?: boolean }>('DELETE', f(id))).kept !== false,
    removedFiles: () => get<Removed>('/removed'),
    bringBack: async (id) => (await call<{ file: FileSummary }>('POST', `/removed/${encodeURIComponent(id)}`)).file,
    forgetRemoved: (id) => call<Removed>('DELETE', `/removed/${encodeURIComponent(id)}`),
    shares: async (id, request) => (await call<{ margins: Margin[] }>('POST', `${f(id)}/shares`, request)).margins,
    transform: (id, body) => change(id, 'transform', body),
    answers: (id, body) => call<OpenAnswers>('POST', `${f(id)}/answers`, body),
    lineUp: (id, body) => call<LineUp>('POST', `${f(id)}/line-up`, body),
    laterOf: async (id) => get<{ later: LaterOf | null; same: WorkedOn | null }>(`${f(id)}/later`),
    lookAtSyntax: (id, text) => call<SyntaxLook>('POST', `${f(id)}/syntax`, { text }),
    redo: (id, times) => change(id, 'redo', times ? { times } : undefined),
    undo: (id, to) => change(id, 'undo', to ? { to } : undefined),
    exportOutput: async (id, request) => {
      if (request.path) return (await call<{ saved: string }>('POST', `${f(id)}/output/export`, request)).saved;
      return download(`${f(id)}/output/export`, request);
    },
    reportBlocks: (id, request) => call<ReportBlocks>('POST', `${f(id)}/output/export`, { format: 'blocks', ...request }),
    downloadData: async (id, request) => {
      if (request.path) {
        const { saved, notes } = await call<{ saved: string; notes?: string[] }>('POST', `${f(id)}/download`, request);
        return { file: saved, notes: notes ?? [] };
      }
      const response = await sent(`${f(id)}/download?format=${request.format}&labels=${Number(request.labels)}`, { method: 'GET' });
      const notes = response.headers.get('X-Notes');
      return { file: await response.blob(), notes: notes ? (JSON.parse(decodeURIComponent(notes)) as string[]) : [] };
    },
    codebook: async (id, request) => {
      if (request.path) return (await call<{ saved: string }>('POST', `${f(id)}/codebook`, request)).saved;
      return download(`${f(id)}/codebook`, request);
    },
    codebookBlocks: (id) => call<ReportBlocks>('POST', `${f(id)}/codebook`, { format: 'blocks' }),
    deleteResult: async (id, resultId) => {
      await call('DELETE', `${f(id)}/output/${resultId}`);
    },
    restoreResult: async (id, resultId) => (await call<{ results: OutputItem[] }>('POST', `${f(id)}/output/${resultId}/restore`)).results,
    openPath: async (path, { anyway, table, history } = {}) => {
      const { file: kept, already_open } = await call<{ file: { id: string }; already_open?: boolean }>('POST', '/files/open', { path, ...(anyway && { anyway }), ...(table && { table, ...(history && { history }) }) });
      const file = (await get<{ file: DataFile }>(f(kept.id))).file;
      return already_open ? { ...file, alreadyOpen: true } : file;
    },
    startEmpty: async () => {
      const { file: made } = await call<{ file: { id: string } }>('POST', '/files/new', {});
      return (await get<{ file: DataFile }>(f(made.id))).file;
    },
    paste: async (text, name) => {
      const { file: kept } = await call<{ file: { id: string } }>('POST', '/files/paste', name ? { text, name } : { text });
      return (await get<{ file: DataFile }>(f(kept.id))).file;
    },
    // In pieces, as the engine takes a file it cannot read from a path.
    upload: async (file, { anyway, table, history } = {}) => {
      const about = { fileName: file.name, size: file.size };
      const { id } = await call<{ id: string }>('POST', '/uploads', anyway ? { ...about, anyway } : about);
      for (let start = 0; start < file.size; start += CHUNK) {
        const end = Math.min(file.size, start + CHUNK) - 1;
        await call('PUT', `/uploads/${id}/chunk`, file.slice(start, end + 1), { 'Content-Range': `bytes ${start}-${end}/${file.size}` });
      }
      const { file: kept } = await call<{ file: { id: string } }>('POST', `/uploads/${id}/finish`, { ...about, ...(table && { table, ...(history && { history }) }) });
      return (await get<{ file: DataFile }>(f(kept.id))).file;
    },
  };
}
