// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The window: a side column with the workspaces and the open files, and the
// workspace on a sheet beside it, as Fairfold's AppShell lays out a page. It
// fills the window and never scrolls itself; each workspace scrolls inside.

import { Dialog } from 'radix-ui';
import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';

import { cx } from '../fairfold/cx.ts';
import { SkipLink } from '../fairfold/SkipLink.tsx';
import { useStore } from '../app/store.tsx';
import type { Workspace } from '../app/store.tsx';
import { Icon, Kbd, modKey, shortcut } from '../ui/icons.tsx';
import { FileItem } from './FileItem.tsx';
import type { IconName } from '../ui/icons.tsx';
import { SchemeSwitch } from '../ui/SchemeSwitch.tsx';
import { TallyMark } from '../ui/TallyMark.tsx';
import { hintAfterClick } from '../app/hints.ts';
import { DraftLanguage } from './LanguageSettings.tsx';
import { ShortcutHint } from './ShortcutHint.tsx';
import { Working } from './EngineWait.tsx';
import type { EngineState } from '../engine/client.ts';
import { useNarrow } from '../app/narrow.ts';
import { msg, plural, t, tr } from '../i18n/index.ts';

export const MAIN_ID = 'workspace';

const workspaces: {
  id: Workspace;
  label: string;
  icon: IconName;
  key: string;
}[] = [
  { id: 'data', label: msg('Data'), icon: 'data', key: '1' },
  { id: 'analyse', label: msg('Analyse'), icon: 'analyse', key: '2' },
  { id: 'report', label: msg('Report'), icon: 'report', key: '3' },
];

