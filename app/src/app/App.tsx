// SPDX-License-Identifier: AGPL-3.0-or-later

import { useCallback, useEffect, useState } from 'react';

import { AnalyseWorkspace } from '../analyse/AnalyseWorkspace.tsx';
import { DataWorkspace } from '../data/DataWorkspace.tsx';
import { ReportWorkspace } from '../report/ReportWorkspace.tsx';
import { CommandPalette } from '../shell/CommandPalette.tsx';
import { Shell } from '../shell/Shell.tsx';
import { Toasts } from '../shell/Toasts.tsx';
import { StoreProvider, useStore } from './store.tsx';
import type { Workspace } from './store.tsx';
import type { Engine } from '../engine/index.ts';

const byKey: Record<string, Workspace> = { '1': 'data', '2': 'analyse', '3': 'report' };

function Window() {
  const { workspace, setWorkspace, loading } = useStore();
  const [palette, setPalette] = useState(false);

  const openFile = useCallback(() => {
    document.querySelector<HTMLInputElement>('input[type="file"]')?.click();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.altKey) return;
      const key = e.key.toLowerCase();
      if (key === 'k') {
        e.preventDefault();
        setPalette((open) => !open);
      } else if (key === 'o') {
        e.preventDefault();
        openFile();
      } else if (byKey[key]) {
        e.preventDefault();
        setWorkspace(byKey[key]);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [setWorkspace, openFile]);

  return (
    <>
      <Shell onPalette={() => setPalette(true)}>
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
      <CommandPalette open={palette} onOpenChange={setPalette} onOpenFile={openFile} />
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
