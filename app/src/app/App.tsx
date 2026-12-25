// SPDX-License-Identifier: AGPL-3.0-or-later

import { useCallback, useEffect, useRef, useState } from 'react';

import { TableChoiceDialog } from '../shell/TableChoiceDialog.tsx';
import { PluginDialog } from '../plugins/PluginDialog.tsx';
import { NotSavedDialog } from '../shell/NotSavedDialog.tsx';
import { RemovedFiles } from '../shell/RemovedFiles.tsx';
import { TooBigDialog } from '../shell/TooBigDialog.tsx';
import { FirstOpen, PreferencesDialog } from '../shell/Preferences.tsx';
import { ownWindow } from '../shell/ownWindow.ts';
import { isMac, isWindows } from '../ui/icons.tsx';
import { ShortcutsDialog } from '../ui/ShortcutsDialog.tsx';

import { AnalyseWorkspace } from '../analyse/AnalyseWorkspace.tsx';
import { DataWorkspace } from '../data/DataWorkspace.tsx';
import { useUnsavedSortings } from '../data/sortDrafts.ts';
import { useUnkept } from '../report/writing.ts';
import { ReportWorkspace } from '../report/ReportWorkspace.tsx';
import { CommandPalette } from '../shell/CommandPalette.tsx';
import { DropAndPaste } from '../shell/DropAndPaste.tsx';
import { MAIN_ID, Shell } from '../shell/Shell.tsx';
import { Toasts } from '../shell/Toasts.tsx';
import { chooseMenuItem, closeWindow, inDesktop, listenToShell, pickDataFile, setWindowUnsaved, takePendingOpens } from '../shell/desktop.ts';
import { menuItemFor, shortcutGroups } from '../shell/shortcuts.ts';
import { StoreProvider, useStore } from './store.tsx';
import type { Workspace } from './store.tsx';
import type { Engine } from '../engine/index.ts';
import { openFind } from '../data/find.ts';
import { learnt } from './hints.ts';
import { EngineWait } from '../shell/EngineWait.tsx';
import { CloseAsk, NoteLostAsk } from '../shell/CloseAsk.tsx';

const byKey: Record<string, Workspace> = { '1': 'data', '2': 'analyse', '3': 'report' };

/**
 * After a workspace is switched by key or menu, the control that had focus
 * may have gone with the old workspace. Unless the new one has put focus
 * somewhere itself, put it on the workspace, so the next Tab starts there.
 */
function focusWorkspace() {
  requestAnimationFrame(() => {
    const at = document.activeElement;
    if (at && at !== document.body && at.isConnected) return;
    document.getElementById(MAIN_ID)?.focus();
  });
}

