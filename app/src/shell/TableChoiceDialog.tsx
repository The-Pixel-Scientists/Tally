// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One file can hold many tables: a workbook's sheets, the data frames R saved
// together, the tables of a database, or the awards, applications and so on of Fairfold's warehouse
// snapshot. The person says which to open, by name; the engine then reads
// that one. A snapshot's tables with nothing in them are counted, not listed.

import { useEffect, useId, useState } from 'react';

import { useStore } from '../app/store.tsx';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { ENGINE_LANGUAGE, locale, msg, plural, t, tr } from '../i18n/index.ts';

const count = (n: number) => plural(n, '{n} row', '{n} rows');

const WORDS = {
  sheet: {
    title: msg('Choose a sheet to open'),
    about: msg('{name} has more than one sheet of data. A sheet opens as a file of its own. Open the workbook again for another.'),
    all: msg('Sheets'),
    open: msg('Open sheet'),
  },
  frame: {
    title: msg('Choose a data frame to open'),
    about: msg('{name} holds more than one data frame. Each opens as a file of its own. Open it again for another.'),
    all: msg('Data frames'),
    open: msg('Open data frame'),
  },
  table: {
    title: msg('Choose a table to open'),
    about: msg('{name} holds more than one table. Each opens as a file of its own. Open it again for another.'),
    all: msg('Tables'),
    open: msg('Open table'),
  },
  file: {
    title: msg('Choose a file to open'),
    about: msg('{name} holds more than one data file. Each opens as a file of its own. Open it again for another.'),
    all: msg('Data files'),
    open: msg('Open file'),
  },
};

/** What the engine calls every sheet with the same headings at once (sheets.py). */
const TOGETHER = '*';

export function TableChoiceDialog() {
  const { tableChoice, answerTable } = useStore();
  const [picked, setPicked] = useState<string | null>(null);
  const [history, setHistory] = useState(false);
  const id = useId();

  const all = tableChoice?.tables ?? [];
  const words = tableChoice?.kind && WORDS[tableChoice.kind];
  const tables = all.filter((t) => t.rows !== 0);
  const empty = all.length - tables.length;
  const table = tables.find((t) => t.name === picked);
  const groups = [...new Set(tables.map((t) => t.group))];
  const every = history && table?.history === true;

  useEffect(() => {
    setPicked(tableChoice?.tables.find((t) => t.rows !== 0)?.name ?? null);
    setHistory(false);
  }, [tableChoice]);

  const made = tableChoice?.created ? new Date(tableChoice.created).toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric' }) : '';

  return (
    <Dialog
      wide
      open={tableChoice !== null}
      onOpenChange={(open) => {
        if (!open) answerTable(null);
      }}
      title={words ? tr(words.title) : t('Choose a table to open')}
      description={
        tableChoice && (
          <>
            <p>
              {words ? tr(words.about, { name: tableChoice.name }) : t('{name} is a Fairfold warehouse snapshot made on {date}. Each table opens as a file of its own, with the names of what it points to beside it. Open the snapshot again for another.', { name: tableChoice.name, date: made })}
            </p>
            {empty > 0 && <p className="mt-1">{plural(empty, 'One table is empty and is not listed.', '{n} tables are empty and are not listed.')}</p>}
          </>
        )
      }
      actions={
        <>
          <Button onClick={() => answerTable(null)}>{t('Cancel')}</Button>
          <Button variant="primary" disabled={!table} onClick={() => table && answerTable({ table: table.name, ...(every && { history: true }) })}>
            {picked === TOGETHER || picked?.endsWith(`/${TOGETHER}`) ? t('Open them together') : words ? tr(words.open) : table ? t('Open {table}', { table: table.label.charAt(0).toLowerCase() + table.label.slice(1) }) : t('Open table')}
          </Button>
        </>
      }
    >
      <div className="max-h-[45dvh] overflow-y-auto rounded-md border border-divider px-3 py-2">
        {groups.map((group) => (
          <fieldset key={group} className="mb-3 last:mb-0">
            {words ? <legend className="sr-only">{tr(words.all)}</legend> : <legend lang={ENGINE_LANGUAGE} className="py-1 text-sm font-semibold text-muted">{group}</legend>}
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
                    <span lang={words ? undefined : ENGINE_LANGUAGE} className="block font-medium break-words">{t.label}</span>
                    {t.about && <span lang={words ? undefined : ENGINE_LANGUAGE} className="block text-sm break-words text-muted">{t.about}</span>}
                  </span>
                  {t.current !== null && <span className="shrink-0 text-sm text-muted tabular-nums">{count((every && t.name === picked && t.rows) || t.current)}</span>}
                </label>
              ))}
          </fieldset>
        ))}
      </div>
      {!words && <label className="flex items-start gap-2.5">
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
      </label>}
    </Dialog>
  );
}
