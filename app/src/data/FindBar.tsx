// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Find in the data (#403): a bar over the cases, there only once Ctrl+F or
// Find in the Data asks for it. The engine does the looking, so a file is
// searched whole however little of it the page holds. Typing looks from where
// the person is; Enter goes to the next and Shift+Enter to the one before.

import { useEffect, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { DataFile } from '../engine/types.ts';
import type { Found } from '../engine/client.ts';
import { Icon } from '../ui/icons.tsx';
import type { Sort } from '../ui/SortHeading.tsx';
import { locale, t } from '../i18n/index.ts';
import { FIND_ID, findField } from './find.ts';

const button = 'inline-flex min-h-control min-w-control items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-ink aria-disabled:opacity-60';

export function FindBar({ file, active, sort, onFound, onClose }: { file: DataFile; active: [number, number]; sort: Sort | null; onFound: (place: [number, number]) => void; onClose: () => void }) {
  const { engine } = useStore();
  const [text, setText] = useState('');
  const [only, setOnly] = useState<string | null>(null);
  const [found, setFound] = useState<Found | 'looking' | null>(null);
  const [wrong, setWrong] = useState<string | null>(null);
  const [back, setBack] = useState(false);
  // Where typing looks from: the place the person was at, not the last one it went to on the way.
  const from = useRef(active);
  // Where a step goes on from. Steps pressed faster than the engine answers wait for one another, so none is lost.
  const place = useRef(active);
  place.current = active;
  const steps = useRef<Promise<void>>(Promise.resolve());
  const turn = useRef(0);
  const pending = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(pending.current), []);

  const order = sort ? file.variables.findIndex((v) => v.name === sort.key) : -1;
  const column = only === null ? -1 : file.variables.findIndex((v) => v.name === only);
  const here = file.variables[active[1]]?.name;

  async function look(words: string, go: 'next' | 'back' | 'here', start: [number, number], inOne = column, mine = ++turn.current) {
    clearTimeout(pending.current);
    pending.current = undefined;
    setWrong(null);
    if (!engine || !words.trim() || words.trim() === '#') return setFound(null);
    setFound('looking');
    try {
      const got = await engine.find(file.id, {
        text: words,
        from: { row: start[0], column: start[1] },
        go,
        ...(inOne >= 0 ? { column: inOne } : {}),
        ...(order >= 0 ? { sort: order, desc: sort?.dir === 'desc' } : {}),
      });
      if (mine !== turn.current) return;
      setFound(got);
      setBack(go === 'back');
      if (got.row === undefined || got.column === undefined) return;
      place.current = [got.row, got.column];
      if (go !== 'here') from.current = place.current;
      onFound(place.current);
    } catch (error) {
      if (mine !== turn.current) return;
      setFound(null);
      setWrong(error instanceof Error ? error.message : String(error));
    }
  }
  const step = (go: 'next' | 'back') => {
    // Pressed before the typing was looked for: look for it now.
    if (pending.current !== undefined) {
      steps.current = look(text, 'here', from.current);
      return;
    }
    const mine = turn.current;
    steps.current = steps.current.then(() => (mine === turn.current ? look(text, go, place.current, column, mine) : undefined));
  };

  const n = (x: number) => x.toLocaleString(locale());
  const said =
    wrong ??
    (found === null
      ? ''
      : found === 'looking'
        ? t('Looking…')
        : found.row === undefined
          ? t('Nowhere in the data')
          : found.total === undefined
            ? t('Case {n}', { n: n(found.case!) })
            : `${t('{nth} of {total}: {variable}, case {n}', { nth: n(found.nth!), total: n(found.total), variable: file.variables[found.column!]?.name ?? '', n: n(found.case!) })}${found.round ? `. ${back ? t('Round again from the end') : t('Round again from the start')}` : ''}`);

  return (
    <div role="search" aria-label={t('Find in the data')} className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-divider bg-surface px-7 py-2">
      <input
        id={FIND_ID}
        type="text"
        value={text}
        aria-label={t('Find a value or label, or # and a case number')}
        placeholder={t('A value or label, or # and a case number')}
        autoComplete="off"
        spellCheck={false}
        onFocus={() => (from.current = active)}
        onChange={(e) => {
          const words = e.target.value;
          setText(words);
          clearTimeout(pending.current);
          pending.current = setTimeout(() => void look(words, 'here', from.current), 250);
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            step(e.shiftKey ? 'back' : 'next');
          } else if (e.key === 'Escape') {
            e.preventDefault();
            onClose();
          }
        }}
        className={cx(findField, 'w-72 max-w-full')}
      />
      <div className="flex items-center">
        <button type="button" className={button} onClick={() => step('back')} aria-disabled={!text.trim() || undefined}>
          <Icon name="chevron" className="-rotate-90" />
          <span className="sr-only">{t('The one before')}</span>
        </button>
        <button type="button" className={button} onClick={() => step('next')} aria-disabled={!text.trim() || undefined}>
          <Icon name="chevron" className="rotate-90" />
          <span className="sr-only">{t('The next one')}</span>
        </button>
      </div>
      {(only ?? here) !== undefined && (
        <label className="inline-flex min-h-control cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={only !== null}
            onChange={(e) => {
              const next = e.target.checked ? here! : null;
              setOnly(next);
              void look(text, 'here', from.current, next === null ? -1 : active[1]);
            }}
            className="size-4 accent-(--color-accent)"
          />
          {t('Only in {variable}', { variable: only ?? here! })}
        </label>
      )}
      {/* The count comes first and stays on one line, however little room there is (#415); a reason is given in full. */}
      <p role="status" title={wrong || !said ? undefined : said} className={cx('min-w-24 flex-1 text-sm', !wrong && 'truncate', wrong || (found && found !== 'looking' && found.row === undefined) ? 'font-medium text-danger' : 'text-muted')}>
        {said}
      </p>
      <button type="button" className={button} onClick={onClose}>
        <Icon name="close" className="size-3.5" />
        <span className="sr-only">{t('Close Find')}</span>
      </button>
    </div>
  );
}
