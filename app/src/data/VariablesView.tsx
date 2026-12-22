// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The variables, one row each: what they hold and how the engine treats them.
// A name opens the variable's description to change.

import { useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import type { DataFile, Variable } from '../engine/types.ts';
import { ariaSort, SortButton, sortPositions } from '../ui/SortHeading.tsx';
import type { Sort } from '../ui/SortHeading.tsx';
import { MeasureIcon, useMeasureWords } from '../ui/icons.tsx';
import { cutApart } from '../ui/cutApart.ts';
import { VariableEditor } from './VariableEditor.tsx';
import { locale, msg, t, tr } from '../i18n/index.ts';

const typeWords = { number: msg('Number'), text: msg('Text'), date: msg('Date') } as const;
const measureOrder = { nominal: 0, ordinal: 1, scale: 2 } as const;

/** The columns; those with a value sort with a click on the heading (#154). File order is the default. */
const COLUMNS: { key: string; label: string; end?: boolean; value?: (v: Variable) => unknown }[] = [
  { key: 'name', label: msg('Name'), value: (v) => v.name },
  { key: 'label', label: msg('Label'), value: (v) => v.label },
  { key: 'type', label: msg('Type'), value: (v) => typeWords[v.type] },
  { key: 'measure', label: msg('Measure'), value: (v) => measureOrder[v.measure] },
  { key: 'labels', label: msg('Value labels') },
  { key: 'valid', label: msg('Valid'), end: true, value: (v) => v.stats.valid },
  { key: 'distinct', label: msg('Distinct'), end: true, value: (v) => v.stats.distinct },
  { key: 'range', label: msg('Range') },
];

export function VariablesView({ file }: { file: DataFile }) {
  const measureWords = useMeasureWords();
  const [editing, setEditing] = useState<string | null>(null);
  const variable = file.variables.find((v) => v.name === editing);
  const [sort, setSort] = useState<Sort | null>(null);
  const column = COLUMNS.find((c) => c.key === sort?.key);
  const shown = sort && column ? sortPositions(file.variables.length, (i) => column.value?.(file.variables[i]!), sort.dir).map((i) => file.variables[i]!) : file.variables;
  const names = file.variables.map((v) => v.name);
  return (
    <div className="min-h-0 flex-1 overflow-auto px-7 py-5">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <caption className="sr-only">{t('Variables in {file}', { file: file.name })}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            {COLUMNS.map((c) => (
              <th key={c.key} scope="col" aria-sort={ariaSort(sort, c.key)} className={cx('sticky top-0 z-10 border-b border-divider bg-surface px-3 py-2 font-semibold whitespace-nowrap first:pl-0', c.end && 'text-right')}>
                {c.value ? <SortButton label={tr(c.label)} sort={sort} sortKey={c.key} onSort={setSort} alignEnd={c.end} /> : tr(c.label)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((v) => {
            const labels = Object.entries(v.values);
            return (
              <tr key={v.name} className="align-top hover:bg-canvas">
                <th scope="row" className="border-b border-divider py-2 pr-3 text-left font-semibold">
                  <button
                    type="button"
                    onClick={() => setEditing(v.name)}
                    title={v.name.length > 32 ? v.name : undefined}
                    // A long name (up to 60 characters) is cut short here, so it cannot push the other columns off the page.
                    className="-mx-1 block max-w-64 truncate rounded-sm px-1 text-left text-accent underline decoration-accent/40 underline-offset-2 hover:decoration-accent"
                  >
                    <span aria-hidden={v.name.length > 32 || undefined}>{cutApart(v.name, names, 32)}</span>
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
                    <MeasureIcon measure={v.measure} className="text-ink" />
                    <span aria-hidden="true">{measureWords[v.measure]}</span>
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
                <td className="border-b border-divider px-3 py-2 text-right">{v.stats.valid.toLocaleString(locale())}</td>
                <td className="border-b border-divider px-3 py-2 text-right">{v.stats.distinct.toLocaleString(locale())}</td>
                <td className="border-b border-divider px-3 py-2 whitespace-nowrap text-muted">
                  {v.stats.min !== undefined && v.stats.max !== undefined ? t('{low} to {high}', { low: v.stats.min, high: v.stats.max }) : ''}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {variable && <VariableEditor key={variable.name} variable={variable} onClose={() => setEditing(null)} />}
    </div>
  );
}
