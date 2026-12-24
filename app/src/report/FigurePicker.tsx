// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Choosing a figure to quote in a note (#94): a result, one of its tables,
// a row and a column, with the figure shown before it goes in.

import { useId, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { isResult } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { figureAt, figureColumns, rowLabel, tablesOf } from './figures.ts';
import { columnName } from './format.ts';
import { figureRef } from './richText.ts';
import { t } from '../i18n/index.ts';

const select = 'min-h-control w-full rounded-md border border-edge bg-surface px-2 text-sm text-ink';

export function FigurePicker({ near, onPick, onCancel }: { near?: string; onPick: (ref: string) => void; onCancel: () => void }) {
  const id = useId();
  const { results } = useStore();
  const usable = results.filter(isResult).filter((r) => tablesOf(r).length > 0);
  const [resultId, setResultId] = useState(() => (usable.some((r) => r.id === near) ? near! : (usable[0]?.id ?? '')));
  const result = usable.find((r) => r.id === resultId);
  const tables = result ? tablesOf(result) : [];
  const [block, setBlock] = useState(() => tables[0]?.block ?? -1);
  const table = tables.find((t) => t.block === block)?.table ?? tables[0]?.table;
  const at = tables.find((t) => t.table === table)?.block ?? -1;
  const [row, setRow] = useState(0);
  const numeric = table ? figureColumns(table) : [];
  const [column, setColumn] = useState(numeric[0]?.key ?? '');
  const col = numeric.find((c) => c.key === column) ?? numeric[0];
  const ref = result && table && col ? figureRef(result.id, at, Math.min(row, table.rows.length - 1), col.key) : '';
  const shown = ref ? figureAt(results, ref) : null;

  if (!usable.length)
    return (
      <div className="flex flex-wrap items-center gap-2 rounded-md border border-divider p-3 text-sm text-muted">
        {t('No result in the Report has a table to quote from yet.')}
        <Button variant="quiet" onClick={onCancel}>
          {t('Close')}
        </Button>
      </div>
    );

  return (
    <fieldset className="grid gap-3 rounded-md border border-divider p-3">
      <legend className="px-1 text-sm font-semibold">{t('Quote a figure')}</legend>
      <p className="text-xs text-muted">{t('The note keeps where the figure comes from, so it changes when the Report is run again on new data.')}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-xs text-muted">
          {t('Result')}
          <select
            className={select}
            value={resultId}
            onChange={(e) => {
              setResultId(e.target.value);
              setBlock(-1);
              setRow(0);
              setColumn('');
            }}
          >
            {usable.map((r, i) => (
              <option key={r.id} value={r.id}>
                {i + 1}. {r.title}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-xs text-muted">
          {t('Table')}
          <select
            className={select}
            value={at}
            onChange={(e) => {
              setBlock(Number(e.target.value));
              setRow(0);
              setColumn('');
            }}
          >
            {tables.map((t) => (
              <option key={t.block} value={t.block}>
                {t.table.title}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-xs text-muted">
          {t('Row')}
          <select className={select} value={row} onChange={(e) => setRow(Number(e.target.value))}>
            {table?.rows.map((_, i) => (
              <option key={i} value={i}>
                {rowLabel(table, i)}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-xs text-muted">
          {t('Column')}
          <select className={select} value={col?.key ?? ''} onChange={(e) => setColumn(e.target.value)}>
            {numeric.map((c) => (
              <option key={c.key} value={c.key}>
                {(table && columnName(table, table.columns.indexOf(c))) || c.key}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p id={`${id}-shown`} aria-live="polite" className="text-sm">
        {shown ? (
          <>
            {t('Figure:')} <span className="font-semibold tabular-nums">{shown.text}</span>
          </>
        ) : (
          t('That place holds no figure.')
        )}
      </p>
      <div className="flex gap-2">
        <Button variant="primary" aria-disabled={!shown || undefined} aria-describedby={`${id}-shown`} onClick={() => shown && onPick(ref)}>
          {t('Put the figure in')}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          {t('Cancel')}
        </Button>
      </div>
    </fieldset>
  );
}
