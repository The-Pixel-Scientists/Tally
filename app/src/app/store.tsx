// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the whole window shares: the engine, its catalogue, the open file and
// its kept results, and which workspace is showing.

import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';

import { connectEngine } from '../engine/index.ts';
import { isPlugin, notSaved, spareIn, tablesToChoose, tooBig } from '../engine/client.ts';
import { addRecentFile, inDesktop } from '../shell/desktop.ts';
import { pickSavePath } from '../report/saveFile.ts';
import { movedSection } from '../report/sections.ts';
import { chartDrawings } from '../report/exportImages.ts';
import { chosenTheme, engineTheme, exportLook, themesFor } from '../report/theme.ts';
import { markKept, MOST, unkept } from '../report/writing.ts';
import type { ReportTheme } from '../report/theme.ts';
import { isPluginFile, usePlugins } from '../plugins/usePlugins.ts';
import { followRenames, markUndone } from '../data/sortDrafts.ts';
import { byNamesNow } from '../report/byNamesNow.ts';
import type { PluginStore } from '../plugins/usePlugins.ts';
import type { Engine } from '../engine/index.ts';
import type { EngineState, NotSaved, SnapshotTable, TablePick } from '../engine/client.ts';
import { isResult } from '../engine/types.ts';
import type { Catalogue, DataFile, FileSummary, OptionValue, OutputItem, OwnItem, Removed, Result, RunRequest, Step, Variable } from '../engine/types.ts';
import type { ChartEdits } from '@tally/charts';
import sampleUrl from '../samples/sample-survey.sav?url';
import { plural, t, tr } from '../i18n/index.ts';

export type Workspace = 'data' | 'analyse' | 'report';

const NO_VARIABLES: Variable[] = [];

export interface Toast {
  id: number;
  tone: 'neutral' | 'danger' | 'success';
  text: string;
  /** A button on the toast, such as Undo. Using it closes the toast without onClose. */
  action?: { label: string; run: () => void };
  /** Runs when the toast closes any other way: timed out or dismissed. */
  onClose?: () => void;
  /** The file whose data it tells of a change to. The message goes once that change is taken back. */
  change?: string;
  /** The file a change to which would not do, as this says. It goes once another has. */
  refused?: string;
  /** When it was said. */
  at?: number;
}

export type Mode = 'basic' | 'expert';

/** Where Basic mode has got to, kept while the person looks at a dialog in full and comes back. */
export interface Guide {
  step: 'goal' | 'variables' | 'look' | 'choose';
  goal: string | null;
  slots: Record<string, string[]>;
}

/** Answers to fill a dialog with when it opens, such as Basic mode's choice. */
export interface Draft {
  procedure: string;
  slots: Record<string, string[]>;
  options: Record<string, OptionValue>;
}

export interface TooBig {
  name: string;
  message: string;
  open: () => void;
}

/** A file that holds several tables, waiting for the person to say which to open. */
export interface TableChoice {
  name: string;
  /** What its tables are; left out for a Fairfold snapshot. */
  kind?: 'sheet' | 'frame' | 'table' | 'file';
  /** When Fairfold made the snapshot. */
  created?: string;
  tables: SnapshotTable[];
  open: (pick: TablePick) => void;
}

interface Store {
  engine: Engine | null;
  catalogue: Catalogue | null;
  files: FileSummary[];
  file: DataFile | null;
  /** The Report in the person's order: results with their own headings and notes. */
  output: OutputItem[];
  /** The results alone, in the Report's order. */
  results: Result[];
  workspace: Workspace;
  setWorkspace: (w: Workspace) => void;
  procedureId: string | null;
  chooseProcedure: (id: string | null, draft?: Omit<Draft, 'procedure'>) => void;
  draft: Draft | null;
  /**
   * The set-up each analysis was last left with, for the open file (#276): it
   * comes back when the analysis opens again, until Reset.
   */
  keptSetup: (procedure: string) => Omit<Draft, 'procedure'> | undefined;
  keepSetup: (procedure: string, setup: Omit<Draft, 'procedure'> | null) => void;
  /** Null until the person has chosen, on first open. */
  mode: Mode | null;
  setMode: (mode: Mode) => void;
  guide: Guide;
  setGuide: (guide: Guide) => void;
  /** A result to scroll to once the Report shows. */
  focusResult: string | null;
  openFile: (id: string) => Promise<void>;
  upload: (file: File) => Promise<string | void>;
  openPath: (path: string) => Promise<string | void>;
  /** Opens files chosen or dropped at once, and offers to put them together where they are one table in parts. */
  openSeveral: (chosen: (File | string)[]) => Promise<void>;
  /** Makes a file from a table on the clipboard. */
  pasteTable: (text: string) => Promise<void>;
  /** Opens the sample survey that comes with the app: 600 made-up respondents, labelled. */
  openSample: () => Promise<void>;
  /** Makes an empty file and opens it, to type or paste into (#401). */
  startEmpty: () => Promise<void>;
  /** The title of a change to the data asked for elsewhere, such as from Find anything, until the Change menu opens it. */
  wantedChange: string | null;
  setWantedChange: (title: string | null) => void;
  /** The file just started empty, until its grid has taken the keyboard. */
  justStarted: string | null;
  setJustStarted: (id: string | null) => void;
  /** Whether Find is open in the Data workspace (#403), over the cases or the list of variables. */
  finding: boolean;
  setFinding: (open: boolean) => void;
  renameFile: (id: string, name: string) => Promise<void>;
  duplicateFile: (id: string) => Promise<void>;
  /** Takes a file off the list at once, with Undo; the engine puts it away when the toast closes. */
  removeFile: (id: string) => void;
  /** The files the engine still has put away, for a week each. */
  removedFiles: Removed;
  /** Back on the list, with its results, and open. Says whether it came. */
  bringBack: (id: string) => Promise<boolean>;
  /** Deletes one of them for good. */
  forgetRemoved: (id: string) => Promise<boolean>;
  /** A file the engine warned may not fit in memory, waiting for the person to say. */
  tooBig: TooBig | null;
  answerTooBig: (open: boolean) => void;
  /** A Save that did not work out, waiting for the person to say what to do instead. */
  notSaved: NotSaved | null;
  answerNotSaved: (answer: 'elsewhere' | 'over' | null) => void;
  tableChoice: TableChoice | null;
  /** The table to open, or null to open none. */
  answerTable: (pick: TablePick | null) => void;
  /** The plugins installed, and the question asked before one is (#38). */
  plugins: PluginStore;
  run: (request: RunRequest) => Promise<Result | null>;
  /** Stops the analysis in progress, where the engine can. Null where it cannot. */
  cancelRun: (() => void) | null;
  /** Takes a result, heading or note out of the Report at once, with Undo. */
  deleteResult: (id: string) => Promise<void>;
  /** Adds a heading or a note to the Report, after an item or at the end. Resolves with it, or null. */
  addToReport: (kind: OwnItem['kind'], text: string, after?: string) => Promise<OwnItem | null>;
  /** Retypes a heading or note, or sets the note under a result. Resolves true when the engine took it. */
  editReportItem: (id: string, change: { text: string } | { note: string } | { chart: number; edits: ChartEdits | null } | { left_out: boolean }) => Promise<boolean>;
  /**
   * Moves an item of the Report to a new place in it, or one place up or down
   * from wherever it is by then, so a key held down moves it every time.
   */
  moveReportItem: (id: string, to: number | 'up' | 'down') => Promise<void>;
  /** Moves a heading with everything under it, up to the next heading, past the section before or after it (#93). */
  moveReportSection: (id: string, to: 'up' | 'down') => Promise<void>;
  /** Runs another file's Report on the open file. */
  replayReport: (from: string) => Promise<void>;
  /** The results the file has moved on from since they ran, by id, each with what has changed. Asked for while the Report is shown (#399). */
  outOfDate: Record<string, string>;
  /** Runs these results again on the file as it is now, each in its place. */
  /** step: with that one of the steps offered under the one result taken. */
  runAgain: (ids: string[], step?: number) => Promise<void>;
  /** Changes the open file. Resolves true when the engine took the change. */
  transform: (body: Record<string, unknown>, how?: { /** Says nothing when it works: a cell filled in shows it well enough. */ quiet?: boolean; /** Where the guide goes on from once it is done, in the file the change made if it made one. */ guide?: (now: Guide) => Guide }) => Promise<boolean>;
  /** The changes made to the open file, oldest first. */
  steps: Step[];
  /** Goes back to just before a step of the open file: the newest by default. */
  undoChange: (to?: string) => Promise<void>;
  /** Does what the data check offers for each of these findings, one after another, with one message and one way back. */
  mendAll: (findings: string[]) => Promise<void>;
  /** Does again the change undone last, or that many of them. */
  redoChange: (times?: number) => Promise<void>;
  /** Ctrl+Z outside a text box: brings back what was just removed, or takes back the last change to the data. */
  undoLast: () => void;
  /** Until called with null, a file that is opened joins the list and is handed over, and this file stays the one shown. */
  openBeside: (then: ((opened: { id: string; name: string }) => void) | null) => void;
  toasts: Toast[];
  /** Shows a toast, and answers with its id. */
  say: (text: string, tone?: Toast['tone'], extra?: Pick<Toast, 'action' | 'onClose'>) => number;
  /** Uses a toast's action and closes it. */
  act: (id: number) => void;
  dismiss: (id: number) => void;
  loading: boolean;
  /** The engine's state: always ready where it cannot change. */
  engineState: EngineState;
  /** Why the engine failed or stopped, when the shell says. */
  engineMessage: string | null;
  /** The name of a file being opened, while the engine reads it. */
  opening: string | null;
  /**
   * Puts the notes and headings being written in the Report, their editors
   * open or left behind, into it as they stand (#392): the open file's, or
   * every file's. Gives the files it wrote to, or null when some could not
   * be kept, which it has said.
   */
  keepWriting: (every?: boolean) => Promise<string[] | null>;
  /** Saves the open file as a .tally project (#22). What is being written in the Report goes with it. */
  saveProject: (how?: { as?: boolean; path?: string }) => Promise<boolean>;
  /** Gives the open file's report a theme of its own, kept in its project; undefined is Fairfold. */
  setReportTheme: (theme: ReportTheme | undefined) => Promise<void>;
  /** Whether the open file changed since it was saved as a project; null when it never was. */
  unsaved: boolean | null;
  /** Asks the engine for the catalogue and files again, after they failed to load. */
  retryLoad: () => void;
}

