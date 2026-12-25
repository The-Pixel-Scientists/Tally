// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The variables, one row each: what they hold and how the engine treats them.
// A name opens the variable's description to change. Those ticked are
// described together or put in a folder, from a bar that is there only while
// any is (#402).

import { memo, startTransition, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';

import { useStore } from '../app/store.tsx';

import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import type { DataFile, Variable } from '../engine/types.ts';
import { ariaSort, SortButton, sortPositions } from '../ui/SortHeading.tsx';
import type { Sort } from '../ui/SortHeading.tsx';
import { Icon, MeasureIcon, useMeasureWords } from '../ui/icons.tsx';
import { cutApart } from '../ui/cutApart.ts';
import { useSteady } from '../ui/useSteady.ts';
import { FolderDialog } from './FolderDialog.tsx';
import { folderNames, inFolders } from './folders.ts';
import { SeveralEditor } from './SeveralEditor.tsx';
import type { LabelsFrom } from './SeveralEditor.tsx';
import { VariableEditor } from './VariableEditor.tsx';
import { FIND_ID, findField } from './find.ts';
import { counted, rangeWords } from './missing.ts';
import { locale, msg, plural, t, tr } from '../i18n/index.ts';

const typeWords = { number: msg('Number'), text: msg('Text'), date: msg('Date') } as const;
const measureOrder = { nominal: 0, ordinal: 1, scale: 2 } as const;

/** The columns; those with a value sort with a click on the heading (#154). File order is the default. */
const COLUMNS: { key: string; label: string; end?: boolean; value?: (v: Variable) => unknown }[] = [
  { key: 'name', label: msg('Name'), value: (v) => v.name },
  { key: 'label', label: msg('Label'), value: (v) => v.label },
  { key: 'type', label: msg('Type'), value: (v) => typeWords[v.type] },
  { key: 'measure', label: msg('Measure'), value: (v) => measureOrder[v.measure] },
  { key: 'labels', label: msg('Value labels') },
  { key: 'valid', label: msg('Valid'), end: true, value: (v) => counted(v).valid },
  { key: 'distinct', label: msg('Distinct'), end: true, value: (v) => counted(v).distinct },
  { key: 'range', label: msg('Range') },
];

const box = 'size-4 cursor-pointer accent-(--color-accent)';

interface RowProps {
  v: Variable;
  shortName: string;
  ticked: boolean;
  onTick: (name: string, on: boolean, upTo: boolean) => void;
  onEdit: (name: string) => void;
}

/** One variable. Kept as it was drawn until something of its own changes: a survey can have a thousand, and each tick would draw them all. */
const Row = memo(function Row({ v, shortName, ticked, onTick, onEdit }: RowProps) {
  const measureWords = useMeasureWords();
  const labels = Object.entries(v.values);
  return (
    <tr className={cx('align-top', ticked ? 'bg-accent-soft' : 'hover:bg-canvas')}>
      <td className="border-b border-divider py-2 pr-3">
        <input
          type="checkbox"
          aria-label={t('Tick {name}', { name: v.name })}
          checked={ticked}
          onChange={(e) => onTick(v.name, e.target.checked, (e.nativeEvent as MouseEvent).shiftKey)}
          className={cx(box, 'mt-0.5 block')}
        />
      </td>
      <th scope="row" className="border-b border-divider py-2 pr-3 text-left font-semibold">
        <button
          type="button"
          onClick={() => onEdit(v.name)}
          title={v.name.length > 32 ? v.name : undefined}
          // A long name (up to 60 characters) is cut short here, so it cannot push the other columns off the page.
          className="-mx-1 block max-w-64 truncate rounded-sm px-1 text-left text-accent underline decoration-accent/40 underline-offset-2 hover:decoration-accent"
        >
          <span aria-hidden={v.name.length > 32 || undefined}>{shortName}</span>
          {v.name.length > 32 && <span className="sr-only">{v.name}</span>}
          <span className="sr-only">{t(', change its description')}</span>
        </button>
      </th>
      <td className="max-w-96 min-w-48 border-b border-divider px-3 py-2">
        {v.label ? (
          <span className="line-clamp-3" title={v.label.length > 120 ? v.label : undefined}>
            {v.label}
          </span>
        ) : (
          <span className="text-muted">{t('None')}</span>
        )}
      </td>
      <td className="border-b border-divider px-3 py-2">{tr(typeWords[v.type])}</td>
      <td className="border-b border-divider px-3 py-2">
        <span className="inline-flex items-center gap-1.5">
          <MeasureIcon measure={v.measure} type={v.type} className="text-ink" />
          <span aria-hidden="true">{v.type === 'date' ? t('Date') : measureWords[v.measure]}</span>
        </span>
      </td>
      <td className="max-w-72 border-b border-divider px-3 py-2">
        {labels.length === 0 ? (
          <span className="text-muted">{t('None')}</span>
        ) : (
          <span className="line-clamp-2">
            {labels.map(([value, label], i) => (
              <span key={value}>
                <span className="text-muted">{value}</span> {label}
                {i < labels.length - 1 && ', '}
              </span>
            ))}
          </span>
        )}
      </td>
      <td className="border-b border-divider px-3 py-2 text-right">{counted(v).valid.toLocaleString(locale())}</td>
      <td className="border-b border-divider px-3 py-2 text-right">{counted(v).distinct.toLocaleString(locale())}</td>
      <td className="border-b border-divider px-3 py-2 whitespace-nowrap text-muted">
        {rangeWords(v)}
      </td>
    </tr>
  );
});

/** How many variables are drawn at once, and how many more at a time after that. */
const FIRST = 60;
const MORE = 120;

export function VariablesView({ file }: { file: DataFile }) {
  const [editing, setEditing] = useState<string | null>(null);
  const variable = file.variables.find((v) => v.name === editing);
  const [sort, setSort] = useState<Sort | null>(null);
  const column = COLUMNS.find((c) => c.key === sort?.key);
  const { finding, setFinding, mode } = useStore();
  const [query, setQuery] = useState('');
  const asked = useDeferredValue(query); // so that typing never waits for the list
  const words = finding ? asked.trim().toLowerCase() : '';
  const listed = sort && column ? sortPositions(file.variables.length, (i) => column.value?.(file.variables[i]!), sort.dir).map((i) => file.variables[i]!) : file.variables;
  const shown = words ? listed.filter((v) => v.name.toLowerCase().includes(words) || v.label.toLowerCase().includes(words) || v.folder?.toLowerCase().includes(words)) : listed;
  const folders = inFolders(shown);
  const foldered = folders.some((f) => f.name !== null);
  // The folders closed here. What is searched for shows wherever it is.
  const [shut, setShut] = useState<{ file: string; names: Set<string | null> }>({ file: file.id, names: new Set() });
  const closed = foldered && !words && shut.file === file.id ? shut.names : new Set<string | null>();
  const short = useMemo(() => {
    const names = file.variables.map((v) => v.name);
    return new Map(names.map((n) => [n, cutApart(n, names, 32)]));
  }, [file.variables]);

  const [ticks, setTicks] = useState<{ file: string; names: Set<string> }>({ file: file.id, names: new Set() });
  const ticked = ticks.file === file.id ? file.variables.filter((v) => ticks.names.has(v.name)) : [];
  const isTicked = new Set(ticked);
  const tick = (which: string[], on: boolean) => {
    const next = new Set(ticked.map((v) => v.name));
    for (const n of which) if (on) next.add(n); else next.delete(n);
    setTicks({ file: file.id, names: next });
  };
  const lastTicked = useRef<string | null>(null);
  const all = useRef<HTMLInputElement>(null);
  const [several, setSeveral] = useState<LabelsFrom | null>(null);
  const [filing, setFiling] = useState(false);
  const close = () => {
    setFinding(false);
    setQuery('');
    all.current?.focus();
  };
  const tickRow = (name: string, on: boolean, upTo: boolean) => {
    // With Shift, all from the last one ticked to this one, as they are listed.
    const list = folders.flatMap((f) => (closed.has(f.name) ? [] : f.variables.map((x) => x.name)));
    const from = upTo && lastTicked.current ? list.indexOf(lastTicked.current) : -1;
    const at = list.indexOf(name);
    tick(from < 0 ? [name] : list.slice(Math.min(from, at), Math.max(from, at) + 1), on);
    lastTicked.current = name;
  };
  const onTick = useSteady(tickRow);

  // The first screenful is there at once, and the rest come a few at a time, so that a long list never holds the window up.
  const [drawn, setDrawn] = useState({ file: file.id, rows: FIRST });
  const most = drawn.file === file.id ? drawn.rows : FIRST;
  const waiting = shown.length > most;
  useEffect(() => {
    if (waiting) startTransition(() => setDrawn({ file: file.id, rows: most + MORE }));
  }, [waiting, most, file.id]);
  let room = most;

  const every = shown.length > 0 && shown.every((v) => isTicked.has(v));
  return (
    <>
      {finding && (
        <div role="search" aria-label={t('Find a variable')} className="flex flex-wrap items-center gap-3 border-b border-divider bg-surface px-7 py-2">
          <input
            id={FIND_ID}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== 'Escape') return;
              e.preventDefault();
              close();
            }}
            aria-label={t('Show the variables whose name or label has')}
            placeholder={t('Part of a name or label')}
            autoComplete="off"
            spellCheck={false}
            className={cx(findField, 'w-80 max-w-full')}
          />
          <p role="status" className={cx('min-w-0 flex-1 text-sm', words && shown.length === 0 ? 'font-medium text-danger' : 'text-muted')}>
            {words && (shown.length === 0 ? t('No variable has that in its name or label') : t('{n} of {total} variables', { n: shown.length, total: file.variables.length }))}
          </p>
          <button type="button" onClick={close} className="inline-flex min-h-control min-w-control items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-ink">
            <Icon name="close" className="size-3.5" />
            <span className="sr-only">{t('Close Find')}</span>
          </button>
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-auto px-7 pb-5">
        <table className="w-full border-separate border-spacing-0 text-sm">
          <caption className="sr-only">{t('Variables in {file}', { file: file.name })}</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="sticky top-0 z-10 w-9 border-b border-divider bg-surface pt-4 pr-3 pb-2 [@media(max-height:44rem)]:pt-2">
                <input
                  ref={(el) => {
                    all.current = el;
                    if (el) el.indeterminate = !every && shown.some((v) => isTicked.has(v));
                  }}
                  type="checkbox"
                  aria-label={words ? t('Tick every variable listed') : t('Tick every variable')}
                  checked={every}
                  onChange={(e) => tick(shown.map((v) => v.name), e.target.checked)}
                  className={cx(box, 'block')}
                />
              </th>
              {COLUMNS.map((c) => (
                <th key={c.key} scope="col" aria-sort={ariaSort(sort, c.key)} className={cx('sticky top-0 z-10 border-b border-divider bg-surface px-3 pt-4 pb-2 font-semibold whitespace-nowrap [@media(max-height:44rem)]:pt-2', c.key === 'name' && 'pl-0', c.end && 'text-right')}>
                  {c.value ? <SortButton label={tr(c.label)} sort={sort} sortKey={c.key} onSort={setSort} alignEnd={c.end} /> : tr(c.label)}
                </th>
              ))}
            </tr>
          </thead>
          {folders.map((folder) => {
            const shut = closed.has(folder.name);
            const inIt = folder.variables.filter((v) => isTicked.has(v)).length;
            const title = folder.name ?? t('In no folder');
            const before = room;
            if (!shut) room = Math.max(0, room - folder.variables.length);
            return (
              <tbody key={folder.name ?? ''}>
                {foldered && (
                  <tr>
                    <td className="border-b border-divider bg-canvas py-2 pr-3">
                      <input
                        ref={(el) => {
                          if (el) el.indeterminate = inIt > 0 && inIt < folder.variables.length;
                        }}
                        type="checkbox"
                        aria-label={folder.name === null ? t('Tick every variable in no folder') : t('Tick every variable in {folder}', { folder: folder.name })}
                        checked={inIt === folder.variables.length}
                        onChange={(e) => tick(folder.variables.map((v) => v.name), e.target.checked)}
                        className={cx(box, 'block')}
                      />
                    </td>
                    <th scope="rowgroup" colSpan={COLUMNS.length} className="border-b border-divider bg-canvas py-1 text-left font-semibold">
                      {words ? (
                        <span className="px-1">{title}</span>
                      ) : (
                        <button
                          type="button"
                          aria-expanded={!shut}
                          onClick={() => {
                            const next = new Set(closed);
                            if (shut) next.delete(folder.name); else next.add(folder.name);
                            setShut({ file: file.id, names: next });
                          }}
                          className="-mx-1 inline-flex min-h-8 items-center gap-2 rounded-sm px-1 hover:bg-sunken"
                        >
                          <Icon name="chevron" className={cx('size-3.5 text-muted transition-transform', !shut && 'rotate-90')} />
                          {title} <span className="font-normal text-muted">{folder.variables.length.toLocaleString(locale())}</span>
                        </button>
                      )}
                    </th>
                  </tr>
                )}
                {!shut && folder.variables.slice(0, before).map((v) => <Row key={v.name} v={v} shortName={short.get(v.name)!} ticked={isTicked.has(v)} onTick={onTick} onEdit={setEditing} />)}
              </tbody>
            );
          })}
        </table>
        {variable && <VariableEditor key={variable.name} variable={variable} onClose={() => setEditing(null)} />}
        {several && ticked.length > 0 && <SeveralEditor file={file} variables={ticked} start={several} onClose={() => setSeveral(null)} />}
        {filing && ticked.length > 0 && <FolderDialog file={file} variables={ticked} onClose={() => setFiling(false)} />}
      </div>
      {ticked.length > 0 && (
        <div data-toasts-clear role="group" aria-label={t('The variables ticked')} className="flex flex-wrap items-center gap-2 border-t border-divider bg-surface px-7 py-3 [@media(max-height:44rem)]:py-1.5">
          <p className="mr-auto text-sm font-semibold">{plural(ticked.length, '{n} variable ticked', '{n} variables ticked')}</p>
          <Button
            variant="quiet"
            onClick={() => {
              setTicks({ file: file.id, names: new Set() });
              all.current?.focus();
            }}
          >
            {t('Untick all')}
          </Button>
          {(mode === 'expert' || folderNames(file.variables).length > 0) && <Button onClick={() => setFiling(true)}>{t('Put in a folder…')}</Button>}
          <Button onClick={() => setSeveral('like')}>{t('Use the labels of…')}</Button>
          <Button variant="primary" onClick={() => setSeveral('keep')}>
            {t('Describe them…')}
          </Button>
        </div>
      )}
    </>
  );
}