export function Shell({ children, onPalette, onOpenFile, onRemoved, onShortcuts, onPreferences }: { children: ReactNode; onPalette: () => void; onOpenFile: () => void; onRemoved: () => void; onShortcuts: () => void; onPreferences: () => void }) {
  const { workspace, setWorkspace, files, file, openSeveral, results, engine, engineState, opening, removedFiles } = useStore();
  const picker = useRef<HTMLInputElement>(null);
  const narrow = useNarrow();
  const [folded, setFolded] = useState(false);
  // In a narrow window the side column opens over the workspace; choosing a
  // workspace or a file there closes it again, the one already open too.
  useEffect(() => setFolded(false), [workspace, file?.id, narrow]);

  const side = (
    <>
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
        <span className="flex-1">{t('Find anything')}</span>
        <span className="flex gap-0.5">
          <Kbd>{modKey}</Kbd>
          <Kbd>K</Kbd>
        </span>
      </button>

      <nav aria-label={t('Workspaces')}>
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
                    setFolded(false);
                    if (!current) hintAfterClick(w.id, e);
                  }}
                  className={cx(
                    'flex min-h-control w-full items-center gap-2.5 rounded-md px-2.5 text-body transition-colors duration-(--motion-fast)',
                    current ? 'bg-accent-soft font-semibold text-ink' : 'text-muted hover:bg-sunken hover:text-ink',
                  )}
                >
                  <Icon name={w.icon} />
                  <span className="flex-1 text-left">{tr(w.label)}</span>
                  {w.id === 'report' && results.length > 0 && (
                    <span className="rounded-full bg-surface px-1.5 text-xs font-medium text-muted ring-1 ring-divider">
                      <span aria-hidden="true">{results.length}</span>
                      <span className="sr-only">{plural(results.length, '{n} result', '{n} results')}</span>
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
            {t('Files')}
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
            <span className="sr-only">{t('Open a file')}</span>
          </button>
        </div>
        {/* Above the list, where the file will be: under a long list it was out of sight. */}
        {opening !== null && (
          <div className="flex shrink-0 flex-col gap-1.5 rounded-md px-2.5 py-2" role="status">
            <span className="truncate text-sm font-medium">{t('Opening {name}…', { name: opening })}</span>
            <Working label={t('Opening {name}', { name: opening })} />
          </div>
        )}
        <ul className="flex min-h-0 flex-col gap-0.5 overflow-y-auto" aria-busy={opening !== null || undefined}>
          {files.map((f) => (
            <FileItem key={f.id} f={f} all={files} onOpen={() => setFolded(false)} />
          ))}
        </ul>
        {removedFiles.files.length > 0 && (
          <button type="button" aria-haspopup="dialog" onClick={onRemoved} className="flex min-h-target items-center gap-2 rounded-md px-2.5 text-left text-xs text-muted hover:text-ink">
            <Icon name="trash" />
            {t('Removed files')} ({removedFiles.files.length})
          </button>
        )}
      </section>

      <div className="flex flex-col gap-3 px-1">
        <ShortcutHint />
        <DraftLanguage onPreferences={onPreferences} />
        <EngineStatus kind={engine?.kind} state={engineState} />
        <button type="button" onClick={onShortcuts} className="flex min-h-target items-center gap-2 px-1.5 text-left text-xs text-muted hover:text-ink">
          <Kbd>?</Kbd>
          {t('Keyboard shortcuts')}
        </button>
        <button type="button" onClick={onPreferences} aria-keyshortcuts="Control+Comma Meta+Comma" className="flex min-h-target items-center gap-2 px-1.5 text-left text-xs text-muted hover:text-ink">
          <Kbd>{modKey}</Kbd>
          <Kbd>,</Kbd>
          {t('Preferences')}
        </button>
        {/* Fairfold's switch, fitted to the side column whatever the font and scale: the three choices share its width, and the legend is read out but not shown. */}
        <SchemeSwitch className="min-w-0 [&_label]:min-w-0 [&_label]:flex-1 [&_label]:justify-center [&_label]:gap-1 [&_label]:px-1.5 [&_label]:text-xs [&_legend]:sr-only [&>div]:flex [&>div]:w-full" />
      </div>
    </>
  );

  const here = workspaces.find((w) => w.id === workspace);

  return (
    <div data-density="compact" className={cx('fixed inset-0 grid bg-canvas text-ink', narrow ? 'grid-cols-[minmax(0,1fr)]' : 'grid-cols-[var(--sidebar-width)_minmax(0,1fr)]')}>
      <SkipLink targetId={MAIN_ID}>{t('Skip to the workspace')}</SkipLink>
      {/* The browser's file picker, kept outside the side column so it is there when the column is folded away. */}
      <input
        ref={picker}
        type="file"
        multiple
        accept=".csv,.tsv,.txt,.xlsx,.xlsm,.xls,.xlsb,.ods,.sav,.zsav,.por,.omv,.dta,.sas7bdat,.xpt,.rds,.rdata,.rda,.parquet,.json,.jsonl,.ndjson,.sqlite,.sqlite3,.db,.db3,.sql,.zip,.tallyplugin"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          void openSeveral(Array.from(event.target.files ?? []));
          event.target.value = '';
        }}
      />
      {narrow ? (
        <Dialog.Root open={folded} onOpenChange={setFolded}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/30" />
            <Dialog.Content
              aria-describedby={undefined}
              className="fixed inset-y-0 left-0 z-50 w-[min(var(--sidebar-width),100vw)] overflow-y-auto border-r border-divider bg-canvas px-3 pt-3 pb-3 text-ink shadow-(--shadow-overlay) outline-none"
              data-density="compact"
            >
              <Dialog.Title className="sr-only">{t('Workspaces and files')}</Dialog.Title>
              {/* The drawer scrolls as a whole, so the files list keeps its height rather than shrinking to fit. */}
              <div className="flex min-h-full flex-col gap-5 [&>section]:flex-[1_0_auto]">{side}</div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      ) : (
        <aside aria-label={t('Workspaces and files')} className="flex min-h-0 flex-col gap-5 px-3 pt-3 pb-3">{side}</aside>
      )}

      <div className={cx('flex min-h-0 min-w-0 flex-col', narrow ? 'p-2' : 'py-3 pr-3')}>
        {narrow && (
          <div className="flex items-center gap-2 pb-2">
            <button type="button" aria-haspopup="dialog" aria-expanded={folded} onClick={() => setFolded(true)} className="inline-flex min-h-target items-center gap-2 rounded-md px-2 text-sm font-medium text-ink hover:bg-sunken">
              <Icon name="menu" />
              <span>{t('Workspaces and files')}</span>
            </button>
            <span className="ml-auto flex min-w-0 items-center gap-2 px-2 text-sm text-muted">
              <TallyMark />
              <span className="truncate">{here && tr(here.label)}</span>
            </span>
          </div>
        )}
        <main id={MAIN_ID} tabIndex={-1} aria-label={here && tr(here.label)} className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border border-divider bg-surface shadow-(--shadow-raised)">
          {children}
        </main>
      </div>
    </div>
  );
}

function EngineStatus({ kind, state }: { kind: 'engine' | 'recorded' | undefined; state: EngineState }) {
  const words =
    kind === 'recorded'
      ? {
          dot: 'bg-warning',
          title: t('Recorded answers'),
          note: t('Six analyses replay a sample'),
        }
      : kind === undefined || state === 'starting'
        ? {
            dot: 'bg-muted animate-pulse',
            title: t('Starting the engine'),
            note: '',
          }
        : state === 'restarting'
          ? {
              dot: 'bg-warning animate-pulse',
              title: t('Restarting the engine'),
              note: '',
            }
          : state === 'ready'
            ? {
                dot: 'bg-success',
                title: t('Engine ready'),
                note: t('Running on this computer'),
              }
            : {
                dot: 'bg-danger',
                title: t('Engine stopped'),
                note: t('See the workspace to try again'),
              };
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
