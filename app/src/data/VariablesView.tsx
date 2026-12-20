// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The variables, one row each: what they hold and how the engine treats them.
// A name opens the variable's description to change.

import { useState } from 'react';

import type { DataFile } from '../engine/types.ts';
import { MeasureIcon, measureWords } from '../ui/icons.tsx';
import { VariableEditor } from './VariableEditor.tsx';

const typeWords = { number: 'Number', text: 'Text', date: 'Date' } as const;

export function VariablesView({ file }: { file: DataFile }) {
  const [editing, setEditing] = useState<string | null>(null);
  const variable = file.variables.find((v) => v.name === editing);
  return (
    <div className="min-h-0 flex-1 overflow-auto px-7 py-5">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <caption className="sr-only">Variables in {file.name}</caption>
        <thead>
          <tr className="text-left text-xs tracking-wide text-muted uppercase">
            {['Name', 'Label', 'Type', 'Measure', 'Value labels', 'Valid', 'Distinct', 'Range'].map((h) => (
              <th key={h} scope="col" className="sticky top-0 z-10 border-b border-divider bg-surface px-3 py-2 font-semibold first:pl-0">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {file.variables.map((v) => {
            const labels = Object.entries(v.values);
            return (
              <tr key={v.name} className="align-top hover:bg-canvas">
                <th scope="row" className="border-b border-divider py-2 pr-3 text-left font-semibold">
                  <button
                    type="button"
                    onClick={() => setEditing(v.name)}
                    className="-mx-1 rounded-sm px-1 text-left text-accent underline decoration-accent/40 underline-offset-2 hover:decoration-accent"
                  >
                    {v.name}
                    <span className="sr-only">, change its description</span>
                  </button>
                </th>
                <td className="border-b border-divider px-3 py-2">{v.label || <span className="text-muted">None</span>}</td>
                <td className="border-b border-divider px-3 py-2">{typeWords[v.type]}</td>
                <td className="border-b border-divider px-3 py-2">
                  <span className="inline-flex items-center gap-1.5">
                    <MeasureIcon measure={v.measure} className="text-ink" />
                    <span aria-hidden="true">{measureWords[v.measure]}</span>
                  </span>
                </td>
                <td className="max-w-72 border-b border-divider px-3 py-2">
                  {labels.length === 0 ? (
                    <span className="text-muted">None</span>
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
                <td className="border-b border-divider px-3 py-2 text-right">{v.stats.valid.toLocaleString('en-GB')}</td>
                <td className="border-b border-divider px-3 py-2 text-right">{v.stats.distinct.toLocaleString('en-GB')}</td>
                <td className="border-b border-divider px-3 py-2 whitespace-nowrap text-muted">
                  {v.stats.min !== undefined && v.stats.max !== undefined ? `${v.stats.min.toLocaleString('en-GB')} to ${v.stats.max.toLocaleString('en-GB')}` : ''}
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
