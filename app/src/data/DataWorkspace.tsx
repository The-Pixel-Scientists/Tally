// SPDX-License-Identifier: AGPL-3.0-or-later

import { Tabs as Primitive } from 'radix-ui';
import { useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import type { IconName } from '../ui/icons.tsx';
import type { DataFile } from '../engine/types.ts';
import { WorkspaceHeader } from '../ui/WorkspaceHeader.tsx';
import { ChangeMenu } from './ChangeMenu.tsx';
import { CheckView, checkCount, useCheck } from './CheckView.tsx';
import { DataGrid } from './DataGrid.tsx';
import { StepsView } from './StepsView.tsx';
import { VariablesView } from './VariablesView.tsx';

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

function OpenFile({ file }: { file: DataFile }) {
  const { transform, steps, unsaved } = useStore();
  const [labels, setLabels] = useState(true);
  const [tab, setTab] = useState('cases');
  const { check, error } = useCheck(file);
  const count = checkCount(check);
  const fixes = check?.counts.fix ?? 0;

  const tabs: { id: string; label: string; icon: IconName }[] = [
    { id: 'cases', label: 'Cases', icon: 'data' },
    { id: 'variables', label: 'Variables', icon: 'table' },
    { id: 'check', label: 'Data check', icon: 'check' },
    { id: 'steps', label: steps.length ? `Steps (${steps.length})` : 'Steps', icon: 'steps' },
  ];

  return (
    <Primitive.Root value={tab} onValueChange={setTab} className="flex min-h-0 flex-1 flex-col">
      <WorkspaceHeader
        eyebrow="Data"
        title={file.name}
        meta={
          <>
            <span>{file.rows.toLocaleString('en-GB')} cases</span>
            <span aria-hidden="true">·</span>
            <span>{file.variables.length.toLocaleString('en-GB')} variables</span>
            <span aria-hidden="true">·</span>
            <span>{file.source.kind === 'pasted' ? 'Pasted' : file.source.format}</span>
            {file.project && (
              <>
                <span aria-hidden="true">·</span>
                <span title={file.project.path}>{unsaved ? 'Changed since it was saved' : `Saved as ${file.project.path.split(/[\\/]/).at(-1)}`}</span>
              </>
            )}
            <FileState icon="weight" label="Weight" value={weightWords(file)} onClear={() => void transform({ op: 'weight', var: null })} clear="Turn off weighting" />
            <FileState icon="filter" label="Filter" value={file.filter?.expr ?? null} onClear={() => void transform({ op: 'select', mode: 'all' })} />
            <FileState icon="split" label="Split by" value={file.split.length ? file.split.join(', ') : null} onClear={() => void transform({ op: 'split', vars: [] })} />
            <FileState icon="table" label="Percentages of" value={file.base === 'asked' ? 'everyone asked' : null} onClear={() => void transform({ op: 'base', base: 'valid' })} clear="Base percentages on the cases with an answer" />
          </>
        }
        actions={
          <div className="flex items-center gap-4">
            {tab === 'cases' && (
              <label className="inline-flex min-h-control cursor-pointer items-center gap-2 text-sm">
                <input type="checkbox" checked={labels} onChange={(e) => setLabels(e.target.checked)} className="size-4 accent-(--color-accent)" />
                Show value labels
              </label>
            )}
            <ChangeMenu file={file} />
          </div>
        }
      >
        <Primitive.List aria-label="Views of the file" className="-mb-px flex flex-wrap gap-x-5">
          {tabs.map((t) => (
            <Primitive.Trigger key={t.id} value={t.id} className={tabClass} aria-label={t.id === 'check' && count > 0 ? `Data check ${count} to ${fixes > 0 ? `look at, ${fixes} of them to fix` : 'look at'}` : undefined}>
              <Icon name={t.icon} />
              {t.label}
              {/* A space, so the words shown read "Data check 2", as the tab's name begins. */}
              {t.id === 'check' && count > 0 && ' '}
              {t.id === 'check' && count > 0 && (
                <span aria-hidden="true" className={cx('rounded-full px-1.5 text-xs font-semibold tabular-nums', fixes > 0 ? 'bg-danger-soft text-danger' : 'bg-warning-soft text-warning')}>
                  {count}
                </span>
              )}
            </Primitive.Trigger>
          ))}
        </Primitive.List>
      </WorkspaceHeader>
      <Primitive.Content value="cases" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <DataGrid file={file} labels={labels} />
      </Primitive.Content>
      <Primitive.Content value="variables" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <VariablesView file={file} />
      </Primitive.Content>
      <Primitive.Content value="check" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <CheckView check={check} error={error} />
      </Primitive.Content>
      <Primitive.Content value="steps" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
        <StepsView file={file} />
      </Primitive.Content>
    </Primitive.Root>
  );
}

/** The weight as the bar shows it: its variable, its kind and the sampling design. */
export function weightWords(file: DataFile): string | null {
  if (!file.weight) return null;
  const d = file.design;
  if (d?.kind === 'frequency') return `${file.weight} (frequency)`;
  const parts = [d?.strata && `strata ${d.strata}`, d?.cluster && `clusters ${d.cluster}`].filter(Boolean);
  return parts.length ? `${file.weight} (${parts.join(', ')})` : file.weight;
}

function FileState({ icon, label, value, onClear, clear }: { icon: IconName; label: string; value: string | null; onClear: () => void; clear?: string }) {
  if (!value) return null;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-info-soft py-0.5 pr-1 pl-2 text-xs font-medium text-info">
      <Icon name={icon} className="size-3.5" />
      {label} {value}
      <button type="button" onClick={onClear} className="inline-flex size-5 items-center justify-center rounded-full hover:bg-info/15">
        <Icon name="close" className="size-3" />
        <span className="sr-only">
          {clear ?? `Clear ${label.toLowerCase()}`}
        </span>
      </button>
    </span>
  );
}

function EmptyData({ onOpenFile }: { onOpenFile: () => void }) {
  const { openSample, opening } = useStore();
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-2 p-10 text-center">
      <Icon name="open" className="size-8 text-muted" />
      <h1 className="text-xl font-semibold">Open a file to begin</h1>
      <p className="max-w-sm text-muted">CSV, SPSS, Stata, SAS, Excel, OpenDocument, JSON and Parquet files open here. Use the plus beside Files, drop a file on this window, or paste a table copied from a spreadsheet.</p>
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        <Button variant="primary" onClick={onOpenFile} aria-keyshortcuts="Control+O Meta+O">
          Open a file…
        </Button>
        <Button onClick={() => void openSample()} aria-disabled={opening !== null || undefined}>
          Try the sample survey
        </Button>
      </div>
      <p className="max-w-sm text-xs text-muted">The sample is 600 made-up respondents, so you can try every analysis before using your own data.</p>
    </div>
  );
}
