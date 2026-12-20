// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the whole window shares: the engine, its catalogue, the open file and
// its kept results, and which workspace is showing.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';

import { connectEngine } from '../engine/index.ts';
import { addRecentFile, inDesktop } from '../shell/desktop.ts';
import type { Engine } from '../engine/index.ts';
import type { Catalogue, DataFile, FileSummary, Result, RunRequest } from '../engine/types.ts';

export type Workspace = 'data' | 'analyse' | 'report';

export interface Toast {
  id: number;
  tone: 'neutral' | 'danger' | 'success';
  text: string;
}

interface Store {
  engine: Engine | null;
  catalogue: Catalogue | null;
  files: FileSummary[];
  file: DataFile | null;
  results: Result[];
  workspace: Workspace;
  setWorkspace: (w: Workspace) => void;
  procedureId: string | null;
  chooseProcedure: (id: string | null) => void;
  /** A result to scroll to once the Report shows. */
  focusResult: string | null;
  openFile: (id: string) => Promise<void>;
  upload: (file: File) => Promise<void>;
  openPath: (path: string) => Promise<void>;
  run: (request: RunRequest) => Promise<Result | null>;
  /** Stops the analysis in progress, where the engine can. Null where it cannot. */
  cancelRun: (() => void) | null;
  deleteResult: (id: string) => Promise<void>;
  transform: (body: Record<string, unknown>) => Promise<void>;
  toasts: Toast[];
  say: (text: string, tone?: Toast['tone']) => void;
  dismiss: (id: number) => void;
  loading: boolean;
}

const StoreContext = createContext<Store | null>(null);

export function useStore(): Store {
  const store = useContext(StoreContext);
  if (!store) throw new Error('useStore needs a StoreProvider.');
  return store;
}

let toastId = 0;

export function StoreProvider({ children, engine: given }: { children: ReactNode; engine?: Engine }) {
  const [engine, setEngine] = useState<Engine | null>(given ?? null);
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [files, setFiles] = useState<FileSummary[]>([]);
  const [file, setFile] = useState<DataFile | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const [workspace, setWorkspace] = useState<Workspace>('data');
  const [procedureId, setProcedureId] = useState<string | null>(null);
  const [focusResult, setFocusResult] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [loading, setLoading] = useState(true);

  const say = useCallback((text: string, tone: Toast['tone'] = 'neutral') => {
    const id = ++toastId;
    setToasts((list) => [...list.slice(-2), { id, tone, text }]);
  }, []);
  const dismiss = useCallback((id: number) => {
    setToasts((list) => list.filter((t) => t.id !== id));
  }, []);
  const fail = useCallback((error: unknown) => say(error instanceof Error ? error.message : String(error), 'danger'), [say]);

  useEffect(() => {
    if (engine) return;
    connectEngine().then(setEngine, fail);
  }, [engine, fail]);

  const openFile = useCallback(
    async (id: string) => {
      if (!engine) return;
      try {
        const [next, kept] = await Promise.all([engine.file(id), engine.results(id)]);
        setFile(next);
        setResults(kept);
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail],
  );

  useEffect(() => {
    if (!engine) return;
    let live = true;
    void (async () => {
      try {
        const [cat, list] = await Promise.all([engine.catalogue(), engine.files()]);
        if (!live) return;
        setCatalogue(cat);
        setFiles(list);
        if (list[0]) await openFile(list[0].id);
      } catch (error) {
        fail(error);
      } finally {
        if (live) setLoading(false);
      }
    })();
    return () => {
      live = false;
    };
  }, [engine, openFile, fail]);

  const upload = useCallback(
    async (chosen: File) => {
      if (!engine) return;
      try {
        const next = await engine.upload(chosen);
        setFiles(await engine.files());
        setFile(next);
        setResults([]);
        setWorkspace('data');
        say(`Opened ${chosen.name}: ${next.rows.toLocaleString('en-GB')} cases and ${next.variables.length} variables.`, 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, say],
  );

  const openPath = useCallback(
    async (path: string) => {
      if (!engine) return;
      try {
        const next = await engine.openPath(path);
        if (inDesktop()) void addRecentFile(path).catch(() => undefined);
        setFiles(await engine.files());
        setFile(next);
        setResults([]);
        setWorkspace('data');
        say(`Opened ${next.name}: ${next.rows.toLocaleString('en-GB')} cases and ${next.variables.length} variables.`, 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, say],
  );

  const cancelled = useRef(false);
  const cancelRun = useMemo(() => {
    const cancel = engine?.cancel;
    if (!cancel) return null;
    return () => {
      cancelled.current = true;
      cancel().catch(fail);
    };
  }, [engine, fail]);

  const run = useCallback(
    async (request: RunRequest) => {
      if (!engine || !file) return null;
      cancelled.current = false;
      try {
        const { result, file: changed } = await engine.run(file.id, request);
        if (changed) {
          setFile(changed);
          setFiles(await engine.files());
          say('The new variables are at the end of the file.', 'success');
        }
        setResults(await engine.results(file.id));
        setFocusResult(result.id);
        setWorkspace('report');
        return result;
      } catch (error) {
        if (cancelled.current) say('Stopped the analysis. Your files are as they were.');
        else fail(error);
        return null;
      }
    },
    [engine, file, fail, say],
  );

  const deleteResult = useCallback(
    async (id: string) => {
      if (!engine || !file) return;
      try {
        await engine.deleteResult(file.id, id);
        setResults((list) => list.filter((r) => r.id !== id));
      } catch (error) {
        fail(error);
      }
    },
    [engine, file, fail],
  );

  const transform = useCallback(
    async (body: Record<string, unknown>) => {
      if (!engine || !file) return;
      try {
        const { file: next, say: words } = await engine.transform(file.id, body);
        setFile(next);
        say(words, 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, file, fail, say],
  );

  const chooseProcedure = useCallback((id: string | null) => {
    setProcedureId(id);
    if (id) setWorkspace('analyse');
  }, []);

  const value = useMemo<Store>(
    () => ({ engine, catalogue, files, file, results, workspace, setWorkspace, procedureId, chooseProcedure, focusResult, openFile, upload, openPath, run, cancelRun, deleteResult, transform, toasts, say, dismiss, loading }),
    [engine, catalogue, files, file, results, workspace, procedureId, chooseProcedure, focusResult, openFile, upload, openPath, run, cancelRun, deleteResult, transform, toasts, say, dismiss, loading],
  );
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}
