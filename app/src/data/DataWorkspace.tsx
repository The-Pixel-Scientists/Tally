// SPDX-License-Identifier: AGPL-3.0-or-later

import { Tabs as Primitive } from 'radix-ui';
import { useEffect, useRef, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import type { IconName } from '../ui/icons.tsx';
import type { Check, DataFile } from '../engine/types.ts';
import { WorkspaceHeader } from '../ui/WorkspaceHeader.tsx';
import { ChangeDialog } from './ChangeDialog.tsx';
import { ChangeMenu } from './ChangeMenu.tsx';
import { filterBy } from './changes.ts';
import { CheckView, checkCount, useCheck, useRemedy } from './CheckView.tsx';
import { DownloadMenu } from './DownloadMenu.tsx';
import { DataGrid } from './DataGrid.tsx';
import type { Place } from './DataGrid.tsx';
import { LaterNote } from './LaterNote.tsx';
import { SortAnswers } from './SortAnswers.tsx';
import { Working } from '../shell/EngineWait.tsx';
import { useUnsavedSortings } from './sortDrafts.ts';
import { StepsView } from './StepsView.tsx';
import { VariableEditor } from './VariableEditor.tsx';
import { VariablesView } from './VariablesView.tsx';
import { plural, t } from '../i18n/index.ts';

// Fairfold's Tabs puts each panel in normal flow; the grid needs the panel to
// fill the sheet, so the same look is drawn here on Radix's own tabs.
const tabClass = cx(
  'relative flex min-h-control shrink-0 items-center gap-1.5 px-1 text-body whitespace-nowrap text-muted',
  'transition-colors duration-(--motion-fast) ease-standard hover:text-ink',
  'aria-selected:font-semibold aria-selected:text-ink focus-visible:-outline-offset-2',
  "after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 after:rounded-full after:content-['']",
  'aria-selected:after:bg-accent',
);

export function DataWorkspace({ onOpenFile }: { onOpenFile: () => void }) {
  const { file } = useStore();
  if (!file) return <EmptyData onOpenFile={onOpenFile} />;
  return <OpenFile file={file} />;
}

const askedOfHeadings = new Set<string>(); // files whose person has been asked, once

/** Headings typed into the first row, as in a spreadsheet: asked about where they are being typed, and not only in the data check. */
function useHeadingsTyped(file: DataFile, check: Check | null) {
  const { say, dismiss } = useStore();
  const remedy = useRemedy();
  const latest = useRef(remedy);
  latest.current = remedy;
  const fix = check?.findings.find((f) => f.id === 'first_row_names')?.fix;
  const typed = Boolean(fix) && file.source.kind === 'blank';
  useEffect(() => {
    if (!typed || !fix || askedOfHeadings.has(file.id)) return;
    askedOfHeadings.add(file.id);
    const id = say(t('The first row looks like headings.'), 'neutral', { action: { label: t('Use it as the names'), run: () => latest.current(fix) } });
    return () => dismiss(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when they are first seen
  }, [typed, file.id]);
}

function OpenFile({ file }: { file: DataFile }) {
  const { transform, steps, unsaved, finding, setFinding, justStarted } = useStore();
  const [labels, setLabels] = useState(true);
  /** Select cases is open, to start with this variable when it was asked for from a heading. */
  const [filtering, setFiltering] = useState<{ by?: string } | null>(null);
  const [first, setFirst] = useState(false); // the cases in use before those the filter sets aside
  const [tab, setTab] = useState('cases');
  // Find works in the cases and in the list of variables; asked for from another view, it goes to the cases.
  if (finding && tab !== 'cases' && tab !== 'variables') setTab('cases');
  if (justStarted === file.id && tab !== 'cases') setTab('cases');
  const waiting = useUnsavedSortings();
  const [sorting, setSorting] = useState(() => waiting.some((s) => s.file === file.id));
  const [asked, setAsked] = useState(0); // drawn afresh each time it is asked for, at the question asked about
  const sorter = useRef<HTMLDivElement>(null);
  const views = useRef<HTMLDivElement>(null);
  const { check, error } = useCheck(file);
  useHeadingsTyped(file, check);
  const [place, setPlace] = useState<Place | null>(null); // the case the data check sent the person to
  const [naming, setNaming] = useState<string | null>(null); // the variable whose numbers the data check asks about
  const named = file.variables.find((v) => v.name === naming);
  const count = checkCount(check);
  const made = steps.length + (file.earlier?.length ?? 0);
  // A copy, or a project opened again, came from no one kind of data file.
  const from = file.source.kind === 'pasted' ? t('Pasted') : file.source.format;
  const fixes = check?.counts.fix ?? 0;

  const tabs: { id: string; label: string; icon: IconName }[] = [
    { id: 'cases', label: t('Cases'), icon: 'data' },
    { id: 'variables', label: t('Variables'), icon: 'table' },
    { id: 'check', label: t('Data check'), icon: 'check' },
    { id: 'steps', label: made ? `${t('Steps')} (${made})` : t('Steps'), icon: 'steps' },
    ...(sorting ? [{ id: 'sort', label: t('Sort answers'), icon: 'edit' as const }] : []),
  ];

  return (
    <Primitive.Root
      value={tab}
      onValueChange={(next) => {
        setTab(next);
        if (next !== 'cases' && next !== 'variables') setFinding(false);
      }}
      className="flex min-h-0 flex-1 flex-col"
    >
      <WorkspaceHeader
        eyebrow={t('Data')}
        title={file.name}
        meta={
          <>
            <span>{plural(file.rows, '{n} case', '{n} cases')}</span>
            <span aria-hidden="true">·</span>
            <span>{plural(file.variables.length, '{n} variable', '{n} variables')}</span>
            {from && (
              <>
                <span aria-hidden="true">·</span>
                <span>{from}</span>
              </>
            )}
            {file.project && (
              <>
                <span aria-hidden="true">·</span>
                <span title={file.project.path}>{unsaved ? t('Changed since it was saved') : t('Saved as {name}', { name: file.project.path.split(/[\\/]/).at(-1)! })}</span>
              </>
            )}
            <FileState icon="weight" label={t('Weight')} value={weightWords(file)} onClear={() => void transform({ op: 'weight', var: null })} clear={t('Turn off weighting')} />
            <FileState icon="filter" label={t('Filter')} value={file.filter?.words ?? file.filter?.expr ?? null} onChange={() => setFiltering({})} change={t('Change the filter')} onClear={() => void transform({ op: 'select', mode: 'all' })} clear={t('Clear filter')} />
            <FileState icon="split" label={t('Split by')} value={file.split.length ? file.split.join(', ') : null} onClear={() => void transform({ op: 'split', vars: [] })} clear={t('Clear split by')} />
            <FileState icon="table" label={t('Percentages of')} value={file.base === 'asked' ? t('everyone asked') : null} onClear={() => void transform({ op: 'base', base: 'valid' })} clear={t('Base percentages on the cases with an answer')} />
          </>
        }
        actions={
          <div className="flex items-center gap-4">
            {tab === 'cases' && file.filter && (
              <label className="inline-flex min-h-control cursor-pointer items-center gap-2 text-sm">
                <input type="checkbox" checked={first} onChange={(e) => setFirst(e.target.checked)} className="size-4 accent-(--color-accent)" />
                {t('Those in use first')}
              </label>
            )}
            {tab === 'cases' && (
              <label className="inline-flex min-h-control cursor-pointer items-center gap-2 text-sm">
                <input type="checkbox" checked={labels} onChange={(e) => setLabels(e.target.checked)} className="size-4 accent-(--color-accent)" />
                {t('Show value labels')}
              </label>
            )}
            <DownloadMenu file={file} />
            <ChangeMenu
              file={file}
              onSort={() => {
                setAsked((n) => n + 1);
                setSorting(true);
                setTab('sort');
              }}
              onSorting={() => sorter.current?.querySelector<HTMLElement>('select, button')?.focus()}
            />
          </div>
        }
      >
        <Primitive.List ref={views} aria-label={t('Views of the file')} className="-mb-px flex flex-wrap gap-x-5">
          {tabs.map((view) => (
            <Primitive.Trigger key={view.id} value={view.id} className={tabClass} aria-label={view.id === 'check' && count > 0 ? fixes > 0 ? t('Data check {n} to look at, {fixes} of them to fix', { n: count, fixes }) : t('Data check {n} to look at', { n: count }) : undefined}>
              <Icon name={view.icon} />
              {view.label}
              {/* A space, so the words shown read "Data check 2", as the tab's name begins. */}
              {view.id === 'check' && count > 0 && ' '}
              {view.id === 'check' && count > 0 && (
                <span aria-hidden="true" className={cx('rounded-full px-1.5 text-xs font-semibold tabular-nums', fixes > 0 ? 'bg-danger-soft text-danger' : 'bg-warning-soft text-warning')}>
                  {count}
                </span>
              )}
            </Primitive.Trigger>
          ))}
        </Primitive.List>
      </WorkspaceHeader>
      <LaterNote file={file} />
      <Primitive.Content value="cases" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <DataGrid file={file} labels={labels} place={place} first={first && file.filter !== null} onFirst={setFirst} onFilter={(by) => setFiltering({ by })} />
      </Primitive.Content>
      <Primitive.Content value="variables" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <VariablesView file={file} />
      </Primitive.Content>
      <Primitive.Content value="check" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <CheckView check={check} error={error} onShow={(row, name) => {
          setPlace({ row, ...(name ? { name } : {}) });
          setTab('cases');
        }} onName={setNaming} />
        {named && <VariableEditor key={named.name} variable={named} naming onClose={() => setNaming(null)} />}
      </Primitive.Content>
      <Primitive.Content value="steps" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <StepsView file={file} />
      </Primitive.Content>
      {sorting && (
        <Primitive.Content ref={sorter} value="sort" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
          <SortAnswers
            key={`${file.id} ${asked}`}
            file={file}
            onClose={() => {
              views.current?.querySelector<HTMLElement>('[role=tab]')?.focus(); // the Close button goes with the view
              setTab('cases');
              setSorting(false);
            }}
          />
        </Primitive.Content>
      )}
      {filtering && <ChangeDialog change={filterBy(filtering.by)} file={file} onClose={() => setFiltering(null)} />}
    </Primitive.Root>
  );
}

/** The weight as the bar shows it: its variable, its kind and the sampling design. */
export function weightWords(file: DataFile): string | null {
  if (!file.weight) return null;
  const d = file.design;
  if (d?.kind === 'frequency') return `${file.weight} (${t('frequency')})`;
  const parts = [d?.strata && t('strata {name}', { name: d.strata }), d?.cluster && t('clusters {name}', { name: d.cluster })].filter(Boolean);
  return parts.length ? `${file.weight} (${parts.join(', ')})` : file.weight;
}

/** onChange: pressing the words opens what they were set with. */
function FileState({ icon, label, value, onClear, clear, onChange, change }: { icon: IconName; label: string; value: string | null; onClear: () => void; clear: string; onChange?: () => void; change?: string }) {
  if (!value) return null;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-info-soft py-0.5 pr-1 pl-2 text-xs font-medium text-info">
      <Icon name={icon} className="size-3.5" />
      {onChange ? (
        <button type="button" onClick={onChange} title={change} className="max-w-md truncate underline-offset-2 hover:underline">
          {label}: {value}
        </button>
      ) : (
        <span className="max-w-md truncate">
          {label} {value}
        </span>
      )}
      <button type="button" onClick={onClear} className="inline-flex size-5 items-center justify-center rounded-full hover:bg-info/15">
        <Icon name="close" className="size-3" />
        <span className="sr-only">
          {clear}
        </span>
      </button>
    </span>
  );
}

function EmptyData({ onOpenFile }: { onOpenFile: () => void }) {
  const { openSample, startEmpty, opening } = useStore();
  if (opening !== null)
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-4 p-10 text-center">
        <p className="max-w-sm text-xl font-semibold wrap-anywhere">{t('Opening {name}…', { name: opening })}</p>
        <div className="w-48" aria-hidden="true">
          <Working label={t('Opening {name}', { name: opening })} />
        </div>
      </div>
    );
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-2 p-10 text-center">
      <Icon name="open" className="size-8 text-muted" />
      <h1 className="text-xl font-semibold">{t('Open a file to begin')}</h1>
      <p className="max-w-sm text-muted">{t('CSV, SPSS, jamovi, Stata, SAS, R, Excel, OpenDocument, JSON, Parquet and SQLite files open here. Use the plus beside Files, drop a file on this window, or paste a table copied from a spreadsheet.')}</p>
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        <Button variant="primary" onClick={onOpenFile} aria-keyshortcuts="Control+O Meta+O">
          {t('Open a file…')}
        </Button>
        <Button onClick={() => void openSample()} aria-disabled={opening !== null || undefined}>
          {t('Try the sample survey')}
        </Button>
      </div>
      <p className="max-w-sm text-sm text-muted">
        {t('Nothing to open yet?')}{' '}
        <button type="button" onClick={() => void startEmpty()} className="min-h-target text-accent underline underline-offset-2 hover:no-underline">
          {t('Start an empty file')}
        </button>{' '}
        {t('and type your answers in.')}
      </p>
      <p className="max-w-sm text-xs text-muted">{t('The sample is 600 made-up respondents, so you can try every analysis before using your own data.')}</p>
    </div>
  );
}
