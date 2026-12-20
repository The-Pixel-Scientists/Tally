// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The window: a side column with the workspaces and the open files, and the
// workspace on a sheet beside it, as Fairfold's AppShell lays out a page. It
// fills the window and never scrolls itself; each workspace scrolls inside.

import { useRef } from 'react';
import type { ReactNode } from 'react';

import { cx } from '../fairfold/cx.ts';
import { ColourSchemeSwitch } from '../fairfold/scheme/ColourSchemeSwitch.tsx';
import { SkipLink } from '../fairfold/SkipLink.tsx';
import { useStore } from '../app/store.tsx';
import type { Workspace } from '../app/store.tsx';
import { Icon, Kbd, modKey, shortcut } from '../ui/icons.tsx';
import { FileItem } from './FileItem.tsx';
import type { IconName } from '../ui/icons.tsx';
import { TallyMark } from '../ui/TallyMark.tsx';
import { hintAfterClick } from '../app/hints.ts';
import { ShortcutHint } from './ShortcutHint.tsx';
import { Working } from './EngineWait.tsx';
import type { EngineState } from '../engine/client.ts';

export const MAIN_ID = 'workspace';

const workspaces: { id: Workspace; label: string; icon: IconName; key: string }[] = [
  { id: 'data', label: 'Data', icon: 'data', key: '1' },
  { id: 'analyse', label: 'Analyse', icon: 'analyse', key: '2' },
  { id: 'report', label: 'Report', icon: 'report', key: '3' },
];

