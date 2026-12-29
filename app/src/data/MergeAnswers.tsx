// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Answers put together under one name: tick them, say what to call them, and
// see what goes where. An answer left alone stays as it is.

import { useEffect, useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { Choosing, DataFile } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { t } from '../i18n/index.ts';
import { Icon } from '../ui/icons.tsx';
import { A_LONG_LIST, input, labelledAnswers, saidOf, tick } from './ChooseCases.tsx';
import { backAsItWas, mergingOf, putTogether } from './merging.ts';
import type { Answer, Merging } from './merging.ts';

export function MergeAnswers({ merging, file, of, also, onChange }: { merging: string; file: DataFile; /** The variable whose answers these are. */ of: string | undefined; /** Others done alike. */ also: string[]; onChange: (merging: string) => void }) {
  const { engine } = useStore();
  const [seen, setSeen] = useState<{ of: string; is: Choosing } | null>(null);
  const [look, setLook] = useState('');
  const v = file.variables.find((x) => x.name === of);
  useEffect(() => {
    if (!engine || !v) return;
    let here = true;
    const known = (a: Choosing | null) => here && setSeen({ of: v.name, is: a ?? labelledAnswers(v) });
    engine.choosing(file.id, { var: v.name, also }).then(known, () => known(null));
    return () => {
      here = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each choice of variables
  }, [engine, file.id, v?.name, also.join('\n')]);
  if (!v) return <p className="text-sm text-muted">{t('Its answers are listed here once it is chosen.')}</p>;
  if (!seen || seen.of !== v.name) return null;
  const answers = seen.is.answers ?? [];
  if (!answers.length) return <p className="text-sm text-muted">{t('{name} has too many different answers to tick. Cut into bands puts numbers together, and Sort open-text answers does it for words.', { name: v.label || v.name })}</p>;

  const m = mergingOf(merging);
  const change = (next: Merging) => onChange(JSON.stringify(next));
  const shown = look.trim() ? answers.filter((a) => saidOf(a).toLowerCase().includes(look.trim().toLowerCase())) : answers;
  const under = (value: Answer) => m.to.find((g) => g.from.includes(value));
  return (
    <fieldset className="grid min-w-0 grid-cols-1 gap-3">
      <legend className="mb-1 text-sm font-semibold">{t('Answers to put together')}</legend>
      {answers.length > A_LONG_LIST && <input type="search" value={look} onChange={(e) => setLook(e.target.value)} aria-label={t('Look for an answer')} placeholder={t('Look for an answer')} className={cx(input, 'w-56')} />}
      <ul className="grid max-h-64 grid-cols-1 overflow-y-auto rounded-lg border border-divider">
        {shown.map((a) => {
          const goes = under(a.value);
          return (
            <li key={String(a.value)} className="flex min-h-control items-center gap-3 border-b border-divider/70 px-3 last:border-b-0">
              <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5 py-1.5 text-sm">
                <input type="checkbox" checked={m.ticked.includes(a.value)} onChange={(e) => change({ ...m, ticked: e.target.checked ? [...m.ticked, a.value] : m.ticked.filter((x) => x !== a.value) })} className={cx(tick, 'mt-0')} />
                <span className="min-w-0 wrap-anywhere">
                  {saidOf(a)}
                  {a.n !== undefined && <span className="text-muted"> {a.n.toLocaleString('en-GB')}</span>}
                </span>
              </label>
              {goes && (
                <span className="flex min-w-0 max-w-1/2 items-center gap-1 text-sm">
                  <Icon name="chevron" className="size-3.5 shrink-0 text-muted" />
                  <span className={cx('truncate', goes.name ? 'font-medium' : 'text-muted')}>{goes.name || t('left out')}</span>
                  <button type="button" onClick={() => change(backAsItWas(m, a.value))} className="inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-ink">
                    <Icon name="close" className="size-3.5" />
                    <span className="sr-only">{t('Leave {answer} as it was', { answer: saidOf(a) })}</span>
                  </button>
                </span>
              )}
            </li>
          );
        })}
      </ul>
      {!shown.length && <p className="text-sm text-muted">{t('No answer has those letters.')}</p>}
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid min-w-48 flex-1 gap-1 text-sm font-medium">
          {t('Call the ticked ones')}
          <input
            value={m.call}
            onChange={(e) => change({ ...m, call: e.target.value })}
            onKeyDown={(e) => {
              if (e.key !== 'Enter' || !m.ticked.length || !m.call.trim()) return;
              e.preventDefault(); // the first name of several, and not the end of the form
              change(putTogether(m, m.call));
            }}
            className={cx(input, 'w-full')}
          />
        </label>
        <Button aria-disabled={!m.ticked.length || !m.call.trim() || undefined} onClick={() => m.ticked.length > 0 && m.call.trim() && change(putTogether(m, m.call))}>
          {t('Put together')}
        </Button>
        <Button aria-disabled={!m.ticked.length || undefined} onClick={() => m.ticked.length > 0 && change({ ...putTogether(m, ''), call: m.call })}>
          {t('Leave out')}
        </Button>
      </div>
    </fieldset>
  );
}