/** The words for a file just read, and what the engine had to settle to read it, such as which way round its dates were. */
function withNotes(words: string, file: DataFile): string {
  const [first, ...more] = file.source.notes ?? [];
  return [words, first, more.length ? t('There is more under Data check.') : null].filter(Boolean).join(' ');
}

/** What opening a file says. A file from jamovi or a saved project may come with a filter on. */
function opened(name: string, file: DataFile): string {
  const size = { name, cases: plural(file.rows, '{n} case', '{n} cases'), variables: plural(file.variables.length, '{n} variable', '{n} variables') };
  return withNotes(file.filter
    ? t('Opened {name}: {cases} and {variables}. It came with a filter ({filter}), so analyses use only the cases that pass it.', { ...size, filter: file.filter.words ?? file.filter.expr })
    : t('Opened {name}: {cases} and {variables}.', size), file);
}

/** A file's data and description, to tell whether they have changed. */
const asKept = (f: DataFile) => JSON.stringify([f.name, f.changed_at, f.rows, f.variables, f.weight, f.design, f.filter, f.split, f.base, f.steps?.length]);
const reportAsKept = (items: OutputItem[]) => JSON.stringify(items.map((r) => (isResult(r) ? [r.id, r.note, r.chart_edits, r.left_out] : [r.id, r.text, r.left_out])));

const StoreContext = createContext<Store | null>(null);

const MODE_KEY = 'tally.mode';
function readMode(): Mode | null {
  try {
    const kept = localStorage.getItem(MODE_KEY);
    return kept === 'basic' || kept === 'expert' ? kept : null;
  } catch {
    return null;
  }
}

// The file on show, so that Tally opens again where the person left off and not on whichever was added last.
const LAST_FILE_KEY = 'tally.file';
function lastFile(): string | null {
  try {
    return localStorage.getItem(LAST_FILE_KEY);
  } catch {
    return null;
  }
}