function Window() {
  const { workspace, setWorkspace, loading, engineState, openPath, say, saveProject, keepWriting, undoLast, redoChange, startEmpty, setFinding, file, unsaved, files } = useStore();
  const sortings = useUnsavedSortings().some((s) => files.some((f) => f.id === s.file));
  // Set while the shell holds a close or quit for the person's answer (#157).
  const [closing, setClosing] = useState<boolean | null>(null);
  // Set instead when a note half written could not be kept first: only the person can say that it may go.
  const [losing, setLosing] = useState<boolean | null>(null);
  const writing = useUnkept();
  // A note being written is kept first (#392). Then there is something to ask only about a project, or answers being sorted.
  const askToClose = async (quitting: boolean, letGo = false) => {
    const wrote = letGo ? [] : await keepWriting(true);
    if (!wrote) return setLosing(quitting);
    if (unsaved || sortings || (file?.project && wrote.includes(file.id))) setClosing(quitting);
    else await closeWindow(quitting).catch((e: unknown) => say(e instanceof Error ? e.message : String(e), 'danger'));
  };
  const askRef = useRef(askToClose);
  askRef.current = askToClose;
  // The shell's listeners are set once; they reach the newest save through this.
  const saveRef = useRef(saveProject);
  saveRef.current = saveProject;
  /** Undo, from its key or the Edit menu (#396). Behind a dialog nothing is changed unseen. */
  const emptyRef = useRef(() => {});
  emptyRef.current = () => void startEmpty();
  const undoRef = useRef(() => {});
  undoRef.current = () => {
    const at = document.activeElement;
    if (at instanceof HTMLElement && typing(at)) undoTyping(at);
    else if (!behindADialog()) undoLast();
  };
  const redoRef = useRef(() => {});
  redoRef.current = () => {
    const at = document.activeElement;
    if (at instanceof HTMLElement && typing(at)) document.execCommand('redo');
    else if (!behindADialog()) void redoChange();
  };
  const [palette, setPalette] = useState(false);
  const [shortcuts, setShortcuts] = useState(false);
  const [removed, setRemoved] = useState(false);
  const closeRemoved = useCallback(() => {
    setRemoved(false);
    // The button that opened it goes with the last file, so the keyboard goes to the workspace.
    setTimeout(() => {
      if (document.activeElement === document.body) document.getElementById(MAIN_ID)?.focus();
    });
  }, []);
  const [preferences, setPreferences] = useState(false);
  const [preferencesAt, setPreferencesAt] = useState<string | null>(null);
  const desktop = inDesktop();

  // In the desktop app the shell's native dialog gives a path the engine reads
  // itself; in a browser the page's own file input sends the file's bytes.
  const openFile = useCallback(() => {
    if (!desktop) {
      document.querySelector<HTMLInputElement>('input[type="file"]')?.click();
      return;
    }
    pickDataFile().then(
      (path) => {
        if (path) void openPath(path);
      },
      (e: unknown) => say(e instanceof Error ? e.message : String(e), 'danger'),
    );
  }, [desktop, openPath, say]);

  useEffect(() => {
    if (!desktop) return;
    let stop: (() => void) | undefined;
    let live = true;
    // Files the system asked to open (a double-clicked file, a second launch) wait in the shell.
    const openPending = () => void takePendingOpens().then((paths) => paths.forEach((p) => void openPath(p)));
    openPending();
    void listenToShell({
      open: (path) => void openPath(path),
      pending: openPending,
      saveAs: (path) => void saveRef.current({ path }),
      closeRequested: (quitting) => void askRef.current(quitting),
      menu: (action) => {
        // Nothing opens over a dialog, or takes the page from under one half filled in.
        if (behindADialog() && !['save', 'undo', 'redo'].includes(action)) return;
        if (action === 'find') setPalette(true);
        else if (action === 'shortcuts') setShortcuts(true);
        else if (action === 'preferences') setPreferences(true);
        else if (action === 'save') void saveRef.current();
        else if (action === 'undo') undoRef.current();
        else if (action === 'redo') redoRef.current();
        else if (action === 'new-file') emptyRef.current();
        else if (action === 'find-data') {
          openFind(() => {
            setWorkspace('data');
            setFinding(true);
          });
        }
        else {
          setWorkspace(action.replace('workspace-', '') as Workspace);
          focusWorkspace();
        }
      },
    }).then((s) => {
      if (live) stop = s;
      else s();
    });
    return () => {
      live = false;
      stop?.();
    };
  }, [desktop, openPath, setWorkspace, say]);

  useEffect(() => (desktop ? ownWindow() : undefined), [desktop]);

  // The dialog that adds from another file has a button to open one (#390).
  useEffect(() => {
    window.addEventListener('tally:open', openFile);
    return () => window.removeEventListener('tally:open', openFile);
  }, [openFile]);

  // The DuckDB offer's button opens Preferences at the add-ons (#137), and a plugin that cannot run at the plugins (#417).
  useEffect(() => {
    const open = (event: Event) => {
      setPreferencesAt(((event as CustomEvent).detail as string | null) ?? null);
      setPreferences(true);
    };
    window.addEventListener('tally:preferences', open);
    return () => window.removeEventListener('tally:preferences', open);
  }, []);

  // The shell holds closing and quitting while this window has unsaved work (#157).
  useEffect(() => {
    if (!desktop) return;
    void setWindowUnsaved(unsaved === true || sortings || writing).catch(() => undefined);
  }, [desktop, unsaved, sortings, writing]);

  // On Windows the menu never sees a key typed in the page, so the page passes its shortcuts on (#324).
  useEffect(() => {
    if (!desktop || !isWindows()) return;
    const onKey = (e: KeyboardEvent) => {
      const item = menuItemFor(e);
      if (!item || ((item === 'undo' || item === 'redo') && typing(e.target))) return; // the text box undoes its own typing
      e.preventDefault();
      e.stopPropagation();
      if (!e.repeat) void chooseMenuItem(item).catch((error: unknown) => say(error instanceof Error ? error.message : String(error), 'danger'));
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [desktop, say]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // ? opens the shortcuts, as the side column shows, except where it is typed (#279).
      if (e.key === '?' && !e.metaKey && !e.ctrlKey && !e.altKey && !typing(e.target)) {
        e.preventDefault();
        if (behindADialog()) return;
        setShortcuts(true);
        return;
      }
      if (!(e.metaKey || e.ctrlKey) || e.altKey) return;
      const key = e.key.toLowerCase();
      if (key === 'k' && (palette || !behindADialog())) {
        e.preventDefault();
        learnt('find');
        setPalette((open) => !open);
      } else if (behindADialog() && (key === 'k' || key === ',' || key === '/' || (key === 'o' && !desktop) || byKey[key])) {
        // The key does nothing, rather than what the browser has it for.
        e.preventDefault();
      } else if (key === 'f' && !e.shiftKey && workspace === 'data' && file && !behindADialog()) {
        e.preventDefault();
        openFind(() => setFinding(true));
      } else if (!desktop && key === 'o') {
        // The shell's menus own Ctrl+O, Ctrl+W, Ctrl+Shift+N, Ctrl+, and Ctrl+/ in the desktop app.
        e.preventDefault();
        learnt('open');
        openFile();
      } else if (!desktop && key === ',') {
        // The shell's menu owns Ctrl+, in the desktop app and sends 'preferences'.
        e.preventDefault();
        setPreferences(true);
      } else if (!desktop && key === 's') {
        // The shell's File menu owns Ctrl+S and Ctrl+Shift+S in the desktop app.
        e.preventDefault();
        void saveRef.current({ as: e.shiftKey });
      } else if (key === 'z' && !e.shiftKey && !typing(e.target)) {
        // Where the shell's Edit menu has taken the key it does not come here.
        e.preventDefault();
        undoRef.current();
      } else if (((key === 'z' && e.shiftKey) || (key === 'y' && !isMac)) && !typing(e.target)) {
        e.preventDefault();
        redoRef.current();
      } else if (!desktop && key === '/') {
        e.preventDefault();
        setShortcuts(true);
      } else if (byKey[key]) {
        e.preventDefault();
        learnt(byKey[key]);
        setWorkspace(byKey[key]);
        focusWorkspace();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [setWorkspace, setFinding, openFile, desktop, workspace, file, palette]);

  return (
    <>
      <Shell onPalette={() => setPalette(true)} onOpenFile={openFile} onRemoved={() => setRemoved(true)} onShortcuts={() => setShortcuts(true)} onPreferences={() => setPreferences(true)}>
        {(loading || engineState === 'failed') && <EngineWait />}
        {!loading && (
          // Out of sight and not gone when the engine will not start: a note half written is still there after "Try again".
          <div className={engineState === 'failed' ? 'hidden' : 'contents'}>
            {workspace === 'data' ? <DataWorkspace onOpenFile={openFile} /> : workspace === 'analyse' ? <AnalyseWorkspace /> : <ReportWorkspace key={file?.id} />}
          </div>
        )}
      </Shell>
      <CommandPalette open={palette} onOpenChange={setPalette} onOpenFile={openFile} onRemoved={() => setRemoved(true)} onShortcuts={() => setShortcuts(true)} onPreferences={() => setPreferences(true)} />
      {removed && <RemovedFiles onClose={closeRemoved} />}
      <TooBigDialog />
      <NotSavedDialog />
      <TableChoiceDialog />
      <PluginDialog />
      <DropAndPaste />
      <FirstOpen workspaceId={MAIN_ID} />
      <PreferencesDialog
        open={preferences}
        at={preferencesAt}
        onOpenChange={(open) => {
          setPreferences(open);
          if (!open) setPreferencesAt(null);
        }}
      />
      <NoteLostAsk
        open={losing !== null}
        onAnswer={(close) => {
          const quit = losing === true;
          setLosing(null);
          if (close) void askToClose(quit, true);
        }}
      />
      <CloseAsk
        quitting={closing}
        onAnswer={(close) => {
          const quit = closing === true;
          setClosing(null);
          if (close) void closeWindow(quit).catch((e: unknown) => say(e instanceof Error ? e.message : String(e), 'danger'));
        }}
      />
      <ShortcutsDialog open={shortcuts} onOpenChange={setShortcuts} groups={shortcutGroups(desktop)} />
      <Toasts />
    </>
  );
}

export function App({ engine }: { engine?: Engine }) {
  return (
    <StoreProvider engine={engine}>
      <Window />
    </StoreProvider>
  );
}

/** Whether a key pressed here would type into something. */
/** The typing in a text box, taken back a step from the Edit menu. The Report's writing has its own undo, on the same key. */
function undoTyping(box: HTMLElement) {
  const key = new KeyboardEvent('keydown', { key: 'z', code: 'KeyZ', ctrlKey: !isMac, metaKey: isMac, bubbles: true, cancelable: true });
  if (box.isContentEditable ? box.dispatchEvent(key) : true) document.execCommand('undo');
}

/** Whether a dialog is open over the page. What drops down from a button is not one. */
function behindADialog(): boolean {
  return document.querySelector(':is([role="dialog"], [role="alertdialog"]):not([data-radix-popper-content-wrapper] *)') !== null;
}

function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  if (target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) return true;
  return target instanceof HTMLInputElement && !['checkbox', 'radio', 'button', 'submit', 'reset', 'range', 'color', 'file'].includes(target.type);
}
