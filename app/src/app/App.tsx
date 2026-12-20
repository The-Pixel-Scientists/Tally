// SPDX-License-Identifier: AGPL-3.0-or-later

import { useCallback, useEffect, useState } from 'react';

import { TooBigDialog } from '../shell/TooBigDialog.tsx';
import { FirstOpen, PreferencesDialog } from '../shell/Preferences.tsx';
import { ShortcutsDialog } from '../fairfold/dialog/ShortcutsDialog.tsx';

import { AnalyseWorkspace } from '../analyse/AnalyseWorkspace.tsx';
import { DataWorkspace } from '../data/DataWorkspace.tsx';
import { ReportWorkspace } from '../report/ReportWorkspace.tsx';
import { CommandPalette } from '../shell/CommandPalette.tsx';
import { DropAndPaste } from '../shell/DropAndPaste.tsx';
import { Shell } from '../shell/Shell.tsx';
import { Toasts } from '../shell/Toasts.tsx';
import { inDesktop, listenToShell, pickDataFile, takePendingOpens } from '../shell/desktop.ts';
import { shortcutGroups } from '../shell/shortcuts.ts';
import { StoreProvider, useStore } from './store.tsx';
import type { Workspace } from './store.tsx';
import type { Engine } from '../engine/index.ts';
import { learnt } from './hints.ts';

const byKey: Record<string, Workspace> = { '1': 'data', '2': 'analyse', '3': 'report' };

function Window() {
  const { workspace, setWorkspace, loading, openPath, say } = useStore();
  const [palette, setPalette] = useState(false);
  const [shortcuts, setShortcuts] = useState(false);
  const [preferences, setPreferences] = useState(false);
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
      menu: (action) => {
        if (action === 'find') setPalette(true);
        else if (action === 'shortcuts') setShortcuts(true);
        else if (action === 'preferences') setPreferences(true);
        else if (action === 'save') say('Saving a project comes with the .tally project file (issue #22).');
        else setWorkspace(action.replace('workspace-', '') as Workspace);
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

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.altKey) return;
      const key = e.key.toLowerCase();
      if (key === 'k') {
        e.preventDefault();
        learnt('find');
        setPalette((open) => !open);
      } else if (!desktop && key === 'o') {
        // The shell's menus own Ctrl+O, Ctrl+W, Ctrl+Shift+N, Ctrl+, and Ctrl+/ in the desktop app.
        e.preventDefault();
        learnt('open');
        openFile();
      } else if (!desktop && key === ',') {
        // The shell's menu owns Ctrl+, in the desktop app and sends 'preferences'.
        e.preventDefault();
        setPreferences(true);
      } else if (!desktop && key === '/') {
        e.preventDefault();
        setShortcuts(true);
      } else if (byKey[key]) {
        e.preventDefault();
        learnt(byKey[key]);
        setWorkspace(byKey[key]);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [setWorkspace, openFile, desktop]);

  return (
    <>
      <Shell onPalette={() => setPalette(true)} onOpenFile={openFile} onShortcuts={() => setShortcuts(true)} onPreferences={() => setPreferences(true)}>
        {loading ? (
          <p className="m-auto text-muted" role="status">
            Starting Tally…
          </p>
        ) : workspace === 'data' ? (
          <DataWorkspace />
        ) : workspace === 'analyse' ? (
          <AnalyseWorkspace />
        ) : (
          <ReportWorkspace />
        )}
      </Shell>
      <CommandPalette open={palette} onOpenChange={setPalette} onOpenFile={openFile} onShortcuts={() => setShortcuts(true)} onPreferences={() => setPreferences(true)} />
      <TooBigDialog />
      <DropAndPaste />
      <FirstOpen />
      <PreferencesDialog open={preferences} onOpenChange={setPreferences} />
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