/** The mode, or null outside a StoreProvider (a part drawn on its own, as in a test). */
export function useMode(): Mode | null {
  return useContext(StoreContext)?.mode ?? null;
}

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
  const [asRun, setResults] = useState<OutputItem[]>([]);
  const output = useMemo(() => byNamesNow(asRun, file?.variables ?? NO_VARIABLES), [asRun, file?.variables]);
  // The file on show, for what comes back after a wait: by then the person
  // may have gone to another file, whose data and Report stay as they are.
  const shownFile = useRef<string | null>(null);
  shownFile.current = file?.id ?? null;
  const showOutput = useCallback((id: string, items: OutputItem[]) => {
    if (shownFile.current === id) setResults(items);
  }, []);
  const fileNow = useRef<DataFile | null>(null);
  fileNow.current = file;
  const shownId = file?.id;
  useEffect(() => {
    if (!shownId) return;
    try {
      localStorage.setItem(LAST_FILE_KEY, shownId);
    } catch {
      // Next time it opens on the newest file.
    }
  }, [shownId]);
  const showChanged = useCallback((changed: DataFile) => {
    if (fileNow.current?.id === changed.id) followRenames(changed.id, fileNow.current.variables, changed.variables);
    setFile((open) => (open?.id === changed.id ? changed : open));
    // The Files list says how big each file is, so a change that adds a variable or drops cases shows there too.
    setFiles((all) => all.map((f) => (f.id === changed.id ? { ...f, rows: changed.rows, variables: changed.variables.length } : f)));
  }, []);
  const results = useMemo(() => output.filter(isResult), [output]);
  const [workspace, setWorkspace] = useState<Workspace>('data');
  const [procedureId, setProcedureId] = useState<string | null>(null);
  const [focusResult, setFocusResult] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [loading, setLoading] = useState(true);
  const [life, setLife] = useState<{ state: EngineState; message?: string | null }>({ state: 'starting' });
  const [opening, setOpening] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const retryLoad = useCallback(() => {
    setLoading(true);
    setTries((n) => n + 1);
  }, []);

  // The toasts as last set, so closing one can run its callbacks outside a state update.
  const shown = useRef<Toast[]>([]);
  const setShown = useCallback((next: Toast[]) => {
    shown.current = next;
    setToasts(next);
  }, []);
  const dismiss = useCallback(
    (id: number) => {
      const toast = shown.current.find((t) => t.id === id);
      setShown(shown.current.filter((t) => t.id !== id));
      toast?.onClose?.();
    },
    [setShown],
  );
  const act = useCallback(
    (id: number) => {
      const toast = shown.current.find((t) => t.id === id);
      setShown(shown.current.filter((t) => t.id !== id));
      toast?.action?.run();
    },
    [setShown],
  );
  const say = useCallback(
    (text: string, tone: Toast['tone'] = 'neutral', extra: Pick<Toast, 'action' | 'onClose' | 'change' | 'refused'> = {}) => {
      const id = ++toastId;
      const now = Date.now();
      // A message with nothing to press gives way once there has been time to read most of it: whoever does the next thing has moved on.
      const still = shown.current.filter((t) => t.tone === 'danger' || t.action || t.onClose || now - (t.at ?? now) < Math.max(2500, t.text.length * 35));
      // Keep three at most; one pushed out closes as if it timed out.
      const out = still.slice(0, -2);
      setShown([...still.slice(-2), { id, tone, text, at: now, ...extra }]);
      for (const t of out) t.onClose?.();
      return id;
    },
    [setShown],
  );
  const fail = useCallback((error: unknown) => void say(error instanceof Error ? error.message : String(error), 'danger'), [say]);

  useEffect(() => {
    if (engine) return;
    connectEngine().then(setEngine, fail);
  }, [engine, fail]);

  // Which file to show is the last one asked for (#256). Opening the files at
  // start and opening a file the system handed over can both be under way;
  // each takes a number, and one that comes back after a later one started
  // leaves the page alone, so the file shown and its Report always match.
  const choice = useRef(0);

  const openFile = useCallback(
    async (id: string, auto?: number) => {
      if (!engine) return;
      // The file opened on its own at start (auto) gives way to any the person or the system asks for.
      const mine = auto ?? ++choice.current;
      try {
        const [next, kept] = await Promise.all([engine.file(id), engine.output(id)]);
        if (mine !== choice.current) return;
        setFile(next);
        setResults(kept);
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail],
  );

  // Files taken off the list whose toast still offers Undo. The engine has
  // them until it closes, so a list read meanwhile leaves them out.
  const removing = useRef(new Map<string, { toast: number; gone?: Promise<void> }>());
  // Lists come back in any order: one asked for before the list on show would
  // take a file opened since off it again, such as one started while the first
  // list was still on its way.
  const lists = useRef({ asked: 0, shown: 0 });
  const [removedFiles, setRemovedFiles] = useState<Removed>({ files: [], days: 7 });
  const showRemoved = useCallback((from: Engine) => from.removedFiles().then(setRemovedFiles).catch(() => undefined), []);     // beside the point of whatever asked for it
  const showFiles = useCallback(async (from: Engine, still: () => boolean = () => true) => {
    const mine = ++lists.current.asked;
    const list = (await from.files()).filter((f) => !removing.current.has(f.id));
    if (mine > lists.current.shown && still()) {
      lists.current.shown = mine;
      setFiles(list);
    }
    return list;
  }, []);
  /** Whether this file was on its way out; if so it goes now, without waiting for its toast. */
  const finishRemoving = useCallback(
    async (id: string) => {
      const leaving = removing.current.get(id);
      if (!leaving) return false;
      dismiss(leaving.toast);
      await leaving.gone;
      return true;
    },
    [dismiss],
  );

  const renameFile = useCallback(
    async (id: string, name: string) => {
      if (!engine) return;
      try {
        const renamed = await engine.renameFile(id, name);
        setFiles((list) => list.map((f) => (f.id === id ? { ...f, name: renamed.name } : f)));
        setFile((open) => (open?.id === id ? { ...open, name: renamed.name } : open));
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail],
  );

  const duplicateFile = useCallback(
    async (id: string) => {
      if (!engine) return;
      try {
        const twin = await engine.duplicateFile(id);
        await showFiles(engine);
        await openFile(twin.id);
        say(t('Made {name}.', { name: twin.name }), 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, openFile, say, showFiles],
  );

  const putTogether = useCallback(
    async (ids: string[]) => {
      if (!engine) return;
      try {
        const made = await engine.putTogether(ids);
        await showFiles(engine);
        await openFile(made.id);
        say(t('Made {name}, with a variable that says which file each case is from.', { name: made.name }), 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, openFile, say, showFiles],
  );

  const removeFile = useCallback(
    (id: string) => {
      if (!engine) return;
      const at = files.findIndex((f) => f.id === id);
      const gone = files[at];
      if (!gone) return;
      const wasOpen = file?.id === id;
      const rest = files.filter((f) => f.id !== id);
      setShown(shown.current.filter((toast) => toast.change !== id)); // nothing to undo or redo in a file that is not here
      setFiles(rest);
      if (wasOpen) {
        const next = rest[Math.min(at, rest.length - 1)];
        if (next) void openFile(next.id);
        else {
          setFile(null);
          setResults([]);
        }
      }
      const toast = say(plural(removedFiles.days, 'Removed {name} and its results. You can bring them back for {n} day.', 'Removed {name} and its results. You can bring them back for {n} days.', { name: gone.name }), 'neutral', {
        action: {
          label: t('Undo'),
          run: () => {
            removing.current.delete(id);
            setFiles((list) => {
              if (list.some((f) => f.id === id)) return list;
              const back = [...list];
              back.splice(Math.min(at, back.length), 0, gone);
              return back;
            });
            if (wasOpen) void openFile(id);
          },
        },
        onClose: () => {
          const r = removing.current.get(id);
          const done = engine
            .deleteFile(id)
            .then((kept) => void (kept || say(t('The disk is full, so {name} was not kept and cannot be brought back.', { name: gone.name }), 'danger')))
            .catch(fail)
            .finally(() => removing.current.delete(id))
            .then(() => showRemoved(engine));
          if (r) r.gone = done;
        },
      });
      removing.current.set(id, { toast });
    },
    [engine, files, file, openFile, say, fail, removedFiles.days, showRemoved, setShown],
  );

  const bringBack = useCallback(
    async (id: string) => {
      if (!engine) return false;
      try {
        const back = await engine.bringBack(id);
        await showFiles(engine);
        await openFile(back.id);
        say(t('Brought back {name}.', { name: back.name }), 'success');
        return true;
      } catch (error) {
        fail(error);
        return false;
      } finally {
        await showRemoved(engine);
      }
    },
    [engine, fail, openFile, say, showFiles, showRemoved],
  );

  const forgetRemoved = useCallback(
    async (id: string) => {
      if (!engine) return false;
      try {
        setRemovedFiles(await engine.forgetRemoved(id));
        return true;
      } catch (error) {
        fail(error);
        return false;
      }
    },
    [engine, fail],
  );

  // Follow the engine where it starts and restarts on its own (the desktop
  // app). Its first start after installing can take a while.
  useEffect(() => {
    if (!engine) return;
    if (!engine.life) {
      setLife({ state: 'ready' });
      return;
    }
    setLife(engine.life.current());
    return engine.life.watch(setLife);
  }, [engine]);
  const ready = life.state === 'ready';
  const plugins = usePlugins(engine, ready, { setCatalogue, say, fail });
  const openPlugin = plugins.open;
  const loaded = useRef(false);
  const opener = useRef(openFile);
  opener.current = openFile;
  const failer = useRef(fail);
  failer.current = fail;

  // The catalogue and the files, once the engine is ready: at the first ready,
  // or the next one after a failure, or when the person tries again.
  useEffect(() => {
    if (!engine || !ready || loaded.current) return;
    let live = true;
    void (async () => {
      try {
        const [cat, list] = await Promise.all([engine.catalogue(), showFiles(engine, () => live)]);
        if (!live) return;
        loaded.current = true;
        setCatalogue(cat);
        void showRemoved(engine);
        // The file they were last in opens, or the newest, unless the person, or the system, has already asked for one.
        const last = lastFile();
        const first = list.find((f) => f.id === last) ?? list[0];
        if (first && choice.current === 0) await opener.current(first.id, 0);
      } catch (error) {
        if (live) failer.current(error);
      } finally {
        if (live) setLoading(false);
      }
    })();
    return () => {
      live = false;
    };
  }, [engine, ready, tries, showFiles, showRemoved]);

  // Changes to the Report go to the engine one at a time, in the order they
  // were made, so that each is made to the Report the last one left.
  const reportQueue = useRef<Promise<unknown>>(Promise.resolve());
  const inTurn = useCallback(<T,>(work: () => Promise<T>): Promise<T> => {
    const mine = reportQueue.current.then(work);
    reportQueue.current = mine.catch(() => undefined);
    return mine;
  }, []);

  // Moves can come faster than React draws: each one starts from the order
  // the last move left, the engine hears them one at a time and in turn, and
  // only the answer to the latest one is shown.
  const latestOutput = useRef(output);
  // As the page draws them and not a moment after: a project saved in between would go without its newest charts.
  useLayoutEffect(() => {
    latestOutput.current = output;
  }, [output]);

  // A file can be changed from outside this window: in another window, or by
  // a connected assistant. So when the person comes back to this one it
  // catches up, before a cell or a result they see is no longer the one they
  // would be changing. What they do meanwhile here comes first.
  const seen = useRef(0);
  useEffect(() => {
    seen.current += 1;
  }, [file, output]);
  const catchUp = useCallback(async (after: 'away' | 'stopped' = 'away') => {
    const before = fileNow.current;
    if (!engine || !loaded.current) return;
    const mine = choice.current;
    try {
      const list = await showFiles(engine, () => mine === choice.current);
      if (mine !== choice.current) return;
      if (!before || removing.current.has(before.id)) return;
      if (!list.some((f) => f.id === before.id)) {
        say(t('{file} was removed in another window.', { file: before.name }));
        if (list[0]) await openFile(list[0].id);
        else {
          setFile(null);
          setResults([]);
        }
        return;
      }
      const at = seen.current;
      const [next, items] = await Promise.all([engine.file(before.id), inTurn(() => engine.output(before.id))]);
      if (at !== seen.current || fileNow.current?.id !== before.id) return;
      const changed = asKept(next) !== asKept(fileNow.current);
      if (changed || next.project?.path !== fileNow.current.project?.path) showChanged(next);
      if (changed) {
        say(
          after === 'away'
            ? t('{file} was changed outside this window. This is how it stands now.', { file: next.name })
            : t('The last change to {file} was made before the engine stopped. This is how it stands now.', { file: next.name }),
        );
      }
      if (reportAsKept(items) !== reportAsKept(latestOutput.current)) setResults(items);
    } catch {
      // Whatever they do next says what is wrong, if it still is.
    }
  }, [engine, showFiles, openFile, say, showChanged, inTurn]);
  useEffect(() => {
    const back = () => void catchUp();
    window.addEventListener('focus', back);
    return () => window.removeEventListener('focus', back);
  }, [catchUp]);
  // And when the engine is back after it stopped: what it was asked last may have been done, with nobody left to say so.
  const stopped = useRef(false);
  useEffect(() => {
    if (!ready) stopped.current = loaded.current;
    else if (stopped.current) {
      stopped.current = false;
      void catchUp('stopped');
    }
  }, [ready, catchUp]);

  // Several files dropped at once can each have a question. They are asked one at a time, in turn.
  const [waiting, setWaiting] = useState<TooBig[]>([]);
  const answerTooBig = useCallback(
    (open: boolean) => {
      setWaiting((all) => all.slice(1));
      if (open) waiting[0]?.open();
    },
    [waiting],
  );

  const [tableChoices, setTableChoices] = useState<TableChoice[]>([]);
  const answerTable = useCallback(
    (pick: TablePick | null) => {
      setTableChoices((all) => all.slice(1));
      if (pick) tableChoices[0]?.open(pick);
    },
    [tableChoices],
  );

  // While a dialog adds from another file, a file opened from it is listed beside this one and does not take its place (#390).
  const beside = useRef<((opened: { id: string; name: string }) => void) | null>(null);
  const openBeside = useCallback((then: ((opened: { id: string; name: string }) => void) | null) => void (beside.current = then), []);

  const upload = useCallback(
    async (chosen: File, anyway = false, pick?: TablePick): Promise<string | void> => {
      if (!engine) return;
      if (isPluginFile(chosen.name)) return openPlugin(chosen);
      setOpening(chosen.name);
      const mine = ++choice.current;
      try {
        const next = await engine.upload(chosen, { anyway, ...pick });
        await showFiles(engine);
        if (mine !== choice.current) return;
        if (beside.current) return beside.current(next);
        setFile(next);
        setResults([]);
        setWorkspace('data');
        say(opened(pick ? next.name : chosen.name, next), 'success');
        return next.id;
      } catch (error) {
        const big = tooBig(error);
        const choice = tablesToChoose(error);
        if (big && !anyway) setWaiting((all) => [...all, { name: chosen.name, message: big.message, open: () => void upload(chosen, true, pick) }]);
        else if (choice) setTableChoices((all) => [...all, { name: chosen.name, ...choice, open: (table) => void upload(chosen, anyway, table) }]);
        else fail(error);
      } finally {
        setOpening(null);
      }
    },
    [engine, fail, say, openPlugin, showFiles],
  );

  const openPath = useCallback(
    async (path: string, anyway = false, pick?: TablePick): Promise<string | void> => {
      if (!engine) return;
      if (isPluginFile(path)) return openPlugin({ path });
      setOpening(path.split(/[\\/]/).at(-1) ?? path);
      const mine = ++choice.current;
      try {
        let got = await engine.openPath(path, { anyway, ...pick });
        // A file just removed and opened again is opened afresh, not switched to and then deleted.
        if (got.alreadyOpen && (await finishRemoving(got.id))) got = await engine.openPath(path, { anyway, ...pick });
        const { alreadyOpen, ...next } = got;
        if (inDesktop()) void addRecentFile(path).catch(() => undefined);
        // A project opens with the results saved in it (#330), and the copy already open keeps its own (#189); the file and its Report change together.
        const [, kept] = await Promise.all([showFiles(engine), engine.output(next.id)]);
        if (mine !== choice.current) return;
        if (beside.current) return beside.current(next);
        setFile(next);
        setResults(kept);
        setWorkspace('data');
        if (alreadyOpen) say(t('{name} is already open, so Tally has switched to it.', { name: next.name }), 'success');
        else say(opened(next.name, next), 'success');
        return next.id;
      } catch (error) {
        const name = path.split(/[\\/]/).at(-1) ?? path;
        const big = tooBig(error);
        const choice = tablesToChoose(error);
        if (big && !anyway) setWaiting((all) => [...all, { name, message: big.message, open: () => void openPath(path, true, pick) }]);
        else if (choice) setTableChoices((all) => [...all, { name, ...choice, open: (table) => void openPath(path, anyway, table) }]);
        else fail(error);
      } finally {
        setOpening(null);
      }
    },
    [engine, fail, say, openPlugin, showFiles, finishRemoving],
  );

  const openSeveral = useCallback(
    async (chosen: (File | string)[]) => {
      const ids: string[] = [];
      for (const one of chosen) {
        const id = await (typeof one === 'string' ? openPath(one) : upload(one));
        if (id) ids.push(id);
      }
      if (!engine || ids.length < 2) return;
      // An offer and no more: the files are open whatever becomes of it.
      if (await engine.filesAlike(ids).catch(() => false))
        say(plural(ids.length, 'These files have the same headings, so they can be one file.', 'These {n} files have the same headings, so they can be one file.'), 'neutral', { action: { label: t('Put them together'), run: () => void putTogether(ids) } });
    },
    [engine, openPath, putTogether, say, upload],
  );

  // Whether the open file has unsaved work (#157). The engine compares the
  // file, its steps and its Report with the saved project; it is asked again
  // a moment after the Report changes, without reloading the file itself.
  const [unsaved, setUnsaved] = useState<boolean | null>(null);
  useEffect(() => setUnsaved(file?.unsaved ?? null), [file]);
  useEffect(() => {
    if (!engine || !file?.project) return;
    const id = file.id;
    const t = setTimeout(() => {
      engine.file(id).then(
        (now) => setUnsaved(now.unsaved ?? null),
        () => undefined,
      );
    }, 300);
    return () => clearTimeout(t);
  }, [engine, file, output]);

  /**
   * Saves the open file as a .tally project (#22). Save goes where it was
   * last saved, or asks where the first time; Save As asks every time,
   * unless the shell's own Save As dialog already gave the path.
   */
  const [notSavedYet, setNotSavedYet] = useState<(NotSaved & { answer: (what: 'elsewhere' | 'over' | null) => void }) | null>(null);
  const answerNotSaved = useCallback(
    (answer: 'elsewhere' | 'over' | null) => {
      setNotSavedYet(null);
      notSavedYet?.answer(answer);
    },
    [notSavedYet],
  );
  const keepNow = useCallback(
    async (every: boolean): Promise<string[] | null> => {
      const wrote = new Set<string>();
      if (!engine) return [];
      for (const w of unkept()) {
        const at = w.place;
        const text = w.text.trim();
        if (every ? !files.some((f) => f.id === w.file) : w.file !== file?.id) continue;
        // A note under a result may be emptied, which takes it away. An empty heading or note is not one.
        if (!text && at.on !== 'result') continue;
        try {
          const items = await engine.output(w.file);
          const id = at.on === 'new' ? at.made : at.id;
          const item = items.find((r) => r.id === id);
          if (id !== undefined && !item) continue; // removed from the Report since
          const most = at.on === 'new' ? MOST[at.kind] : item?.kind === 'heading' ? MOST.heading : MOST.note;
          if (text.length > most) {
            say(t('The note being written in the Report is too long to keep: {length} of {most} characters. Shorten it, then try again.', { length: text.length, most }), 'danger');
            return null;
          }
          if (item) {
            const now = await engine.editOutputItem(w.file, item.id, at.on === 'result' ? { note: text } : { text });
            if (shownFile.current === w.file) setResults((list) => list.map((r) => (r.id === now.id ? now : r)));
            markKept(w);
          } else if (at.on === 'new') {
            const after = items.some((r) => r.id === at.after) ? at.after : null;
            const added = await inTurn(() => engine.addToOutput(w.file, after === null ? { kind: at.kind, text } : { kind: at.kind, text, after }));
            const { item: made } = added;
            markKept(w, made.id);
            const top = at.after === null && items.length > 0;
            showOutput(w.file, top ? await inTurn(() => engine.reorderOutput(w.file, [made.id, ...items.map((r) => r.id)])) : added.results);
          }
          wrote.add(w.file);
        } catch (error) {
          fail(error);
          return null;
        }
      }
      return [...wrote];
    },
    [engine, file, files, fail, say, inTurn, showOutput],
  );
  // One at a time: two saves at once would each add a new note.
  const keeping = useRef<Promise<unknown>>(Promise.resolve());
  const keepWriting = useCallback(
    (every = false) => {
      const mine = keeping.current.then(() => keepNow(every));
      keeping.current = mine;
      return mine;
    },
    [keepNow],
  );

  const saveProject = useCallback(
    async (how: { as?: boolean; path?: string; over?: boolean } = {}): Promise<boolean> => {
      if (!engine || !file) {
        say(t('Open a file first, then save it as a project.'));
        return false;
      }
      if (!(await keepWriting())) return false;
      let path = how.path ?? (how.as ? undefined : file.project?.path);
      // A place just chosen in a dialog, which asks before it replaces anything itself.
      let chosen = how.path !== undefined;
      if (!path) {
        const picked = await pickSavePath(`${file.name}.tally`, { name: t('Tally project'), extensions: ['tally'] }).catch((e: unknown) => {
          fail(e);
          return null;
        });
        if (picked === undefined) {
          say(t('Saving a project needs the desktop app, which can choose where it goes.'));
          return false;
        }
        if (!picked) return false;
        path = picked;
        chosen = true;
      }
      try {
        // The first save records the theme the report has had so far, so it opens in it elsewhere (#98).
        const theme = file.project || file.report ? undefined : chosenTheme();
        if (theme) await engine.setReportTheme(file.id, await engineTheme(theme));
        const look = exportLook(themesFor(file, { themes: [], chosen: chosenTheme() }).chosen);
        const next = await engine.saveProject(file.id, chosen ? path : undefined, chosen || how.over, chartDrawings(latestOutput.current.filter(isResult), look));
        path = next.project?.path ?? path;
        showChanged(next);
        await showFiles(engine);
        if (inDesktop()) void addRecentFile(path).catch(() => undefined);
        say(t('Saved {name}.', { name: path.split(/[\\/]/).at(-1) ?? path }), 'success');
        return true;
      } catch (error) {
        const stuck = inDesktop() ? notSaved(error) : null;
        if (!stuck) {
          fail(error);
          return false;
        }
        const answer = await new Promise<'elsewhere' | 'over' | null>((resolve) => setNotSavedYet({ ...stuck, answer: resolve }));
        if (answer === null) return false;
        return again.current(answer === 'elsewhere' ? { as: true } : { over: true });
      }
    },
    [engine, file, fail, say, showFiles, showChanged, keepWriting],
  );
  const again = useRef(saveProject);
  again.current = saveProject;

  const setReportTheme = useCallback(
    async (theme: ReportTheme | undefined) => {
      if (!engine || !file) return;
      try {
        showChanged(await engine.setReportTheme(file.id, theme ? await engineTheme(theme) : null));
      } catch (error) {
        fail(error);
      }
    },
    [engine, file, fail, showChanged],
  );

  const openSample = useCallback(async () => {
    try {
      const got = await fetch(sampleUrl);
      if (!got.ok) throw new Error(t('The sample survey could not be read ({status}).', { status: String(got.status) }));
      await upload(new File([await got.blob()], 'Sample survey.sav'));
    } catch (error) {
      say(error instanceof Error ? error.message : String(error), 'danger');
    }
  }, [upload, say]);

  const [finding, setFinding] = useState(false);

  const [wantedChange, setWantedChange] = useState<string | null>(null);
  const [justStarted, setJustStarted] = useState<string | null>(null);

  const startEmpty = useCallback(async () => {
    if (!engine) return;
    const mine = ++choice.current;
    try {
      const next = await engine.startEmpty();
      await showFiles(engine);
      if (mine !== choice.current) return;
      setFile(next);
      setResults([]);
      setWorkspace('data');
      setJustStarted(next.id);
      say(t('Type your answers in, or paste them. Double-click a heading to name its variable.'));
    } catch (error) {
      fail(error);
    }
  }, [engine, fail, say, showFiles]);

  const pasteTable = useCallback(
    async (text: string) => {
      if (!engine) return;
      const mine = ++choice.current;
      try {
        const next = await engine.paste(text);
        await showFiles(engine);
        if (mine !== choice.current) return;
        setFile(next);
        setResults([]);
        setWorkspace('data');
        say(withNotes(t('Made {name} from the clipboard: {cases} and {variables}.', { name: next.name, cases: plural(next.rows, '{n} case', '{n} cases'), variables: plural(next.variables.length, '{n} variable', '{n} variables') }), next), 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, say, showFiles],
  );

  const cancelled = useRef(false);
  const [inTheRoom, setInTheRoom] = useState(false);
  const cancelRun = useMemo(() => {
    const cancel = engine?.cancel;
    if (!cancel && !inTheRoom) return null;
    return () => {
      cancelled.current = true;
      // A plugin runs outside the engine, so stopping one leaves the engine going.
      if (!engine?.stopPlugin?.()) cancel?.().catch(fail);
    };
  }, [engine, inTheRoom, fail]);

  const run = useCallback(
    async (request: RunRequest): Promise<Result | null> => {
      if (!engine || !file) return null;
      cancelled.current = false;
      setInTheRoom(isPlugin(request.procedure));
      try {
        const { result, file: changed } = await engine.run(file.id, request);
        if (changed) {
          showChanged(changed);
          await showFiles(engine);
        }
        const items = await engine.output(file.id);
        if (shownFile.current !== file.id) {
          // The person has gone to another file. The result is where it belongs: say so, and leave them where they are.
          // A file they have removed since is not one to open: it goes for good when its Undo does.
          if (removing.current.has(file.id)) return result;
          const show = () => {
            if (removing.current.has(file.id)) say(t('{file} has been removed.', { file: file.name }));
            else void openFile(file.id).then(() => (setFocusResult(result.id), setWorkspace('report')));
          };
          say(t('{analysis} has finished. It is in the Report of {file}.', { analysis: tr(result.title), file: file.name }), 'success', { action: { label: t('Show it'), run: show } });
          return result;
        }
        if (changed) say(t('The new variables are at the end of the file.'), 'success');
        setResults(items);
        setFocusResult(result.id);
        setWorkspace('report');
        return result;
      } catch (error) {
        if (cancelled.current) say(t('Stopped the analysis. Your files are as they were.'));
        else {
          // One of the variables chosen is why there is no answer: the same again without it is a press away.
          const spare = spareIn(error, request.slots);
          if (spare) say((error as Error).message, 'danger', { action: { label: t('Take it out and run again'), run: () => void run({ ...request, slots: spare }) } });
          else fail(error);
        }
        return null;
      } finally {
        setInTheRoom(false);
      }
    },
    [engine, file, fail, say, showFiles, openFile, showChanged],
  );

  // What has been taken out of each Report, the newest last: Ctrl+Z puts it back there after its message has gone too.
  // So it does with results as they were before they were last run again, which the engine keeps too.
  const takenOut = useRef<{ file: string; id: string; title: string | null; ranAgain?: () => Promise<unknown> }[]>([]);
  const putBack = useCallback(
    async (of: string, id: string) => {
      const one = takenOut.current.find((r) => r.file === of && r.id === id);
      takenOut.current = takenOut.current.filter((r) => r !== one);
      try {
        showOutput(of, await inTurn(() => engine!.restoreResult(of, id)));
        return one;
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, inTurn, showOutput],
  );

  const deleteResult = useCallback(
    async (id: string) => {
      if (!engine || !file) return;
      const removed = output.find((r) => r.id === id);
      if (!removed) return;
      const fileId = file.id;
      setResults((list) => list.filter((r) => r.id !== id));
      const words = isResult(removed) ? t('Removed “{title}”.', { title: removed.title }) : removed.kind === 'heading' ? t('Removed the heading “{title}”.', { title: removed.text }) : t('Removed the note.');
      // It leaves the engine at once too, so a download, a saved project or
      // a move made next goes without it. The engine keeps it for Undo.
      const gone = inTurn(() => engine.deleteResult(fileId, id));
      const toast = say(words, 'neutral', {
        action: { label: t('Undo'), run: () => void putBack(fileId, id) },
      });
      takenOut.current.push({ file: fileId, id, title: isResult(removed) ? removed.title : removed.kind === 'heading' ? removed.text : null });
      try {
        await gone;
        // The answer to something asked before it may have come back since with this still in it.
        if (shownFile.current === fileId) setResults((list) => list.filter((r) => r.id !== id));
      } catch (error) {
        takenOut.current = takenOut.current.filter((r) => r.id !== id);
        dismiss(toast);
        fail(error);
        await engine.output(fileId).then(
          (items) => showOutput(fileId, items),
          () => undefined,
        );
      }
    },
    [engine, file, output, fail, say, dismiss, inTurn, showOutput, putBack],
  );

  const addToReport = useCallback(
    async (kind: OwnItem['kind'], text: string, after?: string) => {
      if (!engine || !file) return null;
      try {
        const { item, results: next } = await inTurn(() => engine.addToOutput(file.id, after ? { kind, text, after } : { kind, text }));
        showOutput(file.id, next);
        return item;
      } catch (error) {
        fail(error);
        return null;
      }
    },
    [engine, file, fail, inTurn, showOutput],
  );

  const editReportItem = useCallback(
    async (id: string, change: { text: string } | { note: string } | { chart: number; edits: ChartEdits | null } | { left_out: boolean }) => {
      if (!engine || !file) return false;
      try {
        const item = await engine.editOutputItem(file.id, id, change);
        setResults((list) => list.map((r) => (r.id === id ? item : r)));
        return true;
      } catch (error) {
        fail(error);
        return false;
      }
    },
    [engine, file, fail],
  );

  const moves = useRef(0);
  // Moves can come faster than the engine answers: each starts from the order
  // the last one left, and only the answer to the latest is shown.
  const sendOrder = useCallback(
    async (now: OutputItem[], next: OutputItem[]) => {
      if (!engine || !file) return;
      latestOutput.current = next;
      setResults(next); // at once; the engine's answer settles it
      const mine = ++moves.current;
      try {
        const answer = await inTurn(() => engine.reorderOutput(file.id, next.map((r) => r.id)));
        if (mine === moves.current) showOutput(file.id, answer);
      } catch (error) {
        fail(error);
        if (mine === moves.current) showOutput(file.id, await engine.output(file.id).catch(() => now));
      }
    },
    [engine, file, fail, inTurn, showOutput],
  );

  const moveReportItem = useCallback(
    async (id: string, to: number | 'up' | 'down') => {
      const now = latestOutput.current;
      const from = now.findIndex((r) => r.id === id);
      const place = to === 'up' ? from - 1 : to === 'down' ? from + 1 : to;
      if (from < 0 || place < 0 || place >= now.length || place === from) return;
      const next = [...now];
      next.splice(place, 0, ...next.splice(from, 1));
      await sendOrder(now, next);
    },
    [sendOrder],
  );

  const moveReportSection = useCallback(
    async (id: string, to: 'up' | 'down') => {
      const now = latestOutput.current;
      const next = movedSection(now, id, to);
      if (next) await sendOrder(now, next);
    },
    [sendOrder],
  );

  const replayReport = useCallback(
    async (from: string) => {
      if (!engine || !file) return;
      const source = files.find((f) => f.id === from)?.name ?? t('that file');
      try {
        const { results: added, skipped, say: done, file: changed } = await engine.replayOutput(file.id, from);
        if (changed) {
          ++lastChange.current; // an older message's Undo would take this back
          showChanged(changed);
          if (done) say(done, 'success', { change: file.id });
        }
        showOutput(file.id, await engine.output(file.id));
        const ran = added.filter(isResult).length;
        if (ran === 0 && skipped.length === 0) {
          say(t('{file} has nothing in its Report to run again.', { file: source }));
          return;
        }
        if (ran === 0) {
          say(`${t("None of {source}'s analyses could run on {file}.", { source, file: file.name })} ${skipped[0]!.title}: ${skipped[0]!.reason}`, 'danger');
          return;
        }
        if (shownFile.current === file.id) {
          if (added[0]) setFocusResult(added[0].id);
          setWorkspace('report');
        }
        const runs = plural(ran, 'Ran {n} analysis from {source} on {file}.', 'Ran {n} analyses from {source} on {file}.', { source, file: file.name });
        if (skipped.length === 0) say(runs, 'success');
        else say(`${runs} ${t('Left out {list}.', { list: skipped.map((k) => `${k.title} (${k.reason.replace(/\.$/, '')})`).join('; ') })}`, 'neutral');
      } catch (error) {
        fail(error);
      }
    },
    [engine, file, files, fail, say, showChanged, showOutput],
  );

  const [changedSince, setChangedSince] = useState<{ of: string; by: Record<string, string> } | null>(null);
  const ranLast = results.map((r) => `${r.id} ${r.again ?? ''}`).join();
  useEffect(() => {
    if (!engine || !file || workspace !== 'report' || !ranLast) return;
    let current = true;
    engine.changedSince(file.id).then(
      (by) => current && setChangedSince({ of: file.id, by }),
      () => undefined, // the results are as good as they were: only the word on them is missing
    );
    return () => {
      current = false;
    };
  }, [engine, file, workspace, ranLast]);
  const outOfDate = useMemo(() => (changedSince && changedSince.of === file?.id ? changedSince.by : {}), [changedSince, file?.id]);

  const runAgain = useCallback(
    async (ids: string[], step?: number) => {
      if (!engine || !file) return;
      const of = file.id;
      const settled = (items: OutputItem[]) => {
        showOutput(of, items);
        return engine.changedSince(of).then((by) => setChangedSince({ of, by }), () => undefined);
      };
      try {
        const { results: items, skipped, ran = 0, file: changed } = await engine.runAgain(of, ids, ...(step === undefined ? [] : [step]));
        if (changed) {
          showChanged(changed);
          await showFiles(engine);
        }
        await settled(items);
        const not = skipped.length > 0 ? t('Not run, and left as it was: {list}.', { list: skipped.map((k) => `${k.title} (${k.reason.replace(/\.$/, '')})`).join('; ') }) : '';
        if (ran === 0) return void say(not || t('Those results have already gone.'), 'danger');
        const others = () => takenOut.current.filter((r) => r.file !== of || !r.ranAgain);
        const ranAgain = () => {
          takenOut.current = others();
          return engine.runAgain(of, 'undo').then((back) => settled(back.results).then(() => true), fail);
        };
        takenOut.current = [...others(), { file: of, id: '', title: null, ranAgain }];
        say([changed ? t('The new variables are at the end of the file.') : plural(ran, 'Ran {n} analysis again.', 'Ran {n} analyses again.'), not].filter(Boolean).join(' '), not ? 'neutral' : 'success', {
          action: { label: t('Undo'), run: () => void ranAgain() },
        });
      } catch (error) {
        fail(error);
      }
    },
    [engine, file, fail, say, showOutput, showChanged, showFiles],
  );

  // The changes made to each file. An engine that keeps its own history (#14)
  // sends it as file.steps; until then the steps of this session are kept here.
  const [kept, setKept] = useState<Record<string, Step[]>>({});
  const steps = useMemo<Step[]>(() => (file ? (file.steps ?? kept[file.id] ?? []) : []), [file, kept]);
  const lastChange = useRef(0);

  /** Does again what was undone last in a file, which another may have taken the place of since the message that offers it. */
  const redoIn = useCallback(
    async (id: string, times?: number) => {
      if (!engine) return;
      try {
        lastChange.current += 1;
        const { file: next, say: words } = await engine.redo(id, times);
        showChanged(next);
        setShown(shown.current.filter((shownToast) => shownToast.change !== id));
        say(words, 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail, say, showChanged, setShown],
  );
  const redoChange = useCallback(
    async (times?: number) => {
      if (!file) return;
      if (file.redo) await redoIn(file.id, times);
      else say(t('There is nothing to redo.'));
    },
    [file, redoIn, say],
  );

  /** Goes back to just before a step: the newest by default. many: how many changes that takes back, where it is known. */
  const undoChange = useCallback(
    async (to?: string, many?: number) => {
      if (!engine || !file) return;
      const id = file.id;
      try {
        lastChange.current += 1;
        const { file: back, say: words } = await engine.undo(id, to);
        setKept((all) => {
          const list = all[id] ?? [];
          const at = to ? list.findIndex((st) => st.id === to) : list.length - 1;
          return { ...all, [id]: at < 0 ? list : list.slice(0, at) };
        });
        markUndone(id);
        showChanged(back);
        setShown(shown.current.filter((shownToast) => shownToast.change !== id));
        // One Undo too many, or the wrong step: the way back is beside the words.
        const gone = many ?? (file.steps?.length ?? 0) - (back.steps?.length ?? 0);
        const change = lastChange.current;
        say(words, 'success', back.redo ? { change: id, action: { label: t('Redo'), run: () => void redoIn(id, change === lastChange.current ? Math.max(1, gone) : 1) } } : undefined);
      } catch (error) {
        fail(error);
      }
    },
    [engine, file, fail, say, showChanged, setShown, redoIn],
  );

  /** What Ctrl+Z and Edit, Undo take back outside a text box (#396): what a message still offers to bring back, or else the last change to the data. */
  const undoLast = useCallback(() => {
    // A message about a change to another file says nothing of this one.
    const offers = shown.current.findLast((toast) => toast.action?.label === t('Undo') && (!toast.change || toast.change === file?.id));
    const gone = workspace === 'report' && file ? takenOut.current.findLast((r) => r.file === file.id) : undefined;
    if (offers && !offers.change) act(offers.id);
    else if (gone?.ranAgain && !offers) void gone.ranAgain().then((back) => back && say(t('Put back the results from before they were run again.'), 'success'));
    else if (gone && !offers && file) {
      void putBack(file.id, gone.id).then((back) => back && say(back.title === null ? t('Put back the note.') : t('Put back “{title}”.', { title: back.title }), 'success'));
    }
    else if (!file || steps.length === 0) say(t('There is nothing to undo.'));
    // Out of sight of the data, a change made a while ago may not be what the person means: ask.
    else if (!offers && workspace !== 'data') {
      const change = lastChange.current;
      setShown(shown.current.filter((toast) => toast.change !== file.id));      // asked already
      say(t('The last change was to the data. {change}', { change: steps[steps.length - 1]!.say }), 'neutral', {
        change: file.id,
        action: { label: t('Undo it'), run: () => (change === lastChange.current ? void undoChange() : say(t('Only the last change can be undone from here. Earlier ones are under Steps.'))) },
      });
    } else void undoChange();
  }, [act, file, putBack, say, setShown, steps, undoChange, workspace]);

  // Once a session at most: the engine did a step on a very large file the
  // slow way, and the DuckDB add-on would take less memory (#137). Quiet,
  // never in the way (principle 8), and only where it can be installed.
  const offered = useRef(false);
  const offerDuckdb = useCallback(() => {
    if (offered.current || !inDesktop()) return;
    offered.current = true;
    setTimeout(
      () =>
        say(t('That step worked on a very large file. The free DuckDB add-on would do steps like it with less memory.'), 'neutral', {
          action: { label: t('Get DuckDB'), run: () => window.dispatchEvent(new CustomEvent('tally:preferences', { detail: 'pref-addons' })) },
        }),
      600,
    );
  }, [say]);

  const transform = useCallback(
    async (body: Record<string, unknown>, { quiet = false, guide: goOn }: { quiet?: boolean; guide?: (now: Guide) => Guide } = {}) => {
      if (!engine || !file) return false;
      try {
        const { file: next, say: words, new_file: made, suggest } = await engine.transform(file.id, body);
        if (suggest === 'duckdb') offerDuckdb();
        const from = file.id;
        const carryOn = (of: string) => goOn && setGuided((at) => (at.of === from ? { ...goOn(at), of } : at));
        if (made) {
          // Aggregate and restructure leave this file as it was and make another; it opens.
          await showFiles(engine);
          await openFile(made.id);
          carryOn(made.id);
          say(`${words} ${t('It is open as {name}.', { name: made.name })}`, 'success');
          return true;
        }
        const change = ++lastChange.current;
        const id = file.id;
        // What would not do has been put right, or left: the message about it goes.
        setShown(shown.current.filter((toast) => toast.refused !== id));
        setKept((all) => ({ ...all, [id]: [...(all[id] ?? []), { id: `session-${change}`, op: String(body['op'] ?? ''), say: words, at: new Date().toISOString() }] }));
        showChanged(next);
        carryOn(id);
        // A message about the change before this one would offer to take back this one.
        if (quiet) setShown(shown.current.filter((toast) => toast.change !== id));
        else say(words, 'success', {
          change: id,
          action: {
            label: t('Undo'),
            run: () => {
              // An older toast's Undo would take back a later change too.
              if (change !== lastChange.current) {
                say(t('Only the last change can be undone from here. Earlier ones are under Steps.'), 'neutral');
                return;
              }
              void undoChange();
            },
          },
        });
        return true;
      } catch (error) {
        say(error instanceof Error ? error.message : String(error), 'danger', { refused: file.id });
        return false;
      }
    },
    [offerDuckdb, engine, file, say, undoChange, openFile, showFiles, showChanged, setShown],
  );

  const mendAll = useCallback(
    async (findings: string[]) => {
      if (!engine || !file) return;
      const id = file.id;
      let latest: DataFile | null = null;
      let first: string | undefined;
      let made = 0;
      try {
        for (const each of findings) {
          // Asked again each time: what one mends may be part of what the next would.
          const fix = (await engine.check(id)).findings.find((f) => f.id === each)?.fix;
          if (!fix) continue;
          const { file: next, say: words } = await engine.transform(id, { op: fix.op, ...fix.args });
          latest = next;
          first ??= next.steps?.at(-1)?.id;
          made += 1;
          const change = ++lastChange.current;
          setKept((all) => ({ ...all, [id]: [...(all[id] ?? []), { id: `session-${change}`, op: fix.op, say: words, at: new Date().toISOString() }] }));
        }
      } catch (error) {
        fail(error);
      }
      if (!latest) return;
      showChanged(latest);
      const change = lastChange.current;
      say(plural(made, '{n} fix made. It is under Steps.', '{n} fixes made. Each is under Steps.'), 'success', {
        change: id,
        action: {
          label: t('Undo'),
          run: () => (change === lastChange.current ? void undoChange(first, made) : say(t('Only the last change can be undone from here. Earlier ones are under Steps.'))),
        },
      });
    },
    [engine, file, fail, say, showChanged, undoChange],
  );

  const [mode, setModeState] = useState<Mode | null>(readMode);
  const setMode = useCallback((next: Mode) => {
    setModeState(next);
    try {
      localStorage.setItem(MODE_KEY, next);
    } catch {
      // Private windows may refuse storage; the mode still holds for now.
    }
  }, []);
  const [draft, setDraft] = useState<Draft | null>(null);
  // Not state: a set-up changes with every pick, and nothing has to redraw for it.
  const setups = useRef(new Map<string, Omit<Draft, 'procedure'>>());
  const fileId = file?.id ?? '';
  const keptSetup = useCallback((procedure: string) => setups.current.get(`${fileId}/${procedure}`), [fileId]);
  const keepSetup = useCallback(
    (procedure: string, setup: Omit<Draft, 'procedure'> | null) => {
      if (setup) setups.current.set(`${fileId}/${procedure}`, setup);
      else setups.current.delete(`${fileId}/${procedure}`);
    },
    [fileId],
  );
  const chooseProcedure = useCallback(
    (id: string | null, filled?: Omit<Draft, 'procedure'>) => {
      setProcedureId(id);
      setDraft(id && filled ? { procedure: id, ...filled } : null);
      if (id && filled) keepSetup(id, structuredClone(filled));
      if (id) setWorkspace('analyse');
    },
    [keepSetup],
  );

  const [guided, setGuided] = useState<Guide & { of: string | undefined }>({ step: 'goal', goal: null, slots: {}, of: undefined });
  const setGuide = useCallback((next: Guide) => setGuided({ ...next, of: fileId }), [fileId]);
  // A variable may be renamed or deleted with the guide part way through. In another file the guide starts again: a
  // variable there with the same name was not chosen (#390).
  const guide = useMemo<Guide>(() => {
    if (guided.of !== fileId) return { step: 'goal', goal: null, slots: {} };
    const there = new Set(file?.variables.map((v) => v.name));
    return { ...guided, slots: Object.fromEntries(Object.entries(guided.slots).map(([role, names]) => [role, names.filter((n) => there.has(n))])) };
  }, [guided, fileId, file?.variables]);

  const value = useMemo<Store>(
    () => ({ engine, catalogue, files, file, output, results, workspace, setWorkspace, procedureId, chooseProcedure, draft, keptSetup, keepSetup, mode, setMode, guide, setGuide, focusResult, openFile, upload, openPath, openSeveral, pasteTable, openSample, startEmpty, wantedChange, setWantedChange, justStarted, setJustStarted, finding, setFinding, renameFile, duplicateFile, removeFile, removedFiles, bringBack, forgetRemoved, tooBig: waiting[0] ?? null, answerTooBig, notSaved: notSavedYet, answerNotSaved, tableChoice: tableChoices[0] ?? null, answerTable, plugins, run, cancelRun, deleteResult, addToReport, editReportItem, moveReportItem, moveReportSection, replayReport, outOfDate, runAgain, transform, mendAll, steps, undoChange, redoChange, undoLast, openBeside, toasts, say, act, dismiss, loading, engineState: life.state, engineMessage: life.message ?? null, opening, retryLoad, keepWriting, saveProject, setReportTheme, unsaved }),
    [engine, catalogue, files, file, output, results, workspace, procedureId, chooseProcedure, draft, keptSetup, keepSetup, mode, setMode, guide, setGuide, focusResult, openFile, upload, openPath, openSeveral, pasteTable, openSample, startEmpty, wantedChange, justStarted, finding, renameFile, duplicateFile, removeFile, removedFiles, bringBack, forgetRemoved, waiting, answerTooBig, notSavedYet, answerNotSaved, tableChoices, answerTable, plugins, run, cancelRun, deleteResult, addToReport, editReportItem, moveReportItem, moveReportSection, replayReport, outOfDate, runAgain, transform, mendAll, steps, undoChange, redoChange, undoLast, openBeside, toasts, say, act, dismiss, loading, life, opening, retryLoad, keepWriting, saveProject, setReportTheme, unsaved],
  );
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}
