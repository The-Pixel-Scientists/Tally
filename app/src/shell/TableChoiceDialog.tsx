// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Fairfold's warehouse snapshot is one file holding many tables: awards,
// applications, organisations and so on. The person says which to open, by
// name; the engine then reads that one. Tables with nothing in them are
// counted, not listed.

import { useEffect, useId, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { ENGINE_LANGUAGE, locale, plural, t } from '../i18n/index.ts';

const count = (n: number) => plural(n, '{n} row', '{n} rows');

export function TableChoiceDialog() {
  const { tableChoice, answerTable } = useStore();
  const [picked, setPicked] = useState<string | null>(null);
  const [history, setHistory] = useState(false);
  const id = useId();

  const all = tableChoice?.tables ?? [];
  const tables = all.filter((t) => t.rows > 0);
  const empty = all.length - tables.length;
  const table = tables.find((t) => t.name === picked);
  const groups = [...new Set(tables.map((t) => t.group))];
  const every = history && table?.history === true;

  useEffect(() => {
    setPicked(tableChoice?.tables.find((t) => t.rows > 0)?.name ?? null);
    setHistory(false);
  }, [tableChoice]);

  const made = tableChoice ? new Date(tableChoice.created).toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric' }) : '';

  return (
    <Dialog
      wide
      open={tableChoice !== null}
      onOpenChange={(open) => {
        if (!open) answerTable(null);
      }}
      title={t('Choose a table to open')}
      description={
        tableChoice && (
          <>
            <p>
              {t('{name} is a Fairfold warehouse snapshot made on {date}. Each table opens as a file of its own, with the names of what it points to beside it. Open the snapshot again for another.', { name: tableChoice.name, date: made })}
            </p>
            {empty > 0 && <p className="mt-1">{plural(empty, 'One table is empty and is not listed.', '{n} tables are empty and are not listed.')}</p>}
          </>
        )
      }
      actions={
        <>
          <Button onClick={() => answerTable(null)}>{t('Cancel')}</Button>
          <Button variant="primary" disabled={!table} onClick={() => table && answerTable({ table: table.name, ...(every && { history: true }) })}>
            {table ? t('Open {table}', { table: table.label.charAt(0).toLowerCase() + table.label.slice(1) }) : t('Open table')}
          </Button>
        </>
      }
    >
      <div className="max-h-[45dvh] overflow-y-auto rounded-md border border-divider px-3 py-2">
        {groups.map((group) => (
          <fieldset key={group} className="mb-3 last:mb-0">
            <legend lang={ENGINE_LANGUAGE} className="py-1 text-sm font-semibold text-muted">{group}</legend>
            {tables
              .filter((t) => t.group === group)
              .map((t) => (
                <label key={t.name} className="flex cursor-pointer items-start gap-2.5 rounded-md px-2 py-1.5 hover:bg-canvas">
                  <input
                    type="radio"
                    name={`${id}-table`}
                    className="mt-0.5 size-4 shrink-0 accent-(--color-accent)"
                    checked={picked === t.name}
                    onChange={() => setPicked(t.name)}
                    data-autofocus={t.name === tables[0]?.name ? true : undefined}
                  />
                  <span className="min-w-0 flex-1">
                    <span lang={ENGINE_LANGUAGE} className="block font-medium">{t.label}</span>
                    {t.about && <span lang={ENGINE_LANGUAGE} className="block text-sm text-muted">{t.about}</span>}
                  </span>
                  <span className="shrink-0 text-sm text-muted tabular-nums">{count(every && t.name === picked ? t.rows : t.current)}</span>
                </label>
              ))}
          </fieldset>
        ))}
      </div>
      <label className="flex items-start gap-2.5">
        <input
          type="checkbox"
          className="mt-0.5 size-4 shrink-0 accent-(--color-accent)"
          checked={every}
          disabled={!table?.history}
          onChange={(e) => setHistory(e.target.checked)}
          aria-labelledby={`${id}-every`}
          aria-describedby={`${id}-history`}
        />
        <span>
          <span id={`${id}-every`} className="block font-medium">
            {t('Open every version')}
          </span>
          <span id={`${id}-history`} className="block text-sm text-muted">
            {table && !table.history
              ? t('Fairfold keeps no earlier versions of this table.')
              : t('Fairfold keeps a version of a row each time it changes. Left off, you get one row for each thing, as it stands now.')}
          </span>
        </span>
      </label>
    </Dialog>
  );
}