export function Shell({ children, onPalette, onOpenFile, onShortcuts, onPreferences }: { children: ReactNode; onPalette: () => void; onOpenFile: () => void; onShortcuts: () => void; onPreferences: () => void }) {
  const { workspace, setWorkspace, files, upload, results, engine, engineState, opening } = useStore();
  const picker = useRef<HTMLInputElement>(null);

  return (
    <div data-density="compact" className="fixed inset-0 grid grid-cols-[var(--sidebar-width)_minmax(0,1fr)] bg-canvas text-ink">
      <SkipLink targetId={MAIN_ID}>Skip to the workspace</SkipLink>
      <aside className="flex min-h-0 flex-col gap-5 px-3 pt-3 pb-3">
        <p className="flex items-center gap-2.5 px-2 pt-1 text-lg font-semibold tracking-tight">
          <TallyMark />
          Tally
        </p>

        <button
          type="button"
          onClick={onPalette}
          className="flex min-h-control items-center gap-2 rounded-md border border-divider bg-surface px-2.5 text-left text-sm text-muted shadow-(--shadow-raised) transition-colors duration-(--motion-fast) hover:border-edge hover:text-ink"
        >
          <Icon name="search" />
          <span className="flex-1">Find anything</span>
          <span className="flex gap-0.5">
            <Kbd>{modKey}</Kbd>
            <Kbd>K</Kbd>
          </span>
        </button>

        <nav aria-label="Workspaces">
          <ul className="flex flex-col gap-0.5">
            {workspaces.map((w) => {
              const current = workspace === w.id;
              return (
                <li key={w.id}>
                  <button
                    type="button"
                    aria-current={current ? 'page' : undefined}
                    onClick={(e) => {
                      setWorkspace(w.id);
                      if (!current) hintAfterClick(w.id, e);
                    }}
                    className={cx(
                      'flex min-h-control w-full items-center gap-2.5 rounded-md px-2.5 text-body transition-colors duration-(--motion-fast)',
                      current ? 'bg-accent-soft font-semibold text-ink' : 'text-muted hover:bg-sunken hover:text-ink',
                    )}
                  >
                    <Icon name={w.icon} />
                    <span className="flex-1 text-left">{w.label}</span>
                    {w.id === 'report' && results.length > 0 && (
                      <span className="rounded-full bg-surface px-1.5 text-xs font-medium text-muted ring-1 ring-divider">
                        {results.length}
                        <span className="sr-only"> results</span>
                      </span>
                    )}
                    <span className="hidden text-xs text-muted lg:inline" aria-hidden="true">
                      {shortcut(w.key)}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <section aria-labelledby="files-heading" className="flex min-h-0 flex-1 flex-col gap-1.5">
          <div className="flex items-center justify-between px-2.5">
            <h2 id="files-heading" className="text-xs font-semibold tracking-wide text-muted uppercase">
              Files
            </h2>
            <button
              type="button"
              onClick={(e) => {
                onOpenFile();
                hintAfterClick('open', e);
              }}
              className="inline-flex min-h-target min-w-target items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-ink"
            >
              <Icon name="plus" />
              <span className="sr-only">Open a file</span>
            </button>
            <input
              ref={picker}
              type="file"
              accept=".csv,.tsv,.txt,.xlsx,.xlsm,.ods,.sav,.zsav,.por,.dta,.sas7bdat,.xpt,.parquet,.json,.jsonl,.ndjson"
              className="sr-only"
              tabIndex={-1}
              aria-hidden="true"
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                if (chosen) void upload(chosen);
                event.target.value = '';
              }}
            />
          </div>
          <ul className="flex min-h-0 flex-col gap-0.5 overflow-y-auto" aria-busy={opening !== null || undefined}>
            {files.map((f) => (
              <FileItem key={f.id} f={f} all={files} />
            ))}
            {opening !== null && (
              <li className="flex flex-col gap-1.5 rounded-md px-2.5 py-2" role="status">
                <span className="truncate text-sm font-medium">Opening {opening}…</span>
                <Working label={`Opening ${opening}`} />
              </li>
            )}
          </ul>
        </section>

        <div className="flex flex-col gap-3 px-1">
          <ShortcutHint />
          <EngineStatus kind={engine?.kind} state={engineState} />
          <button type="button" onClick={onShortcuts} className="flex min-h-target items-center gap-2 px-1.5 text-left text-xs text-muted hover:text-ink">
            <Kbd>?</Kbd>
            Keyboard shortcuts
          </button>
          <button type="button" onClick={onPreferences} aria-keyshortcuts="Control+Comma Meta+Comma" className="flex min-h-target items-center gap-2 px-1.5 text-left text-xs text-muted hover:text-ink">
            <Kbd>{modKey}</Kbd>
            <Kbd>,</Kbd>
            Preferences
          </button>
          {/* Fairfold's switch, fitted to the side column whatever the font and scale: the three choices share its width, and the legend is read out but not shown. */}
          <ColourSchemeSwitch className="min-w-0 [&_label]:min-w-0 [&_label]:flex-1 [&_label]:justify-center [&_label]:gap-1 [&_label]:px-1.5 [&_label]:text-xs [&_legend]:sr-only [&>div]:flex [&>div]:w-full" />
        </div>
      </aside>

      <div className="flex min-h-0 min-w-0 flex-col py-3 pr-3">
        <main
          id={MAIN_ID}
          tabIndex={-1}
          className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border border-divider bg-surface shadow-(--shadow-raised)"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

function EngineStatus({ kind, state }: { kind: 'engine' | 'recorded' | undefined; state: EngineState }) {
  const words =
    kind === 'recorded'
      ? { dot: 'bg-warning', title: 'Recorded answers', note: 'Six analyses replay a sample' }
      : kind === undefined || state === 'starting'
        ? { dot: 'bg-muted animate-pulse', title: 'Starting the engine', note: '' }
        : state === 'restarting'
          ? { dot: 'bg-warning animate-pulse', title: 'Restarting the engine', note: '' }
          : state === 'ready'
            ? { dot: 'bg-success', title: 'Engine ready', note: 'Running on this computer' }
            : { dot: 'bg-danger', title: 'Engine stopped', note: 'See the workspace to try again' };
  return (
    <p className="flex items-start gap-2 px-1.5 text-xs" role="status">
      <span aria-hidden="true" className={cx('mt-1 size-2 shrink-0 rounded-full', words.dot)} />
      <span className="flex flex-col">
        <span className="font-medium text-ink">{words.title}</span>
        {words.note && <span className="text-muted">{words.note}</span>}
      </span>
    </p>
  );
}
